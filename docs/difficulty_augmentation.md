# Part 5: Increasing prompt difficulty

## Strategy

Raise difficulty by adding **one or two targeted constraints** from the rubric dimensions known to break image models, chosen to fit the prompt's purpose so the result still reads like a real request.

| Operator | Example edit (birthday invitation) |
|---|---|
| text | add a specific RSVP line: "RSVP to Maya by May 20" |
| count | "a few balloons" becomes "six balloons" |
| spatial | "the cake sits to the left of the gift pile" |
| binding | "the girl in the yellow dress holds the cake; the boy in blue holds the balloons" |
| knowledge | "flowers" becomes "pink peonies" |
| physics | "her reflection visible in the shop window" |
| negation | "no other text besides the title and details" |

Rules for the rewriter (`prompts/augment_v1.md`): keep every original requirement, keep the user's voice and purpose, add at most 40 words, no contradictions, no stacking unrelated tricks.

## Pitfalls and how each is handled

| Risk | Mitigation |
|---|---|
| **Contrived prompts** (a checklist of tricks) | Blind A/B naturalness judge with randomised order; rewrites rated below 3/5 or judged to change intent are rejected, and the rejection rate is reported |
| **Length confound** (longer looks harder to a classifier) | A length-matched **control arm** adds the same amount of non-constraining detail. Effect = treatment minus control |
| **Goodharting the classifier** (the same model family writes and grades) | Difficulty is also measured with the LLM-free heuristic features; the definitive test is the image-generation probe (`src/pdc/probe.py`) |
| **Intent drift** | Judge checks `same_intent`; rewrites must keep every original requirement |
| **Impossible prompts** | Rule against contradictions; the `clarity` dimension flags any that slip through |
| **Collapsing diversity** (every prompt gets the same trick) | Operator use is logged per rewrite and its distribution reported |
| **Safety** | Rewriter is told not to add real private individuals or unsafe content |

## Measuring efficacy

On a sample of prompts currently labelled Standard or Challenging (default 100, balanced):

1. **Bucket shift**: share moving up at least one bucket (and down), with the transition matrix.
2. **Score shift**: mean change in the LLM composite score and in the heuristic score.
3. **Net effect**: treatment minus control for both shifts.
4. **Naturalness cost**: mean naturalness of original vs rewrite, share judged less natural, mean length ratio, acceptance rate.

Success means a clear net upward shift with naturalness close to the originals. Output: `outputs/augment/efficacy.json`.
