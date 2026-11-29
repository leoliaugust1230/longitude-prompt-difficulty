"""The difficulty rubric: one source of truth for the LLM prompt, the heuristic
baseline, the annotation sheet and the bucket decision rule.

First-principles model
----------------------
A text-to-image prompt is *fulfilled* only when every explicit constraint in it is
satisfied. Treating constraints as roughly independent, P(success) ~= prod_i p_i, so
difficulty is driven by (a) how many verifiable constraints a prompt contains and
(b) how hard each type of constraint is for current diffusion/autoregressive image
models. Published failure analyses (T2I-CompBench, GenEval, DrawBench, TIFA, DSG,
text-rendering benchmarks) converge on the same weak spots, which become the
dimensions below. Each is scored 0-3 by the annotator or the LLM.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Dimension:
    key: str
    name: str
    question: str
    levels: tuple[str, str, str, str]  # descriptions for scores 0..3
    weight: float  # relative failure risk at a given level; used for the composite score


DIMENSIONS: tuple[Dimension, ...] = (
    Dimension(
        "text", "Text rendering",
        "How much exact text must appear legibly and correctly in the image?",
        ("No required text.",
         "One short string (<= ~4 words), placement free.",
         "Several strings or a sentence; or specific font/placement for a short string.",
         "Dense copy: many fields/lines, long sentences, exact numbers/dates/addresses, per-line layout or typography rules."),
        1.3,
    ),
    Dimension(
        "count", "Counting and enumeration",
        "Does the prompt require exact quantities of objects or parts?",
        ("No counts, or counts of 1.",
         "One small count (2-3).",
         "A count of 4-6, or two different counted sets.",
         "Counts >= 7, several counted sets, or counts tied to attributes (\"three red, two blue\")."),
        1.1,
    ),
    Dimension(
        "spatial", "Spatial layout and composition",
        "How constrained is the arrangement of elements?",
        ("Free composition.",
         "One simple relation (\"in the background\", \"on the left\").",
         "Several relations, a multi-panel or grid layout, or a specific camera framing.",
         "Precise multi-element layout (ordered sequence, clockwise cycle, side-by-side cards with sub-elements, mirrored/nested views)."),
        1.0,
    ),
    Dimension(
        "binding", "Attribute binding and entity count",
        "How many distinct entities carry distinct attributes that must not leak between them?",
        ("One main subject.",
         "Two entities, or one entity with several attributes.",
         "Three to four entities with distinct attributes/actions.",
         "Five or more entities, or crowded scenes where each entity has its own attributes/actions."),
        1.0,
    ),
    Dimension(
        "data", "Structured or factual content",
        "Must the image encode structured information correctly (charts with values, tables, maps, diagrams, UI screens, step-by-step instructions)?",
        ("None.",
         "Decorative chart/diagram/UI with no values to verify.",
         "Diagram or UI whose structure must be correct (process cycle, flowchart, labelled parts).",
         "Exact data: charts or stat cards with specified numbers, tables, accurate maps, multi-step instructional graphics."),
        1.3,
    ),
    Dimension(
        "knowledge", "Specific knowledge and named entities",
        "Does success depend on rendering a specific real thing correctly?",
        ("Generic objects and scenes.",
         "Well-known, visually canonical entities (Eiffel Tower, a golden retriever).",
         "Less common specifics: particular species, named poses, constellations, period-accurate details, real brands.",
         "Obscure or easily-confused specifics, exact logos or likenesses, technically precise depictions."),
        0.9,
    ),
    Dimension(
        "physics", "Physical, anatomical and viewpoint plausibility",
        "Does the prompt demand hard geometry, anatomy, reflections, unusual viewpoints or counter-prior scenes?",
        ("Common, prior-aligned scene.",
         "Mild challenge: hands doing something simple, a reflection, a common action.",
         "Hard: complex poses, interacting hands/bodies, mirrors, transparency, impossible-to-fake viewpoints (both sides of a card visible).",
         "Counter-prior or self-contradictory physics (horse riding an astronaut, object-inside-object recursion), or several hard items at once."),
        1.0,
    ),
    Dimension(
        "negation", "Negation, exclusion and global constraints",
        "Are there exclusions or global constraints that models tend to ignore?",
        ("None.",
         "One mild global constraint (\"black and white\", a colour theme).",
         "A negation (\"no people\", \"without text\") or a strict global rule (exact gradient, palette limits, aspect ratio + layout).",
         "Several negations/strict global rules that interact with other constraints."),
        0.8,
    ),
    Dimension(
        "clarity", "Linguistic clarity and internal consistency",
        "Is the request clear and internally consistent? (Confusing or contradictory requests cannot be fulfilled as written.)",
        ("Clear and consistent.",
         "Minor typos or mild vagueness that do not change what to draw.",
         "Ambiguity that forces the model to guess on an important element.",
         "Contradictory or garbled instructions (e.g. impossible times, conflicting placements)."),
        0.7,
    ),
)

DIM_KEYS = tuple(d.key for d in DIMENSIONS)
# Dimensions whose top level is, in practice, near-certain failure for current models,
# so a 3 on any of them decides the bucket on its own.
HARD_CAP_DIMS = ("text", "data", "count")


def composite_score(scores: dict[str, int]) -> float:
    """Weighted sum of dimension scores, normalised to 0-100."""
    max_total = sum(3 * d.weight for d in DIMENSIONS)
    total = sum(d.weight * int(scores.get(d.key, 0)) for d in DIMENSIONS)
    return round(100 * total / max_total, 1)


def rubric_bucket(scores: dict[str, int]) -> str:
    """Deterministic decision rule from dimension scores to a bucket.

    Aspirational: any hard-cap dimension at 3, or >= 3 dimensions at >= 2, or
                  >= 2 dimensions at 3.
    Standard:     no dimension above 1 and at most 3 dimensions at 1.
    Challenging:  everything else.

    The thresholds are a starting hypothesis; ``pdc evaluate`` reports how well the
    rule agrees with manual labels so they can be recalibrated on held-out data.
    """
    s = {k: int(scores.get(k, 0)) for k in DIM_KEYS}
    n3 = sum(v >= 3 for v in s.values())
    n2 = sum(v >= 2 for v in s.values())
    n1 = sum(v >= 1 for v in s.values())
    if any(s[k] >= 3 for k in HARD_CAP_DIMS) or n2 >= 3 or n3 >= 2:
        return "Aspirational"
    if n2 == 0 and n1 <= 3:
        return "Standard"
    return "Challenging"


def rubric_markdown() -> str:
    """Render the rubric as a Markdown table block for prompts and docs."""
    lines = []
    for d in DIMENSIONS:
        lines.append(f"### {d.key} - {d.name}\n{d.question}")
        for i, desc in enumerate(d.levels):
            lines.append(f"- {i}: {desc}")
        lines.append("")
    return "\n".join(lines).strip()
