"""Accuracy measurement against manual labels.

Reports, for each predictor column:
  * 3x3 confusion matrix (rows = manual label, columns = prediction)
  * per-bucket precision, recall, F1 and support
  * accuracy, macro-F1, Cohen's kappa and linearly weighted kappa (buckets are ordinal)
  * 95% bootstrap confidence intervals, because a 25-50 item gold set is small and a
    point estimate alone overstates certainty.
"""
from __future__ import annotations

import json
import warnings

import numpy as np
import pandas as pd

from .io import LABELS, LABEL_TO_INT

K = len(LABELS)


def confusion(y_true: list[str], y_pred: list[str]) -> np.ndarray:
    m = np.zeros((K, K), dtype=int)
    for t, p in zip(y_true, y_pred):
        m[LABEL_TO_INT[t], LABEL_TO_INT[p]] += 1
    return m


def per_class(m: np.ndarray) -> dict[str, dict[str, float]]:
    out = {}
    for i, lab in enumerate(LABELS):
        tp = m[i, i]
        pred = m[:, i].sum()
        true = m[i, :].sum()
        p = tp / pred if pred else float("nan")
        r = tp / true if true else float("nan")
        f1 = 2 * p * r / (p + r) if pred and true and (p + r) else float("nan")
        out[lab] = {"precision": p, "recall": r, "f1": f1, "support": int(true), "predicted": int(pred)}
    return out


def kappa(m: np.ndarray, weights: str | None = None) -> float:
    n = m.sum()
    if n == 0:
        return float("nan")
    idx = np.arange(K)
    if weights == "linear":
        w = np.abs(idx[:, None] - idx[None, :]) / (K - 1)
    else:
        w = (idx[:, None] != idx[None, :]).astype(float)
    expected = np.outer(m.sum(1), m.sum(0)) / n
    denom = (w * expected).sum()
    return float(1 - (w * m).sum() / denom) if denom else float("nan")


def summary(m: np.ndarray) -> dict[str, float]:
    pc = per_class(m)
    f1s = [v["f1"] for v in pc.values() if not np.isnan(v["f1"])]
    return {
        "n": int(m.sum()),
        "accuracy": float(np.trace(m) / m.sum()) if m.sum() else float("nan"),
        "macro_f1": float(np.mean(f1s)) if f1s else float("nan"),
        "kappa": kappa(m),
        "kappa_linear": kappa(m, "linear"),
        "within_one_bucket": float(sum(m[i, j] for i in range(K) for j in range(K) if abs(i - j) <= 1) / m.sum()),
    }


def bootstrap_ci(y_true: list[str], y_pred: list[str], n_boot: int = 2000, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    yt, yp = np.array(y_true), np.array(y_pred)
    stats: dict[str, list[float]] = {}
    for _ in range(n_boot):
        idx = rng.integers(0, len(yt), len(yt))
        m = confusion(list(yt[idx]), list(yp[idx]))
        for k, v in summary(m).items():
            stats.setdefault(k, []).append(v)
        for lab, d in per_class(m).items():
            for metric in ("precision", "recall"):
                stats.setdefault(f"{lab}_{metric}", []).append(d[metric])
    with warnings.catch_warnings():  # empty buckets in a resample give NaN; the CI is then n/a
        warnings.simplefilter("ignore", RuntimeWarning)
        return {k: (float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5)))
                for k, v in stats.items() if k != "n"}


def evaluate(merged: pd.DataFrame, pred_cols: list[str], n_boot: int = 2000) -> dict:
    results = {}
    for col in pred_cols:
        sub = merged.dropna(subset=["label", col])
        yt, yp = list(sub["label"]), list(sub[col])
        m = confusion(yt, yp)
        results[col] = {
            "confusion": m.tolist(),
            "summary": summary(m),
            "per_class": per_class(m),
            "ci95": bootstrap_ci(yt, yp, n_boot=n_boot),
        }
    return results


def signal_correlations(merged: pd.DataFrame, cols: list[str]) -> dict[str, float]:
    """Spearman correlation of continuous difficulty signals with the ordinal manual label.

    Covers the "difficulty measures" idea from the solution notes: composite scores,
    number of atomic requirements, and LLM effort (output tokens, latency).
    """
    y = merged["label"].map(LABEL_TO_INT)
    out = {}
    for c in cols:
        if c in merged and merged[c].notna().sum() >= 5:
            out[c] = float(pd.Series(merged[c]).astype(float).rank().corr(y.rank()))
    return out


def _fmt(x: float) -> str:
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.2f}"


