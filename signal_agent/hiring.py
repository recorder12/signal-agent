"""US job postings by occupation from Indeed Hiring Lab, and job openings by industry from the government.

Indeed publishes daily values, so weeks can be compared. The government survey (JOLTS) is monthly.
No model is used. What is unusual is arithmetic: a four-week change that beats all others in two years.
"""
from __future__ import annotations

import csv
import io
import json
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

from .trends import pct
from .web import SourceError, agent, fetch

INDEED = "https://raw.githubusercontent.com/hiring-lab/"
SECTORS = INDEED + "job_postings_tracker/master/US/job_postings_by_sector_US.csv"
TOTAL = INDEED + "job_postings_tracker/master/US/aggregate_job_postings_US.csv"
AI = {"AI": INDEED + "ai-tracker/main/AI_posting.csv"}
BLS = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
WEEKS = {"week": 1, "month": 4, "quarter": 13, "year": 52}
SHOWN, LOOK_BACK = 104, 104
ALL = "All postings"
# Official names, from download.bls.gov/pub/time.series/jt/jt.industry. These add up to the total without overlap.
INDUSTRIES = {
    "000000": "All industries", "110099": "Mining and logging", "230000": "Construction", "300000": "Manufacturing", "420000": "Wholesale trade",
    "440000": "Retail trade", "480099": "Transportation, warehousing, and utilities", "510000": "Information", "520000": "Finance and insurance",
    "530000": "Real estate and rental and leasing", "540099": "Professional and business services", "610000": "Private educational services",
    "620000": "Health care and social assistance", "710000": "Arts, entertainment, and recreation", "720000": "Accommodation and food services",
    "810000": "Other services", "900000": "Government"}


def post(url: str, body: dict) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"User-Agent": agent(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=90) as r:
            return json.loads(r.read())
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise SourceError(f"api.bls.gov: {e}") from e


