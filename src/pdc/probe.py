"""Optional empirical difficulty probe (not run by default).

Idea from the solution notes: prompt -> image -> check the image against the
prompt. We use the question-decomposition form of that idea (TIFA / Davidsonian
Scene Graph): turn the prompt into atomic yes/no questions, generate images with
one or more T2I models, answer each question with a vision-language model, and
define empirical difficulty as the failure rate:

    difficulty(prompt) = 1 - mean_over_models_and_seeds( all questions answered "yes" )

This gives *behavioural* ground truth that does not depend on any annotator's
intuition, at the cost of image-generation spend. The classifier already returns
the atomic requirement list (``llm_requirements``), which is step 1 here.

Implementations of ``ImageGenerator`` and ``VQAJudge`` are intentionally left as
interfaces so the probe can be pointed at whatever models the team uses.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence


class ImageGenerator(Protocol):
    name: str

    def generate(self, prompt: str, seed: int) -> bytes: ...


class VQAJudge(Protocol):
    def answer(self, image: bytes, question: str) -> bool: ...


@dataclass
class ProbeResult:
    prompt_id: str
    model: str
    seed: int
    passed: list[bool]

    @property
    def fulfilled(self) -> bool:
        return all(self.passed)


def probe(prompt_id: str, prompt: str, questions: Sequence[str], generators: Sequence[ImageGenerator],
          judge: VQAJudge, seeds: Sequence[int] = (0, 1, 2)) -> list[ProbeResult]:
    results = []
    for g in generators:
        for s in seeds:
            img = g.generate(prompt, s)
            results.append(ProbeResult(prompt_id, g.name, s, [judge.answer(img, q) for q in questions]))
    return results


def empirical_bucket(results: Sequence[ProbeResult], standard_min: float = 0.7, aspirational_max: float = 0.15) -> str:
    """Map a fulfilment rate onto the three buckets (thresholds follow the bucket definitions)."""
    rate = sum(r.fulfilled for r in results) / max(1, len(results))
    if rate >= standard_min:
        return "Standard"
    if rate <= aspirational_max:
        return "Aspirational"
    return "Challenging"
