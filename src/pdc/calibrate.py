"""Fit the axis cut-offs on the calibration set only, then freeze them.

The calibration set is small and, in practice, unbalanced across the four
clarity x complexity cells (there were not enough clean examples of every cell).
The fit is therefore deliberately conservative:

1. **One axis at a time.** Clarity cut-offs are fitted on the clarity labels and
   complexity cut-offs on the complexity labels (from the annotator's grid class;
   Standard implies clear+simple and Aspirational unclear+complex when no grid class
   is recorded). Two parameters per axis instead of four jointly.
2. **Balanced accuracy.** Each axis is scored as the mean of the per-class recalls,
   so the over-represented cell does not dominate the fit.
3. **Small neighbourhood.** Totals may move at most 3 points from the starting values.
4. **Ties keep the starting values.** Among equally good cut-offs the one closest to
   the starting values wins; the starting values win any tie.
5. **Leave-one-out gate.** The whole fitting procedure is re-run with each prompt held
   out. The fitted cut-offs replace the starting values only if they predict held-out
   prompts strictly better than the starting values do; otherwise the axis keeps its
   starting values.

The frozen cut-offs are written to ``outputs/calibration/thresholds.json`` and applied,
unchanged, on the gold set.
"""
from __future__ import annotations

import itertools
import json
from dataclasses import asdict, replace
from pathlib import Path

import pandas as pd

from .rubric import DEFAULT_THRESHOLDS, DIM_KEYS, Thresholds, is_complex, is_unclear

MAX_SHIFT = 3  # max move of a total cut-off away from its starting value

AXES = {
    # axis: (label column, positive class, negative class, predicate, total field, single field, single range)
    "clarity": ("label_clarity", "unclear", "clear", is_unclear, "unclear_total", "unclear_single", (1, 2, 3, 4)),
    "complexity": ("label_complexity", "complex", "simple", is_complex, "complex_total", "complex_single", (2, 3, 4)),
}
IMPLIED = {"Standard": ("clear", "simple"), "Aspirational": ("unclear", "complex")}


def _scores(row) -> dict[str, int]:
    return {k: int(row[f"llm_{k}"]) for k in DIM_KEYS}


def axis_targets(merged: pd.DataFrame) -> pd.DataFrame:
    """One row per labelled prompt with LLM scores and a target for each axis (None if unknown)."""
    rows = merged.dropna(subset=[f"llm_{DIM_KEYS[0]}"]).copy()
    for i, (axis, col) in enumerate((("clarity", "label_clarity"), ("complexity", "label_complexity"))):
        given = rows[col] if col in rows else pd.Series(None, index=rows.index)
        implied = rows["label"].map(lambda b: IMPLIED.get(b, (None, None))[i])
        rows[f"target_{axis}"] = [g if isinstance(g, str) else m for g, m in zip(given, implied)]
    return rows


def balanced_accuracy(y: list[str], p: list[str]) -> float:
    recalls = [sum(pi == c for yi, pi in zip(y, p) if yi == c) / sum(yi == c for yi in y) for c in set(y)]
    return sum(recalls) / len(recalls) if recalls else float("nan")


def _predict(axis: str, scores: list[dict], t: Thresholds) -> list[str]:
    _, pos, neg, pred, *_ = AXES[axis]
    return [pos if pred(s, t) else neg for s in scores]


def _candidates(axis: str, base: Thresholds) -> list[Thresholds]:
    *_, tot, single, single_range = AXES[axis]
    d = getattr(DEFAULT_THRESHOLDS, tot)
    return [replace(base, **{tot: a, single: b})
            for a, b in itertools.product(range(max(1, d - MAX_SHIFT), d + MAX_SHIFT + 1), single_range)]


def _distance(axis: str, t: Thresholds) -> int:
    *_, tot, single, _ = AXES[axis]
    return abs(getattr(t, tot) - getattr(DEFAULT_THRESHOLDS, tot)) + abs(getattr(t, single) - getattr(DEFAULT_THRESHOLDS, single))


def _fit_axis(axis: str, scores: list[dict], y: list[str], base: Thresholds) -> Thresholds:
    """Best balanced accuracy; ties go to the cut-offs closest to the starting values."""
    return max(_candidates(axis, base),
               key=lambda t: (round(balanced_accuracy(y, _predict(axis, scores, t)), 9), -_distance(axis, t)))