def to_markdown(results: dict, correlations: dict[str, float]) -> str:
    lines = ["# Classifier accuracy vs manual labels", ""]
    for col, r in results.items():
        s, ci = r["summary"], r["ci95"]
        lines += [f"## `{col}`  (n = {s['n']})", "",
                  f"Accuracy **{_fmt(s['accuracy'])}** (95% CI {_fmt(ci['accuracy'][0])}-{_fmt(ci['accuracy'][1])}), "
                  f"macro-F1 {_fmt(s['macro_f1'])}, Cohen's kappa {_fmt(s['kappa'])}, "
                  f"linear-weighted kappa {_fmt(s['kappa_linear'])}, within one bucket {_fmt(s['within_one_bucket'])}.", "",
                  "Confusion matrix (rows = manual label, columns = prediction):", "",
                  "| manual \\ predicted | " + " | ".join(LABELS) + " | total |",
                  "|---|" + "---|" * (K + 1)]
        for i, lab in enumerate(LABELS):
            row = r["confusion"][i]
            lines.append(f"| **{lab}** | " + " | ".join(str(v) for v in row) + f" | {sum(row)} |")
        col_tot = [sum(r["confusion"][i][j] for i in range(K)) for j in range(K)]
        lines += ["| total | " + " | ".join(map(str, col_tot)) + f" | {sum(col_tot)} |", "",
                  "| bucket | precision | recall | F1 | support |", "|---|---|---|---|---|"]
        for lab, d in r["per_class"].items():
            pci, rci = ci[f"{lab}_precision"], ci[f"{lab}_recall"]
            lines.append(f"| {lab} | {_fmt(d['precision'])} ({_fmt(pci[0])}-{_fmt(pci[1])}) | "
                         f"{_fmt(d['recall'])} ({_fmt(rci[0])}-{_fmt(rci[1])}) | {_fmt(d['f1'])} | {d['support']} |")
        lines.append("")
    if correlations:
        lines += ["## Continuous difficulty signals (Spearman rho with manual label)", "",
                  "| signal | rho |", "|---|---|"]
        lines += [f"| {k} | {_fmt(v)} |" for k, v in correlations.items()]
    return "\n".join(lines) + "\n"


def dump_json(results: dict, path) -> None:
    def conv(o):
        if isinstance(o, (np.floating, np.integer)):
            return o.item()
        raise TypeError(type(o))
    with open(path, "w") as fh:
        json.dump(results, fh, indent=2, default=conv)



def axis_report(merged: pd.DataFrame) -> list[dict]:
    """Clarity and complexity agreement with the annotator's recorded grid class (2x2 per axis)."""
    out = []
    for pred_prefix in ("llm", "llm_calibrated", "h"):
        for axis, values in (("clarity", ("clear", "unclear")), ("complexity", ("simple", "complex"))):
            pc, lc = f"{pred_prefix}_{axis}", f"label_{axis}"
            if pc not in merged or lc not in merged:
                continue
            sub = merged.dropna(subset=[pc, lc])
            if not len(sub):
                continue
            m = np.zeros((2, 2), dtype=int)
            for t, p in zip(sub[lc], sub[pc]):
                m[values.index(t), values.index(p)] += 1
            n = m.sum()
            po = np.trace(m) / n
            pe = (m.sum(0) * m.sum(1)).sum() / n**2
            out.append({"pred": pc, "axis": axis, "n": int(n), "accuracy": float(po),
                        "kappa": float((po - pe) / (1 - pe)) if pe < 1 else float("nan"), "confusion": m.tolist()})
    return out


def compare(merged: pd.DataFrame, baseline: str, other: str, n_boot: int = 2000, seed: int = 0) -> dict:
    """Paired comparison of two predictors on the same labelled prompts (``other`` minus ``baseline``)."""
    sub = merged.dropna(subset=["label", baseline, other])
    y, a, b = (np.array(sub[c]) for c in ("label", baseline, other))
    rng = np.random.default_rng(seed)
    diffs = {"accuracy": [], "kappa": []}
    for _ in range(n_boot):
        i = rng.integers(0, len(y), len(y))
        sa, sb = summary(confusion(list(y[i]), list(a[i]))), summary(confusion(list(y[i]), list(b[i])))
        diffs["accuracy"].append(sb["accuracy"] - sa["accuracy"])
        diffs["kappa"].append(sb["kappa"] - sa["kappa"])
    sa, sb = summary(confusion(list(y), list(a))), summary(confusion(list(y), list(b)))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        ci = {k: (float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5))) for k, v in diffs.items()}
    return {"baseline": baseline, "other": other, "n": int(len(y)),
            "baseline_accuracy": sa["accuracy"], "other_accuracy": sb["accuracy"],
            "baseline_kappa": sa["kappa"], "other_kappa": sb["kappa"],
            "diff_accuracy": sb["accuracy"] - sa["accuracy"], "diff_kappa": sb["kappa"] - sa["kappa"], "ci95": ci,
            "only_baseline_right": int(((a == y) & (b != y)).sum()), "only_other_right": int(((b == y) & (a != y)).sum())}


def compare_markdown(c: dict) -> str:
    f = _fmt
    return "\n".join([
        f"## Baseline vs Claude: `{c['baseline']}` (rule-based baseline) vs `{c['other']}` (Claude's own bucket), n = {c['n']}", "",
        "| | baseline (rule) | Claude | difference (95% paired bootstrap CI) |", "|---|---|---|---|",
        f"| accuracy | {f(c['baseline_accuracy'])} | {f(c['other_accuracy'])} | {c['diff_accuracy']:+.2f} ({c['ci95']['accuracy'][0]:+.2f} to {c['ci95']['accuracy'][1]:+.2f}) |",
        f"| Cohen's kappa | {f(c['baseline_kappa'])} | {f(c['other_kappa'])} | {c['diff_kappa']:+.2f} ({c['ci95']['kappa'][0]:+.2f} to {c['ci95']['kappa'][1]:+.2f}) |", "",
        f"Prompts only the baseline gets right: {c['only_baseline_right']}; only Claude gets right: {c['only_other_right']}.", ""]) + "\n"
