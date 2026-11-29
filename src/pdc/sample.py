"""Draw the manual-annotation sample and write an annotation sheet.

The sample is stratified on the LLM-free heuristic composite score so that the hand
labels cover easy, middle and hard prompts. A purely random sample from a skewed
pool would leave the rarest bucket with a handful of examples, which makes its
precision/recall estimates meaningless.
"""
from __future__ import annotations

import pandas as pd

from .rubric import DIM_KEYS


def stratified_sample(feat: pd.DataFrame, n: int = 50, n_strata: int = 5, seed: int = 13) -> pd.DataFrame:
    pool = feat[~feat["is_duplicate"]].copy()
    pool["stratum"] = pd.qcut(pool["h_score"].rank(method="first"), n_strata, labels=False)
    per = [n // n_strata + (i < n % n_strata) for i in range(n_strata)]
    parts = [pool[pool["stratum"] == s].sample(k, random_state=seed + s) for s, k in enumerate(per)]
    # Shuffle so the annotator does not see prompts ordered by expected difficulty.
    return pd.concat(parts).sample(frac=1, random_state=seed).reset_index(drop=True)


def annotation_sheet(sample: pd.DataFrame) -> pd.DataFrame:
    sheet = sample[["id", "prompt"]].copy()
    for k in DIM_KEYS:
        sheet[k] = ""
    sheet["manual_label"] = ""
    sheet["confidence_1to3"] = ""
    sheet["notes"] = ""
    return sheet
