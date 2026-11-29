"""Command-line entry point: ``python -m pdc <command>`` (or ``pdc <command>`` once installed)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import yaml

from .features import featurize
from .io import load_labels, load_prompts
from .llm import LLMConfig, api_available

ROOT = Path(__file__).resolve().parents[2]


def default_labels(stem: str) -> str:
    """data/labels/<stem>.csv, or .xlsx if only that exists."""
    base = ROOT / "data" / "labels"
    for ext in (".csv", ".xlsx"):
        if (base / f"{stem}{ext}").exists():
            return str(base / f"{stem}{ext}")
    return str(base / f"{stem}.csv")


def load_config(path: str | None) -> dict:
    p = Path(path) if path else ROOT / "config.yaml"
    return yaml.safe_load(p.read_text()) if p.exists() else {}


def llm_cfg(cfg: dict, args) -> LLMConfig:
    c = cfg.get("llm", {})
    return LLMConfig(model=args.model or c.get("model", "claude-opus-5-5"),
                     effort=args.effort or c.get("effort", "medium"),
                     max_tokens=c.get("max_tokens", 4000),
                     use_fallbacks=c.get("use_fallbacks", True),
                     log_dir=str(ROOT / c.get("log_dir", "llm_logs")))


def out_dir(*parts: str) -> Path:
    p = ROOT.joinpath("outputs", *parts)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _require_api(offline: bool) -> None:
    if not offline and not api_available():
        sys.exit("No API key set. Export LONGITUDE_API_KEY (or ANTHROPIC_API_KEY), or pass --offline to use the heuristic baseline only.")


def cmd_features(cfg, args):
    df = featurize(load_prompts(ROOT / cfg["data"]["prompts"]))
    path = out_dir() / "features.csv"
    df.to_csv(path, index=False)
    print(f"Wrote {len(df)} rows to {path}")
    print(df["h_bucket"].value_counts().to_string())


def cmd_sample(cfg, args):
    from .sample import annotation_sheet, stratified_sample

    feat = featurize(load_prompts(ROOT / cfg["data"]["prompts"]))
    s = stratified_sample(feat, n=args.n, seed=args.seed)
    d = out_dir("annotation")
    sheet = annotation_sheet(s)
    sheet.to_csv(d / "annotation_sheet.csv", index=False)
    sheet.to_excel(d / "annotation_sheet.xlsx", index=False)
    print(f"Wrote {len(sheet)}-prompt annotation sheet to {d}. Label it with docs/annotation_guidelines.md, "
          f"then save as data/labels/manual_labels.csv")


def _classify(df: pd.DataFrame, cfg, args, run_name: str) -> pd.DataFrame:
    from .classify import aggregate_samples, classify_frame

    raw = classify_frame(df, llm_cfg(cfg, args), run_name, prompt_version=args.prompt_version,
                         n_samples=args.n_samples, workers=args.workers)
    return raw, aggregate_samples(raw)


def cmd_classify(cfg, args):
    _require_api(args.offline)
    df = featurize(load_prompts(ROOT / cfg["data"]["prompts"]))
    if args.limit:
        df = df.head(args.limit)
    d = out_dir()
    if args.offline:
        res = df.assign(final_bucket=df["h_bucket"], label_source="heuristic")
    else:
        raw, agg = _classify(df[~df["is_duplicate"]], cfg, args, run_name=f"classify_{args.prompt_version}")
        raw.to_csv(d / "classifications_raw.csv", index=False)
        res = df.merge(agg, on="id", how="left")
        res = _apply_frozen(res)
        res["final_bucket"] = res["rule_bucket"]  # rule-based baseline; Claude's own bucket kept alongside
        res["label_source"] = "llm"
    res.to_csv(d / "classifications.csv", index=False)
    cols = {"row": "row", "id": "id", "prompt": "prompt", "final_bucket": "difficulty"}
    if "rule_bucket" in res:
        cols = {"row": "row", "id": "id", "prompt": "prompt", "rule_bucket": "rule_bucket (baseline)",
                "llm_bucket": "claude_bucket", "llm_agreement": "claude_vote_agreement"}
    res[list(cols)].rename(columns=cols).to_excel(d / "Take_Home_Prompts_classified.xlsx", index=False)
    print(f"Wrote {len(res)} classifications to {d}")
    print(res["final_bucket"].value_counts().to_string())


def _apply_frozen(res: pd.DataFrame) -> pd.DataFrame:
    """Rule bucket from the metric scores with the frozen cut-offs (starting cut-offs if none are saved)."""
    from .calibrate import load as load_thresholds
    from .rubric import DEFAULT_THRESHOLDS, DIM_KEYS, rubric_bucket

    t = load_thresholds(ROOT / "outputs" / "calibration" / "thresholds.json") or DEFAULT_THRESHOLDS
    ok = res[f"llm_{DIM_KEYS[0]}"].notna()
    sc = res.loc[ok, [f"llm_{k}" for k in DIM_KEYS]].astype(int).rename(columns=lambda c: c[4:]).to_dict("records")
    res.loc[ok, "rule_bucket"] = [rubric_bucket(s, t) for s in sc]
    return res


def contamination_check(labels: pd.DataFrame, prompts_text: str) -> list[str]:
    """Return IDs of labelled prompts whose text appears in a classifier prompt (few-shot leakage)."""
    hits = []
    for r in labels.itertuples():
        snippet = str(getattr(r, "prompt", ""))[:80]
        if snippet and len(snippet) > 30 and snippet in prompts_text:
            hits.append(r.id)
    return hits


def _labelled_predictions(cfg, args, labels_path: str, tag: str) -> pd.DataFrame:
    """Labels joined with predictions; labelled prompts without an LLM prediction are classified now."""
    from .io import prompt_id

    labels = load_labels(labels_path)
    raw = pd.read_csv(labels_path) if labels_path.endswith(".csv") else pd.read_excel(labels_path)
    text_col = next((c for c in raw.columns if str(c).lower().strip() in ("prompt", "prompt text")), None)

    pred_path = ROOT / "outputs" / "classifications.csv"
    preds = pd.read_csv(pred_path) if pred_path.exists() else pd.DataFrame(columns=["id"])
    has_llm = preds.set_index("id")["llm_bucket"].dropna().index if "llm_bucket" in preds else pd.Index([])
    todo = labels[~labels["id"].isin(has_llm)]
    if len(todo):
        # Prompt text: from the labels file if present, otherwise from the main prompt set.
        texts = load_prompts(ROOT / cfg["data"]["prompts"]).set_index("id")["prompt"].to_dict()
        if text_col is not None:
            texts.update({prompt_id(t): str(t).strip() for t in raw[text_col].dropna()})
        miss = [i for i in todo["id"] if i not in texts]
        if miss:
            sys.exit(f"{len(miss)} labelled IDs have no prompt text (not in the labels file or the prompt set).")
        extra = pd.DataFrame({"id": list(todo["id"]), "prompt": [texts[i] for i in todo["id"]]})
        extra["row"], extra["is_duplicate"] = -1, False
        extra = featurize(extra[["id", "row", "prompt", "is_duplicate"]])
        if api_available():
            _, agg = _classify(extra, cfg, args, run_name=f"classify_{args.prompt_version}_{tag}")
            extra = extra.merge(agg, on="id", how="left")
            print(f"Classified {len(extra)} labelled prompts ({tag}).")
        preds = pd.concat([preds[~preds["id"].isin(extra["id"])], extra], ignore_index=True)

    all_prompts = "".join(p.read_text() for p in (ROOT / "prompts").glob("*.md"))
    leaks = contamination_check(labels.merge(preds[["id", "prompt"]], on="id", how="left"), all_prompts)
    if leaks:
        print(f"WARNING: {len(leaks)} labelled prompts appear verbatim in prompts/*.md: {leaks}")
    return labels.merge(preds, on="id", how="inner")


def cmd_calibrate(cfg, args):
    from .calibrate import fit, save

    merged = _labelled_predictions(cfg, args, args.labels, "calibration")
    gold = Path(default_labels("manual_labels"))
    if gold.exists():
        overlap = set(merged["id"]) & set(load_labels(gold)["id"])
        if overlap:
            sys.exit(f"{len(overlap)} calibration prompts are also in the gold set; they must be disjoint.")
    if "llm_constraints" not in merged or merged["llm_constraints"].isna().all():
        sys.exit("Calibration needs LLM metric scores: set LONGITUDE_API_KEY (or ANTHROPIC_API_KEY) so the calibration prompts can be classified.")
    t, report = fit(merged)
    d = out_dir("calibration")
    save(t, report, d / "thresholds.json")
    merged.to_csv(d / "calibration_predictions.csv", index=False)  # gitignored: contains prompt text
    print((d / "calibration_report.md").read_text())


def cmd_evaluate(cfg, args):
    from .calibrate import load as load_thresholds
    from .evaluate import axis_report, compare, compare_markdown, dump_json, evaluate, signal_correlations, to_markdown
    from .rubric import DIM_KEYS, prompt_class, rubric_bucket

    merged = _labelled_predictions(cfg, args, args.labels, "gold")
    t = load_thresholds(ROOT / "outputs" / "calibration" / "thresholds.json")
    if t is not None and f"llm_{DIM_KEYS[0]}" in merged:
        ok = merged[f"llm_{DIM_KEYS[0]}"].notna()
        sc = merged.loc[ok, [f"llm_{k}" for k in DIM_KEYS]].astype(int).rename(columns=lambda c: c[4:]).to_dict("records")
        merged.loc[ok, "llm_calibrated_bucket"] = [rubric_bucket(s, t) for s in sc]
        cls = [prompt_class(s, t) for s in sc]
        merged.loc[ok, "llm_calibrated_clarity"] = [c[0] for c in cls]
        merged.loc[ok, "llm_calibrated_complexity"] = [c[1] for c in cls]
        print(f"Applying frozen calibrated thresholds: {t}")
    pred_cols = [c for c in ("llm_bucket", "llm_rule_bucket", "llm_calibrated_bucket", "h_bucket") if c in merged]
    results = evaluate(merged, pred_cols, n_boot=args.n_boot)
    axes = axis_report(merged)
    corr = signal_correlations(merged, ["llm_score", "llm_complexity_total", "llm_clarity_problem_total",
                                        "llm_n_requirements", "output_tokens", "latency_s", "h_score", "n_words",
                                        "llm_agreement"])
    base = "llm_calibrated_bucket" if "llm_calibrated_bucket" in merged else "llm_rule_bucket"
    cmp = compare(merged, base, "llm_bucket", n_boot=args.n_boot) if {base, "llm_bucket"} <= set(merged) else None
    d = out_dir("eval")
    dump_json({"comparison": cmp, "results": results, "axes": axes, "correlations": corr,
               "thresholds": None if t is None else t.__dict__}, d / "metrics.json")
    report = to_markdown(results, corr)
    if cmp:
        head, rest = report.split("\n", 1)
        report = head + "\n\n" + compare_markdown(cmp) + rest
    if axes:
        report += "\n## Per-axis agreement (where the grid class was recorded)\n\n| prediction | axis | n | accuracy | kappa |\n|---|---|---|---|---|\n"
        report += "\n".join(f"| {a['pred']} | {a['axis']} | {a['n']} | {a['accuracy']:.2f} | {a['kappa']:.2f} |" for a in axes) + "\n"
    (d / "report.md").write_text(report)
    merged.to_csv(d / "labelled_predictions.csv", index=False)
    print(report)


def cmd_prompts(cfg, args):
    """Write the exact classification prompts (system, user template, output schema, settings) to Markdown."""
    from .classify import CLASSIFY_SCHEMA, load_system_prompt, user_message
    from .rubric import DEFAULT_THRESHOLDS

    c = llm_cfg(cfg, args)
    fence = "~~~~"
    doc = f"""# Classification prompts and commands

