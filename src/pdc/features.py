"""Deterministic, LLM-free features for each prompt.

Uses:
  * a transparent baseline classifier to compare the LLM against,
  * strata for drawing the manual annotation sample (so the 25-50 hand labels
    cover the whole difficulty range rather than the easy majority),
  * an independent check on the difficulty-augmentation step that does not share
    the LLM's biases.
"""
from __future__ import annotations

import re

import pandas as pd

from .rubric import DIM_KEYS, composite_score, rubric_bucket

QUOTE_RE = re.compile(r"[\"“”']([^\"“”']{2,200})[\"“”']")
NUM_RE = re.compile(r"\b\d[\d,\.]*%?\b")
NUMBER_WORDS = r"two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozen"
COUNT_RE = re.compile(rf"\b(\d+|{NUMBER_WORDS})\s+(?!(?:am|pm|years?|days?|weeks?|minutes?|hours?|%)\b)[a-z]+", re.I)
SPATIAL_RE = re.compile(
    r"\b(left|right|top|bottom|above|below|under|behind|in front of|beside|next to|between|"
    r"center|centre|corner|foreground|background|side-by-side|clockwise|grid|row|column|"
    r"upper|lower|quadrant|border|arch|overlaid|surrounded)\b", re.I)
DATA_RE = re.compile(
    r"\b(chart|graph|dashboard|table|infographic|diagram|flowchart|timeline|map|stat cards?|"
    r"metrics?|kpi|website|webpage|app screen|ui|interface|menu|schedule|steps?|instructions?)\b", re.I)
TEXT_RE = re.compile(r"\b(text|title|caption|headline|font|lettering|written|says?|reads?|words?|label(?:ed|led)?|tagline|slogan)\b", re.I)
NEG_RE = re.compile(r"\b(no|not|without|never|avoid|exclude|don't|do not|nothing)\b", re.I)
GLOBAL_RE = re.compile(r"\b(black and white|monochrome|gradient|palette|only|exactly|must|aspect ratio|\d+:\d+)\b", re.I)
PHYSICS_RE = re.compile(
    r"\b(reflect\w*|mirror\w*|transparent|both sides|upside down|hands?|fingers?|holding|pose|"
    r"yoga|juggl\w*|riding|perspective|macro|x-ray|cross-section|inside)\b", re.I)
PROPER_RE = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]+)*")
PERSON_RE = re.compile(r"\b(man|woman|men|women|boy|girl|child|children|people|person|kids?|family|crowd|guests?|students?)\b", re.I)


def _clip(x: float) -> int:
    return int(max(0, min(3, round(x))))


def extract(prompt: str) -> dict[str, float]:
    quotes = QUOTE_RE.findall(prompt)
    quoted_words = sum(len(q.split()) for q in quotes)
    words = len(prompt.split())
    f = {
        "n_words": words,
        "n_quotes": len(quotes),
        "quoted_words": quoted_words,
        "n_numbers": len(NUM_RE.findall(prompt)),
        "n_counts": len(COUNT_RE.findall(prompt)),
        "n_spatial": len(SPATIAL_RE.findall(prompt)),
        "n_data": len(DATA_RE.findall(prompt)),
        "n_text_cues": len(TEXT_RE.findall(prompt)),
        "n_negations": len(NEG_RE.findall(prompt)),
        "n_global": len(GLOBAL_RE.findall(prompt)),
        "n_physics": len(PHYSICS_RE.findall(prompt)),
        "n_proper": len(PROPER_RE.findall(prompt)),
        "n_people": len(PERSON_RE.findall(prompt)),
        "n_sentences": max(1, len(re.findall(r"[.!?](\s|$)", prompt))),
    }
    return f


def heuristic_scores(f: dict[str, float]) -> dict[str, int]:
    """Map raw counts onto the 0-3 rubric scale. Thresholds are hand-set, documented guesses."""
    text_load = f["quoted_words"] + 0.5 * f["n_numbers"] * (f["n_text_cues"] > 0)
    s = {
        "text": _clip(0 if (f["n_quotes"] == 0 and f["n_text_cues"] == 0)
                      else 1 + (text_load > 6) + (text_load > 15 or f["n_quotes"] >= 4)),
        "count": _clip(f["n_counts"] * 0.75),
        "spatial": _clip(f["n_spatial"] / 2),
        "binding": _clip((f["n_people"] + f["n_proper"] * 0.3) / 2),
        "data": _clip(f["n_data"] * 0.75 + (f["n_numbers"] >= 5) * (f["n_data"] > 0)),
        "knowledge": _clip(f["n_proper"] / 3),
        "physics": _clip(f["n_physics"] * 0.75),
        "negation": _clip(f["n_negations"] * 0.75 + f["n_global"] * 0.25),
        "clarity": 0,
    }
    return {k: s[k] for k in DIM_KEYS}


def featurize(df: pd.DataFrame) -> pd.DataFrame:
    """Add raw features, heuristic dimension scores, composite and heuristic bucket."""
    rows = []
    for p in df["prompt"]:
        f = extract(p)
        s = heuristic_scores(f)
        rows.append({**f, **{f"h_{k}": v for k, v in s.items()},
                     "h_score": composite_score(s), "h_bucket": rubric_bucket(s)})
    return pd.concat([df.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