def fit(merged: pd.DataFrame) -> tuple[Thresholds, dict]:
    """``merged`` has ``label`` (+ optional ``label_clarity``/``label_complexity``) and ``llm_<metric>`` columns."""
    rows = axis_targets(merged)
    t = DEFAULT_THRESHOLDS
    report: dict = {"n": len(rows), "default_thresholds": asdict(DEFAULT_THRESHOLDS), "axes": {},
                    "cells": rows.groupby(["target_clarity", "target_complexity"]).size()
                    .rename(lambda x: x).to_dict() if len(rows) else {}}
    report["cells"] = {f"{a} {b}": int(n) for (a, b), n in report["cells"].items()}
    report["bucket_counts"] = {k: int(v) for k, v in rows["label"].value_counts().items()}
    for axis in AXES:
        sub = rows[rows[f"target_{axis}"].notna()]
        scores, y = [_scores(r) for _, r in sub.iterrows()], list(sub[f"target_{axis}"])
        info: dict = {"n": len(y), "class_counts": {c: y.count(c) for c in sorted(set(y))}}
        if len(set(y)) < 2:
            info.update(decision="kept starting values (only one class present)")
            report["axes"][axis] = info
            continue
        fitted = _fit_axis(axis, scores, y, DEFAULT_THRESHOLDS)
        # Leave-one-out: re-run the whole fit without each prompt, predict that prompt.
        loo = [_predict(axis, [scores[i]], _fit_axis(axis, scores[:i] + scores[i + 1:], y[:i] + y[i + 1:],
                                                     DEFAULT_THRESHOLDS))[0] for i in range(len(y))]
        default_pred = _predict(axis, scores, DEFAULT_THRESHOLDS)
        info.update(
            fitted={k: getattr(fitted, k) for k in AXES[axis][4:6]},
            balanced_accuracy_default=balanced_accuracy(y, default_pred),
            balanced_accuracy_fitted_in_sample=balanced_accuracy(y, _predict(axis, scores, fitted)),
            balanced_accuracy_fitted_loo=balanced_accuracy(y, loo),
            accuracy_default=sum(a == b for a, b in zip(y, default_pred)) / len(y),
            accuracy_fitted_loo=sum(a == b for a, b in zip(y, loo)) / len(y),
        )
        adopt = fitted != DEFAULT_THRESHOLDS and info["balanced_accuracy_fitted_loo"] > info["balanced_accuracy_default"]
        if adopt:
            *_, tot, single, _ = AXES[axis]
            t = replace(t, **{tot: getattr(fitted, tot), single: getattr(fitted, single)})
            info["decision"] = "adopted fitted cut-offs (beat the starting values on held-out prompts)"
        elif fitted == DEFAULT_THRESHOLDS:
            info["decision"] = "kept starting values (already the best fit)"
        else:
            info["decision"] = "kept starting values (fitted cut-offs did not beat them on held-out prompts)"
        report["axes"][axis] = info
    report["thresholds"] = asdict(t)
    from .rubric import rubric_bucket
    sc = [_scores(r) for _, r in rows.iterrows()]
    lab = list(rows["label"])
    report["bucket_accuracy_default"] = sum(rubric_bucket(s) == l for s, l in zip(sc, lab)) / len(lab) if lab else None
    report["bucket_accuracy"] = sum(rubric_bucket(s, t) == l for s, l in zip(sc, lab)) / len(lab) if lab else None
    return t, report


def to_markdown(report: dict) -> str:
    f = lambda x: "n/a" if x is None else f"{x:.2f}"
    lines = ["# Calibration (fit on the calibration set only, then frozen)", "",
             f"n = {report['n']} prompts. Grid cells: " + ", ".join(f"{k}: {v}" for k, v in report["cells"].items()) + ".",
             "The cells are unbalanced, so each axis is fitted separately on balanced accuracy, "
             f"totals may move at most {MAX_SHIFT} points, ties keep the starting values, and a fitted "
             "cut-off is adopted only if it beats the starting values in leave-one-out.", "",
             "| axis | n | classes | default bal. acc | fitted (in-sample) | fitted (LOO) | fitted cut-offs | decision |",
             "|---|---|---|---|---|---|---|---|"]
    for axis, a in report["axes"].items():
        lines.append(f"| {axis} | {a['n']} | {a['class_counts']} | {f(a.get('balanced_accuracy_default'))} | "
                     f"{f(a.get('balanced_accuracy_fitted_in_sample'))} | {f(a.get('balanced_accuracy_fitted_loo'))} | "
                     f"{a.get('fitted', '-')} | {a['decision']} |")
    lines += ["", f"Frozen cut-offs: `{report['thresholds']}` (starting values `{report['default_thresholds']}`).", "",
              f"Bucket accuracy on the calibration set: starting values {f(report['bucket_accuracy_default'])}, "
              f"frozen {f(report['bucket_accuracy'])} (in-sample, optimistic by construction)."]
    return "\n".join(lines) + "\n"


def save(t: Thresholds, report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2))
    path.with_name("calibration_report.md").write_text(to_markdown(report))


def load(path: Path) -> Thresholds | None:
    if not path.exists():
        return None
    return Thresholds(**json.loads(path.read_text())["thresholds"])
