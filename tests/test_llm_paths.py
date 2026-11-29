"""Exercise the LLM-dependent code paths with a fake client (no network)."""
import pandas as pd

from pdc import augment as aug_mod
from pdc.classify import classify_one, load_system_prompt
from pdc.llm import LLMResult
from pdc.rubric import DIM_KEYS


class FakeClient:
    def __init__(self, payloads):
        self.payloads = payloads
        self.calls = []

    def json_call(self, system, user, schema, tag="", salt=""):
        self.calls.append((system, user, tag))
        kind = tag.split(":")[0]
        data = self.payloads[kind](user) if callable(self.payloads[kind]) else self.payloads[kind]
        return LLMResult(data, "{}", {"output_tokens": 10}, 0.1, "fake", "end_turn", False)


def test_system_prompt_renders_rubric():
    sp = load_system_prompt()
    assert "{rubric}" not in sp and all(f"### {k} " in sp for k in DIM_KEYS) and "Clarity metrics" in sp


def test_classify_one():
    payload = {"requirements": ["a", "b"], "scores": {**{k: 0 for k in DIM_KEYS}, "text": 3, "ambiguity": 2},
               "clarity": "unclear", "complexity": "complex", "bucket": "Aspirational", "departs_from_rule": False, "confidence": 0.8, "rationale": "dense text"}
    row = classify_one(FakeClient({"classify": payload}), "SYS", "id1", "a prompt")
    assert row["llm_bucket"] == "Aspirational" and row["llm_rule_bucket"] == "Aspirational"
    assert row["llm_n_requirements"] == 2 and row["error"] is None
    assert row["llm_clarity"] == "unclear" and row["llm_complexity"] == "complex"


def test_classify_one_refusal():
    row = classify_one(FakeClient({"classify": None}), "SYS", "id1", "a prompt")
    assert row["llm_bucket"] is None and row["error"]


def test_rewrite_and_judge_unflip():
    rw = {"operators": ["count"], "added_requirements": ["five lanterns"], "rewritten_prompt": "X with five lanterns"}

    def judge(user):  # the rewrite always gets 2, the original 5, whichever slot it is in
        a = user.split("<prompt_A>\n")[1].split("\n</prompt_A>")[0]
        rew_is_a = "five lanterns" in a
        return {"naturalness_A": 2 if rew_is_a else 5, "naturalness_B": 5 if rew_is_a else 2,
                "same_intent": True, "more_natural": "B" if rew_is_a else "A", "reason": "r"}

    c = FakeClient({"augment": rw, "judge": judge})
    r = aug_mod.rewrite(c, "id1", "X", control=False, n_ops=2, max_added_words=40)
    assert r["prompt"] == "X with five lanterns" and r["arm"] == "treatment"
    for seed in range(4):
        j = aug_mod.judge(c, "id1", "treatment", "X", r["prompt"], seed)
        assert j["nat_rewrite"] == 2 and j["nat_original"] == 5 and j["rewrite_judged_less_natural"]


def test_efficacy_net_effect():
    orig = pd.DataFrame({"id": ["a", "b"], "llm_bucket": ["Standard", "Challenging"], "llm_score": [10.0, 30.0]})
    aug = pd.DataFrame({
        "id": ["a", "a", "b", "b"], "arm": ["treatment", "control"] * 2,
        "prompt": ['p a with "Big Sale" text and five cats', "p a calm", 'p b with "Hello" title', "p b calm"],
        "original_prompt": ["p a", "p a", "p b", "p b"], "accepted": [True] * 4,
        "nat_rewrite": [4] * 4, "nat_original": [5] * 4, "rewrite_judged_less_natural": [False] * 4,
        "length_ratio": [1.2] * 4, "operators": ["count,text", "control", "text", "control"]})
    pred = pd.DataFrame({"id": ["a", "a", "b", "b"], "arm": ["treatment", "control"] * 2,
                         "llm_bucket": ["Challenging", "Standard", "Aspirational", "Challenging"],
                         "llm_score": [25.0, 11.0, 50.0, 30.0]})
    eff = aug_mod.efficacy(orig, pred, aug)
    assert eff["treatment"]["share_moved_up"] == 1 and eff["control"]["share_moved_up"] == 0
    assert eff["net_effect"]["llm_score_delta_vs_control"] > 0
    assert eff["treatment"]["operator_counts"]["text"] == 2



def test_api_key_prefers_longitude_var(monkeypatch):
    from pdc import llm
    monkeypatch.setenv("LONGITUDE_API_KEY", "a")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "b")
    assert llm.api_key() == "a"
    monkeypatch.setenv("LONGITUDE_API_KEY", "")
    assert llm.api_key() == "b"
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert llm.api_key() is None and not llm.api_available()
