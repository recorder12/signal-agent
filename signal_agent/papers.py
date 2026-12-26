"""Keeps the paper database complete: a one-time load of past years, then a daily update.

Stored for every week, for good: papers per category and papers per phrase.
Stored for the last weeks only: titles and abstracts, used as evidence.
"""
from __future__ import annotations

import gzip
import json
import re
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import arxiv, phrases
from .trends import monday
from .web import SourceError

RECENT_WEEKS = 6
FIELD_SIZE = 60   # papers a week. Smaller fields are too noisy to rank keywords in.
FIELD_BYTES = 150_000_000  # the free database holds 512 MB in total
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
            **({"who": p["who"]} if p.get("who") else {}), "body": gzip.compress(json.dumps([p["title"], p["text"]]).encode())}}, upsert=True) for p in papers], ordered=False)

    def week(self, week: str) -> list[dict]:
        out = []
        for d in self.c.find({"week": week}):
            title, text = json.loads(gzip.decompress(d["body"]))
            out.append({"id": d["_id"], "created": d["created"], "category": d["category"], "title": title, "text": text, "who": d.get("who", "")})
        return out

    def forget_before(self, week: str) -> None:
        self.c.delete_many({"week": {"$lt": week}})


def plain_who(name: str) -> str:
    """"SAMSUNG ELECTRONICS CO., LTD." and "Samsung Electronics Co., Ltd." are one."""
    return re.sub(r"[^a-z0-9&]+", " ", name.lower()).strip()


def count_week(rows: list[dict], vocabulary=frozenset(), fields=None, minimum: int = 3, field_minimum: float = 3, tidy=None) -> tuple[dict, dict]:
    """The shared counting rules, after `tidy` has marked words that no phrase may contain."""
    whole, parts = phrases.count_week([tidy(p) for p in rows] if tidy else rows, vocabulary, fields, minimum, field_minimum)
    if any("who" in p and p["who"] for p in rows):
        whole["by_who"] = dict(Counter(plain_who(p["who"]) for p in rows if p.get("who")))
    return whole, parts


def update(today: date, recent, weeks, meta, fields=None, read=arxiv.changed, tidy=None) -> int:
    """Adds what arXiv listed since the last update and recounts the weeks that changed."""
    if "state" not in meta:
        raise SourceError("The paper history is not loaded yet: run the Load history workflow once")
    if fields is not None and "fields" not in meta:
        raise SourceError("The history was loaded by an older version without fields: run the Load history workflow again")
    if meta["state"].get("rules") != phrases.rules():
        raise SourceError("The counting rules changed. Waiting for the Load history workflow to count everything again")
    state, vocabulary = meta["state"], set(meta["vocabulary"])
    known = {f: set(meta[f"vocabulary:{f}"]) for f in meta["fields"]} if fields is not None else {}
    first = max(monday(today) - timedelta(weeks=RECENT_WEEKS - 1), date.fromisoformat(state["recent_from"])).isoformat()
    touched, added = set(), 0
    # One day of overlap: arXiv adds to a day until it ends.
    for page in read(date.fromisoformat(state["updated"]) - timedelta(days=1)):
        new = [p for p in page if p["created"] >= first]
        recent.add(new)
        added += len(new)
        touched |= {monday(date.fromisoformat(p["created"])).isoformat() for p in new}
    for week in sorted(touched):
        stats, parts = count_week(recent.week(week), vocabulary, known, tidy=tidy)
        vocabulary |= {k for k, n in stats["counts"].items() if n >= 8}
        weeks[week] = stats
        if fields is not None:
            fields[week] = parts
            for f, s in parts.items():
                known[f] |= {k for k, n in s["counts"].items() if n >= 5}
    recent.forget_before(first)
    for f, words in known.items():
        if touched:
            meta[f"vocabulary:{f}"] = sorted(words)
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


_VOCABULARY: frozenset = frozenset()
_FIELDS: dict[str, frozenset] = {}
_TIDY = None


def _prepare(vocabulary, fields, tidy=None) -> None:
    """Sent to each worker once, not with every week."""
    global _VOCABULARY, _FIELDS, _TIDY
    _VOCABULARY, _FIELDS, _TIDY = vocabulary, fields, tidy