Generated by `pdc prompts` from the code that runs the classifier, so it is exactly what is sent to Claude.
Re-generate after any change to `prompts/{args.prompt_version}.md` or `src/pdc/rubric.py`.

## Settings

| setting | value |
|---|---|
| model | `{c.model}` |
| effort | `{c.effort}` |
| max_tokens | {c.max_tokens} |
| output | structured JSON (`output_config.format`, schema below) |
| system prompt caching | `cache_control: ephemeral` on the system block |
| refusal fallback | server-side `fallbacks: "default"` (beta `server-side-fallback-2026-07-01`) |
| votes per prompt | 1 on the full set; 3 on labelled prompts (`--n-samples`) |
| aggregation | per-metric median over votes; Claude's bucket by majority vote, ties to the harder bucket |
| rule cut-offs (starting) | `{DEFAULT_THRESHOLDS}`; frozen values in `outputs/calibration/thresholds.json` |

Two predictions are produced per prompt:
- **rule bucket (baseline):** the 2x2 rule applied to Claude's metric scores with the frozen cut-offs (`rubric_bucket`);
- **Claude's bucket:** the `bucket` field Claude returns, which may depart from the rule with a stated reason.

## Commands

```bash
make build                                   # Docker image
export LONGITUDE_API_KEY=...                 # or ANTHROPIC_API_KEY; never committed
# labels (gitignored): data/labels/calibration_labels.xlsx, data/labels/manual_labels.xlsx
make calibrate                               # classify the calibration prompts (3 votes), fit + freeze cut-offs
make evaluate                                # blind gold evaluation: rule baseline vs Claude, 3x3, P/R, kappa, CIs
make classify                                # all 1,025 prompts, 1 vote: rule bucket + Claude bucket per prompt
make prompts                                 # regenerate this file
```

