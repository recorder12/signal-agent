"""Rises and falls by week, month, quarter and year. Arithmetic only.

A month is 4 full weeks, a quarter 13 and a year 52, so every period is complete and
the same length as the one it is compared with.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from math import log2

PERIODS = {"week": 1, "month": 4, "quarter": 13, "year": 52}
MINIMUM = {"week": 15, "month": 30, "quarter": 60, "year": 120}
NEEDED = 104  # weeks


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def last_full_week(today: date) -> date:
    """Papers sent on a Sunday are listed by Tuesday, so a week closes on Wednesday."""
    return monday(today - timedelta(days=9))


def weeks_back(end: date, first: int, n: int) -> list[str]:
    return [(end - timedelta(weeks=first + i)).isoformat() for i in range(n)]


def spans(end: date) -> dict[str, dict[str, list[str]]]:
    out = {}
    for name, n in PERIODS.items():
        # One week alone is noisy, so it is compared with the four weeks before it.
        out[name] = {"now": weeks_back(end, 0, n), "before": weeks_back(end, n, 4 if n == 1 else n)}
        if n < 52:
            out[name]["year_ago"] = weeks_back(end, 52, n)
    return out


def pct(now: float, before: float) -> float | None:
    return round((now / before - 1) * 100, 1) if before else None


def compare(series: dict[str, float], span: dict[str, list[str]]) -> dict:
    """`series` maps a week to a number."""
    n = len(span["now"])
    now = sum(series.get(w, 0) for w in span["now"])
    before = sum(series.get(w, 0) for w in span["before"]) * n / len(span["before"])
    out = {"now": now, "before": round(before, 1), "change": pct(now, before)}
    if "year_ago" in span:
        ago = sum(series.get(w, 0) for w in span["year_ago"])
        out |= {"year_ago": ago, "yoy": pct(now, ago)}
    return out


def categories(weeks: dict[str, dict], end: date, names: dict[str, str]) -> list[dict]:
    periods, codes = spans(end), {c for w in weeks.values() for c in w["by_category"]}
    history = sorted(weeks)[-NEEDED:]
    rows = []
    for code in codes | {"ALL"}:
        series = {k: w["papers"] if code == "ALL" else w["by_category"].get(code, 0) for k, w in weeks.items()}
        rows.append({"code": code, "name": "All of arXiv" if code == "ALL" else names.get(code, code),
                     "periods": {p: compare(series, s) for p, s in periods.items()},
                     "weekly": [series[k] for k in history]})
    return sorted(rows, key=lambda r: -r["periods"]["year"]["now"])


def keywords(weeks: dict[str, dict], end: date, top: int = 60, bottom: int = 30) -> dict[str, dict[str, list[dict]]]:
    """Phrases whose share of all papers rose or fell by more than chance explains."""
    out = {}
    for name, span in spans(end).items():
        sums, papers = {}, {}
        for part, keys in span.items():
            total: Counter = Counter()
            for k in keys:
                for phrase, n in weeks[k]["counts"].items():
                    total[phrase] += n
            sums[part], papers[part] = total, sum(weeks[k]["papers"] for k in keys)
        scale = papers["now"] / papers["before"]
        rows = []
        for phrase in sums["now"].keys() | sums["before"].keys():
            n, expected = sums["now"][phrase], sums["before"][phrase] * scale
            if max(n, expected) < MINIMUM[name]:
                continue
            z = (n - expected) / ((expected + 1) * (1 + scale)) ** 0.5
            # The added 10 keeps tiny counts from looking like the largest changes.
            score = log2((n + 10) / (expected + 10))
            if z >= 4 and score >= 0.4 and n >= MINIMUM[name] or z <= -4 and score <= -0.4:
                row = {"phrase": phrase, "now": n, "before": round(expected, 1), "change": pct(n, expected), "score": round(score, 3)}
                if "year_ago" in span:
                    row["yoy"] = pct(n, sums["year_ago"][phrase] * papers["now"] / papers["year_ago"])
                rows.append(row)
        rows.sort(key=lambda r: -r["score"])
        out[name] = {"rising": distinct([r for r in rows if r["score"] > 0], top),
                     "falling": distinct([r for r in reversed(rows) if r["score"] < 0], bottom)}
    return out


def distinct(rows: list[dict], limit: int) -> list[dict]:
    """"world", "world model" and "latent world model" are one row: the longest that keeps most of the count."""
    kept: list[dict] = []
    for r in rows:
        words, size = f" {r['phrase']} ", lambda x: max(x["now"], x["before"])
        same = next((k for k in kept if words in f" {k['phrase']} " or f" {k['phrase']} " in words), None)
        if same is None:
            kept.append(r)
            continue
        longer, shorter = (r, same) if len(r["phrase"]) > len(same["phrase"]) else (same, r)
        kept[kept.index(same)] = longer if size(longer) >= 0.6 * size(shorter) else shorter
    unique = {r["phrase"]: r for r in kept}
    return list(unique.values())[:limit]
