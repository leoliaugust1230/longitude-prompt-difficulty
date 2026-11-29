# Difficulty methodology (one-page write-up)

*Zehan (Leo) Li, PhD. Draft for the Longitude Labs take-home.*

## 1. Definition

Difficulty is how hard it is for an image model to fulfil a prompt. The direct measure would be to generate images and check them, but that is too resource-intensive for this exercise, so difficulty is estimated **from the prompt text alone (NLP only)** along two axes:

- **Complexity**: how much the prompt asks for. Every extra requirement is another chance to fail.
- **Clarity**: how clearly and consistently it asks. Unclear prompts force the model to guess, and guesses often miss what the user wanted.

| | Simple | Complex |
|---|---|---|
| **Clear** | Standard | Challenging |
| **Unclear** | Challenging | Aspirational |

## 2. Metrics

Each metric is scored 0-3 with written anchors (`src/pdc/rubric.py`).

**Complexity** (0 = little, 3 = a lot):

| Metric | What is measured | 0 → 3 |
|---|---|---|
| Constraint count | separate checkable requirements | 1-3 → 4-6 → 7-10 → 10+ |
| Text to render | exact text in the image | none → one short string → several strings / dates → many fields or layout rules |
| Entities and binding | subjects with their own attributes | one → two → three-four → five+ |
| Quantities and data | exact counts, charts, tables | none → count of 4-6 → counts 7+ / structured diagram → specified values |
| Spatial layout | constraints on arrangement | free → one relation → several / multi-panel → precise grid or sequence |
| Specialised content | specific knowledge, unusual depictions | generic → well-known → less common specifics → obscure / counter-intuitive |

**Clarity** (problem severity, 0 = none, 3 = severe):

| Metric | What is measured |
|---|---|
| Ambiguity | could readers picture substantially different images? |
| Internal consistency | do requirements conflict (e.g. "7 PM to 12 PM")? |
| Missing information | content requested but not supplied ("include the details") |
| Language quality | typos or grammar that obscure meaning |
| Organisation | is it clear which instruction applies to which element? |

**Axis rules** (starting thresholds, recalibrated on the labelled set):
- **Complex** if the complexity metrics sum to ≥ 7 (of 18), or any one is 3.
- **Unclear** if the clarity metrics sum to ≥ 4 (of 15), or any one is ≥ 2.

## 3. Ground truth and calibration

- **Calibration set (13 prompts):** hand-labelled, used only to fit the axis cut-offs, which are then frozen. The plan was 3 prompts per clarity × complexity cell, but the pool did not contain enough clean examples of every cell, so the set is unbalanced: clear-simple 2, clear-complex 2, unclear-simple 4, unclear-complex 5. The fit (`pdc calibrate`, `src/pdc/calibrate.py`) is built to resist that:
  1. each axis is fitted separately on its own label (clarity cut-offs on clarity, complexity on complexity), two parameters at a time;
  2. the objective is balanced accuracy, so the larger cells do not dominate;
  3. totals may move at most 3 points from the starting values;
  4. ties keep the starting values;
  5. a leave-one-out gate: the fitting procedure is re-run with each prompt held out, and fitted cut-offs are adopted only if they predict held-out prompts strictly better than the starting values.
- **Gold set (25 prompts):** a separate hand-labelled set, disjoint from the calibration set (checked by code), used only for the blind evaluation with the frozen cut-offs.
- Labels record the bucket (S / C / A) and the grid class ("clear simple", ...), which allows per-axis scoring.
- Labelled prompts are classified with 3 samples; the bucket is the majority vote and each metric score is the median over the samples.
- Labels and prompt text stay out of the repository and out of the classifier prompt; only aggregate metrics are committed.
- **This is a pilot.** With 13 calibration and 25 gold prompts, every figure carries a wide 95% bootstrap interval, and the Aspirational bucket in the gold set has very few examples.

## 4. Automation

`claude-opus-5-5` receives the metric definitions, lists the prompt's checkable requirements, scores each metric, decides clarity and complexity, and returns the bucket as structured JSON. Each prompt is run three times and the majority wins. A keyword-count baseline (`src/pdc/features.py`) scores the same metrics without an LLM, for comparison. Every API call is logged.

## 5. Accuracy

On the gold set: a 3×3 confusion matrix, precision and recall per bucket, accuracy and Cohen's kappa with 95% bootstrap intervals (the gold set is small), reported for the LLM's own bucket, the default-rule bucket and the calibrated-rule bucket; plus clarity and complexity agreement where the grid class was recorded.

[Results from `outputs/eval/report.md`.]

## 6. The ideal case (not run here)

The NLP-only scheme is a proxy. With enough compute, difficulty would be measured directly (`src/pdc/probe.py`):

1. **Round trip:** prompt → text-to-image model → image → image-to-text model → description, then measure how far the description is from the original prompt.
2. **Difficulty measures:** time to completion, token consumption, and the linguistic distance (lost words such as rendered text, names, counts) and semantic distance (embedding similarity) between prompt and description.
3. **Noise:** subjective and technical image quality affects the description without saying anything about the prompt, so it is scored per image and controlled for (low-quality renders dropped or used as a covariate).
4. **Model selection strategy:** several text-to-image models across capability tiers and seeds, so the buckets match their definitions (Standard: most models succeed; Aspirational: almost none do), with one fixed strong image-to-text model so captioning error is constant, checked against a second captioner on a subsample.

The NLP-only labels and the round-trip scores can then be compared directly, which tests whether clarity and complexity predict real failure.
