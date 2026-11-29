# Text-to-image prompt difficulty classification

Longitude Labs take-home exercise. Sorts 1,025 text-to-image prompts into **Standard / Challenging / Aspirational** by how hard they are for an image model to fulfil, measures the classifier against hand labels, and systematically makes prompts harder without making them contrived.

> Submitted for the Longitude Labs interview process. The prompt set itself is not included (see [data/raw/README.md](data/raw/README.md)).

## Approach in one paragraph

Difficulty is estimated from the prompt text alone along two axes: **complexity** (how much the prompt asks for: requirement count, text to render, entities, quantities, layout, specialised content) and **clarity** (ambiguity, internal consistency, missing information, language quality, organisation). Each metric is scored 0-3; clear + simple is Standard, clear + complex or unclear + simple is Challenging, and unclear + complex is Aspirational. The same metrics are used by the human annotator, the LLM classifier and a keyword baseline. Accuracy is reported with a confusion matrix, per-bucket precision/recall and kappa. See [docs/methodology.md](docs/methodology.md).

## The ideal case

The delivered method is NLP-only because generating images for 1,025 prompts is too resource-intensive here. The ideal-case design, sketched in [`src/pdc/probe.py`](src/pdc/probe.py) and [docs/methodology.md](docs/methodology.md#6-the-ideal-case-not-run-here):

1. **Round trip:** prompt → text-to-image → image → image-to-text → description; compare the description with the prompt.
2. **Difficulty measures:** time to completion, token consumption, linguistic and semantic distance.
3. **Noise:** image quality is scored and controlled for, so a bad render is not mistaken for a hard prompt.
4. **Model selection:** several text-to-image models and seeds, one fixed image-to-text model.

## Deliverables map

| Brief asks for | Where |
|---|---|
| One-page methodology write-up | [docs/methodology.md](docs/methodology.md) |
| LLM classification prompt(s) | [prompts/classifier_v1.md](prompts/classifier_v1.md) (rubric rendered from [src/pdc/rubric.py](src/pdc/rubric.py)) |
| All 1,025 prompts with labels | `outputs/classifications.csv`, `outputs/Take_Home_Prompts_classified.xlsx` (generated locally, submitted directly, not committed) |
| Confusion matrix + per-bucket precision/recall | `outputs/eval/report.md`, `outputs/eval/metrics.json` |
| Difficulty-increase strategy, implementation, efficacy | [docs/difficulty_augmentation.md](docs/difficulty_augmentation.md), [src/pdc/augment.py](src/pdc/augment.py), `outputs/augment/` |
| All LLM chats | `llm_logs/*.jsonl` (every API call; contains prompt text, so submitted directly) and `chats/` (interactive sessions) |
| Code | `src/pdc/`, `tests/` |

## Run it

Requires Docker and an Anthropic API key for the LLM steps.

```bash
make build                      # add PIP_CERT=/path/ca.crt behind a TLS-intercepting proxy
make test                       # unit tests (no network)
make features                   # LLM-free features + heuristic baseline
make sample                     # 50-prompt stratified annotation sheet
export LONGITUDE_API_KEY=...          # or ANTHROPIC_API_KEY
make classify                   # all prompts, 3 self-consistency samples each
# put labels in data/labels/ (see data/labels/README.md)
make calibrate                  # fit axis cut-offs on the 13 calibration prompts (robust to unbalanced cells), then freeze
make evaluate                   # blind on the gold set: confusion matrix, precision/recall, kappa, CIs
make augment                    # Part 5: harder rewrites + efficacy
```

Without Docker: `pip install -e .[dev]`, then `pdc <command>` (or `python -m pdc <command>`). `pdc classify --offline` runs the heuristic baseline with no API calls.

## Layout

```
config.yaml              model, effort, paths
prompts/                 classifier, rewriter and naturalness-judge prompts (versioned)
src/pdc/
  rubric.py              clarity and complexity metrics, anchors, 2x2 class rule
  features.py            LLM-free features and heuristic baseline
  classify.py            LLM classifier, self-consistency voting
  calibrate.py           fit axis cut-offs on the calibration set, then freeze
  evaluate.py            confusion matrix, P/R/F1, kappa, bootstrap CIs, per-axis agreement
  sample.py              stratified annotation sample
  augment.py             difficulty operators, control arm, naturalness judge, efficacy
  probe.py               ideal case: text-to-image -> image-to-text round trip (not run)
  llm.py                 Claude client: structured output, cache, JSONL transcripts
data/raw/                the unlabeled prompt set
data/labels/             hand labels (gitignored, supplied separately)
docs/                    methodology, annotation guidelines, augmentation strategy
```

## Notes on the data

- The sheet has 1,025 prompts (the brief says 1,000). One prompt appears twice; it is classified once and flagged `is_duplicate`.
- Each prompt has a stable `id` (hash of its text), so labels from any file join by text, not row order.
