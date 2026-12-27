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
from math import log
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import communities as c, lasting, trends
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
    return {"words": words, "from": day, **{k: [len(w[k]) for w in weeks] for k in ("people", "threads", "aside")}, "fresh": fresh, **mentions(words, day, get, sleep)}


def mentions(words: str, day: str, get, sleep) -> dict:
    """Posts that name the topic in the first and the third year. In parts, so none reaches the limit of what the search counts exactly."""
    first = trends.monday(date.fromisoformat(day))
    at = lambda week: _start(first + timedelta(weeks=week))
    return {k: sum(posts(words, at(i), at(i + 13), get, sleep) for i in range(start, start + 52, 13)) for k, start in (("posts_1", 0), ("posts_3", 104))}


def volume(get=fetch, sleep=time.sleep) -> dict[str, int]:
    """All posts on Hacker News in one week of each month. The search only guesses the size of long spans, so single days are added up."""
    path = FOLDER / "volume.json"
    out = json.loads(path.read_text()) if path.exists() else {}
    for m in range(2007 * 12 + 3, 2026 * 12 + 11):
        month = date(m // 12, m % 12 + 1, 8)
        if month.isoformat()[:7] not in out:
            a = _start(month)
            out[month.isoformat()[:7]] = sum(posts("", a + i * 86400, a + (i + 1) * 86400, get, sleep) for i in range(7))
            path.write_text(json.dumps(out, indent=0) + "\n")
    return out


def total(volume: dict[str, int], day: str, start: int, weeks: int) -> int:
    first = trends.monday(date.fromisoformat(day))
    return sum(volume[(first + timedelta(weeks=i)).isoformat()[:7]] for i in range(start, start + weeks))


def lasted(r: dict, volume: dict[str, int]) -> bool:
    """Its share of everything written there was at least as large in the third year as in the first."""
    return r["posts_3"] / total(volume, r["from"], 104, 52) >= r["posts_1"] / total(volume, r["from"], 0, 52)


def collect(part: str, get=fetch, sleep=time.sleep, clock=time.time) -> int:
    path, began = FOLDER / f"{part}.json", clock()
    done = {r["words"]: r for r in json.loads(path.read_text())} if path.exists() else {}
    for words, day in topics(part):
        if words in done and "posts_1" not in done[words]:
            done[words] = {k: v for k, v in done[words].items() if k not in ("year_1", "year_3")} | mentions(words, day, get, sleep)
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
    path.write_text("[\n" + ",\n".join(json.dumps(r) for r in done.values()) + "\n]\n")
    print(f"::notice title=Study::{part}: {len(done)} of {len(topics(part))} topics")
    return 0 if len(done) == len(topics(part)) else 1


def _weeks(volume: dict[str, int], day: str, n: int) -> list[int]:
    first = trends.monday(date.fromisoformat(day))
    return [volume[(first + timedelta(weeks=i)).isoformat()[:7]] for i in range(n)]


def grade(rows: list[dict], volume: dict[str, int], rule: dict) -> dict:
    """What the rule says about every topic, against what happened. Written before the sealed half was read."""
    out: dict = {"rows": [{"name": r["words"], "from": r["from"], "stayed": lasted(r, volume), "weekly": r["people"]} for r in rows], "ages": {}}
    stayed = [r["stayed"] for r in out["rows"]]
    for age, w in rule["ages"].items():
        signs = [lasting.signs(r["people"], r["fresh"], _weeks(volume, r["from"], int(age)), int(age)) for r in rows]
        result = {}
        for name, scores in (("rule", [lasting.score(s, w["weights"]) for s in signs]), ("size_alone", [w["size_alone"]["start"] + w["size_alone"]["small"] * s["small"] for s in signs])):
            found, false = sum(s > 0 and y for s, y in zip(scores, stayed)), sum(s > 0 and not y for s, y in zip(scores, stayed))
            good, bad = sum(stayed), len(stayed) - sum(stayed)
            pairs = [(scores[i] > scores[j]) + 0.5 * (scores[i] == scores[j]) for i in range(len(rows)) for j in range(len(rows))
                     if stayed[i] and not stayed[j] and abs(signs[i]["small"] - signs[j]["small"]) < log(2)]
            result[name] = {"found": found, "stayed": good, "false_alarms": false, "faded": bad, "right": found + bad - false, "all": len(rows),
                            "balanced": round((found / good + 1 - false / bad) / 2, 3), "same_size_pairs": round(sum(pairs) / len(pairs), 3) if pairs else None}
            if name == "rule":
                for row, s in zip(out["rows"], scores):
                    row[f"said_{age}"] = s > 0
        out["ages"][age] = result
    first = out["ages"]["26"]
    out["passed"] = first["rule"]["balanced"] >= 0.65 and first["rule"]["balanced"] > first["size_alone"]["balanced"] and (first["rule"]["same_size_pairs"] or 0) >= 0.6
    return out


def published() -> dict | None:
    """The sealed half for the site, whatever it says."""
    path = FOLDER / "result.json"
    if not path.exists():
        return None
    d = json.loads(path.read_text())
    return d["sealed"] | {"read_at": d["read_at"], "practice": {k: v["rule"] for k, v in d["practice"]["ages"].items()}}


def finished(r: dict, today: date) -> bool:
    return trends.monday(date.fromisoformat(r["from"])) + timedelta(weeks=156) <= today.replace(day=1)


if __name__ == "__main__":
    # The sealed half opens only when the rule has been written down.
    part = "sealed" if (FOLDER / "rule.json").exists() else "practice"
    try:
        volumes = volume()
        if collect(part) == 0 and part == "sealed" and not (FOLDER / "result.json").exists():
            today = datetime.now(timezone.utc).date()
            read = lambda half: [r for r in json.loads((FOLDER / f"{half}.json").read_text()) if finished(r, today)]
            out = {half: grade(read(half), volumes, lasting.rule()) for half in ("sealed", "practice")} | {"read_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            (FOLDER / "result.json").write_text(json.dumps(out) + "\n")
            print(f"::notice title=Sealed half::passed {out['sealed']['passed']} {out['sealed']['ages']}")
    except SourceError as e:
        print(f"::warning title=Study::{str(e)[:200]}")
    sys.exit(0)
