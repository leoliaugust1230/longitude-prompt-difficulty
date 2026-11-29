# Difficulty methodology (one-page write-up)

*Zehan (Leo) Li, PhD. Draft for the Longitude Labs take-home. Bracketed items are filled in after the labelled run.*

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

## 3. Ground truth

- A 50-prompt sample is drawn evenly across levels of a keyword-based difficulty score, so all three buckets have enough examples for per-bucket precision and recall.
- The prompts are labelled by hand with the same metrics, shuffled, and without seeing any model output.
- The labels are kept out of the repository and out of the prompt, so the classifier cannot be tuned on them.

## 4. Automation

`claude-opus-5-5` receives the metric definitions, lists the prompt's checkable requirements, scores each metric, decides clarity and complexity, and returns the bucket as structured JSON. Each prompt is run three times and the majority wins. A keyword-count baseline (`src/pdc/features.py`) scores the same metrics without an LLM, for comparison. Every API call is logged.

## 5. Accuracy

Against the manual labels: a 3×3 confusion matrix, precision and recall per bucket, accuracy, and Cohen's kappa, with 95% bootstrap intervals because ~50 labels is a small sample.

[Results from `outputs/eval/report.md`.]

## 6. Limits and the ideal case

The text-only estimate is a proxy. The ideal case generates images with several models and checks each requirement with a vision-language model (`src/pdc/probe.py`, not run here); FinCosmos (Cao et al., 2026, arXiv:2611.07464), which I co-authored, is a reference for that kind of evaluation at full scale.
