# Part 5: Increasing prompt difficulty

## Strategy

Move prompts along the two axes of the method, in the ways real users write:

- **More complex (preferred):** add 1-2 checkable requirements that fit the prompt's purpose.
- **Less clear (sparingly):** leave content unspecified or loosen one description, as users often do.

| Operator | Axis | Example edit (birthday invitation) |
|---|---|---|
| text | complexity | add "RSVP to Maya by May 20" |
| count | complexity | "a few balloons" becomes "six balloons" |
| spatial | complexity | "the cake sits to the left of the gift pile" |
| binding | complexity | "the girl in yellow holds the cake; the boy in blue holds the balloons" |
| knowledge | complexity | "flowers" becomes "pink peonies" |
| underspecify | clarity | list of party details becomes "include the party details" |
| vague_reference | clarity | "pastel pink and mint" becomes "a fun color scheme" |

Rules for the rewriter (`prompts/augment_v1.md`): keep the user's voice and purpose, keep every original requirement when adding complexity, add at most 40 words, no contradictions or garbled text.

## Pitfalls and how each is handled

| Risk | Mitigation |
|---|---|
| **Contrived prompts** (a checklist of tricks) | Blind A/B naturalness judge with randomised order; rewrites rated below 3/5 or judged to change intent are rejected, and the rejection rate is reported |
| **Length confound** (longer looks harder to a classifier) | A length-matched **control arm** adds the same amount of non-constraining detail. Effect = treatment minus control |
| **Goodharting the classifier** (the same model family writes and grades) | Difficulty is also measured with the LLM-free heuristic features; the definitive test is the image-generation probe (`src/pdc/probe.py`) |
| **Intent drift** | Judge checks `same_intent`; complexity rewrites must keep every original requirement |
| **Making prompts worse rather than harder** (lowering clarity measures user error, not model capability) | Clarity operators are limited to natural under-specification, used sparingly, and reported separately from complexity operators |
| **Impossible prompts** | Rule against contradictions; the consistency metric flags any that slip through |
| **Collapsing diversity** (every prompt gets the same trick) | Operator use is logged per rewrite and its distribution reported |
| **Safety** | Rewriter is told not to add real private individuals or unsafe content |

## Measuring efficacy

On a sample of prompts currently labelled Standard or Challenging (default 100, balanced):

1. **Bucket shift**: share moving up at least one bucket (and down), with the transition matrix.
2. **Score shift**: mean change in the LLM composite score and in the heuristic score.
3. **Net effect**: treatment minus control for both shifts.
4. **Naturalness cost**: mean naturalness of original vs rewrite, share judged less natural, mean length ratio, acceptance rate.

Success means a clear net upward shift with naturalness close to the originals. Output: `outputs/augment/efficacy.json`.
