"""Layer C: US business formation. Plain arithmetic, no model involved.

Sources
- Census Business Formation Statistics (national, by sector, monthly)
- Connecticut Business Registry (one state, six-digit industry codes, daily)
"""
from __future__ import annotations

import csv
import io
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone

BFS_URL = "https://www.census.gov/econ/bfs/csv/bfs_monthly.csv"
CT_URL = "https://data.ct.gov/resource/n7gp-d28j.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; signal-agent)"}

SECTORS = {
    "TOTAL": "All sectors", "NAICS11": "Agriculture", "NAICS21": "Mining", "NAICS22": "Utilities",
    "NAICS23": "Construction", "NAICSMNF": "Manufacturing", "NAICS42": "Wholesale",
    "NAICSRET": "Retail", "NAICSTW": "Transportation & Warehousing", "NAICS51": "Information",
    "NAICS52": "Finance & Insurance", "NAICS53": "Real Estate",
    "NAICS54": "Professional, Scientific & Technical", "NAICS55": "Management of Companies",
    "NAICS56": "Administrative & Support", "NAICS61": "Education", "NAICS62": "Health Care",
    "NAICS71": "Arts & Recreation", "NAICS72": "Accommodation & Food", "NAICS81": "Other Services",
    "NONAICS": "Unclassified",
}
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
Series = dict[tuple[int, int], int]


class SourceError(Exception):
    pass


def fetch(url: str) -> bytes:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
            return r.read()
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SourceError(f"{urllib.parse.urlsplit(url).netloc}: {e}") from e


def parse_bfs(text: str) -> dict[tuple[str, str], Series]:
    """National, not seasonally adjusted counts keyed by (sector, series)."""
    out: dict[tuple[str, str], Series] = {}
    for row in csv.DictReader(io.StringIO(text)):
        if row.get("sa") != "U" or row.get("geo") != "US" or row.get("naics_sector") not in SECTORS:
            continue
        if row.get("series") not in ("BA_BA", "BA_HBA"):
            continue
        series = out.setdefault((row["naics_sector"], row["series"]), {})
        for i, name in enumerate(MONTHS, 1):
            value = (row.get(name) or "").strip()
            if value.isdigit():
                series[int(row["year"]), i] = int(value)
    if ("TOTAL", "BA_BA") not in out:
        raise SourceError("Census file layout changed: no national total found")
    return out


def back(month: tuple[int, int], n: int) -> tuple[int, int]:
    k = month[0] * 12 + month[1] - 1 - n
    return k // 12, k % 12 + 1


def window(series: Series, end: tuple[int, int], n: int) -> int | None:
    values = [series.get(back(end, i)) for i in range(n)]
    return None if None in values else sum(values)


def yoy(series: Series, end: tuple[int, int], n: int) -> float | None:
    now, before = window(series, end, n), window(series, back(end, 12), n)
    if now is None or not before:
        return None
    return round((now / before - 1) * 100, 1)


def summarize_bfs(data: dict[tuple[str, str], Series]) -> dict:
    latest = max(data["TOTAL", "BA_BA"])
    total = window(data["TOTAL", "BA_BA"], latest, 3)
    sectors = []
    for code, name in SECTORS.items():
        allapps, employer = data.get((code, "BA_BA"), {}), data.get((code, "BA_HBA"), {})
        apps = window(allapps, latest, 3)
        if apps is None:
            continue
        change, employer_change = yoy(allapps, latest, 3), yoy(employer, latest, 3)
        previous = yoy(allapps, back(latest, 3), 3)
        sectors.append({
            "code": code, "name": name, "applications_3m": apps,
            "share_pct": round(apps / total * 100, 1) if total else None,
            "yoy_3m": change, "yoy_1m": yoy(allapps, latest, 1), "yoy_12m": yoy(allapps, latest, 12),
            "employer_yoy_3m": employer_change, "previous_yoy_3m": previous,
            # Census counts every food-service application as likely employer.
            "diverging": (code != "NAICS72" and change is not None and employer_change is not None
                          and change > 5 and employer_change < 0),
            "direction_changed": (change is not None and previous is not None
                                  and change * previous < 0 and abs(change - previous) >= 5),
            "monthly": [{"month": f"{y}-{m:02d}", "applications": n}
                        for (y, m), n in sorted(allapps.items()) if (y, m) >= back(latest, 35)],
        })
    return {"latest_month": f"{latest[0]}-{latest[1]:02d}", "sectors": sectors}


def _ct_counts(start: str, end: str) -> dict[str, tuple[str, int]]:
    query = urllib.parse.urlencode({
        "$select": "naics_code,count(*) as n",
        "$where": f'date_registration>="{start}" AND date_registration<"{end}" '
                  'AND status!="Rejected" AND citizenship="Domestic"',
        "$group": "naics_code", "$limit": "5000"})
    out: dict[str, tuple[str, int]] = {}
    for row in json.loads(fetch(f"{CT_URL}?{query}")):
        raw = row.get("naics_code") or ""
        found = re.search(r"(\d{6})", raw)
        if not found:
            continue
        code, label = found[1], re.sub(r"\s*\(?\d{6}\)?\s*", "", raw)
        old = out.get(code, ("", 0))
        out[code] = (old[0] or label, old[1] + int(row["n"]))
    if not out:
        raise SourceError("data.ct.gov returned no rows")
    return out


def summarize_ct(today: date, counts=_ct_counts, minimum: int = 40) -> dict:
    """Last three complete months against the same months a year earlier."""
    end = today.replace(day=1)
    y, m = back((end.year, end.month), 3)
    start = date(y, m, 1)
    now = counts(start.isoformat(), end.isoformat())
    before = counts(start.replace(year=y - 1).isoformat(), end.replace(year=end.year - 1).isoformat())
    rows = []
    for code in set(now) | set(before):
        a, b = before.get(code, ("", 0)), now.get(code, ("", 0))
        if a[1] and a[1] + b[1] >= minimum:
            rows.append({"code": code, "name": b[0] or a[0] or code, "before": a[1], "now": b[1],
                         "yoy": round((b[1] / a[1] - 1) * 100, 1)})
    rows.sort(key=lambda r: r["now"] - r["before"], reverse=True)
    return {"from": start.isoformat(), "to": end.isoformat(), "rising": rows[:8],
            "falling": [r for r in reversed(rows) if r["now"] < r["before"]][:8]}


def run(previous: dict | None = None, now: datetime | None = None) -> dict:
    """A failed source keeps its last good data and says so. It never becomes a trend."""
    now = now or datetime.now(timezone.utc)
    previous = previous or {}
    out: dict = {"layer": "C", "run_at": now.isoformat(timespec="seconds"), "sources": {}}
    jobs = {"census": lambda: summarize_bfs(parse_bfs(fetch(BFS_URL).decode("utf-8-sig"))),
            "connecticut": lambda: summarize_ct(now.date())}
    for name, job in jobs.items():
        try:
            out[name] = job()
            out["sources"][name] = {"status": "ok", "checked_at": out["run_at"]}
        except (SourceError, ValueError, KeyError) as e:
            out[name] = previous.get(name)
            last = previous.get("sources", {}).get(name, {})
            out["sources"][name] = {"status": "source_error", "message": str(e)[:200],
                                    "checked_at": last.get("checked_at")}
    return out