Without Docker: `pip install -e .[dev]` then `python -m pdc calibrate|evaluate|classify|prompts`.

## System prompt

{fence}text
{load_system_prompt(args.prompt_version)}
{fence}

## User message (one per prompt)

{fence}text
{user_message("<the prompt text>")}
{fence}

## Output schema

{fence}json
{json.dumps(CLASSIFY_SCHEMA, indent=2)}
{fence}
"""
    out = Path(args.out)
    out.write_text(doc)
    print(f"Wrote {out}")


def cmd_augment(cfg, args):
    _require_api(False)
    from .augment import efficacy, run_augmentation

    preds = pd.read_csv(ROOT / "outputs" / "classifications.csv")
    if "llm_bucket" not in preds:
        sys.exit("Run `pdc classify` (online) first: augmentation is measured against LLM labels.")
    pool = preds[(~preds["is_duplicate"]) & preds["llm_bucket"].isin(args.from_buckets)]
    base = pool.groupby("llm_bucket", group_keys=False).apply(
        lambda g: g.sample(min(len(g), args.n // len(args.from_buckets)), random_state=args.seed))
    aug = run_augmentation(base[["id", "prompt"]], llm_cfg(cfg, args), "augment_v1", n_ops=args.n_ops,
                           max_added_words=args.max_added_words, workers=args.workers, seed=args.seed)
    d = out_dir("augment")
    aug.to_csv(d / "rewrites.csv", index=False)

    rew = aug.dropna(subset=["prompt"]).copy()
    rew["orig_id"] = rew["id"]
    rew["id"] = rew["id"] + ":" + rew["arm"]
    rew["row"], rew["is_duplicate"] = -1, False
    _, agg = _classify(rew[["id", "row", "prompt", "is_duplicate"]], cfg, args, run_name="classify_augmented")
    agg = agg.merge(rew[["id", "orig_id", "arm"]], on="id")
    agg["id"] = agg["orig_id"]
    agg.to_csv(d / "rewrites_classified.csv", index=False)

    eff = efficacy(preds, agg, aug)
    (d / "efficacy.json").write_text(json.dumps(eff, indent=2))
    print(json.dumps(eff, indent=2))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pdc", description="Prompt difficulty classification pipeline")
    ap.add_argument("--config", default=None)
    ap.add_argument("--model", default=None, help="Override llm.model from config.yaml")
    ap.add_argument("--effort", default=None, help="Override llm.effort (low|medium|high|xhigh|max)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("features", help="LLM-free features and heuristic baseline buckets")

    pr = sub.add_parser("prompts", help="Write the exact classification prompts and commands to Markdown")
    pr.add_argument("--prompt-version", default="classifier_v1")
    pr.add_argument("--out", default=str(ROOT / "docs" / "classification_prompts.md"))

    s = sub.add_parser("sample", help="Draw a stratified sample and write an annotation sheet")
    s.add_argument("--n", type=int, default=50)
    s.add_argument("--seed", type=int, default=13)

    for name in ("classify", "calibrate", "evaluate", "augment"):
        p = sub.add_parser(name)
        p.add_argument("--prompt-version", default="classifier_v1")
        p.add_argument("--n-samples", type=int, default=3 if name in ("calibrate", "evaluate") else 1,
                       help="Self-consistency samples per prompt (3 by default on labelled prompts)")
        p.add_argument("--workers", type=int, default=8)
        if name == "classify":
            p.add_argument("--limit", type=int, default=0)
            p.add_argument("--offline", action="store_true", help="Heuristic baseline only, no API calls")
        if name == "calibrate":
            p.add_argument("--labels", default=default_labels("calibration_labels"))
        if name == "evaluate":
            p.add_argument("--labels", default=default_labels("manual_labels"))
            p.add_argument("--n-boot", type=int, default=2000)
        if name == "augment":
            p.add_argument("--n", type=int, default=100)
            p.add_argument("--from-buckets", nargs="+", default=["Standard", "Challenging"])
            p.add_argument("--n-ops", type=int, default=2)
            p.add_argument("--max-added-words", type=int, default=40)
            p.add_argument("--seed", type=int, default=0)

    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    {"features": cmd_features, "sample": cmd_sample, "classify": cmd_classify, "calibrate": cmd_calibrate,
     "evaluate": cmd_evaluate, "augment": cmd_augment, "prompts": cmd_prompts}[args.cmd](cfg, args)


if __name__ == "__main__":
    main()
