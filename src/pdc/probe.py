"""Ideal case (not run by default): measure difficulty by actually generating images.

Design (from the solution notes):

1. **Round trip.** prompt -> text-to-image model -> image -> image-to-text model ->
   description. Compare the description with the original prompt: the further the
   description drifts from the prompt, the harder the prompt was to fulfil.
2. **Difficulty measures** per round trip:
   - semantic distance between prompt and description (1 - cosine similarity of
     sentence embeddings),
   - linguistic distance (1 - content-word overlap; misses exact words such as
     rendered text, names and counts that embeddings smooth over),
   - time to completion of the image generation,
   - token consumption of the description step (and any model-reported tokens or
     steps on the generation side).
3. **Noise.** Subjective / aesthetic image quality is not what we want to measure,
   but a low-quality image also produces a worse description. Image quality is
   recorded per image and used as a covariate (residualise distance on quality, or
   report it alongside) so prompt difficulty is not confused with a bad render.
4. **Model selection strategy.** Several text-to-image models across capability tiers
   (so "Standard" means most models succeed and "Aspirational" means almost none do,
   matching the bucket definitions), several seeds per model, and one fixed, strong
   image-to-text model so that captioning error is constant across prompts. A second
   captioner on a subsample checks that the ranking does not depend on the captioner.

Generation is too resource-intensive for this exercise, so the pipeline uses the
NLP-only clarity x complexity classifier instead. The model interfaces below are
left abstract so the probe can be pointed at whichever models are available.
"""
from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass
from statistics import mean
from typing import Protocol, Sequence


class TextToImage(Protocol):
    name: str

    def generate(self, prompt: str, seed: int) -> bytes: ...


class ImageToText(Protocol):
    name: str

    def describe(self, image: bytes) -> tuple[str, int]:
        """Return (description, tokens used)."""
        ...


class Embedder(Protocol):
    def embed(self, text: str) -> list[float]: ...


class QualityScorer(Protocol):
    def score(self, image: bytes) -> float:
        """Image quality in [0, 1] (aesthetic / technical quality model)."""
        ...


_STOP = set("a an the and or of to in on at with for by from is are be this that it its as into over under "
            "should must will make create generate design image picture show include have has".split())


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9']+", text.lower()) if w not in _STOP and len(w) > 1}


def linguistic_distance(prompt: str, description: str) -> float:
    """1 - share of the prompt's content words that the description mentions."""
    p = _content_words(prompt)
    return 1 - len(p & _content_words(description)) / len(p) if p else 0.0


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


@dataclass
class RoundTrip:
    prompt_id: str
    t2i_model: str
    seed: int
    semantic_distance: float
    linguistic_distance: float
    seconds: float
    tokens: int
    image_quality: float


def round_trip(prompt_id: str, prompt: str, t2i: TextToImage, i2t: ImageToText, embedder: Embedder,
               quality: QualityScorer, seed: int) -> RoundTrip:
    t0 = time.time()
    image = t2i.generate(prompt, seed)
    seconds = time.time() - t0
    description, tokens = i2t.describe(image)
    return RoundTrip(
        prompt_id, t2i.name, seed,
        semantic_distance=1 - cosine(embedder.embed(prompt), embedder.embed(description)),
        linguistic_distance=linguistic_distance(prompt, description),
        seconds=seconds, tokens=tokens, image_quality=quality.score(image),
    )


def probe(prompt_id: str, prompt: str, t2i_models: Sequence[TextToImage], i2t: ImageToText,
          embedder: Embedder, quality: QualityScorer, seeds: Sequence[int] = (0, 1, 2)) -> list[RoundTrip]:
    return [round_trip(prompt_id, prompt, m, i2t, embedder, quality, s) for m in t2i_models for s in seeds]


def difficulty_score(trips: Sequence[RoundTrip], w_semantic: float = 0.5, quality_floor: float = 0.3) -> float:
    """0-1 difficulty: mean of semantic and linguistic distance over round trips.

    Round trips whose image quality is below ``quality_floor`` are dropped as noise
    (a broken render says little about the prompt).
    """
    kept = [t for t in trips if t.image_quality >= quality_floor] or list(trips)
    return mean(w_semantic * t.semantic_distance + (1 - w_semantic) * t.linguistic_distance for t in kept)


def empirical_bucket(score: float, standard_max: float = 0.3, aspirational_min: float = 0.6) -> str:
    """Thresholds are placeholders, to be set from the score distribution on labelled prompts."""
    if score <= standard_max:
        return "Standard"
    if score >= aspirational_min:
        return "Aspirational"
    return "Challenging"
