"""Will people still talk about it in two years? Three signs from the first 26 or 52 weeks on Hacker News.

small: few people for the size of the site. Loud beginnings fade more often.
back: the share of people who had written about it before. People come back to what they use.
growth: people in the last 13 weeks against the first 13.
The weights were fitted on the practice half of the study and are fixed in research/rule.json.
"""
from __future__ import annotations

import json
from math import log
from pathlib import Path

RULE = Path(__file__).resolve().parent.parent / "research" / "rule.json"
AGES = (26, 52)


def signs(people: list[int], fresh: list[int], volume: list[int], age: int) -> dict[str, float]:
    """All lists are weeks from the beginning of the topic: its people, those who write about it for the first time, and all posts on the site."""
    n = sum(people[:age])
    return {"small": -log(max(n, 1) / sum(volume[:age]) * 1e6), "back": 1 - sum(fresh[:age]) / max(1, n),
            "growth": log((sum(people[age - 13:age]) + 1) / (sum(people[:13]) + 1))}


def score(found: dict[str, float], weights: dict[str, float]) -> float:
    """Above zero: more likely to last than not."""
    return weights["start"] + sum(weights[k] * v for k, v in found.items())


def rule() -> dict:
    return json.loads(RULE.read_text())
