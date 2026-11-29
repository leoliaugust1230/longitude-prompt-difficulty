"""Ideal-case round trip with fake models (no network)."""
from pdc import probe as pr


class T2I:
    name = "fake-t2i"

    def generate(self, prompt, seed):
        return prompt.encode()  # the "image" is just the prompt


class Lossy:
    name = "fake-i2t"

    def describe(self, image):
        words = image.decode().split()
        return " ".join(words[:6]), 50  # a capacity-limited model: only the first few things survive


class BagEmbed:
    def embed(self, text):
        vocab = ["red", "fox", "snow", "poster", "title", "five", "lanterns", "girl", "boy"]
        return [text.lower().count(w) for w in vocab]


class Q:
    def score(self, image):
        return 0.9


def test_round_trip_distance_grows_with_prompt_load():
    easy = "a red fox in the snow"
    hard = 'a poster titled "Lantern Night" with five lanterns, a girl in yellow, a boy in green, snow and a red fox'
    d_easy = pr.difficulty_score(pr.probe("e", easy, [T2I()], Lossy(), BagEmbed(), Q()))
    d_hard = pr.difficulty_score(pr.probe("h", hard, [T2I()], Lossy(), BagEmbed(), Q()))
    assert d_hard > d_easy
    assert pr.empirical_bucket(0.1) == "Standard" and pr.empirical_bucket(0.9) == "Aspirational"


def test_linguistic_distance():
    assert pr.linguistic_distance("red fox snow", "a red fox in the snow") == 0
    assert pr.linguistic_distance("red fox snow", "a blue whale") == 1
