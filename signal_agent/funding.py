"""Private raises from SEC Form D: every one is stored, counted by industry, and the unusual ones are listed.

What is unusual is arithmetic, not opinion. Form D does not say what a company makes, so for the listed
ones Claude searches the web. That part is shown as a web finding, with its sources.
"""
from __future__ import annotations

import csv
import html
import io
import json
import re
import time
import zipfile
from bisect import bisect_right
from datetime import date, datetime, timedelta, timezone
from statistics import median

from . import trends
from .budget import BudgetExceeded
from .crosscheck import load_prompt
from .filings import BASE, listed_days, quarter
from .models import ModelError, Rejected
from .web import SourceError, contact, fetch, fetch_start

ZIPS = ("https://www.sec.gov/files/datastandardsinnovation/data/form-d-data-sets/{}_d.zip",
        "https://www.sec.gov/files/structureddata/data/form-d-data-sets/{}_d.zip")
PAUSE = 0.15
MINUTES = 100        # then it saves and stops. The next run goes on.
SHOWN_DAYS = 45
LOOKUPS_A_RUN = 25
TRIES = 3            # Each try costs money, so a company that fails three times is left alone.
FUNDS = "Pooled Investment Fund"
# Money that is not a company building something.
FINANCE = {FUNDS, "Investing", "Investment Banking", "Commercial Banking", "Other Banking and Financial Services", "REITS and Finance",
           "Commercial", "Residential", "Other Real Estate", "Construction"}
VEHICLE = re.compile(r"\b(fund|spv|series [a-z0-9]+ of|a series of|co-?invest\w*|feeder|syndicate|capital partners|l\.?p\.?|trust|reit|investors|"
                     r"acquisition (?:corp|co|llc|holdings)|(?:holdco|aggregator|blocker)\w*)\b", re.I)


# ---- reading -------------------------------------------------------------

def money(text: str | None) -> int:
    try:
        return max(0, int(float(text or 0)))
    except ValueError:  # "Indefinite"
        return 0


def industry(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "Other").replace("&", "and")).strip() or "Other"


def read_zip(name: str, get=fetch) -> list[dict] | None:
    """All new raises of one quarter, or None if SEC has not published it."""
    raw = None
    for address in ZIPS:
        try:
            raw = get(address.format(name))
            break
        except SourceError as e:
            if "HTTP 404" not in str(e):
                raise
    if raw is None:
        return None
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        table = lambda end: csv.DictReader(io.TextIOWrapper(z.open(next(n for n in z.namelist() if n.upper().endswith(end))), "utf-8", errors="replace"), delimiter="\t")
        filed = {r["ACCESSIONNUMBER"]: datetime.strptime(r["FILING_DATE"][:11].title(), "%d-%b-%Y").date().isoformat()
                 for r in table("FORMDSUBMISSION.TSV") if r["SUBMISSIONTYPE"] == "D" and r["TESTORLIVE"] == "LIVE"}
        who = {r["ACCESSIONNUMBER"]: r for r in table("ISSUERS.TSV") if r["IS_PRIMARYISSUER_FLAG"] == "YES"}
        out = []
        for r in table("OFFERING.TSV"):
            number = r["ACCESSIONNUMBER"]
            if number not in filed or number not in who:
                continue
            w = who[number]
            out.append({"id": number, "date": filed[number], "name": w["ENTITYNAME"].strip(), "cik": w["CIK"].lstrip("0"), "city": w["CITY"].strip().title(),
                        "state": w["STATEORCOUNTRY"], "industry": industry(r["INDUSTRYGROUPTYPE"]), "founded": money(w["YEAROFINC_VALUE_ENTERED"]),
                        "sold": money(r["TOTALAMOUNTSOLD"]), "offered": money(r["TOTALOFFERINGAMOUNT"]), "merger": r["ISBUSINESSCOMBINATIONTRANS"] == "true"})
    except (zipfile.BadZipFile, KeyError, StopIteration, ValueError) as e:
        raise SourceError(f"SEC file {name} had an unknown layout: {e!r}") from e
    if not out:
        raise SourceError(f"SEC file {name} had no raises")
    return out


