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
# Official names, shortened. Titles that would mislead or run on are written by hand.
OWN_NAMES = {
    "H01L": "Semiconductor devices and their manufacture", "none": "No class given", "A61F": "Implants, prostheses and bandages", "A61K": "Medicines and cosmetics",
    "A61M": "Devices that bring medicine into the body", "A61B": "Diagnosis and surgery", "C07K": "Peptides and proteins", "C12N": "Microorganisms, enzymes and genetics", "G01N": "Testing and analysis of materials",
    "G06F": "Computing", "G06N": "AI and other computing models", "G06Q": "Business and finance software", "G06T": "Image processing", "G06V": "Image and video recognition",
    "H01M": "Batteries and fuel cells", "H04B": "Radio and optical transmission", "H04L": "Digital communication", "H04N": "Cameras, video and television", "H04W": "Wireless networks", "H10K": "Organic electronics, such as OLED"}
RULES = 3  # raised when the ranking rules change, so the class pages are made again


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


def one_name(key: str) -> str:
    """"taiwan semiconductor manufacturing company ltd" and "... co ltd" are one company."""
    same = {"company": "co", "limited": "ltd", "corporation": "corp", "incorporated": "inc"}
    return " ".join(same.get(w, w) for w in key.split())


def who_filed(p: dict) -> str:
    return one_name(papers.plain_who(p["who"])) if p.get("who") else ""


def spellings(rows: list[dict]) -> dict[str, str]:
    seen: dict[str, Counter] = {}
    for p in rows:
        if p.get("who"):
            seen.setdefault(who_filed(p), Counter())[p["who"]] += 1
    # "Samsung Electronics" reads better than "SAMSUNG ELECTRONICS" when both occur.
    return {k: max(c, key=lambda s: (not s.isupper(), c[s])) for k, c in seen.items()}


def companies(weeks: dict[str, dict], end: date, shown: dict[str, str], top: int = 25) -> dict[str, list[dict]]:
    """The organisations with the most published applications."""
    series: dict[str, Counter] = {}
    for k, w in weeks.items():
        for name, n in w["by_who"].items():
            series.setdefault(one_name(name), Counter())[k] += n
    out, spans = {}, trends.spans(end)
    for period in ("quarter", "year"):
        largest = sorted(series, key=lambda n: -sum(series[n][k] for k in spans[period]["now"]))[:top]
        out[period] = [{"name": shown.get(n, n.title())} | trends.compare(series[n], spans[period]) for n in largest]
    return out


def add_who(keywords: dict, latest: list[dict], shown: dict[str, str]) -> None:
    """Who files, in the last four weeks. A word that comes mostly from one organisation is its own plan, not a wave."""
    rows = [r for sides in keywords.values() for side in sides.values() for r in side]
    wanted = {r["phrase"] for r in rows}
    who, uses = {}, Counter()
    for p in latest:
        for phrase in phrases.extract(p["title"], p["text"], wanted) & wanted:
            uses[phrase] += 1
            if p.get("who"):
                who.setdefault(phrase, Counter())[who_filed(p)] += 1
    # Applicants are kept for the last weeks only, so they cannot explain a change over a whole year.
    yearly = {id(r) for side in keywords.get("year", {}).values() for r in side}
    for r in rows:
        first = who.get(r["phrase"], Counter()).most_common(3)
        r["who"] = [{"name": shown[n], "count": c} for n, c in first if c >= 2]
        r["one"] = id(r) not in yearly and bool(first) and uses[r["phrase"]] >= 5 and first[0][1] >= uses[r["phrase"]] * 0.4


def add_papers(keywords: dict, weeks, end: date) -> None:
    """The same words in research papers, over the same period. Shown only where they rise there too."""
    wanted = {r["phrase"] for sides in keywords.values() for r in sides["rising"]}
    counts, total = {p: Counter() for p in wanted}, {}
    weeks_shown = trends.weeks_back(end, 0, trends.NEEDED)[::-1]
    for k in trends.weeks_back(end, 0, trends.NEEDED):
        w = weeks[k]
        total[k] = w["papers"]
        for p in wanted:
            counts[p][k] = w["counts"].get(p, 0)
    for period, sides in keywords.items():
        span = trends.spans(end)[period]
        size = trends.compare(total, span)
        for r in sides["rising"]:
            c = trends.compare(counts[r["phrase"]], span)
            grew = trends.pct(c["now"], c["before"] * size["now"] / size["before"])
            r["in_papers"] = {"now": c["now"], "change": grew, "weekly": [round(counts[r["phrase"]][k] / total[k] * 10000, 2) for k in weeks_shown]} if c["now"] >= trends.MINIMUM[period] / 2 and (grew is None or grew >= 15) else None


def run(previous: dict | None, *, recent, weeks, meta, names, fields=None, paper_weeks=None, model=None, cache=None, save_fields=None,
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
        result, _, whole = layer_1.summarize(today, recent, weeks, names, model, cache, end=end, link=link, seasonal=True)
        latest = [p for k in trends.weeks_back(end, 0, 4) for p in recent.week(k)]
        shown = spellings(latest)
        add_who(result["keywords"], latest, shown)
        out["papers_through"] = None
        if paper_weeks is not None:
            last = trends.last_full_week(today)
            try:
                add_papers(result["keywords"], paper_weeks, last)
                out["papers_through"] = (last + timedelta(days=6)).isoformat()
            except KeyError as e:
                result["note"] = f"{result['note']} Papers could not be compared: week {e} is missing.".strip()
        data = {k: weeks[k] for k in trends.weeks_back(end, 0, trends.NEEDED)}
        for c in result["categories"]:
            if c["code"] == "ALL":
                c["name"] = "All applications"
        out |= {"through": through, "weeks": result["weeks"], "categories": result["categories"], "keywords": result["keywords"], "note": result["note"],
                "companies": companies(data, end, shown)}
        if fields is not None and (previous.get("through") != through or previous.get("history") != meta["state"].get("loaded") or previous.get("rules") != RULES or not previous.get("fields")):
            made = layer_1.summarize_fields(today, recent, fields, names, whole, model, cache, end=end, link=link, seasonal=True)
            for code, f in made.items():
                f["through"] = through
                add_who(f["keywords"], [p for p in latest if p["category"] == code], shown)
            save_fields(made)
            out["fields"] = [{"code": c, "name": v["name"]} for c, v in sorted(made.items(), key=lambda i: i[1]["name"])]
        out["history"], out["rules"] = meta["state"].get("loaded"), RULES
        out["sources"]["patents"] = {"status": "ok", "checked_at": at}
    except SourceError as e:
        out = previous | {"run_at": at, "added": 0, "sources": {"patents": {"status": "source_error", "message": str(e)[:200],
                                                               "checked_at": previous.get("sources", {}).get("patents", {}).get("checked_at")}}}
    return out
