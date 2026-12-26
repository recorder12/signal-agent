"""Keeps the paper database complete: a one-time load of past years, then a daily update.

Stored for every week, for good: papers per category and papers per phrase.
Stored for the last weeks only: titles and abstracts, used as evidence.
"""
from __future__ import annotations

import gzip
import json
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from . import arxiv, phrases
from .trends import monday
from .web import SourceError

RECENT_WEEKS = 6
YEARS_BACK = 157  # weeks


class RecentPapers:
    """Titles and abstracts of the last weeks, in MongoDB."""

    def __init__(self, collection):
        self.c = collection

    def add(self, papers: list[dict]) -> None:
        from pymongo import UpdateOne
        if not papers:
            return
        self.c.create_index("week")
        self.c.bulk_write([UpdateOne({"_id": p["id"]}, {"$setOnInsert": {
            "week": monday(date.fromisoformat(p["created"])).isoformat(), "created": p["created"], "category": p["category"],
            "body": gzip.compress(json.dumps([p["title"], p["text"]]).encode())}}, upsert=True) for p in papers], ordered=False)

    def week(self, week: str) -> list[dict]:
        out = []
        for d in self.c.find({"week": week}):
            title, text = json.loads(gzip.decompress(d["body"]))
            out.append({"id": d["_id"], "created": d["created"], "category": d["category"], "title": title, "text": text})
        return out

    def forget_before(self, week: str) -> None:
        self.c.delete_many({"week": {"$lt": week}})


def update(today: date, recent, weeks, meta, read=arxiv.changed) -> int:
    """Adds what arXiv listed since the last update and recounts the weeks that changed."""
    if "state" not in meta:
        raise SourceError("The paper history is not loaded yet: run the Load history workflow once")
    state, vocabulary = meta["state"], set(meta["vocabulary"])
    first = max(monday(today) - timedelta(weeks=RECENT_WEEKS - 1), date.fromisoformat(state["recent_from"])).isoformat()
    touched, added = set(), 0
    # One day of overlap: arXiv adds to a day until it ends.
    for page in read(date.fromisoformat(state["updated"]) - timedelta(days=1)):
        new = [p for p in page if p["created"] >= first]
        recent.add(new)
        added += len(new)
        touched |= {monday(date.fromisoformat(p["created"])).isoformat() for p in new}
    for week in sorted(touched):
        stats = phrases.week_stats(recent.week(week), vocabulary)
        vocabulary |= {k for k, n in stats["counts"].items() if n >= 8}
        weeks[week] = stats
    recent.forget_before(first)
    meta["vocabulary"] = sorted(vocabulary)
    meta["state"] = state | {"updated": today.isoformat(), "recent_from": first}
    return added


# ---- one-time load -------------------------------------------------------

def _months(start: date, end: date):
    while start <= end:
        nxt = (start.replace(day=1) + timedelta(days=32)).replace(day=1)
        yield start, min(nxt - timedelta(days=1), end)
        start = nxt


def _read_lines(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def _count(job: tuple[Path, frozenset]) -> tuple[str, dict]:
    path, vocabulary = job
    return path.name.split(".")[0], phrases.week_stats(list(_read_lines(path)), vocabulary)


def load_history(today: date, folder: Path, recent, weeks, meta, hours: float = 5.0, read=arxiv.changed, workers: int = 4,
                 years: int = 3) -> bool:
    """Returns False if time ran out. Finished months stay in `folder`, so the next run continues.

    `years` below 3 only downloads that many years. The database is filled when all three are there.
    """
    began, first = time.time(), monday(today) - timedelta(weeks=YEARS_BACK)
    raw, by_week = folder / "raw", folder / "weeks"
    raw.mkdir(parents=True, exist_ok=True)
    by_week.mkdir(exist_ok=True)
    for a, b in _months(first, today):
        if years < 3 and a >= first + timedelta(days=365 * years):
            print(f"Year {years} of 3 is downloaded")
            return True
        path = raw / f"{a:%Y-%m}.jsonl.gz"
        if path.exists() and b < today - timedelta(days=40):
            continue
        if time.time() - began > hours * 3600:
            print(f"Time is up before {a:%Y-%m}. Run this workflow again to continue.")
            return False
        n, part = 0, path.with_suffix(".part")
        with gzip.open(part, "wt", encoding="utf-8") as f:
            # The last month has no end date, so papers edited during the load are not lost.
            for page in read(a, None if b == today else b):
                for p in page:
                    if p["created"] >= first.isoformat():
                        f.write(json.dumps(p, ensure_ascii=False) + "\n")
                        n += 1
        part.rename(path)
        print(f"{a:%Y-%m}: {n} papers, {(time.time() - began) / 60:.0f} min", flush=True)

    for old in by_week.glob("*"):
        old.unlink()
    seen, files, start = set(), {}, (monday(today) - timedelta(weeks=RECENT_WEEKS - 1)).isoformat()
    batch: list[dict] = []
    for path in sorted(raw.glob("*.jsonl.gz")):
        for p in _read_lines(path):
            if p["id"] in seen:
                continue
            seen.add(p["id"])
            week = monday(date.fromisoformat(p["created"])).isoformat()
            if week not in files:
                files[week] = gzip.open(by_week / f"{week}.jsonl.gz", "wt", encoding="utf-8", compresslevel=1)
            files[week].write(json.dumps(p, ensure_ascii=False) + "\n")
            if week >= start:
                batch.append(p)
    for f in files.values():
        f.close()
    paths = sorted(by_week.glob("*.jsonl.gz"))
    if len(paths) < YEARS_BACK:
        raise SourceError(f"Only {len(paths)} weeks have papers, expected {YEARS_BACK}")
    with ProcessPoolExecutor(workers) as pool:
        total, vocabulary = Counter(), set()
        for _, stats in pool.map(_count, [(p, frozenset()) for p in paths]):
            total.update(stats["counts"])
            vocabulary |= {k for k, n in stats["counts"].items() if n >= 8}
        vocabulary |= {k for k, n in total.items() if n >= 40}
        size = 0
        for week, stats in pool.map(_count, [(p, frozenset(vocabulary)) for p in paths]):
            weeks[week] = stats
            size += len(stats["counts"])
    for i in range(0, len(batch), 1000):
        recent.add(batch[i:i + 1000])
    meta["vocabulary"] = sorted(vocabulary)
    meta["state"] = {"updated": today.isoformat(), "recent_from": start, "history_from": paths[0].name[:10], "papers": len(seen)}
    print(f"Loaded {len(seen)} papers, {len(paths)} weeks, {len(vocabulary)} phrases, {size} weekly counts")
    return True
