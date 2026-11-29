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
| Under-specification | how much of the image the model must decide on its own (subject look, setting, layout, style)? Added after the pilot, see §5 |

**Axis rules** (starting thresholds, recalibrated on the labelled set):
- **Complex** if the complexity metrics sum to ≥ 7 (of 18), or any one is 3.
- **Unclear** if the clarity metrics sum to ≥ 4 (of 18), or any one is ≥ 2.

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

`claude-opus-5-5` receives the metric definitions, lists the prompt's checkable requirements, scores each metric, decides clarity and complexity, and returns the bucket as structured JSON. Two predictions are kept for every prompt: the **rule bucket** (the 2x2 rule applied to Claude's metric scores with the frozen cut-offs), which is the baseline, and **Claude's own bucket** (which may depart from the rule with a stated reason). Labelled prompts are run three times (median scores, majority bucket); the full set is run once. The exact prompts and commands are in [classification_prompts.md](classification_prompts.md). A keyword-count baseline (`src/pdc/features.py`) scores the same metrics without an LLM, for comparison. Every API call is logged.

## 5. Accuracy

On the gold set: a 3×3 confusion matrix, precision and recall per bucket, accuracy and Cohen's kappa with 95% bootstrap intervals (the gold set is small), reported for the LLM's own bucket, the default-rule bucket and the calibrated-rule bucket; plus clarity and complexity agreement where the grid class was recorded.

### Pilot results (2026-11-29)

**Calibration (13 prompts, 3 votes each).** Matches out of 13 with the hand labels:

| | S/C/A (3 class) | grid (4 cells) | clarity | complexity |
|---|---|---|---|---|
| starting cut-offs | 6 | 3 | 6 | 7 |
| frozen cut-offs | 5 | 4 | 6 | 9 |

- Clarity: the refit scored 0.64 balanced accuracy in-sample but 0.46 under leave-one-out, below the starting 0.54, so the starting cut-offs were kept.
- Complexity: the refit raised held-out balanced accuracy from 0.50 to 0.61, so it was adopted: complex if the total is ≥ 10 (was 7); a single metric at 3 no longer makes a prompt complex on its own.
- The 3-class score fell by one prompt while the grid rose by one, because clear-complex and unclear-simple both map to Challenging: a prompt can sit in a wrong cell and still get the right bucket.

**Blind gold evaluation (25 prompts, 3 votes each, frozen cut-offs).** Gold labels: Standard 7, Challenging 16, Aspirational 2.

| predictor | accuracy (95% CI) | kappa | within one bucket |
|---|---|---|---|
| LLM's own bucket | 0.40 (0.20-0.60) | -0.04 | 0.92 |
| rule, starting cut-offs | 0.36 (0.16-0.56) | -0.07 | 0.92 |
| rule, frozen cut-offs | 0.24 (0.08-0.40) | -0.16 | 0.92 |
| keyword baseline (no LLM) | 0.36 (0.16-0.56) | -0.22 | 0.92 |

Confusion matrix for the LLM's own bucket (rows = hand label, columns = prediction):

| hand \ predicted | Standard | Challenging | Aspirational |
|---|---|---|---|
| Standard | 0 | 5 | 2 |
| Challenging | 1 | 9 | 6 |
| Aspirational | 0 | 1 | 1 |

Precision / recall: Standard 0.00 / 0.00, Challenging 0.60 / 0.56, Aspirational 0.11 / 0.50. Full tables for every predictor, with intervals, are in `outputs/eval/report.md`.

Per axis on gold: clarity 0.44 (LLM) / 0.48 (frozen), complexity 0.40 (LLM) / 0.60 (frozen, kappa 0.26). Calibration helped complexity on unseen prompts; clarity stays at chance.

**Reading.** Agreement with the hand labels is at chance (kappa ≈ 0), so these numbers do not support using the classifier as-is. The diagnosis points at the clarity axis, not at the cut-offs:
- The annotator's "unclear" prompts are short (median 60 words against 110 for "clear"), and 9 of 13 of them were scored clear by the model. The annotator reads a short, under-specified prompt as unclear; the rubric's clarity metrics (ambiguity, conflicts, missing content, language, scope) mostly look for defects in what is written, so a short clean prompt scores clear.
- Prompt length correlates negatively with the hand label (Spearman -0.36), so "more requirements = harder" is not how the labels were drawn.
- The model never predicts Standard and over-predicts Aspirational, while its three votes agree 93% of the time: the error is systematic, not noise.

