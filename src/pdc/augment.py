"""Part 5: systematically increase prompt difficulty without making prompts contrived.

Design (see docs/difficulty_augmentation.md for the full strategy and risks):

* **Targeted operators on both axes.** Each rewrite either adds 1-2 requirements
  (complexity: text, count, spatial, binding, knowledge) or makes the request less
  fully specified in the way real users do (clarity: underspecify, vague_reference),
  chosen by the LLM for fit with the prompt's purpose.
* **Length-matched control.** The same prompts are also rewritten with a
  ``control`` operator that adds the same amount of *non-constraining* detail
  (mood, lighting, style). Difficulty gains are reported as treatment minus
  control, so "longer prompt looks harder" is not counted as success.
* **Naturalness guardrail.** A blind A/B judge (order randomised) rates
  naturalness and checks intent preservation. Rewrites that fail are rejected
  and the rejection rate is reported.
* **Independent measurement.** Difficulty is re-measured both with the frozen
  LLM classifier and with the LLM-free heuristic features, so the result does not
  rest only on the same model family that wrote the rewrite.
"""
from __future__ import annotations

import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from .features import featurize
from .llm import LLMClient, LLMConfig

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"
# Complexity operators add checkable requirements; clarity operators reproduce the
# under-specification real users write. Both move a prompt along one axis of the 2x2.
COMPLEXITY_OPS = ("text", "count", "spatial", "binding", "knowledge")
CLARITY_OPS = ("underspecify", "vague_reference")
OPERATORS = COMPLEXITY_OPS + CLARITY_OPS

CONTROL_BLOCK = (
    "\n## Control condition\nThis is a CONTROL rewrite. Use only the `control` operator: add a similar amount of "
    "natural, NON-constraining detail (mood, lighting, colour feeling, artistic style, purpose) that does not add any "
    "new checkable object, count, text, layout, attribute or exclusion.\n"
)

AUGMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "operators": {"type": "array", "items": {"type": "string", "enum": [*OPERATORS, "control"]}},
        "added_requirements": {"type": "array", "items": {"type": "string"}},
        "rewritten_prompt": {"type": "string"},
    },
    "required": ["operators", "added_requirements", "rewritten_prompt"],
    "additionalProperties": False,
}

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "naturalness_A": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "naturalness_B": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "same_intent": {"type": "boolean"},
        "more_natural": {"type": "string", "enum": ["A", "B", "tie"]},
        "reason": {"type": "string"},
    },
    "required": ["naturalness_A", "naturalness_B", "same_intent", "more_natural", "reason"],
    "additionalProperties": False,
}


def _augment_system(control: bool, n_ops: int, max_added_words: int) -> str:
    t = (PROMPTS_DIR / "augment_v1.md").read_text()
    return (t.replace("{n_ops}", "one" if control else f"1-{n_ops}")
             .replace("{max_added_words}", str(max_added_words))
             .replace("{control_block}", CONTROL_BLOCK if control else ""))


def rewrite(client: LLMClient, pid: str, prompt: str, control: bool, n_ops: int, max_added_words: int) -> dict:
    system = _augment_system(control, n_ops, max_added_words)
    user = f"Rewrite this prompt.\n\n<prompt>\n{prompt}\n</prompt>"
    arm = "control" if control else "treatment"
    res = client.json_call(system, user, AUGMENT_SCHEMA, tag=f"augment:{arm}:{pid}")
    d = res.data or {}
    return {"id": pid, "arm": arm, "prompt": d.get("rewritten_prompt"),
            "operators": ",".join(d.get("operators", [])),
            "added_requirements": " | ".join(d.get("added_requirements", [])),
            "error": None if res.data else (res.stop_reason or "parse_error")}


def judge(client: LLMClient, pid: str, arm: str, original: str, rewritten: str, seed: int) -> dict:
    flip = random.Random(f"{seed}:{pid}:{arm}").random() < 0.5
    a, b = (rewritten, original) if flip else (original, rewritten)
    system = (PROMPTS_DIR / "naturalness_judge_v1.md").read_text()
    user = f"<prompt_A>\n{a}\n</prompt_A>\n\n<prompt_B>\n{b}\n</prompt_B>"
    res = client.json_call(system, user, JUDGE_SCHEMA, tag=f"judge:{arm}:{pid}")
    d = res.data
    if not d:
        return {"id": pid, "arm": arm, "judge_error": res.stop_reason or "parse_error"}
    rew, orig = ("A", "B") if flip else ("B", "A")
    pref = d["more_natural"]
    return {"id": pid, "arm": arm,
            "nat_original": d[f"naturalness_{orig}"], "nat_rewrite": d[f"naturalness_{rew}"],
            "same_intent": d["same_intent"],
            "rewrite_judged_less_natural": pref == orig, "judge_reason": d["reason"], "judge_error": None}


