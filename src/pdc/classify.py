"""LLM classification of prompt difficulty against the rubric."""
from __future__ import annotations

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

from .io import LABELS
from .llm import LLMClient, LLMConfig
from .rubric import DIM_KEYS, clarity_problem_total, complexity_total, composite_score, rubric_bucket, rubric_markdown

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"

CLASSIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "requirements": {"type": "array", "items": {"type": "string"}},
        "scores": {
            "type": "object",
            "properties": {k: {"type": "integer", "enum": [0, 1, 2, 3]} for k in DIM_KEYS},
            "required": list(DIM_KEYS),
            "additionalProperties": False,
        },
        "clarity": {"type": "string", "enum": ["clear", "unclear"]},
        "complexity": {"type": "string", "enum": ["simple", "complex"]},
        "bucket": {"type": "string", "enum": list(LABELS)},
        "departs_from_rule": {"type": "boolean"},
        "confidence": {"type": "number"},
        "rationale": {"type": "string"},
    },
    "required": ["requirements", "scores", "clarity", "complexity", "bucket", "departs_from_rule", "confidence", "rationale"],
    "additionalProperties": False,
}


def load_system_prompt(version: str = "classifier_v1") -> str:
    template = (PROMPTS_DIR / f"{version}.md").read_text()
    return template.replace("{rubric}", rubric_markdown())


def user_message(prompt: str) -> str:
    return f"Classify the difficulty of this text-to-image prompt.\n\n<prompt>\n{prompt}\n</prompt>"


def classify_one(client: LLMClient, system: str, pid: str, prompt: str, sample: int = 0) -> dict:
    res = client.json_call(system, user_message(prompt), CLASSIFY_SCHEMA,
                           tag=f"classify:{pid}:s{sample}", salt=f"s{sample}" if sample else "")
    row = {"id": pid, "sample": sample, "model": res.model, "latency_s": res.latency_s,
           "output_tokens": res.usage.get("output_tokens"), "stop_reason": res.stop_reason}
    if res.data is None:
        return {**row, "llm_bucket": None, "error": res.stop_reason or "parse_error"}
    scores = {k: int(res.data["scores"][k]) for k in DIM_KEYS}
    return {
        **row,
        **{f"llm_{k}": v for k, v in scores.items()},
        "llm_clarity": res.data["clarity"],
        "llm_complexity": res.data["complexity"],
        "llm_complexity_total": complexity_total(scores),
        "llm_clarity_problem_total": clarity_problem_total(scores),
        "llm_bucket": res.data["bucket"],
        "llm_rule_bucket": rubric_bucket(scores),
        "llm_score": composite_score(scores),
        "llm_n_requirements": len(res.data["requirements"]),
        "llm_confidence": res.data["confidence"],
        "llm_departs_from_rule": res.data["departs_from_rule"],
        "llm_rationale": res.data["rationale"],
        "llm_requirements": json.dumps(res.data["requirements"], ensure_ascii=False),
        "error": None,
    }


def classify_frame(df: pd.DataFrame, cfg: LLMConfig, run_name: str, prompt_version: str = "classifier_v1",
                   n_samples: int = 1, workers: int = 8) -> pd.DataFrame:
    """Classify every prompt ``n_samples`` times; return one row per (id, sample)."""
    client = LLMClient(cfg, run_name)
    system = load_system_prompt(prompt_version)
    jobs = [(r.id, r.prompt, s) for r in df.itertuples() for s in range(n_samples)]
    out = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(classify_one, client, system, pid, p, s) for pid, p, s in jobs]
        for i, fut in enumerate(as_completed(futs), 1):
            out.append(fut.result())
            if i % 50 == 0 or i == len(futs):
                print(f"  classified {i}/{len(futs)}", flush=True)
    return pd.DataFrame(out)


def aggregate_samples(raw: pd.DataFrame) -> pd.DataFrame:
    """Collapse self-consistency samples to one row per prompt: majority vote + agreement rate.

    Ties are broken toward the harder bucket (a conservative choice for a benchmark
    whose purpose is to find hard prompts); the tie is flagged for review.
    """
    order = {lab: i for i, lab in enumerate(LABELS)}
    rows = []
    for pid, g in raw.groupby("id"):
        votes = Counter(b for b in g["llm_bucket"] if isinstance(b, str))
        first = g.sort_values("sample").iloc[0].to_dict()
        ok = g[g["llm_bucket"].notna()]
        if len(ok) > 1 and f"llm_{DIM_KEYS[0]}" in ok:  # metric scores: per-metric median over the valid samples, not sample 0 alone
            med = {k: int(round(ok[f"llm_{k}"].astype(float).median())) for k in DIM_KEYS}
            first.update({f"llm_{k}": v for k, v in med.items()},
                         llm_complexity_total=complexity_total(med), llm_clarity_problem_total=clarity_problem_total(med),
                         llm_rule_bucket=rubric_bucket(med), llm_score=composite_score(med))
            cls = Counter(zip(ok["llm_clarity"], ok["llm_complexity"])).most_common(1)[0][0]
            first["llm_clarity"], first["llm_complexity"] = cls
        if not votes:
            rows.append({**first, "llm_agreement": None, "llm_tie": False})
            continue
        top = max(votes.values())
        winners = [b for b, c in votes.items() if c == top]
        bucket = max(winners, key=order.get)
        rows.append({**first, "llm_bucket": bucket, "llm_agreement": top / sum(votes.values()),
                     "llm_tie": len(winners) > 1, "llm_votes": json.dumps(dict(votes))})
    return pd.DataFrame(rows).drop(columns=["sample"])
