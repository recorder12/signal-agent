"""Would the rules have worked before? Topics that lasted and topics that faded, as people on Hacker News wrote about them at the time.

Two lists. The rule was chosen with the first one, so its result there flatters it. The second was written after the rule
was fixed and before anyone looked, so it is the honest result. Wrong answers are published, and no topic may be removed. Hacker News is the only community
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

# Written on December 26, 2026, after the rule was fixed.
FRESH = [
    ("Go", "golang", "2009-11-09", True), ("Node.js", "node.js", "2009-11-09", True), ("Bitcoin", "bitcoin", "2010-07-12", True), ("Redis", "redis", "2009-03-02", True),
    ("React Native", "react native", "2015-01-26", True), ("DuckDB", "duckdb", "2019-06-24", True), ("Terraform", "terraform", "2014-07-28", True), ("WireGuard", "wireguard", "2016-06-27", True),
    ("Jupyter", "jupyter", "2014-07-07", True), ("Svelte", "svelte", "2016-11-28", True), ("Supabase", "supabase", "2020-05-25", True), ("llama.cpp", "llama.cpp", "2023-03-13", True),
    ("App.net", "app.net", "2012-08-13", False), ("Ouya", "ouya", "2012-07-09", False), ("Diaspora", "diaspora", "2010-05-10", False), ("Firefox OS", "firefox os", "2012-07-02", False),
    ("Leap Motion", "leap motion", "2012-05-21", False), ("Magic Leap", "magic leap", "2014-10-20", False), ("Stadia", "stadia", "2019-03-18", False), ("Filecoin", "filecoin", "2017-07-31", False),
    ("Hyperloop", "hyperloop", "2013-08-12", False), ("AutoGPT", "autogpt", "2023-04-10", False), ("Bored Ape", "bored ape", "2021-05-03", False), ("Google Buzz", "google buzz", "2010-02-08", False),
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


def tally(rows: list[dict]) -> dict:
    return {"right": sum(r["said"] == r["stayed"] for r in rows), "all": len(rows), "found": sum(r["said"] and r["stayed"] for r in rows), "stayed": sum(r["stayed"] for r in rows),
            "false_alarms": sum(r["said"] and not r["stayed"] for r in rows), "faded": sum(not r["stayed"] for r in rows)}


def run(get=fetch, sleep=time.sleep, counts: dict | None = None) -> dict:
    """`counts` keeps what was read before: the past does not change, only the rules do."""
    counts = {} if counts is None else counts
    rows = []
    for fresh, cases in ((False, CASES), (True, FRESH)):
        for name, words, day, stayed in cases:
            key = f"{words}:{day}"
            if key not in counts:
                counts[key] = weekly_people(words, trends.monday(date.fromisoformat(day)), get, sleep)
            week = spread.first_steady(counts[key])
            rows.append({"name": name, "from": day, "fresh": fresh, "stayed": stayed, "said": week is not None, "week": week, "weekly": counts[key]})
    return {"rows": rows, "chosen": tally([r for r in rows if not r["fresh"]]), "result": tally([r for r in rows if r["fresh"]])}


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
