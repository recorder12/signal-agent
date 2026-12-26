"""Patents: what is rising in newly published US applications. Counted like papers, with the same rules.

An application is published about 18 months after it was filed, so patents show later what companies
decided earlier. Code counts. A model only cleans names.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from . import layer_1, papers, patent_words, phrases, trends, uspto
from .web import SourceError

FIELD_BYTES = 45_000_000
# In 2025 and 2026 this class was split into new ones. Counted apart, each new class would look like a boom.
JOINED = {c: "H01L" for c in ("H10D", "H10F", "H10H", "H10P", "H10W")}
OWN_NAMES = {"H01L": "Semiconductor devices and their manufacture", "none": "No class given"}


def joined(p: dict) -> dict:
    return p | {"category": JOINED.get(p["category"], p["category"])}


def read(start: date, end: date | None = None, published=uspto.published):
    for week in published(start, end):
        yield [joined(p) for p in week]


def load(today: date, folder, box: dict, published=uspto.published, **more) -> bool:
    done = papers.load_history(today, folder, **box, read=lambda a, b: read(a, b, published), tidy=patent_words.tidy, field_bytes=FIELD_BYTES, **more)
    if done and "state" in box["meta"]:
        box["meta"]["state"] = box["meta"]["state"] | {"words": patent_words.rules()}
    return done


def link(p: dict) -> str:
    return f"https://patents.google.com/patent/{p['id']}"


def last_week(today: date, weeks) -> date:
    """Applications come out on Thursday, all at once. A week is complete when its file is counted."""
    end = trends.monday(today)
    for _ in range(3):
        if end.isoformat() in weeks and weeks[end.isoformat()]["papers"] >= 1000:
            return end
        end -= timedelta(weeks=1)
    raise SourceError("The last three weeks of patents are missing")


def companies(weeks: dict[str, dict], end: date, shown: dict[str, str], least: int = 60, top: int = 25) -> dict[str, list[dict]]:
    """Organisations whose published applications rose or fell most over a quarter and a year."""
    out, spans = {}, trends.spans(end)
    for period in ("quarter", "year"):
        rows, names = [], set()
        for k in spans[period]["now"] + spans[period]["before"]:
            names |= {n for n, c in weeks[k]["by_who"].items() if c >= 2}
        for n in names:
            s = trends.compare({k: weeks[k]["by_who"].get(n, 0) for k in {w for v in spans[period].values() for w in v}}, spans[period])
            if max(s["now"], s["before"]) >= least * (4 if period == "year" else 1):
                rows.append({"name": shown.get(n, n.title())} | s)
        rows.sort(key=lambda r: -r["now"])
        out[period] = rows[:top]
    return out


def add_context(result: dict, latest: list[dict], research: dict | None) -> None:
    """Who files, and whether the same words also rise in papers."""
    rows = [r for sides in result["keywords"].values() for r in sides["rising"]]
    wanted, who = {r["phrase"] for r in rows}, {}
    for p in latest:
        if p.get("who"):
            for phrase in phrases.extract(p["title"], p["text"]) & wanted:
                who.setdefault(phrase, Counter())[papers.plain_who(p["who"])] += 1
    shown = spellings(latest)
    risen: dict[str, tuple[str, float | None]] = {}
    for period in ("year", "quarter", "month"):
        for r in ((research or {}).get("keywords") or {}).get(period, {}).get("rising", []):
            for name in {r["phrase"], layer_1.plain_form(re.sub(r"\s*\([^()]*\)\s*$", "", r["name"]))}:
                risen[name] = (period, r["change"])
    for r in rows:
        r["who"] = [{"name": shown[n], "count": c} for n, c in who.get(r["phrase"], Counter()).most_common(3) if c >= 2]
        found = risen.get(r["phrase"]) or risen.get(layer_1.plain_form(re.sub(r"\s*\([^()]*\)\s*$", "", r["name"])))
        r["in_papers"] = {"period": found[0], "change": found[1]} if found else None


def spellings(rows: list[dict]) -> dict[str, str]:
    seen: dict[str, Counter] = {}
    for p in rows:
        if p.get("who"):
            seen.setdefault(papers.plain_who(p["who"]), Counter())[p["who"]] += 1
    # "Samsung Electronics" reads better than "SAMSUNG ELECTRONICS" when both occur.
    return {k: max(c, key=lambda s: (not s.isupper(), c[s])) for k, c in seen.items()}


def run(previous: dict | None, *, recent, weeks, meta, names, fields=None, research=None, model=None, cache=None, save_fields=None,
        now: datetime | None = None, published=uspto.published) -> dict:
    now, previous = now or datetime.now(timezone.utc), previous or {}
    today, at, cache = now.date(), now.isoformat(timespec="seconds"), {} if cache is None else cache
    out = previous | {"run_at": at, "sources": {}, "added": 0}
    try:
        if "state" not in meta or meta["state"].get("words") != patent_words.rules():
            raise SourceError("The patent history is not loaded with these rules yet: waiting for the Load patents workflow")
        # Three days of overlap, in case a file came late.
        out["added"] = papers.update(today, recent, weeks, meta, fields, read=lambda d: read(d - timedelta(days=2), None, published), tidy=patent_words.tidy)
        end = last_week(today, weeks)
        through = (end + timedelta(days=3)).isoformat()
        result, _, whole = layer_1.summarize(today, recent, weeks, names, model, cache, end=end, link=link)
        latest = [p for k in trends.weeks_back(end, 0, 4) for p in recent.week(k)]
        add_context(result, latest, research)
        data = {k: weeks[k] for k in trends.weeks_back(end, 0, trends.NEEDED)}
        for c in result["categories"]:
            if c["code"] == "ALL":
                c["name"] = "All applications"
        out |= {"through": through, "weeks": result["weeks"], "categories": result["categories"], "keywords": result["keywords"], "note": result["note"],
                "companies": companies(data, end, spellings(latest))}
        if fields is not None and (previous.get("through") != through or previous.get("history") != meta["state"].get("loaded") or not previous.get("fields")):
            made = layer_1.summarize_fields(today, recent, fields, names, whole, model, cache, end=end, link=link)
            for f in made.values():
                f["through"] = through
            save_fields(made)
            out["fields"] = [{"code": c, "name": v["name"]} for c, v in sorted(made.items(), key=lambda i: i[1]["name"])]
        out["history"] = meta["state"].get("loaded")
        out["sources"]["patents"] = {"status": "ok", "checked_at": at}
    except SourceError as e:
        out = previous | {"run_at": at, "added": 0, "sources": {"patents": {"status": "source_error", "message": str(e)[:200],
                                                               "checked_at": previous.get("sources", {}).get("patents", {}).get("checked_at")}}}
    return out
