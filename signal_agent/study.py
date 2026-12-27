"""A study of what early talk on Hacker News says about the years after. It picks the rule that Layer 2 uses.

`research/topics.json` was written before any of its new topics was looked at. A hash, not a person, puts each one in the
practice half or the sealed half. Rules are made on the practice half. The sealed half is read once, after the rule is fixed.
Whether a topic lasted is measured: its share of all Hacker News posts in the third year against the first.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import communities as c, trends
from .web import SourceError, fetch

FOLDER = Path(__file__).resolve().parent.parent / "research"
MINUTES = 200


def sealed(words: str) -> bool:
    return hashlib.sha256(f"signal-agent:{words}".encode()).digest()[0] % 2 == 1


def topics(part: str) -> list[tuple[str, str]]:
    t = json.loads((FOLDER / "topics.json").read_text())
    return [(w, d) for w, d in t["new"] if sealed(w) == (part == "sealed")] + ([(w, d) for w, d in t["seen"]] if part == "practice" else [])


def _start(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


def posts(words: str, a: int, b: int, get, sleep) -> int:
    from urllib.parse import quote
    sleep(c.PAUSE["hacker-news"])
    query = "&query=" + quote(f'"{words}"') + "&typoTolerance=false" if words else ""
    return c._json(f"https://hn.algolia.com/api/v1/search_by_date?tags=(story,comment)&hitsPerPage=0{query}&numericFilters=created_at_i%3E%3D{a},created_at_i%3C{b}", get)["nbHits"]


def look(words: str, day: str, get=fetch, sleep=time.sleep) -> dict:
    """The first year by week: people, discussions, people who bring it up where the title is about something else, and new people."""
    first = trends.monday(date.fromisoformat(day))
    at = lambda week: _start(first + timedelta(weeks=week))
    rows = c.hn_search([(at(i), at(i + 4)) for i in range(0, 52, 4)], get, sleep, f'"{words}"')
    name = re.compile(r"(?<![a-z0-9])" + re.escape(words) + r"(?![a-z0-9])")
    weeks = [{"people": set(), "threads": set(), "aside": set()} for _ in range(52)]
    for h in rows:
        w = weeks[(h["at"] - at(0)) // 604_800]
        w["people"].add(h["who"])
        w["threads"].add(h["thread"])
        if not name.search(h["about"].lower()):
            w["aside"].add(h["who"])
    known: set[str] = set()
    fresh = []
    for w in weeks:
        fresh.append(len(w["people"] - known))
        known |= w["people"]
    # Four parts of a year, so a very busy topic cannot reach the limit of what the search counts exactly.
    share = {}
    for name_, start in (("year_1", 0), ("year_3", 104)):
        mine = sum(posts(words, at(start + i), at(start + i + 13), get, sleep) for i in range(0, 52, 13))
        share[name_] = mine / sum(posts("", at(start + i), at(start + i + 13), get, sleep) for i in range(0, 52, 13)) * 1e6
    return {"words": words, "from": day, **{k: [len(w[k]) for w in weeks] for k in ("people", "threads", "aside")}, "fresh": fresh, **{k: round(v, 2) for k, v in share.items()}}


def collect(part: str, get=fetch, sleep=time.sleep, clock=time.time) -> int:
    path, began = FOLDER / f"{part}.json", clock()
    done = {r["words"]: r for r in json.loads(path.read_text())} if path.exists() else {}
    for words, day in topics(part):
        if words in done or clock() - began > MINUTES * 60:
            continue
        for wait in (60, 0):
            try:
                done[words] = look(words, day, get, sleep)
                break
            except SourceError as e:
                print(f"{words}: {str(e)[:120]}", flush=True)
                sleep(wait)
        path.write_text("[\n" + ",\n".join(json.dumps(r) for r in done.values()) + "\n]\n")
    print(f"::notice title=Study::{part}: {len(done)} of {len(topics(part))} topics")
    return 0 if len(done) == len(topics(part)) else 1


if __name__ == "__main__":
    # The sealed half opens only when the rule has been written down.
    part = "sealed" if (FOLDER / "rule.json").exists() else "practice"
    collect(part)
    sys.exit(0)