def read_form(row: list[str], text: str) -> dict:
    get = lambda tag, inside=text: html.unescape((re.search(rf"<{tag}>\s*([^<]*?)\s*</{tag}>", inside) or [None, ""])[1])
    first = text.partition("<primaryIssuer>")[2].partition("</primaryIssuer>")[0]
    if not first or "<offeringData>" not in text:
        raise SourceError("Form D had an unknown layout")
    day = row[3]
    return {"id": row[4].rsplit("/", 1)[-1].removesuffix(".txt"), "date": f"{day[:4]}-{day[4:6]}-{day[6:8]}", "name": get("entityName", first),
            "cik": get("cik", first).lstrip("0"), "city": get("city", first).title(), "state": get("stateOrCountry", first),
            "industry": industry(get("industryGroupType")), "founded": money(get("value", first.partition("<yearOfInc>")[2])),
            "sold": money(get("totalAmountSold")), "offered": money(get("totalOfferingAmount")),
            "merger": get("isBusinessCombinationTransaction") == "true"}


def read_day(d: date, get=fetch, read=fetch_start, sleep=time.sleep) -> list[dict]:
    lines = [l.split("|") for l in get(f"{quarter(d)}/master.{d:%Y%m%d}.idx").decode("latin-1").splitlines()]
    rows = {l[4].rsplit("/", 1)[-1]: l for l in lines if len(l) == 5 and l[2] == "D"}
    out, lost = [], 0
    for r in rows.values():
        sleep(PAUSE)
        try:
            out.append(read_form(r, read(f"{BASE}/{r[4]}", 2_000_000).decode("utf-8", "replace")))
        except SourceError:
            lost += 1
    if lost > max(2, len(rows) * 0.03):
        raise SourceError(f"{lost} of {len(rows)} raises of {d} could not be read")
    return out


def quarters(today: date, n: int = 13) -> list[str]:
    y, q = today.year, (today.month - 1) // 3 + 1
    out = []
    for _ in range(n):
        q -= 1
        if q == 0:
            y, q = y - 1, 4
        out.append(f"{y}q{q}")
    return out[::-1]


def first_day(name: str) -> date:
    return date(int(name[:4]), int(name[5]) * 3 - 2, 1)


def collect(today: date, weeks, meta, get=fetch, read=fetch_start, sleep=time.sleep, clock=time.time) -> dict:
    """`weeks` maps a Monday to its raises. Returns how many are new and how many days are left."""
    if get is fetch and not contact():
        raise SourceError("SEC needs a contact address: add the secret CONTACT_EMAIL")
    began, state, new = clock(), meta["state"] if "state" in meta else {"quarters": [], "days": [], "daily_from": None}, 0

    def save(rows: list[dict]) -> int:
        groups: dict[str, list[dict]] = {}
        for r in rows:
            groups.setdefault(trends.monday(date.fromisoformat(r["date"])).isoformat(), []).append(r)
        added = 0
        for week, found in groups.items():
            old = {r["id"]: r for r in (weeks[week] if week in weeks else [])}
            fresh = {r["id"]: r for r in found if r["id"] not in old}
            if fresh:
                weeks[week] = list((old | fresh).values())
            added += len(fresh)
        return added

    if state["daily_from"] is None:
        for name in quarters(today):
            if name in state["quarters"]:
                continue
            sleep(PAUSE)
            rows = read_zip(name, get)
            if rows is None:
                break  # not published yet: read day by day from here
            new += save(rows)
            state["quarters"].append(name)
            meta["state"] = state
            print(f"{name}: {len(rows)} raises", flush=True)
        if not state["quarters"]:
            raise SourceError("SEC has none of the Form D files")
        # Filings after 5:30 pm on the last day of a quarter are left out of its file.
        after = first_day(state["quarters"][-1]) + timedelta(days=95)
        state["daily_from"] = (after.replace(day=1) - timedelta(days=4)).isoformat()
        meta["state"] = state
    start, days = date.fromisoformat(state["daily_from"]), []
    while start <= today:
        end = min(today, start + timedelta(days=80))
        days += listed_days(start, end, get)
        start = end + timedelta(days=1)
    todo = sorted(d for d in set(days) if d.isoformat() not in state["days"])
    done = 0
    for d in todo:
        if clock() - began > MINUTES * 60:
            break
        n = save(read_day(d, get, read, sleep))
        new, done = new + n, done + 1
        state["days"].append(d.isoformat())
        meta["state"] = state
        print(f"{d}: {n} raises", flush=True)
    return {"new": new, "left": len(todo) - done, "next": todo[done].isoformat() if done < len(todo) else None}


