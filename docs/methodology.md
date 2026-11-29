# Difficulty methodology (one-page write-up)

*Zehan (Leo) Li, PhD. Draft for the Longitude Labs take-home. Numbers in brackets are filled in after the labelled evaluation run.*

## 1. What "difficult" means here

A prompt is **fulfilled** when a strict reviewer can tick every explicit requirement in the generated image: each requested object, count, string of text, layout, attribute and exclusion. Aesthetic quality is out of scope; it is noise for this purpose (it varies by taste and by seed, not by prompt).

Because all requirements must hold at once, success behaves like a product of per-requirement success rates, P(fulfil) ≈ Π pᵢ. Difficulty therefore has two drivers:

1. **Constraint load**: how many independent, checkable requirements the prompt contains.
2. **Constraint hardness**: how often current models fail each *type* of requirement.

The bucket definitions in the brief map onto P(fulfil): *Standard* (most models succeed, high P), *Challenging* (sometimes fail, middle), *Aspirational* (almost always fail, P near zero).

A second, separate axis is **linguistic difficulty**: contradictory or garbled requests cannot be fulfilled as written. It enters the rubric as the `clarity` dimension, kept separate so it can be reported on its own.

## 2. The rubric

Nine dimensions, each scored 0-3 with written anchors (`src/pdc/rubric.py`, rendered into the classifier prompt so the human and the LLM use the same codebook):

| Dimension | Why it is hard for image models |
|---|---|
| Text rendering | Glyph-level accuracy; error rate rises steeply with string count and length |
| Counting | Models have no explicit object counter; > 3 items is unreliable |
| Spatial layout | Relations and ordered layouts are weakly grounded in text encoders |
| Attribute binding | Attributes leak between entities ("red cube, blue ball" swaps) |
| Structured / factual content | Charts, stat cards and diagrams look right but encode wrong values |
| Specific knowledge | Rare named entities, poses, logos and maps are under-represented |
| Physics, anatomy, viewpoint | Hands, mirrors, transparency, counter-prior scenes |
| Negation and global rules | "No X" often produces X; strict palettes and gradients drift |
| Clarity | Contradictions make the prompt unfulfillable as written |

The dimensions come from the failure categories that recur across public T2I evaluations (T2I-CompBench, GenEval, DrawBench, TIFA, Davidsonian Scene Graph and text-rendering benchmarks), and were checked against the prompt set itself: the set is dominated by design artefacts (invitations, cards, posters, dashboards, UI mock-ups), so text and structured-content load are weighted most heavily.

**Decision rule** (default; the LLM may depart from it with a stated reason):
- *Aspirational* if text, data or count scores 3; or three or more dimensions score ≥ 2; or two or more score 3.
- *Standard* if no dimension exceeds 1 and at most three dimensions score 1.
- *Challenging* otherwise.

## 3. Ground truth and annotation protocol

This is the part borrowed from building clinical and biomedical benchmarks, where label quality decides whether any downstream number means anything:

- **Codebook first, labels second.** The rubric anchors were written before labelling, and the same text is the LLM's instructions, so the two are measured against one definition.
- **Stratified sample.** The [50] manual prompts are drawn evenly across quintiles of an LLM-free heuristic score, so the rare *Aspirational* and *Standard* buckets both have enough support for per-bucket precision and recall to be meaningful.
- **Blind and ordered at random.** The annotation sheet is shuffled and shows no model output.
- **No contamination.** Labels live outside the repository history; the classifier's few-shot examples are synthetic; `pdc evaluate` checks that no labelled prompt appears in any prompt file.
- **Uncertainty reported.** With n ≈ 50, a point accuracy is misleading, so every metric comes with a 95% bootstrap interval, and Cohen's kappa (unweighted and linearly weighted, since the buckets are ordinal) is reported alongside accuracy.

## 4. Automation

`claude-opus-5-5` reads the rubric, lists the prompt's atomic requirements (TIFA/DSG-style decomposition), scores each dimension, applies the decision rule, and returns structured JSON. Three self-consistency samples per prompt are majority-voted; ties go to the harder bucket and are flagged. Every call is logged to `llm_logs/*.jsonl`.

Two baselines are scored on the same gold set: the deterministic rule applied to the LLM's own dimension scores (separating scoring error from decision error), and a regex-feature heuristic with no LLM at all.

## 5. Results

[Confusion matrix, per-bucket precision/recall with CIs, and kappa from `outputs/eval/report.md`.]

[Bucket distribution over the 1,025 prompts.]

## 6. Limits and the ideal case

The rubric estimates difficulty from the prompt text. The direct measure is behavioural: generate images with several models and seeds, check each atomic requirement with a vision-language model, and use the fulfilment rate as ground truth (`src/pdc/probe.py`). That would also allow the rubric thresholds to be calibrated against observed failure rates instead of judgment.

For a reference of what a full-scale evaluation looks like, see FinCosmos (Cao et al., 2026, arXiv:2611.07464), which I co-authored: programs that verify what they can and bound the LLM judge, veto rules, seeded task generation, and an expert study reporting judge-human agreement (κ = 0.87 against expert-expert κ = 0.93).