**Next step.** Redefine clarity to include under-specification (what the image model must decide on its own), re-run calibration, and only then classify the full set. With 25 gold prompts and 2 Aspirational examples, all figures remain a pilot.

### Iteration 2: under-specification added to clarity (2026-11-29)

The diagnosis above was already visible on the calibration set alone (6 of its 9 "unclear" prompts were scored clear), so a sixth clarity metric, **under-specification**, was added (how much of the image the model must decide on its own), with one note and updated worked examples in the classifier prompt. Calibration and the gold evaluation were then re-run with the same procedure. The gold set has now been looked at twice, so the second gold result is no longer strictly blind; it is reported as an iteration, not as a final score.

Matches with the hand labels (calibration out of 13, gold out of 25):

| | S/C/A | grid | clarity | complexity |
|---|---|---|---|---|
| v1, frozen rule, calibration | 5/13 | 4/13 | 6/13 | 9/13 |
| v2, frozen rule, calibration | 7/13 | 5/13 | 8/13 | 7/13 |
| v1, frozen rule, gold | 6/25 | 5/25 | 12/25 | 15/25 |
| v2, frozen rule, gold | 7/25 | 4/25 | **16/25** | 8/25 |
| v2, LLM's own call, gold | 10/25 | 3/25 | 11/25 | 8/25 |

- **Clarity improved where it is computed from the metric scores**: rule-based clarity on gold went from 0.48 to 0.64 (kappa from -0.03 to 0.28). The model's own clear/unclear call did not change (identical on all 25 gold prompts), so the metric scores, not the model's overall judgement, carry the fix.
- **Complexity is now the bottleneck.** With the v2 scores the leave-one-out gate kept the starting cut-off (total ≥ 7), and at that cut-off 24 of 25 gold prompts are called complex. The annotator's complex prompts do have higher complexity totals (median 11 against 9), so the axis is ordered correctly but the cut-off is too low. In v1 the gate adopted a total of 10 and complexity on gold reached 15/25; in v2 the fitted 9 did not pass the gate on 13 prompts.
- Bucket accuracy on gold therefore stays near chance (frozen rule 0.28, LLM's own bucket 0.40). The axes now fail separately rather than together, which is a more useful position: each has a specific fix.

**Next step.** A larger calibration set (more clear-simple and clear-complex examples) so the complexity cut-off can pass the leave-one-out gate on calibration data alone, then one final gold evaluation.

### Full prompt set (1,025 prompts, 1 vote, frozen cut-offs)

Every prompt was classified once (1,024 unique; the duplicate takes its twin's labels), with no failures. The labels themselves are not committed; they are delivered as `outputs/Take_Home_Prompts_classified.xlsx` with both buckets per prompt.

| bucket | rule (baseline) | Claude's own | gold labels, for reference |
|---|---|---|---|
| Standard | 64 (6%) | 76 (7%) | 7 of 25 (28%) |
| Challenging | 437 (43%) | 617 (60%) | 16 of 25 (64%) |
| Aspirational | 523 (51%) | 331 (32%) | 2 of 25 (8%) |

The two methods agree on 79% of prompts. Almost all disagreements (195) are rule Aspirational → Claude Challenging. Both put far more prompts in Aspirational than the hand labels suggest, the rule much more so; this is the complexity cut-off problem seen on gold (total ≥ 7 calls most prompts complex). Claude's own bucket is closer to the hand-label distribution and scored higher on gold (0.40 vs 0.28), but the difference is not significant at n = 25. Cost of the run: about $10.

## 6. The ideal case (not run here)

The NLP-only scheme is a proxy. With enough compute, difficulty would be measured directly (`src/pdc/probe.py`):

1. **Round trip:** prompt → text-to-image model → image → image-to-text model → description, then measure how far the description is from the original prompt.
2. **Difficulty measures:** time to completion, token consumption, and the linguistic distance (lost words such as rendered text, names, counts) and semantic distance (embedding similarity) between prompt and description.
3. **Noise:** subjective and technical image quality affects the description without saying anything about the prompt, so it is scored per image and controlled for (low-quality renders dropped or used as a covariate).
4. **Model selection strategy:** several text-to-image models across capability tiers and seeds, so the buckets match their definitions (Standard: most models succeed; Aspirational: almost none do), with one fixed strong image-to-text model so captioning error is constant, checked against a second captioner on a subsample.

The NLP-only labels and the round-trip scores can then be compared directly, which tests whether clarity and complexity predict real failure.
