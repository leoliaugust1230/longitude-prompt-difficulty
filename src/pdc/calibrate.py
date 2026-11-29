"""Fit the axis cut-offs on the calibration set only, then freeze them.

The calibration prompts (3 per clarity x complexity cell) are kept separate from the
gold set. The LLM's metric scores are computed once; the cut-offs are then chosen by
grid search to best reproduce the calibration labels (bucket, plus the grid class when
the annotator recorded it). The frozen cut-offs are written to
``outputs/calibration/thresholds.json`` and applied, unchanged, on the gold set.
"""
from __future__ import annotations

import itertools
import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from .rubric import DEFAULT_THRESHOLDS, DIM_KEYS, Thresholds, prompt_class, rubric_bucket


def _scores(row) -> dict[str, int]:
    return {k: int(row[f"llm_{k}"]) for k in DIM_KEYS}


def fit(merged: pd.DataFrame) -> tuple[Thresholds, dict]:
    """``merged`` has ``label`` (+ optional ``label_clarity``/``label_complexity``) and ``llm_<metric>`` columns."""
    rows = merged.dropna(subset=[f"llm_{DIM_KEYS[0]}"])
    has_axes = "label_clarity" in rows and rows["label_clarity"].notna().any()
    d = DEFAULT_THRESHOLDS

    def score(t: Thresholds) -> tuple:
        bucket_hits = axis_hits = 0
        for _, r in rows.iterrows():
            s = _scores(r)
            bucket_hits += rubric_bucket(s, t) == r["label"]
            if has_axes and isinstance(r.get("label_clarity"), str):
                c, x = prompt_class(s, t)
                axis_hits += (c == r["label_clarity"]) + (x == r["label_complexity"])
        # tie-break: stay close to the a-priori defaults
        dist = (abs(t.complex_total - d.complex_total) + abs(t.unclear_total - d.unclear_total)
                + abs(t.complex_single - d.complex_single) + abs(t.unclear_single - d.unclear_single))
        return (bucket_hits, axis_hits, -dist)

    grid = [Thresholds(ct, cs, ut, us) for ct, cs, ut, us in
            itertools.product(range(3, 14), (2, 3, 4), range(1, 9), (1, 2, 3, 4))]
    best = max(grid, key=score)
    b, a, _ = score(best)
    b0, a0, _ = score(d)
    n = len(rows)
    report = {"n": n, "thresholds": asdict(best), "default_thresholds": asdict(d),
              "bucket_accuracy": b / n if n else None, "bucket_accuracy_default": b0 / n if n else None,
              "axis_accuracy": a / (2 * n) if has_axes and n else None,
              "axis_accuracy_default": a0 / (2 * n) if has_axes and n else None}
    return best, report


def save(t: Thresholds, report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2))


def load(path: Path) -> Thresholds | None:
    if not path.exists():
        return None
    return Thresholds(**json.loads(path.read_text())["thresholds"])
