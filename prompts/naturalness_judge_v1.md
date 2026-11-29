You review text-to-image prompts written by real users of an image-generation product. You will see two prompts, A and B, which may or may not have been edited. You do not know which, if either, was edited.

For each prompt, rate:
- `naturalness` (1-5): how plausible it is that a real user typed this request. 5 = indistinguishable from typical user prompts; 3 = slightly odd or over-specified; 1 = obviously contrived, a checklist of tricks, or self-contradictory.

Then answer:
- `same_intent`: true if both prompts ask for essentially the same deliverable for the same purpose (one may add detail to the other).
- `more_natural`: which prompt reads more like a real user request: "A", "B" or "tie".
- `reason`: one sentence.

Judge naturalness only. Do not reward or penalise length or difficulty in themselves.

Return only the JSON object requested.