def run_augmentation(base: pd.DataFrame, cfg: LLMConfig, run_name: str, n_ops: int = 2,
                     max_added_words: int = 40, workers: int = 8, seed: int = 0) -> pd.DataFrame:
    """Rewrite each prompt in ``base`` under treatment and control, then judge naturalness."""
    client = LLMClient(cfg, run_name)
    jobs = [(r.id, r.prompt, ctrl) for r in base.itertuples() for ctrl in (False, True)]
    with ThreadPoolExecutor(max_workers=workers) as ex:
        rewrites = list(ex.map(lambda j: rewrite(client, j[0], j[1], j[2], n_ops, max_added_words), jobs))
    rw = pd.DataFrame(rewrites)
    orig = base.set_index("id")["prompt"]
    ok = rw.dropna(subset=["prompt"])
    with ThreadPoolExecutor(max_workers=workers) as ex:
        judged = list(ex.map(lambda r: judge(client, r.id, r.arm, orig[r.id], r.prompt, seed), ok.itertuples()))
    out = rw.merge(pd.DataFrame(judged), on=["id", "arm"], how="left")
    out["original_prompt"] = out["id"].map(orig)
    out["length_ratio"] = out["prompt"].str.split().str.len() / out["original_prompt"].str.split().str.len()
    out["accepted"] = (out["error"].isna() & (out["nat_rewrite"] >= 3) & out["same_intent"].fillna(False).astype(bool)
                       & (out["length_ratio"] <= 1.6))
    return out


def efficacy(orig_pred: pd.DataFrame, aug_pred: pd.DataFrame, aug: pd.DataFrame) -> dict:
    """Compare difficulty before/after for treatment and control arms.

    ``orig_pred`` and ``aug_pred`` hold classifier outputs (``id``, ``llm_bucket``, ``llm_score``);
    ``aug_pred`` is keyed by ``id`` + ``arm``.
    """
    from .io import LABEL_TO_INT

    out: dict = {}
    base = orig_pred.drop_duplicates("id").set_index("id")  # the prompt set has one duplicate
    h_orig = featurize(aug[["id", "original_prompt"]].rename(columns={"original_prompt": "prompt"})
                       .drop_duplicates("id")).set_index("id")["h_score"]
    for arm in ("treatment", "control"):
        a = aug_pred[aug_pred["arm"] == arm].merge(aug[aug["arm"] == arm][["id", "accepted", "nat_rewrite", "nat_original",
                                                                          "rewrite_judged_less_natural", "length_ratio", "prompt", "operators"]],
                                                  on="id", how="left")
        acc = a[a["accepted"].fillna(False).astype(bool)].copy()
        acc["b0"] = acc["id"].map(base["llm_bucket"]).map(LABEL_TO_INT)
        acc["b1"] = acc["llm_bucket"].map(LABEL_TO_INT)
        acc["s0"] = acc["id"].map(base["llm_score"])
        has_rule = "rule_bucket" in base and "llm_rule_bucket" in acc
        if has_rule:  # rule-based baseline bucket, before and after
            acc["r0"] = acc["id"].map(base["rule_bucket"]).map(LABEL_TO_INT)
            acc["r1"] = acc["llm_rule_bucket"].map(LABEL_TO_INT)
        h_new = featurize(acc[["id", "prompt"]])["h_score"].values if len(acc) else []
        acc["h_delta"] = h_new - acc["id"].map(h_orig).values if len(acc) else []
        trans = pd.crosstab(acc["b0"], acc["b1"]).to_dict() if len(acc) else {}
        out[arm] = {
            "n_rewritten": int(len(a)),
            "acceptance_rate": float(a["accepted"].fillna(False).astype(bool).mean()) if len(a) else None,
            "share_moved_up": float((acc["b1"] > acc["b0"]).mean()) if len(acc) else None,
            "share_moved_down": float((acc["b1"] < acc["b0"]).mean()) if len(acc) else None,
            "rule_share_moved_up": float((acc["r1"] > acc["r0"]).mean()) if len(acc) and has_rule else None,
            "rule_share_moved_down": float((acc["r1"] < acc["r0"]).mean()) if len(acc) and has_rule else None,
            "mean_llm_score_delta": float((acc["llm_score"] - acc["s0"]).mean()) if len(acc) else None,
            "mean_heuristic_score_delta": float(acc["h_delta"].mean()) if len(acc) else None,
            "mean_naturalness_original": float(acc["nat_original"].mean()) if len(acc) else None,
            "mean_naturalness_rewrite": float(acc["nat_rewrite"].mean()) if len(acc) else None,
            "share_judged_less_natural": float(acc["rewrite_judged_less_natural"].mean()) if len(acc) else None,
            "mean_length_ratio": float(acc["length_ratio"].mean()) if len(acc) else None,
            "operator_counts": (a.loc[a["accepted"].fillna(False).astype(bool), "operators"].fillna("")
                                .str.split(",").explode().loc[lambda x: x != ""].value_counts().to_dict()
                                if "operators" in a else {}),
            "transition_counts": {str(k): {str(kk): int(vv) for kk, vv in v.items()} for k, v in trans.items()},
        }
    t, c = out["treatment"], out["control"]
    if t["share_moved_up"] is not None and c["share_moved_up"] is not None:
        out["net_effect"] = {
            "moved_up_vs_control": t["share_moved_up"] - c["share_moved_up"],
            "rule_moved_up_vs_control": (t["rule_share_moved_up"] - c["rule_share_moved_up"]
                                         if t["rule_share_moved_up"] is not None and c["rule_share_moved_up"] is not None else None),
            "llm_score_delta_vs_control": t["mean_llm_score_delta"] - c["mean_llm_score_delta"],
            "heuristic_score_delta_vs_control": t["mean_heuristic_score_delta"] - c["mean_heuristic_score_delta"],
        }
    return out
