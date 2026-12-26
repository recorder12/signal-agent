"""Would the rules have worked before? Topics that lasted and topics that faded, as people on Hacker News wrote about them at the time.

The list was written before the test was run, and wrong answers are published too. Hacker News is the only community
with an open archive that goes back far enough, so only the first two tests (appeared, lasted) can be tried.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import communities, spread, trends
from .web import SourceError, fetch

WEEKS = 52
# (topic, words to search, the month it first became known, what happened later)
CASES = [
    ("Ethereum", "ethereum", "2014-01-06", True), ("Docker", "docker", "2013-03-18", True), ("Kubernetes", "kubernetes", "2014-06-09", True),
    ("TypeScript", "typescript", "2012-10-01", True), ("TensorFlow", "tensorflow", "2015-11-09", True), ("WebAssembly", "webassembly", "2015-06-15", True),
    ("Stable Diffusion", "stable diffusion", "2022-08-08", True), ("GraphQL", "graphql", "2015-01-26", True), ("CRISPR", "crispr", "2013-01-07", True),
    ("Raspberry Pi", "raspberry pi", "2011-05-02", True), ("RISC-V", "risc-v", "2014-08-04", True), ("PyTorch", "pytorch", "2017-01-16", True),
    ("Dogecoin", "dogecoin", "2013-12-09", False), ("Clubhouse", "clubhouse", "2020-12-28", False), ("Ello", "ello", "2014-09-22", False),
    ("Juicero", "juicero", "2017-04-17", False), ("Humane AI Pin", "humane ai pin", "2023-11-06", False), ("Rabbit R1", "rabbit r1", "2024-01-08", False),
    ("LK-99", "lk-99", "2023-07-24", False), ("Google Glass", "google glass", "2012-04-02", False), ("Famo.us", "famo.us", "2014-04-07", False),
    ("Yo (the app)", "yo app", "2014-06-16", False), ("Quibi", "quibi", "2020-04-06", False), ("Google Wave", "google wave", "2009-05-25", False),
]


def weekly_people(words: str, first: date, get=fetch, sleep=time.sleep) -> list[int]:
    start = lambda d: int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
    spans = [(start(first + timedelta(weeks=i)), start(first + timedelta(weeks=i + 4))) for i in range(0, WEEKS, 4)]
    people: list[set[str]] = [set() for _ in range(WEEKS)]
    for h in communities.hn_search(spans, get, sleep, f'"{words}"'):
        people[(h["at"] - spans[0][0]) // 604_800].add(h["who"])
    return [len(p) for p in people]


def rules() -> str:
    return hashlib.sha256(Path(__file__).read_bytes() + Path(spread.__file__).read_bytes()).hexdigest()[:12]


def run(get=fetch, sleep=time.sleep, counts: dict | None = None) -> dict:
    """`counts` keeps what was read before: the past does not change, only the rules do."""
    counts = {} if counts is None else counts
    rows = []
    for name, words, day, stayed in CASES:
        key = f"{words}:{day}"
        if key not in counts:
            counts[key] = weekly_people(words, trends.monday(date.fromisoformat(day)), get, sleep)
        r = spread.lasted_from_start(counts[key])
        rows.append({"name": name, "from": day, "stayed": stayed, "said": r["lasted"] is not None, "week": r["lasted"] and r["lasted"] + 1, "weekly": counts[key]})
    right = sum(r["said"] == r["stayed"] for r in rows)
    return {"rows": rows, "result": {"right": right, "all": len(rows), "found": sum(r["said"] and r["stayed"] for r in rows), "stayed": sum(r["stayed"] for r in rows),
                                     "false_alarms": sum(r["said"] and not r["stayed"] for r in rows), "faded": sum(not r["stayed"] for r in rows)}}


def saved(meta, get=fetch, sleep=time.sleep) -> dict | None:
    """Runs again only when the rules changed. A failure keeps the last test and never stops the agent."""
    old = meta["backtest"] if "backtest" in meta else {}
    if old.get("rules") == rules():
        return old
    counts = dict(meta["backtest_counts"]) if "backtest_counts" in meta else {}
    try:
        new = run(get, sleep, counts) | {"rules": rules()}
        meta["backtest"] = new
        return new
    except SourceError as e:
        print(f"::warning title=Backtest::{str(e)[:200]}")
        return old or None
    finally:
        meta["backtest_counts"] = counts