# ---- counting ------------------------------------------------------------

def is_company(r: dict) -> bool:
    return r["industry"] not in FINANCE and not r["merger"] and not VEHICLE.search(r["name"])


def statistics(weeks: dict[str, list[dict]], end: date) -> list[dict]:
    keys = sorted(weeks)[-trends.NEEDED:]
    groups: dict[str, dict[str, dict[str, float]]] = {}
    for k in keys:
        for r in weeks[k]:
            for g in (("All companies", r["industry"]) if is_company(r) else ("Funds, finance and real estate",)):
                box = groups.setdefault(g, {"count": {}, "dollars": {}})
                box["count"][k] = box["count"].get(k, 0) + 1
                box["dollars"][k] = box["dollars"].get(k, 0) + r["sold"]
    out = []
    for name, box in groups.items():
        out.append({"name": name, "weekly": [box["count"].get(k, 0) for k in keys],
                    "periods": {p: {"count": trends.compare(box["count"], s), "dollars": trends.compare(box["dollars"], s)} for p, s in trends.spans(end).items()}})
    return sorted(out, key=lambda r: -r["periods"]["year"]["count"]["now"])


def unusual(weeks: dict[str, list[dict]], today: date) -> list[dict]:
    """Raises that stand out against the same industry in the 52 weeks before."""
    out, since = [], (today - timedelta(days=SHOWN_DAYS)).isoformat()
    for week in sorted(k for k in weeks if k >= trends.monday(date.fromisoformat(since)).isoformat()):
        start = date.fromisoformat(week)
        past: dict[str, list[int]] = {}
        for i in range(1, 53):
            for r in weeks.get((start - timedelta(weeks=i)).isoformat(), []):
                if r["sold"] and is_company(r):
                    past.setdefault(r["industry"], []).append(r["sold"])
        for amounts in past.values():
            amounts.sort()
        for r in weeks[week]:
            if r["date"] < since or not r["sold"] or not is_company(r):
                continue
            amounts = past.get(r["industry"], [])
            if not amounts:
                continue
            usual, share = median(amounts), bisect_right(amounts, r["sold"] - 1) / len(amounts)
            big = sum(a >= 10_000_000 for a in amounts)
            why = []
            if r["sold"] >= 20_000_000 and r["sold"] >= 10 * usual and share >= 0.99:
                why.append("large")
            if r["founded"] >= int(r["date"][:4]) - 1 and r["sold"] >= 10_000_000 and share >= 0.95:
                why.append("young")
            if r["sold"] >= 10_000_000 and big <= 6:
                why.append("rare")
            if why:
                out.append(r | {"why": why, "usual": int(usual), "larger_than": round(share * 100, 1), "compared_with": len(amounts), "big_raises": big})
    return sorted(out, key=lambda r: -r["sold"])


# ---- what the company does -----------------------------------------------

