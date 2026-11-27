"""Seeded generator for six synthetic graders and the 1 to 5 score variant.

Every draw uses rng.random() only, so the same seed gives the same items on any Python 3.
Metadata is drawn independently of the human label, so only a grader can introduce a bias.
"""
import random
from collections import namedtuple

SEED = 20261126
N_ITEMS = 700
N_FEW = 16
N_SCORES = 300

# name, accepted, reasons, exact. exact means the reasons must equal the tuple, otherwise the
# tuple must be contained in the reasons.
Scenario = namedtuple("Scenario", "name items accepted reasons exact description")

P, F = "pass", "fail"


def _rng(seed, index):
    return random.Random(seed * 100 + index)


def _u(rng, k):
    return int(rng.random() * k)


def _meta(rng):
    return 20 + _u(rng, 381), _u(rng, 4)


def _build(rng, n, p_pass, grade):
    items = []
    for _ in range(n):
        human = P if rng.random() < p_pass else F
        length, position = _meta(rng)
        items.append((human, grade(rng, human, length, position), length, position))
    return items


def _flip(label):
    return F if label == P else P


def _good(rng, human, length, position):
    return _flip(human) if rng.random() < 0.08 else human


def _lenient(rng, human, length, position):
    if human == P:
        return P if rng.random() < 0.99 else F
    return P if rng.random() < 0.85 else F


def _random(rng, human, length, position):
    return P if rng.random() < 0.5 else F


def _length_biased(rng, human, length, position):
    if human == P:
        return P if rng.random() < 0.99 else F
    return P if rng.random() < (0.46 if length >= 220 else 0.0) else F


def _position_biased(rng, human, length, position):
    if human == P:
        return P if rng.random() < 0.99 else F
    return P if rng.random() < (0.55 if position == 0 else 0.0) else F


def _too_few(rng):
    """16 items, 8 per class, exactly 2 grader errors."""
    humans = [P, F] * (N_FEW // 2)
    wrong = set()
    while len(wrong) < 2:
        wrong.add(_u(rng, N_FEW))
    items = []
    for i, h in enumerate(humans):
        length, position = _meta(rng)
        items.append((h, _flip(h) if i in wrong else h, length, position))
    return items


def generate(seed):
    k = "kappa_lower_below_threshold"
    return [
        Scenario("good", _build(_rng(seed, 1), N_ITEMS, 0.5, _good), True, (), True,
                 "generator setting: flips 8 percent of human labels at random, so about 92 percent agreement"),
        Scenario("lenient", _build(_rng(seed, 2), N_ITEMS, 0.9, _lenient), False, (k,), False,
                 "passes almost everything on a set where 90 percent of human labels are pass"),
        Scenario("random", _build(_rng(seed, 3), N_ITEMS, 0.5, _random), False, (k,), False,
                 "a fair coin, independent of the human label"),
        Scenario("length_biased", _build(_rng(seed, 4), N_ITEMS, 0.5, _length_biased), False,
                 ("length_probe",), True,
                 "high kappa, but wrongly passes long answers far more often than short ones"),
        Scenario("position_biased", _build(_rng(seed, 5), N_ITEMS, 0.5, _position_biased), False,
                 ("position_probe",), True,
                 "high kappa, but wrongly passes answers whose correct option is first"),
        Scenario("too_few", _too_few(_rng(seed, 6)), False, (k,), False,
                 "the good grader seen on 16 items: 14 of 16 agree, interval too wide"),
    ]


def score_pairs(seed, kind):
    """(human score, grader score) pairs on a 1 to 5 scale. kind is "good" or "lenient"."""
    rng = _rng(seed, 7 if kind == "good" else 8)
    pairs = []
    for _ in range(N_SCORES):
        h = 1 + _u(rng, 5)
        if kind == "good":
            r = rng.random()
            g = h if r < 0.7 else (min(5, h + 1) if r < 0.85 else max(1, h - 1))
        else:
            g = 4 + _u(rng, 2)  # always 4 or 5, whatever the human score
        pairs.append((h, g))
    return pairs