def table(raw: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


def weekly(days: dict[str, float], end: date, name: str) -> list[float]:
    """One value a week, oldest first. Each daily value is already the average of seven days, so nothing is lost."""
    out, d = [], end
    while d.isoformat() in days:
        out.append(days[d.isoformat()])
        d -= timedelta(days=7)
    if len(out) < 2 * 52 + LOOK_BACK:
        raise SourceError(f"Indeed data for {name} has a gap at {d}")
    return out[::-1]


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def compare(w: list[float], n: int) -> dict:
    now, before = mean(w[-n:]), mean(w[-2 * n:-n])
    out = {"now": round(now, 1), "before": round(before, 1), "change": pct(now, before)}
    if n < 52:
        ago = mean(w[-52 - n:-52])
        out |= {"year_ago": round(ago, 1), "yoy": pct(now, ago)}
    return out


def record(w: list[float]) -> str | None:
    """"rise" or "fall" if the four-week change is the largest of its kind in two years."""
    changes = [mean(w[i - 4:i]) / mean(w[i - 8:i - 4]) - 1 for i in range(len(w) - LOOK_BACK, len(w) + 1)]
    now, past = changes[-1], changes[:-1]
    # Four-week windows overlap, so the last three weeks are part of the same move.
    past = past[:-3]
    return "rise" if now > max(0, *past) else "fall" if now < min(0, *past) else None


def read_postings(get=fetch) -> dict:
    kinds = {"total postings": "total", "new postings": "new"}
    days: dict[tuple[str, str], dict[str, float]] = {}
    try:
        for r in table(get(TOTAL)):
            days.setdefault((ALL, kinds[r["variable"]]), {})[r["date"]] = float(r["indeed_job_postings_index_SA"])
        for r in table(get(SECTORS)):
            days.setdefault((r["display_name"], kinds[r["variable"]]), {})[r["date"]] = float(r["indeed_job_postings_index"])
    except (KeyError, ValueError) as e:
        raise SourceError(f"Indeed file had an unknown layout: {e!r}") from e
    names = {n for n, _ in days}
    if ALL not in names or len(names) < 30:
        raise SourceError(f"Indeed files had only {len(names)} groups")
    end = min(max(d) for d in days.values())
    return {"through": end, "series": {n: {k: weekly(days.get((n, k), {}), date.fromisoformat(end), n) for k in ("total", "new")} for n in sorted(names)}}


def postings(data: dict) -> dict:
    # New postings drop in holiday weeks, so they are compared only over a quarter or a year.
    rows = []
    for name, s in data["series"].items():
        rows.append({"name": name, "latest": s["total"][-1], "record": record(s["total"]), "weekly": s["total"][-SHOWN:],
                     "periods": {p: compare(s["total"], n) | {"new_change": compare(s["new"], n)["change"] if n >= 13 else None} for p, n in WEEKS.items()}})
    return {"through": data["through"], "rows": sorted(rows, key=lambda r: (r["name"] != ALL, -(r["periods"]["month"]["change"] or 0)))}


def read_ai(get=fetch) -> dict:
    out = {}
    for name, url in AI.items():
        days = {}
        try:
            for r in table(get(url)):
                if r["jobcountry"] == "US":
                    days[r["date"]] = float(next(v for k, v in r.items() if k not in ("date", "jobcountry")))
        except (KeyError, ValueError, StopIteration) as e:
            raise SourceError(f"Indeed AI file had an unknown layout: {e!r}") from e
        if not days:
            raise SourceError("Indeed AI file had no US rows")
        end = max(days)
        w = weekly(days, date.fromisoformat(end), name)
        out[name] = {"through": end, "share": round(w[-1], 2), "quarter_ago": round(w[-14], 2), "year_ago": round(w[-53], 2), "weekly": [round(v, 2) for v in w[-SHOWN:]]}
    return out


def read_openings(today: date, send=post) -> dict:
    ids = {f"JTS{c}000000000JOL": c for c in INDUSTRIES}
    d = send(BLS, {"seriesid": list(ids), "startyear": str(today.year - 3), "endyear": str(today.year)})
    try:
        if d["status"] != "REQUEST_SUCCEEDED":
            raise SourceError(f"BLS refused: {str(d.get('message'))[:150]}")
        found = {ids[s["seriesID"]]: {f"{x['year']}-{x['period'][1:]}": int(x["value"]) for x in s["data"] if x["period"] != "M13" and x["value"].isdigit()}
                 for s in d["Results"]["series"]}
    except (KeyError, TypeError, ValueError) as e:
        raise SourceError(f"BLS answer had an unknown layout: {e!r}") from e
    if set(found) != set(INDUSTRIES) or not all(found.values()):
        raise SourceError("BLS did not send every industry")
    month = min(max(v) for v in found.values())
    y, m = map(int, month.split("-"))
    back = lambda n: f"{(y * 12 + m - 1 - n) // 12}-{(y * 12 + m - 1 - n) % 12 + 1:02d}"
    rows = []
    for code, name in INDUSTRIES.items():
        v = found[code]
        three = lambda start: [v.get(back(start + i)) for i in range(3)]
        now, ago = three(0), three(12)
        rows.append({"code": code, "name": name, "openings": v[month] * 1000, "month_change": pct(v[month], v[back(1)]) if back(1) in v else None,
                     "yoy": pct(v[month], v[back(12)]) if back(12) in v else None,
                     # Single months jump around in a survey, so three months are compared too.
                     "yoy_3m": pct(sum(now), sum(ago)) if None not in now + ago else None,
                     "monthly": [v[k] for k in sorted(v) if k <= month][-24:]})
    return {"month": month, "rows": [rows[0]] + sorted(rows[1:], key=lambda r: -(r["yoy_3m"] if r["yoy_3m"] is not None else -1e9))}


def run(previous: dict | None, box=None, now: datetime | None = None, get=fetch, send=post) -> dict:
    """Each source stands alone: if one is down, its last good data stays and the others go on."""
    now, previous = now or datetime.now(timezone.utc), previous or {}
    at = now.isoformat(timespec="seconds")
    out = {"run_at": at, "sources": {}}

    def step(name: str, job) -> None:
        try:
            out[name] = job()
            out["sources"][name] = {"status": "ok", "checked_at": at}
        except SourceError as e:
            out[name] = previous.get(name)
            out["sources"][name] = {"status": "source_error", "message": str(e)[:200], "checked_at": previous.get("sources", {}).get(name, {}).get("checked_at")}

    def read() -> dict:
        data = read_postings(get)
        if box is not None and (box["postings"]["through"] if "postings" in box else "") != data["through"]:
            box["postings"] = data
        return postings(data)

    step("postings", read)
    step("ai", lambda: read_ai(get))
    step("openings", lambda: read_openings(now.date(), send))
    return out
