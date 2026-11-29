"""Data loading with stable prompt IDs.

Every prompt gets an ID derived from its text (sha1, first 10 hex chars), so that
labels, LLM outputs and augmented variants can be joined regardless of row order.
The row index from the source spreadsheet is kept as ``row`` for traceability.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pandas as pd

LABELS = ("Standard", "Challenging", "Aspirational")
LABEL_TO_INT = {lab: i for i, lab in enumerate(LABELS)}


def prompt_id(text: str) -> str:
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()[:10]


def load_prompts(path: str | Path, text_col: str = "Prompt Text") -> pd.DataFrame:
    """Load the prompt spreadsheet (xlsx or csv) into ``id, row, prompt, is_duplicate``."""
    path = Path(path)
    if path.suffix.lower() in {".xlsx", ".xls"}:
        df = pd.read_excel(path)
    else:
        df = pd.read_csv(path)
    if text_col not in df.columns:
        raise ValueError(f"Column {text_col!r} not found in {path}; columns are {list(df.columns)}")
    out = pd.DataFrame({"row": range(len(df)), "prompt": df[text_col].astype(str).str.strip()})
    out = out[out["prompt"].str.len() > 0].reset_index(drop=True)
    out["id"] = out["prompt"].map(prompt_id)
    out["is_duplicate"] = out["id"].duplicated(keep="first")
    return out[["id", "row", "prompt", "is_duplicate"]]


def normalize_label(value: object) -> str | None:
    """Map free-form label spellings ("std", "aspirational ", "C") onto the three buckets."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    v = str(value).strip().lower()
    if not v:
        return None
    for lab in LABELS:
        if v == lab.lower() or v == lab[0].lower() or lab.lower().startswith(v[:3]):
            return lab
    raise ValueError(f"Unrecognised difficulty label: {value!r}")


def load_labels(path: str | Path, label_col: str | None = None) -> pd.DataFrame:
    """Load a manually labelled file into ``id, label``.

    Accepts either an ``id`` column, or a ``prompt``/``Prompt Text`` column from which the
    ID is recomputed. The label column is auto-detected (``label``, ``manual_label``,
    ``difficulty``, ``bucket``) unless given.
    """
    path = Path(path)
    df = pd.read_excel(path) if path.suffix.lower() in {".xlsx", ".xls"} else pd.read_csv(path)
    cols = {c.lower().strip(): c for c in df.columns}
    if label_col is None:
        for cand in ("manual_label", "label", "difficulty", "bucket", "gold"):
            if cand in cols:
                label_col = cols[cand]
                break
    if label_col is None:  # e.g. "Leo label (Standard / Challenging / Aspirational)"
        label_col = next((c for c in df.columns if any(w in str(c).lower() for w in ("label", "difficulty", "bucket"))), None)
    if label_col is None:
        raise ValueError(f"No label column found in {path}; columns are {list(df.columns)}")
    # Prefer the prompt text: sheet IDs such as "P0859" are row numbers, not the text-hash ID used here.
    text_col = cols.get("prompt") or cols.get("prompt text")
    if text_col is not None:
        ids = df[text_col].astype(str).map(prompt_id)
    elif "id" in cols:
        ids = df[cols["id"]].astype(str)
    else:
        raise ValueError("Labels file needs an 'id' or 'prompt' column")
    out = pd.DataFrame({"id": ids, "label": df[label_col].map(normalize_label)})
    if "id" in cols and text_col is not None:
        out["source_id"] = df[cols["id"]].astype(str)
    reason_col = next((cols[c] for c in ("main reason", "main reason (optional)", "reason", "grid", "class") if c in cols), None)
    if reason_col is None:
        reason_col = next((c for c in df.columns if str(c).lower().startswith("main reason")), None)
    if reason_col is not None:
        grid = df[reason_col].map(parse_grid_class)
        out["label_clarity"] = [g[0] if g else None for g in grid]
        out["label_complexity"] = [g[1] if g else None for g in grid]
    return out.dropna(subset=["label"]).drop_duplicates("id").reset_index(drop=True)


def parse_grid_class(text: object) -> tuple[str, str] | None:
    """Find the clarity x complexity class in free text, e.g. "Unclear complex: no date given"."""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return None
    t = str(text).lower()
    clarity = "unclear" if re.search(r"\bunclear\b", t) else ("clear" if re.search(r"\bclear\b", t) else None)
    complexity = "complex" if re.search(r"\bcomplex\b", t) else ("simple" if re.search(r"\bsimple\b", t) else None)
    return (clarity, complexity) if clarity and complexity else None
