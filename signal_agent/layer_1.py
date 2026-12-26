"""Layer 1: which technologies are moving, from papers and company filings.

Code counts and picks what moved. The two models only judge what the code picked.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import arxiv, sec
from .crosscheck import NO_RESULT, Candidate, CrossChecker, signal_level
from .models import ModelError
from .web import SourceError

THEMES = json.loads((Path(__file__).parent / "themes.json").read_text())
RECENT, BEFORE = 28, 84
LAG = 2          # arXiv lists papers one or two days after they are submitted
MAX_CHECKED = 10
BATCH = 5


def movement(now: int, before: int, scale: float) -> dict:
    """Change against what `before` predicts, and how unlikely it is to be chance."""
    expected = before * scale
    if expected <= 0:
        return {"now": now, "expected": 0, "change_pct": None, "z": round(now ** 0.5, 2)}
    z = (now - expected) / (expected * (1 + scale)) ** 0.5
    return {"now": now, "expected": round(expected, 1), "change_pct": round((now / expected - 1) * 100, 1), "z": round(z, 2)}


def papers(today: date, themes=THEMES, count=arxiv.count) -> dict:
    """Last 28 days against the 84 days before, corrected for arXiv's total volume.

    The correction matters: submissions drop in holiday weeks and grow every year.
    """
    recent = arxiv.window(today - timedelta(days=LAG), RECENT)
    before = arxiv.window(recent[0] - timedelta(days=1), BEFORE)
    total_now, total_before = count(None, recent), count(None, before)
    if not total_now or not total_before:
        raise SourceError("arXiv returned no papers at all")
    scale = total_now / total_before
    return {"from": recent[0].isoformat(), "to": recent[1].isoformat(), "total": total_now,
            "themes": {t["id"]: movement(count(t["papers"], recent), count(t["papers"], before), scale) for t in themes}}


def filings(today: date, themes=THEMES, search=sec.search) -> dict:
    """Last 28 days against the same days a year earlier, because filings are seasonal."""
    recent = arxiv.window(today - timedelta(days=1), RECENT)
    before = (recent[0] - timedelta(days=364), recent[1] - timedelta(days=364))
    rows, hits = {}, {}
    for t in themes:
        now, hits[t["id"]] = search(t["filings"], recent)
        rows[t["id"]] = movement(now, search(t["filings"], before)[0], 1.0)
    if not any(r["now"] for r in rows.values()):
        raise SourceError("SEC search returned nothing for every theme")
    return {"from": recent[0].isoformat(), "to": recent[1].isoformat(), "themes": rows, "hits": hits}


def discover(today: date, store: dict, themes=THEMES, read=arxiv.all_papers) -> dict:
    """Phrases outside the themes that rose this week. `store` keeps finished baseline weeks."""
    span = arxiv.window(today - timedelta(days=LAG), 7)
    monday = today - timedelta(days=today.weekday())
    base = []
    for weeks in (4, 8, 12):
        start = monday - timedelta(weeks=weeks)
        key = start.isoformat()
        if key not in store:
            store[key] = arxiv.phrase_counts(read((start, start + timedelta(days=6))))
        base.append(store[key])
    latest = read(span)
    known = [p for t in themes for p in t["papers"]]
    return {"from": span[0].isoformat(), "to": span[1].isoformat(), "papers": len(latest),
            "phrases": arxiv.rising(arxiv.phrase_counts(latest), base, known, latest)}


def moved(m: dict | None, minimum: int) -> bool:
    if not m or max(m["now"], m["expected"]) < minimum:
        return False
    if m["change_pct"] is None:
        return True  # nothing before, and enough now
    return abs(m["z"]) >= 2 and abs(m["change_pct"]) >= 20


def pick(themes: list[dict], paper_rows: dict, filing_rows: dict) -> list[dict]:
    picked = [t for t in themes if moved(paper_rows.get(t["id"]), 10) or moved(filing_rows.get(t["id"]), 5)]
    strength = lambda t: max(abs((r.get(t["id"]) or {"z": 0})["z"]) for r in (paper_rows, filing_rows))
    return sorted(picked, key=strength, reverse=True)[:MAX_CHECKED]


def _count_text(name: str, m: dict | None, basis: str) -> list[dict]:
    if not m:
        return []
    change = "none before" if m["change_pct"] is None else f"{m['change_pct']:+}%"
    return [{"kind": "count", "url": "",
             "text": f"{name}: {m['now']} in the last {RECENT} days, {m['expected']} expected {basis} ({change})."}]


def gather(theme: dict, today: date, paper_rows: dict, filing_rows: dict, hits: dict,
           ask=arxiv.query, read_filings=sec.evidence) -> Candidate:
    items = _count_text("Papers", paper_rows.get(theme["id"]), "from the 84 days before")
    items += _count_text("Filings", filing_rows.get(theme["id"]), "from the same days last year")
    if theme["id"] in paper_rows:
        span = arxiv.window(today - timedelta(days=LAG), RECENT)
        try:
            _, found = ask(f"{arxiv.phrases(theme['papers'])} AND {arxiv.dates(*span)}", 0, 6)
        except SourceError:
            found = []
        items += [{"kind": "paper", "title": p["title"], "text": f"{p['title']}. {p['text'][:600]}", "url": p["url"]}
                  for p in found]
    if hits.get(theme["id"]):
        items += read_filings(hits[theme["id"]], theme["filings"])
    return Candidate(theme["id"], theme["name"], items)


def judge(candidates: list[Candidate], checker: CrossChecker | None) -> dict[str, dict]:
    out = {}
    for i in range(0, len(candidates), BATCH):
        batch = candidates[i:i + BATCH]
        try:
            if checker is None:
                raise ModelError("Models are not configured")
            results = {r.id: r for r in checker.run(batch)}
        except Exception as e:  # one failed batch must not lose the collected data
            note = str(e)[:160] if isinstance(e, ModelError) else type(e).__name__
            out.update({c.id: {"tag": NO_RESULT, "level": "Unconfirmed", "final": None, "opinions": {}, "note": note,
                               "evidence": c.evidence} for c in batch})
            continue
        for c in batch:
            r = results[c.id].to_dict()
            out[c.id] = {k: r[k] for k in ("tag", "final", "opinions", "note", "blind")} | {
                "level": signal_level(results[c.id], c), "evidence": c.evidence}
    return out


def run(previous: dict | None = None, checker: CrossChecker | None = None, store: dict | None = None,
        now: datetime | None = None, steps: dict | None = None) -> dict:
    now, previous = now or datetime.now(timezone.utc), previous or {}
    today = now.date()
    out: dict = {"layer": 1, "run_at": now.isoformat(timespec="seconds"), "sources": {}}
    store = {} if store is None else store
    steps = steps or {"papers": lambda: papers(today), "filings": lambda: filings(today),
                      "discovery": lambda: discover(today, store)}
    fresh = {}
    for name, step in steps.items():
        try:
            out[name] = fresh[name] = step()
            out["sources"][name] = {"status": "ok", "checked_at": out["run_at"]}
        except (SourceError, ValueError, KeyError) as e:
            out[name] = previous.get(name)
            out["sources"][name] = {"status": "source_error", "message": str(e)[:200],
                                    "checked_at": previous.get("sources", {}).get(name, {}).get("checked_at")}
    hits = (fresh.get("filings") or {}).pop("hits", {})
    # Only data read today can make a theme a candidate. Old data is shown, not judged again.
    rows = [(fresh.get(n) or {}).get("themes", {}) for n in ("papers", "filings")]
    if any(rows):
        chosen = pick(THEMES, *rows)
        out["checked"] = judge([gather(t, today, *rows, hits) for t in chosen], checker)
        out["checked_at"] = out["run_at"]
    else:
        out["checked"], out["checked_at"] = previous.get("checked", {}), previous.get("checked_at")
    out["themes"] = [{k: t[k] for k in ("id", "name", "domain")} for t in THEMES]
    return out
