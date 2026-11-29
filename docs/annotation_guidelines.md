# Annotation guidelines

Use these when filling in `outputs/annotation/annotation_sheet.xlsx`.

## Procedure (per prompt, about 1-2 minutes)

1. Read the prompt once for intent, then again listing every **checkable** requirement: something a reviewer could answer yes/no about by looking at the image. Ignore mood words ("beautiful", "vibrant") unless they constrain something checkable.
2. Score each dimension 0-3 using the anchors in `src/pdc/rubric.py` (also rendered in `prompts/classifier_v1.md`). Score what the prompt **demands**.
3. Apply the decision rule to get a provisional bucket.
4. Override only when the rule clearly misjudges the prompt, and write why in `notes`.
5. Record confidence 1-3 (3 = sure).

## Edge cases

- **Long but easy.** Long descriptive prompts with few checkable constraints are not hard. Count constraints, not words.
- **Unspecified text.** "Include the date and location" without the strings still requires legible, plausible text in several fields: score `text` at least 2.
- **Real brands and people.** Logos and likenesses depend on knowledge and policy: score `knowledge` 2-3.
- **Typos.** Score `clarity` only when the typo changes what to draw.
- **Contradictions** (e.g. "begins at 7PM and concludes at 12PM"): `clarity` 3. The text can still be rendered, so judge whether the contradiction blocks fulfilment.

## Quality control

- Label in one sitting where possible, and re-label 10 random prompts at the end without looking at the first pass. The agreement between passes (intra-rater kappa) gives a ceiling on what any classifier can reach.
- If a second annotator is available, both label the same 20 prompts, compute Cohen's kappa, and adjudicate disagreements before the final gold set is frozen.
- Never tune the classifier prompt while looking at the gold labels. If the prompt changes, re-split: tune on one half, report on the other.
