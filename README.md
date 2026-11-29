# Text-to-image prompt difficulty classification

Longitude Labs take-home exercise. Sorts 1,025 text-to-image prompts into **Standard / Challenging / Aspirational** by how hard they are for an image model to fulfil, measures the classifier against hand labels, and systematically makes prompts harder without making them contrived.

> Submitted for the Longitude Labs interview process. The prompt set itself is not included (see [data/raw/README.md](data/raw/README.md)).

## Approach in one paragraph

A prompt is fulfilled only if every explicit requirement holds, so difficulty is driven by how many checkable constraints a prompt has and how hard each kind is for current models. A nine-dimension rubric (text rendering, counting, spatial layout, attribute binding, structured content, specific knowledge, physics/viewpoint, negation, clarity) is the single codebook used by the human annotator, the LLM classifier and an LLM-free heuristic baseline. Accuracy is reported with confusion matrices, per-bucket precision/recall, kappa and bootstrap confidence intervals. See [docs/methodology.md](docs/methodology.md).

## Reference: the ideal case

This repo keeps the method simple for a 3-hour exercise. For what a full-scale version would look like, see [FinCosmos](https://arxiv.org/abs/2611.07464) (Cao et al., 2026), an evaluation benchmark I co-authored: programmatic checks that bound the LLM judge, veto rules, seeded task generation, and a two-phase expert study with judge-human agreement. The optional `src/pdc/probe.py` (generate images, check each requirement with a VLM) is the step in that direction for this task.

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
export ANTHROPIC_API_KEY=...
make classify                   # all prompts, 3 self-consistency samples each
# put hand labels in data/labels/manual_labels.csv (see data/labels/README.md)
make evaluate                   # confusion matrix, precision/recall, kappa, CIs
make augment                    # Part 5: harder rewrites + efficacy
```

Without Docker: `pip install -e .[dev]`, then `pdc <command>` (or `python -m pdc <command>`). `pdc classify --offline` runs the heuristic baseline with no API calls.

## Layout

```
config.yaml              model, effort, paths
prompts/                 classifier, rewriter and naturalness-judge prompts (versioned)
src/pdc/
  rubric.py              dimensions, anchors, decision rule (single source of truth)
  features.py            LLM-free features and heuristic baseline
  classify.py            LLM classifier, self-consistency voting
  evaluate.py            confusion matrix, P/R/F1, kappa, bootstrap CIs, signal correlations
  sample.py              stratified annotation sample
  augment.py             difficulty operators, control arm, naturalness judge, efficacy
  probe.py               optional image-generation + VQA probe (behavioural ground truth)
  llm.py                 Claude client: structured output, cache, JSONL transcripts
data/raw/                the unlabeled prompt set
data/labels/             hand labels (gitignored, supplied separately)
docs/                    methodology, annotation guidelines, augmentation strategy
```

## Notes on the data

- The sheet has 1,025 prompts (the brief says 1,000). One prompt appears twice; it is classified once and flagged `is_duplicate`.
- Each prompt has a stable `id` (hash of its text), so labels from any file join by text, not row order.
