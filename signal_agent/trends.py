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
FIELD_MINIMUM = {"week": 8, "month": 12, "quarter": 25, "year": 50}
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


def add_up(weeks, end: date, part=lambda w: {"": w}) -> dict[str, dict]:
    """{group: {period: {now/before/year_ago: (counts, papers)}}}. Reads one week at a time to save memory."""
    where: dict[str, list[tuple[str, str]]] = {}
    for period, span in spans(end).items():
        for side, keys in span.items():
            for k in keys:
                where.setdefault(k, []).append((period, side))
    out: dict[str, dict] = {}
    for k, places in where.items():
        for group, stats in part(weeks[k]).items():
            for period, side in places:
                box = out.setdefault(group, {}).setdefault(period, {}).setdefault(side, [Counter(), 0])
                counts = box[0]
                for phrase, n in stats["counts"].items():
                    counts[phrase] += n
                box[1] += stats["papers"]
    return out


def movers(sums: dict, minimum: dict[str, int], z_least: float, top: int, bottom: int, whole: dict | None = None, seasonal: bool = False) -> dict[str, dict[str, list[dict]]]:
    """Phrases whose share of the papers rose or fell by more than chance explains.

    With `seasonal`, a rise that only returns to the level of a year ago is left out, and so is such a fall.
    With `whole`, each row also gets the change of the same phrase in all of arXiv.
    """
    out = {}
    for name in PERIODS:
        side = sums.get(name, {})
        if not side.get("now", [0, 0])[1] or not side.get("before", [0, 0])[1]:
            out[name] = {"rising": [], "falling": []}
            continue
        (now, papers_now), (before, papers_before) = side["now"], side["before"]
        scale, rows = papers_now / papers_before, []
        for phrase in now.keys() | before.keys():
            n, expected = now[phrase], before[phrase] * scale
            if max(n, expected) < minimum[name]:
                continue
            z = (n - expected) / ((expected + 1) * (1 + scale)) ** 0.5
            # The added 10 keeps tiny counts from looking like the largest changes.
            score = log2((n + 10) / (expected + 10))
            if z >= z_least and score >= 0.4 and n >= minimum[name] or z <= -z_least and score <= -0.4:
                row = {"phrase": phrase, "now": n, "before": round(expected, 1), "change": pct(n, expected), "score": round(score, 3)}
                if "year_ago" in side and side["year_ago"][1]:
                    row["yoy"] = pct(n, side["year_ago"][0][phrase] * papers_now / side["year_ago"][1])
                    if seasonal and row["yoy"] is not None and row["yoy"] * row["score"] <= 0:
                        continue
                if whole:
                    w = whole[name]
                    row["everywhere"] = pct(w["now"][0][phrase], w["before"][0][phrase] * w["now"][1] / w["before"][1])
                rows.append(row)
        rows.sort(key=lambda r: -r["score"])
        out[name] = {"rising": distinct([r for r in rows if r["score"] > 0], top),
                     "falling": distinct([r for r in reversed(rows) if r["score"] < 0], bottom)}
    return out


def keywords(weeks: dict[str, dict], end: date, top: int = 60, bottom: int = 30) -> dict[str, dict[str, list[dict]]]:
    return movers(add_up(weeks, end)[""], MINIMUM, 4, top, bottom)


def pieces_of_one(a: str, b: str) -> bool:
    """One phrase is inside the other, or the end of one is the start of the other by two words or more."""
    if f" {a} " in f" {b} " or f" {b} " in f" {a} ":
        return True
    x, y = a.split(), b.split()
    return any(p[-n:] == q[:n] for p, q in ((x, y), (y, x)) for n in range(2, min(len(x), len(y))))


def distinct(rows: list[dict], limit: int) -> list[dict]:
    """"world", "world model" and "latent world model" are one row: the longest that keeps most of the count."""
    size = lambda r: max(r["now"], r["before"])
    # A common word and a rare name that contains it are two facts, so only similar counts are joined.
    alike = lambda a, b: min(size(a), size(b)) >= 0.4 * max(size(a), size(b))
    groups: list[tuple[dict, list[dict]]] = []  # the row shown, and every row it stands for
    for r in rows:
        same = [g for g in groups if any(alike(m, r) and pieces_of_one(m["phrase"], r["phrase"]) for m in g[1])]
        best, members = r, [r]
        for row, others in same:
            longer, shorter = (best, row) if len(best["phrase"]) > len(row["phrase"]) else (row, best)
            best, members = longer if size(longer) >= 0.6 * size(shorter) else shorter, members + others
        if same:
            groups[groups.index(same[0])] = (best, members)
            groups = [g for g in groups if not any(g is s for s in same[1:])]
        else:
            groups.append((best, members))
    return [row for row, _ in groups][:limit]
