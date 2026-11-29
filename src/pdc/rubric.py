"""The difficulty rubric: two NLP-only axes, clarity and complexity.

Difficulty is read from the prompt text alone (no image generation):

    | class            | bucket        |
    |------------------|---------------|
    | clear, simple    | Standard      |
    | clear, complex   | Challenging   |
    | unclear, simple  | Challenging   |
    | unclear, complex | Aspirational  |

Each axis is measured by a small set of metrics scored 0-3 with written anchors.
The same definitions drive the LLM classifier prompt, the annotation sheet and the
keyword baseline, so all three measure the same thing.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Metric:
    key: str
    axis: str  # "complexity" or "clarity"
    name: str
    question: str
    levels: tuple[str, str, str, str]  # anchors for scores 0..3


COMPLEXITY = (
    Metric("constraints", "complexity", "Constraint count",
           "How many separate, checkable requirements does the prompt contain (objects, attributes, text, layout, style rules)?",
           ("1-3 requirements.", "4-6 requirements.", "7-10 requirements.", "More than 10 requirements.")),
    Metric("text", "complexity", "Text to render",
           "How much exact text must appear in the image?",
           ("None.", "One short string (up to ~4 words).",
            "Several strings, a sentence, or exact dates/times/prices.",
            "Many fields or lines, long passages, or per-line font and placement rules.")),
    Metric("entities", "complexity", "Entities and attribute binding",
           "How many distinct subjects or objects carry their own attributes or actions?",
           ("One main subject.", "Two, or one with several attributes.",
            "Three or four, each with distinct attributes or actions.",
            "Five or more, or a crowded scene where each has its own attributes.")),
    Metric("quantities", "complexity", "Quantities and data",
           "Does the prompt require exact counts or numeric/structured content?",
           ("None, or counts of 1-3.", "A count of 4-6, or a decorative chart.",
            "Several counts, counts of 7+, or a diagram whose structure must be correct.",
            "Charts, tables or stat cards with specified values.")),
    Metric("layout", "complexity", "Spatial layout",
           "How constrained is the arrangement of elements?",
           ("Free composition.", "One simple relation (e.g. 'in the background').",
            "Several relations, a specific framing, or a multi-panel layout.",
            "A precise multi-element layout (ordered sequence, grid of cards, nested views).")),
    Metric("specificity", "complexity", "Specialised content",
           "Does success depend on specific real-world knowledge or unusual depictions?",
           ("Generic objects and scenes.", "Well-known entities or common actions.",
            "Less common specifics (species, named poses, real brands, reflections, hands doing something).",
            "Obscure or technically precise content, or counter-intuitive scenes.")),
)

CLARITY = (
    Metric("ambiguity", "clarity", "Ambiguity",
           "Could a reasonable reader picture substantially different images from this prompt?",
           ("One clear reading.", "Minor vagueness that does not change what to draw.",
            "An important element is vague or has several plausible readings.",
            "The main subject or purpose is unclear.")),
    Metric("consistency", "clarity", "Internal consistency",
           "Do any requirements conflict with each other or with physical/common sense?",
           ("No conflicts.", "A small tension a model can easily resolve.",
            "A real conflict that forces the model to drop or bend a requirement.",
            "Several conflicts, or a requirement that cannot be satisfied as written.")),
    Metric("completeness", "clarity", "Missing information",
           "Does the prompt ask for content without supplying it (e.g. 'include the date and address' with no date or address)?",
           ("Everything needed is given.", "One minor detail left to the model.",
            "Key content must be invented by the model.",
            "Most of the required content is missing.")),
    Metric("language", "clarity", "Language quality",
           "Do typos, grammar or word choice obscure the meaning?",
           ("Clean.", "Typos that do not affect meaning.",
            "Errors that make part of the request uncertain.",
            "Hard to parse; meaning must be guessed.")),
    Metric("structure", "clarity", "Organisation",
           "Is it clear which attribute or instruction applies to which element?",
           ("Clear scope throughout.", "One loose reference that is easy to resolve.",
            "Scattered or nested instructions where scope is unclear in places.",
            "Instructions are tangled; it is unclear what applies to what.")),
    Metric("underspecification", "clarity", "Under-specification",
           "How much of the image must the model decide on its own because the prompt does not say "
           "(what the subject looks like, setting, composition, style, the content of any text)?",
           ("The image is pinned down; little is left to the model.",
            "Some secondary choices (background, style) are left open.",
            "Key choices about the main subject, setting or layout are left to the model.",
            "Only a topic or purpose is given; almost everything about the image is left to the model.")),
)

METRICS = COMPLEXITY + CLARITY
METRIC_KEYS = tuple(m.key for m in METRICS)
COMPLEXITY_KEYS = tuple(m.key for m in COMPLEXITY)
CLARITY_KEYS = tuple(m.key for m in CLARITY)
DIM_KEYS = METRIC_KEYS  # name used elsewhere in the package

# Axis thresholds: starting values, to be recalibrated on the labelled set.
COMPLEX_TOTAL = 7   # complexity total (0-18) at or above this -> complex
UNCLEAR_TOTAL = 4   # clarity-problem total (0-15) at or above this -> unclear
CLASS_TO_BUCKET = {
    ("clear", "simple"): "Standard",
    ("clear", "complex"): "Challenging",
    ("unclear", "simple"): "Challenging",
    ("unclear", "complex"): "Aspirational",
}


def complexity_total(scores: dict[str, int]) -> int:
    return sum(int(scores.get(k, 0)) for k in COMPLEXITY_KEYS)


def clarity_problem_total(scores: dict[str, int]) -> int:
    return sum(int(scores.get(k, 0)) for k in CLARITY_KEYS)


@dataclass(frozen=True)
class Thresholds:
    """Axis cut-offs. Defaults are the starting values; ``pdc calibrate`` fits them on the calibration set."""
    complex_total: int = COMPLEX_TOTAL     # complexity sum at or above -> complex
    complex_single: int = 3                # any one complexity metric at or above -> complex (4 = off)
    unclear_total: int = UNCLEAR_TOTAL     # clarity-problem sum at or above -> unclear
    unclear_single: int = 2                # any one clarity metric at or above -> unclear (4 = off)


DEFAULT_THRESHOLDS = Thresholds()


def is_complex(scores: dict[str, int], t: Thresholds = DEFAULT_THRESHOLDS) -> bool:
    """Complex if the total load is high, or any single complexity metric is at its maximum."""
    return (complexity_total(scores) >= t.complex_total
            or any(int(scores.get(k, 0)) >= t.complex_single for k in COMPLEXITY_KEYS))


def is_unclear(scores: dict[str, int], t: Thresholds = DEFAULT_THRESHOLDS) -> bool:
    """Unclear if any clarity problem is serious, or several small ones add up."""
    return (clarity_problem_total(scores) >= t.unclear_total
            or any(int(scores.get(k, 0)) >= t.unclear_single for k in CLARITY_KEYS))


def prompt_class(scores: dict[str, int], t: Thresholds = DEFAULT_THRESHOLDS) -> tuple[str, str]:
    return ("unclear" if is_unclear(scores, t) else "clear", "complex" if is_complex(scores, t) else "simple")


def rubric_bucket(scores: dict[str, int], t: Thresholds = DEFAULT_THRESHOLDS) -> str:
    return CLASS_TO_BUCKET[prompt_class(scores, t)]


def composite_score(scores: dict[str, int]) -> float:
    """0-100 difficulty score; the two axes are weighted equally."""
    c = complexity_total(scores) / (3 * len(COMPLEXITY_KEYS))
    u = clarity_problem_total(scores) / (3 * len(CLARITY_KEYS))
    return round(50 * (c + u), 1)


def rubric_markdown() -> str:
    """Render the metrics as Markdown for the classifier prompt and docs."""
    out = []
    for axis, metrics, note in (
        ("Complexity", COMPLEXITY, "how much the prompt asks for (0 = little, 3 = a lot)"),
        ("Clarity", CLARITY, "how serious each clarity problem is (0 = none, 3 = severe)"),
    ):
        out.append(f"## {axis} metrics: {note}\n")
        for m in metrics:
            out.append(f"### {m.key} - {m.name}\n{m.question}")
            out += [f"- {i}: {d}" for i, d in enumerate(m.levels)]
            out.append("")
    return "\n".join(out).strip()
