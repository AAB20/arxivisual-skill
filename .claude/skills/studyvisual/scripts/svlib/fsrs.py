"""FSRS-4.5 spaced-repetition scheduler (default parameters, no optimizer).

Same formulas as the JavaScript copy in assets/fsrs.js; tests/test_fsrs.py checks they agree.
Reference: open-spaced-repetition, "FSRS-4.5" algorithm description.

Ratings: 1 Again, 2 Hard, 3 Good, 4 Easy. Stability S is in days; R is recall probability.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

W = [0.4872, 1.4003, 3.7145, 13.8206, 5.1618, 1.2298, 0.8975, 0.031, 1.6474, 0.1367, 1.0461,
     2.1072, 0.0793, 0.3246, 1.587, 0.2272, 2.8755]
DECAY = -0.5
FACTOR = 19 / 81  # so that R(S, S) = 0.9
REQUEST_RETENTION = 0.9
MAX_INTERVAL = 365
LEARNING_STEPS_MIN = {1: 1, 2: 5}  # minutes for Again/Hard on new or relearning cards


@dataclass
class Card:
    state: str = "new"          # new | learning | review | relearning
    stability: float = 0.0
    difficulty: float = 0.0
    reps: int = 0
    lapses: int = 0
    last_review: float | None = None  # days (epoch days, float)
    due: float | None = None          # days

    def to_dict(self) -> dict:
        return asdict(self)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def retrievability(elapsed_days: float, stability: float) -> float:
    if stability <= 0:
        return 0.0
    return (1 + FACTOR * elapsed_days / stability) ** DECAY


def init_stability(g: int) -> float:
    return max(W[g - 1], 0.1)


def init_difficulty(g: int) -> float:
    return _clamp(W[4] - (g - 3) * W[5], 1, 10)


def next_difficulty(d: float, g: int) -> float:
    nd = d - W[6] * (g - 3)
    return _clamp(W[7] * init_difficulty(3) + (1 - W[7]) * nd, 1, 10)


def stability_after_success(d: float, s: float, r: float, g: int) -> float:
    hard = W[15] if g == 2 else 1.0
    easy = W[16] if g == 4 else 1.0
    return s * (math.exp(W[8]) * (11 - d) * s ** (-W[9]) * (math.exp(W[10] * (1 - r)) - 1) * hard * easy + 1)


def stability_after_failure(d: float, s: float, r: float) -> float:
    return min(W[11] * d ** (-W[12]) * ((s + 1) ** W[13] - 1) * math.exp(W[14] * (1 - r)), s)


def interval_days(s: float) -> int:
    ivl = s / FACTOR * (REQUEST_RETENTION ** (1 / DECAY) - 1)
    return int(_clamp(round(ivl), 1, MAX_INTERVAL))


def review(card: Card, rating: int, now_days: float) -> Card:
    """Return the card after a review at `now_days` with rating 1-4."""
    if rating not in (1, 2, 3, 4):
        raise ValueError("rating must be 1-4")
    c = Card(**card.to_dict())
    elapsed = 0.0 if c.last_review is None else max(0.0, now_days - c.last_review)
    if c.state == "new":
        c.stability = init_stability(rating)
        c.difficulty = init_difficulty(rating)
        c.state = "learning" if rating in (1, 2) else "review"
    else:
        r = retrievability(elapsed, c.stability)
        c.difficulty = next_difficulty(c.difficulty, rating)
        if rating == 1:
            c.stability = stability_after_failure(c.difficulty, c.stability, r)
            c.lapses += 1 if c.state == "review" else 0
            c.state = "relearning"
        else:
            c.stability = stability_after_success(c.difficulty, c.stability, r, rating)
            c.state = "review"
    c.reps += 1
    c.last_review = now_days
    if c.state in ("learning", "relearning"):
        c.due = now_days + LEARNING_STEPS_MIN.get(rating, 10) / 1440
    else:
        c.due = now_days + interval_days(c.stability)
    return c


def bucket(card: dict | None, now_days: float) -> str:
    """Reader/analytics grouping: new, learning, due, difficult, mastered, review."""
    if not card or card.get("state", "new") == "new":
        return "new"
    if card.get("lapses", 0) >= 2 or card.get("difficulty", 0) >= 8:
        b = "difficult"
    elif card.get("state") in ("learning", "relearning"):
        b = "learning"
    elif card.get("stability", 0) >= 21:
        b = "mastered"
    else:
        b = "review"
    if card.get("due") is not None and card["due"] <= now_days and b != "difficult":
        return "due"
    return b
