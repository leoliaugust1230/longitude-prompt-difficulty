import pandas as pd

from pdc.calibrate import fit
from pdc.evaluate import axis_report
from pdc.io import load_labels, parse_grid_class
from pdc.rubric import DEFAULT_THRESHOLDS, DIM_KEYS, Thresholds, rubric_bucket


def test_parse_grid_class():
    assert parse_grid_class("Unclear complex: no date given") == ("unclear", "complex")
    assert parse_grid_class("clear / simple") == ("clear", "simple")
    assert parse_grid_class("Clear, complex - many fields") == ("clear", "complex")
    assert parse_grid_class("lots of text") is None
    assert parse_grid_class(None) is None


def test_load_labels_leo_format(tmp_path):
    f = tmp_path / "l.csv"
    pd.DataFrame({"Prompt Text": ["a cat", "a dog on a skateboard"],
                  "Leo label (Standard / Challenging / Aspirational)": ["S", "A"],
                  "Main reason (optional)": ["clear simple", "unclear complex, missing details"]}).to_csv(f, index=False)
    lab = load_labels(f)
    assert list(lab["label"]) == ["Standard", "Aspirational"]
    assert list(lab["label_clarity"]) == ["clear", "unclear"]


def _row(label, clarity, complexity, **scores):
    s = {k: 0 for k in DIM_KEYS} | scores
    return {"label": label, "label_clarity": clarity, "label_complexity": complexity, **{f"llm_{k}": v for k, v in s.items()}}


def test_fit_moves_threshold_when_data_demand_it():
    # The annotator calls total-5 prompts complex; the default cut-off (7) calls them simple.
    rows = [_row("Challenging", "clear", "complex", constraints=2, text=2, layout=1) for _ in range(3)]
    rows += [_row("Standard", "clear", "simple", constraints=1, text=1) for _ in range(3)]
    df = pd.DataFrame(rows)
    t, rep = fit(df)
    assert rep["bucket_accuracy"] == 1 and rep["bucket_accuracy_default"] < 1
    assert t != DEFAULT_THRESHOLDS  # smallest change that fits (here: a single metric at 2 counts as complex)


def test_fit_keeps_defaults_when_they_already_fit():
    rows = [_row("Standard", "clear", "simple"), _row("Aspirational", "unclear", "complex", text=3, ambiguity=2)]
    t, rep = fit(pd.DataFrame(rows))
    assert t == DEFAULT_THRESHOLDS and rep["bucket_accuracy"] == 1


def test_thresholds_change_bucket():
    s = {k: 0 for k in DIM_KEYS} | {"constraints": 2, "text": 2, "layout": 1}
    assert rubric_bucket(s) == "Standard"
    assert rubric_bucket(s, Thresholds(complex_total=5)) == "Challenging"


def test_axis_report():
    df = pd.DataFrame({"label_clarity": ["clear", "unclear", "clear"], "llm_clarity": ["clear", "unclear", "unclear"],
                       "label_complexity": ["simple"] * 3, "llm_complexity": ["simple"] * 3})
    rep = {(r["pred"], r["axis"]): r for r in axis_report(df)}
    assert rep[("llm_clarity", "clarity")]["accuracy"] == 2 / 3
    assert rep[("llm_complexity", "complexity")]["accuracy"] == 1


def test_fit_unbalanced_keeps_defaults_when_loo_does_not_improve():
    # One odd prompt should not move the cut-offs: a single "complex" at total 5 among clear simple prompts.
    rows = [_row("Standard", "clear", "simple", constraints=1) for _ in range(4)]
    rows += [_row("Challenging", "clear", "complex", constraints=2, text=2, layout=1)]
    rows += [_row("Aspirational", "unclear", "complex", text=3, ambiguity=2) for _ in range(5)]
    t, rep = fit(pd.DataFrame(rows))
    assert rep["cells"]["clear simple"] == 4 and rep["axes"]["complexity"]["n"] == 10
    assert t.complex_total == DEFAULT_THRESHOLDS.complex_total


def test_load_labels_uses_prompt_text_for_id(tmp_path):
    from pdc.io import prompt_id
    f = tmp_path / "l.csv"
    pd.DataFrame({"id": ["P0001"], "prompt": ["a cat"], "Leo label (S/C/A)": ["S"],
                  "Main reason (optional)": ["clear simple"]}).to_csv(f, index=False)
    lab = load_labels(f)
    assert lab["id"][0] == prompt_id("a cat") and lab["source_id"][0] == "P0001"
