# Manual labels (not committed)

Place the hand-labelled file here as `manual_labels.csv` (or pass `--labels <path>`).

Accepted columns:
- `id` (from `outputs/annotation/annotation_sheet.csv`) **or** `prompt` / `Prompt Text`
- `manual_label` (or `label`, `difficulty`, `bucket`): `Standard`, `Challenging`, `Aspirational`
- optional rubric columns (`text`, `count`, ...) are kept but not required

Labelled prompts that are not in the main 1,025-prompt set (a separate held-out set)
are classified on the fly by `pdc evaluate`.

Everything in this folder except this README is gitignored, so labels never reach
the prompt-engineering loop or the public history.
