import numpy as np
import pandas as pd
import pytest

from pdc.classify import aggregate_samples
from pdc.cli import contamination_check
from pdc.evaluate import confusion, kappa, per_class, summary
from pdc.features import extract, featurize, heuristic_scores
from pdc.io import normalize_label, prompt_id
from pdc.rubric import DIM_KEYS, composite_score, prompt_class, rubric_bucket


def zeros(**kw):
    return {**{k: 0 for k in DIM_KEYS}, **kw}


def test_rubric_rule():
    # 2x2 mapping: clarity x complexity
    assert prompt_class(zeros()) == ("clear", "simple") and rubric_bucket(zeros()) == "Standard"
    assert rubric_bucket(zeros(constraints=2, text=2, layout=2, entities=1)) == "Challenging"  # total 7 -> complex
    assert rubric_bucket(zeros(constraints=2, text=2, layout=2)) == "Standard"  # total 6, no 3 -> simple
    assert rubric_bucket(zeros(text=3)) == "Challenging"  # single maxed complexity metric -> complex
    assert rubric_bucket(zeros(ambiguity=2)) == "Challenging"  # one serious clarity problem -> unclear
    assert rubric_bucket(zeros(ambiguity=1, language=1, structure=1)) == "Standard"  # total 3 -> still clear
    assert rubric_bucket(zeros(ambiguity=1, language=1, structure=1, completeness=1)) == "Challenging"
    assert rubric_bucket(zeros(text=3, consistency=2)) == "Aspirational"


def test_composite_bounds():
    assert composite_score(zeros()) == 0
    assert composite_score({k: 3 for k in DIM_KEYS}) == 100


def test_labels():
    assert normalize_label(" aspirational ") == "Aspirational"
    assert normalize_label("S") == "Standard"
    assert normalize_label("chall") == "Challenging"
    assert normalize_label(None) is None
    with pytest.raises(ValueError):
        normalize_label("impossible")


def test_prompt_id_stable():
    assert prompt_id(" a cat ") == prompt_id("a cat")


def test_metrics_perfect_and_known():
    y = ["Standard", "Challenging", "Aspirational"] * 4
    m = confusion(y, y)
    assert summary(m)["accuracy"] == 1 and kappa(m) == pytest.approx(1)
    yt = ["Standard", "Standard", "Challenging", "Aspirational"]
    yp = ["Standard", "Challenging", "Challenging", "Challenging"]
    m = confusion(yt, yp)
    pc = per_class(m)
    assert pc["Standard"]["precision"] == 1 and pc["Standard"]["recall"] == 0.5
    assert pc["Challenging"]["precision"] == pytest.approx(1 / 3) and pc["Challenging"]["recall"] == 1
    assert np.isnan(pc["Aspirational"]["precision"]) and pc["Aspirational"]["recall"] == 0
    assert kappa(m, "linear") > kappa(m) - 1  # defined


def test_aggregate_majority_and_tie():
    raw = pd.DataFrame({"id": ["a", "a", "a", "b", "b"], "sample": [0, 1, 2, 0, 1],
                        "llm_bucket": ["Standard", "Standard", "Challenging", "Standard", "Aspirational"]})
    agg = aggregate_samples(raw).set_index("id")
    assert agg.loc["a", "llm_bucket"] == "Standard" and agg.loc["a", "llm_agreement"] == pytest.approx(2 / 3)
    assert agg.loc["b", "llm_bucket"] == "Aspirational" and bool(agg.loc["b", "llm_tie"])


def test_features_monotone():
    easy = "A watercolor painting of a fox sleeping in the snow."
    vague = "make something cool for my thing,   maybe with the details and stuff etc"
    hard = ('An infographic dashboard with four bar charts showing 12%, 18%, 25% and 31%, a title that says '
            '"Quarterly Sales Overview", a footer reading "Source: internal data", and five icons on the left.')
    s_easy, s_hard = heuristic_scores(extract(easy)), heuristic_scores(extract(hard))
    assert composite_score(s_hard) > composite_score(s_easy)
    assert rubric_bucket(s_easy) == "Standard"
    assert prompt_class(heuristic_scores(extract(vague)))[0] == "unclear"
    df = featurize(pd.DataFrame({"prompt": [easy, hard]}))
    assert {"h_score", "h_bucket"} <= set(df.columns)


def test_contamination_check():
    labels = pd.DataFrame({"id": ["x"], "prompt": ["Create a poster for a lemonade stand with three kids and a dog"]})
    assert contamination_check(labels, "...Create a poster for a lemonade stand with three kids and a dog...") == ["x"]
    assert contamination_check(labels, "unrelated") == []



def test_compare_paired():
    from pdc.evaluate import compare
    df = pd.DataFrame({"label": ["Standard", "Challenging", "Aspirational", "Challenging"],
                       "base": ["Standard", "Standard", "Standard", "Standard"],
                       "other": ["Standard", "Challenging", "Aspirational", "Standard"]})
    c = compare(df, "base", "other", n_boot=50)
    assert c["baseline_accuracy"] == 0.25 and c["other_accuracy"] == 0.75
    assert c["only_other_right"] == 2 and c["only_baseline_right"] == 0