def look_up(rows: list[dict], notes, model, limit: int = LOOKUPS_A_RUN, sleep=time.sleep) -> dict:
    """Searches the web once for each listed company. Links must be among the search results."""
    tries = lambda r: notes[r["id"] + " tries"] if r["id"] + " tries" in notes else 0
    todo = [r for r in rows if r["id"] not in notes and tries(r) < TRIES]
    count = {"searched": 0, "failed": 0, "left": max(0, len(todo) - limit), "errors": []}
    for r in todo[:limit]:
        facts = {"company": r["name"], "city": r["city"], "state": r["state"], "industry_on_form": r["industry"], "year_incorporated": r["founded"] or "more than five years ago",
                 "raised_dollars": r["sold"], "filed": r["date"]}
        try:
            question = json.dumps(facts, ensure_ascii=False)
            try:
                reply, found = model.search(load_prompt("company"), question)
            except Rejected as e:
                if "HTTP 429" not in str(e):
                    raise
                sleep(65)  # The limit is per minute, and pages found in a search count.
                reply, found = model.search(load_prompt("company"), question)
            a = json.loads(re.search(r"\{.*\}", reply.text, re.S)[0])
            links = [{"title": found[u][:120], "url": u} for u in dict.fromkeys(a.get("sources") or []) if u in found]
            known = a.get("found") is True and bool(links) and bool(str(a.get("does", "")).strip())
            notes[r["id"]] = {"found": True, "does": str(a["does"])[:240], "technology": str(a.get("technology", ""))[:80], "investors": str(a.get("investors", ""))[:160],
                              "sources": links[:3]} if known else {"found": False}
            count["searched"] += 1
        except BudgetExceeded:
            count["left"] += len(todo[:limit]) - count["searched"] - count["failed"]
            break
        except (ModelError, Rejected, ValueError, TypeError, KeyError) as e:
            count["errors"].append(f"{r['name']}: {type(e).__name__} {str(e)[:120]}")
            count["failed"] += 1
            notes[r["id"] + " tries"] = tries(r) + 1
    return count


def run(previous: dict | None, weeks, meta, notes, model=None, now: datetime | None = None, **sources) -> dict:
    now, previous = now or datetime.now(timezone.utc), previous or {}
    today, at = now.date(), now.isoformat(timespec="seconds")
    out = previous | {"run_at": at, "sources": {}, "collected": {"new": 0, "left": 0, "next": None}, "looked_up": {"searched": 0, "failed": 0, "left": 0}}
    try:
        out["collected"] = collect(today, weeks, meta, **sources)
    except SourceError as e:
        out["sources"]["raises"] = {"status": "source_error", "message": str(e)[:200],
                                    "checked_at": previous.get("sources", {}).get("raises", {}).get("checked_at")}
        return out
    out["sources"]["raises"] = {"status": "ok", "checked_at": at}
    # A week counts only when all its days are read. SEC lists a Friday by the weekend.
    end = trends.monday(today - timedelta(days=8))
    if out["collected"]["next"]:
        end = min(end, trends.monday(date.fromisoformat(out["collected"]["next"])) - timedelta(weeks=1))
    keys = trends.weeks_back(end, 0, trends.NEEDED)
    this_week = [k.isoformat() for i in range(8) if (k := end + timedelta(weeks=i)) <= today]
    data = {k: weeks[k] for k in keys + this_week if k in weeks}
    missing = [k for k in keys if k not in data]
    if missing:
        out["sources"]["raises"] = {"status": "source_error", "message": f"{len(missing)} weeks are missing, first {missing[-1]}", "checked_at": at}
        return out
    rows = unusual(data, today)
    if model:
        out["looked_up"] = look_up(rows, notes, model)
    out["through"] = (end + timedelta(days=6)).isoformat()
    out["industries"] = statistics({k: data[k] for k in keys}, end)
    out["highlights"] = [{k: r[k] for k in ("id", "date", "name", "city", "state", "industry", "founded", "sold", "offered", "why", "usual", "larger_than", "compared_with", "big_raises")}
                         | {"note": {k: v for k, v in notes[r["id"]].items() if k != "same"} if r["id"] in notes else None,
                            "url": f"{BASE}/edgar/data/{r['cik']}/{r['id'].replace('-', '')}/{r['id']}-index.htm"} for r in rows]
    return out
