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

## Results (2026-11-29)

100 prompts (50 labelled Standard and 50 Challenging by Claude's bucket on the full run) were each rewritten twice, once under treatment and once under the length-matched control. Both versions were judged blind for naturalness and re-classified once with the frozen classifier. All rewrites are logged in `llm_logs/augment_v1.jsonl`.

| | treatment | control | net (treatment − control) |
|---|---|---|---|
| rewrites accepted by the naturalness/intent gate | 80% | 89% | |
| moved up ≥ 1 bucket, Claude's bucket | 49% | 22% | **+26 pts** |
| moved up ≥ 1 bucket, rule bucket (baseline) | 40% | 13% | **+27 pts** |
| moved down, rule bucket | 9% | 7% | |
| composite LLM score change | +4.5 | +0.8 | +3.7 |
| heuristic (no LLM) score change | +8.6 | +2.4 | +6.2 |
| naturalness, original → rewrite (1-5) | 4.7 → 3.7 | 4.7 → 3.7 | ≈ 0 |
| length ratio | ×1.34 | ×1.32 | |

Operators used in accepted treatment rewrites: text 58, spatial 39, binding 26, count 21, knowledge 16. The rewriter chose complexity operators only; it did not use the clarity operators, in line with the "sparingly" rule.

**Reading.** Adding 1-2 fitting requirements raises difficulty well beyond what extra length alone does. The net effect is about +26 points in the share of prompts that move up a bucket, and it is consistent across Claude's bucket, the rule bucket and the LLM-free heuristic. The naturalness cost is the same in both arms (about one point on a 5-point scale), so it comes from rewriting a prompt at all, not from making it harder. A next iteration should aim at smaller edits that keep more of the user's wording. Caveats: the same model family rewrites and grades the prompts (the heuristic is the independent check), the classifier is the pilot one described in the methodology, and the definitive test is generating images (`src/pdc/probe.py`).
