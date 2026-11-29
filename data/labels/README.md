# Labels (not committed)

Two disjoint files, both gitignored:

| File | What | Used by |
|---|---|---|
| `calibration_labels.csv` (or .xlsx) | 13 prompts (planned 3 per clarity x complexity cell; actual 2/2/4/5) | `pdc calibrate`: fits the axis cut-offs, which are then frozen |
| `manual_labels.csv` (or .xlsx) | the gold set | `pdc evaluate`: blind evaluation with the frozen cut-offs |

Accepted columns:
- `prompt` / `Prompt Text` (preferred: the ID is the hash of the text) **or** `id`; a sheet ID such as `P0859` is kept as `source_id`
- the label: `manual_label`, `label`, or any column whose name contains "label" (e.g.
  `Leo label (Standard / Challenging / Aspirational)`); values `S`/`C`/`A` or full names
- optional `Main reason`: free text; if it names the grid class ("clear simple",
  "unclear complex", ...) it is used for per-axis scoring

Prompts that are not in the main 1,025-prompt set are classified on the fly.
`pdc calibrate` refuses to run if the two files share any prompt.
