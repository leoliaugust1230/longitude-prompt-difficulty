# Annotation guidelines

Use these when filling in `outputs/annotation/annotation_sheet.xlsx`.

## Per prompt (about 1-2 minutes)

1. Read the prompt for intent, then list its separate, checkable requirements.
2. Score the six **complexity** metrics 0-3 (how much is asked).
3. Score the five **clarity** metrics 0-3 (how serious each problem is).
4. Decide the axes: complex if the complexity sum is ≥ 7 or any metric is 3; unclear if the clarity sum is ≥ 4 or any metric is ≥ 2.
5. Map to the bucket: clear + simple = Standard, clear + complex or unclear + simple = Challenging, unclear + complex = Aspirational.
6. Override only when the rule clearly misjudges the prompt, and note why. Record confidence 1-3.

Anchors for every metric are in `src/pdc/rubric.py` and `prompts/classifier_v1.md`.

## Edge cases

- **Long but easy.** Descriptive mood and style words are not requirements. Count requirements, not words.
- **Casual wording** is clear if the meaning is clear. Typos count only when they change or hide the meaning.
- **"Include the date and location" with no values** is a missing-information problem (the model has to invent content), and also adds text to render.
- **Contradictions** (impossible times, conflicting placements) are consistency problems.

## Quality control

- Re-label 10 random prompts at the end without looking at the first pass; the agreement is a ceiling on what the classifier can reach.
- Do not edit the classifier prompt while looking at the labels.