def _count(job: tuple[Path, float]) -> tuple[str, dict, dict]:
    path, field_minimum = job
    whole, parts = count_week(list(_read_lines(path)), _VOCABULARY, _FIELDS, 3, field_minimum, _TIDY)
    return path.name.split(".")[0], whole, parts


def load_history(today: date, folder: Path, recent, weeks, meta, fields=None, hours: float = 5.0, read=arxiv.changed, workers: int = 4,
                 years: int = 3, tidy=None, field_bytes: int = FIELD_BYTES) -> bool:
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
    sizes: Counter = Counter()
    year_ago = (monday(today) - timedelta(weeks=52)).isoformat()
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
            if week >= year_ago:
                sizes.update(phrases.fields_of(p["category"]))
    for f in files.values():
        f.close()
    paths = sorted(by_week.glob("*.jsonl.gz"))
    if len(paths) < YEARS_BACK:
        raise SourceError(f"Only {len(paths)} weeks have papers, expected {YEARS_BACK}")
    chosen = sorted(f for f, n in sizes.items() if n >= FIELD_SIZE * 52) if fields is not None else []
    total, vocabulary = Counter(), set()
    field_total, words = {f: Counter() for f in chosen}, {f: set() for f in chosen}
    with ProcessPoolExecutor(workers, initializer=_prepare, initargs=(frozenset(), {f: frozenset() for f in chosen}, tidy)) as pool:
        for _, stats, parts in pool.map(_count, [(p, 2) for p in paths]):
            total.update(stats["counts"])
            vocabulary |= {k for k, n in stats["counts"].items() if n >= 8}
            for f, s in parts.items():
                field_total[f].update(s["counts"])
                words[f] |= {k for k, n in s["counts"].items() if n >= 5}
    vocabulary |= {k for k, n in total.items() if n >= 40}
    for f in chosen:
        words[f] |= {k for k, n in field_total[f].items() if n >= 40}
    del field_total, total

    # Measure a few weeks first. If the fields would not fit, only the more common phrases stay.
    known = {f: frozenset(w) for f, w in words.items()}
    limit, sample = 1, paths[-8:-1:2]
    _prepare(frozenset(vocabulary), known, tidy)
    trial = [_count((p, 3))[2] for p in sample] if chosen else []
    packed = lambda n: sum(len(gzip.compress(json.dumps({f: {"counts": {k: v for k, v in s["counts"].items() if v >= n}} for f, s in t.items()}).encode()))
                           for t in trial) / max(1, len(trial)) * len(paths)
    while chosen and packed(limit) > field_bytes and limit < 5:
        limit += 1
    print(f"{len(chosen)} fields, about {packed(limit) / 1e6 if chosen else 0:.0f} MB, smallest weekly count kept {limit}", flush=True)
    size = 0
    with ProcessPoolExecutor(workers, initializer=_prepare, initargs=(frozenset(vocabulary), known, tidy)) as pool:
        for week, stats, parts in pool.map(_count, [(p, 3) for p in paths]):
            weeks[week] = stats
            size += len(stats["counts"])
            if chosen:
                fields[week] = {f: {"papers": s["papers"], "counts": {k: v for k, v in s["counts"].items() if v >= limit}} for f, s in parts.items()}
    for i in range(0, len(batch), 1000):
        recent.add(batch[i:i + 1000])
    meta["vocabulary"] = sorted(vocabulary)
    meta["fields"] = chosen
    for f in chosen:
        meta[f"vocabulary:{f}"] = sorted(words[f])
    # Written last: without it, no agent treats the load as finished.
    meta["state"] = {"updated": today.isoformat(), "recent_from": start, "history_from": paths[0].name[:10],
                     "rules": phrases.rules(), "loaded": datetime.now(timezone.utc).isoformat(timespec="seconds"), "papers": len(seen)}
    print(f"Loaded {len(seen)} papers, {len(paths)} weeks, {len(vocabulary)} phrases, {size} weekly counts")
    return True
