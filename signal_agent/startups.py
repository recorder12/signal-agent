"""Startups: young private companies from three public lists, joined by code and put in order by signs that can be counted.

- SEC Form D: who told the SEC that it sold shares, how much and when.
- The Y Combinator directory: what a company does, in its own words.
- SBIR and STTR: research money from the US government, which takes no shares.
No model ranks a company. Research on the few at the top is in profile.py, and memos are in memo.py.
"""
from __future__ import annotations

import csv
import io
import json
import re
from bisect import bisect_left
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .companies import plain
from .funding import is_company
from .web import SourceError, fetch, fetch_start

YC = "https://yc-oss.github.io/api/companies/all.json"
SBIR = "https://data.www.sbir.gov/mod_awarddatapublic_no_abstract/award_data_no_abstract.csv"
SBIR_BYTES = 9_000_000      # newest awards come first: this reaches back about three years
CHOICES = Path(__file__).with_name("follow.json")
WEEKS = 104
YOUNG = 6                   # years since it was incorporated
SMALL, LARGE = 500_000, 40_000_000    # all money raised in two years: the range of Seed to Series A
YC_YEARS = 4
RECENT = 180                # days
KEEP_INDUSTRY = {"Other Technology", "Computers", "Telecommunications", "Biotechnology", "Pharmaceuticals", "Other Health Care", "Manufacturing", "Other Energy", "Energy Conservation",
                 "Environmental Services", "Electric Utilities", "Business Services", "Other"}
# Firms that sell shares to outside investors are nearly always corporations.
CORPORATION = re.compile(r"\b(inc|incorporated|corp|corporation|co|pbc)$", re.I)
SIGNS = {"new": "New raise", "again": "Raised more than once", "large": "Large for its industry", "yc": "Y Combinator", "grant": "US research grant", "patent": "Patent applications", "topic": "Works on a rising topic", "layer": "Named by a layer"}


# The SEC writes places outside the US as codes (sec.gov/edgar/searchedgar/edgarstatecodes.htm). A rare one is left out.
PLACES = {"A0": "Alberta", "A1": "British Columbia", "A2": "Manitoba", "A5": "Nova Scotia", "A6": "Ontario", "A8": "Quebec", "Z4": "Canada", "C3": "Australia", "C4": "Austria", "C9": "Belgium", "D0": "Bermuda", "D5": "Brazil", "D8": "British Virgin Islands", "E9": "Cayman Islands", "F3": "Chile",
          "F4": "China", "F5": "Taiwan", "F8": "Colombia", "G4": "Cyprus", "G7": "Denmark", "1H": "Estonia", "H9": "Finland", "I0": "France", "2M": "Germany", "J3": "Greece", "K3": "Hong Kong", "K7": "India", "K8": "Indonesia", "L2": "Ireland", "L3": "Israel", "L6": "Italy", "M0": "Japan", "M3": "Kenya", "M5": "South Korea",
          "1Q": "Lithuania", "N4": "Luxembourg", "N8": "Malaysia", "O5": "Mexico", "P7": "Netherlands", "Q2": "New Zealand", "Q5": "Nigeria", "Q8": "Norway", "R5": "Peru", "R6": "Philippines", "R9": "Poland", "S1": "Portugal", "T0": "Saudi Arabia", "U0": "Singapore", "T3": "South Africa", "U3": "Spain", "V7": "Sweden",
          "V8": "Switzerland", "W1": "Thailand", "W8": "Turkey", "2H": "Ukraine", "C0": "United Arab Emirates", "X0": "United Kingdom", "X3": "Uruguay", "Q1": "Vietnam"}


def area(state: str) -> str:
    return PLACES.get(state, "") if re.search(r"\d", state) else state


TECH = {"yc", "grant", "patent", "topic"}


# ---- the three lists ----------------------------------------------------

def from_raises(weeks: dict[str, list[dict]], today: date) -> dict[str, dict]:
    """{cik: firm}. A raise is the sum that the company told the SEC it had sold."""
    book: dict[str, dict] = {}
    for w in sorted(weeks):
        for r in weeks[w]:
            if not r["cik"] or r["industry"] not in KEEP_INDUSTRY or not is_company(r) or not CORPORATION.search(re.sub(r"[.,\s]+$", "", r["name"].replace(".", ""))):
                continue
            f = book.setdefault(r["cik"], {"cik": r["cik"], "founded": 0, "raises": []})
            f |= {"name": r["name"], "city": r["city"], "state": r["state"], "industry": r["industry"], "founded": r["founded"] or f["founded"]}
            if r["sold"]:
                f["raises"].append({"id": r["id"], "date": r["date"], "sold": r["sold"]})
    return {c: f for c, f in book.items() if f["founded"] >= today.year - YOUNG and SMALL <= sum(r["sold"] for r in f["raises"]) <= LARGE}


def year_of(batch: str) -> int:
    return int((re.search(r"20\d\d", batch or "") or ["0"])[0])


def read_yc(today: date, get=fetch) -> list[dict]:
    try:
        rows = json.loads(get(YC))
        out = [{"name": r["name"], "slug": r["slug"], "batch": r["batch"], "does": (r.get("one_liner") or "").strip(), "about": (r.get("long_description") or "").strip()[:900], "website": r.get("website") or "",
                "place": (r.get("all_locations") or "").split(";")[0], "team": r.get("team_size"), "url": f"https://www.ycombinator.com/companies/{r['slug']}"}
               for r in rows if r.get("status") == "Active" and not r.get("nonprofit") and year_of(r.get("batch")) >= today.year - YC_YEARS]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise SourceError("The Y Combinator list had an unknown layout") from e
    if len(out) < 100:
        raise SourceError("The Y Combinator list was nearly empty")
    return out


def read_sbir(get=fetch_start) -> dict[str, dict]:
    """{name|state: awards}. Names of researchers in the file are not kept."""
    text = get(SBIR, SBIR_BYTES).decode("utf-8-sig", "replace")
    out: dict[str, dict] = {}
    try:
        for r in list(csv.DictReader(io.StringIO(text)))[:-1]:  # the last line is cut
            day = r["Proposal Award Date"][:10] or f"{r['Award Year']}-01-01"
            g = out.setdefault(f"{plain(r['Company'])}|{r['State'].strip().upper()[:2]}", {"count": 0, "usd": 0, "last": "", "agency": "", "title": "", "website": ""})
            g["count"] += 1
            g["usd"] += int(float((r["Award Amount"] or "0").replace(",", "")))
            if day > g["last"]:
                g |= {"last": day, "agency": r["Agency"], "title": r["Award Title"][:160]}
            g["website"] = g["website"] or (r["Company Website"] or "").strip()
    except (KeyError, ValueError, TypeError, AttributeError, csv.Error) as e:
        raise SourceError("The SBIR file had an unknown layout") from e
    if len(out) < 500:
        raise SourceError("The SBIR file was nearly empty")
    return out


# ---- joining --------------------------------------------------------------

def _tidy(name: str) -> str:
    name = re.sub(r"\s*/[A-Za-z]{2,3}/?$", "", name).strip()
    short = re.sub(r"[,\s]+(inc|incorporated|corp|corporation|co|pbc)\.?$", "", name, flags=re.I).strip() or name
    return short.title() if short == short.upper() and len(short) > 5 else short


def join(raised: dict[str, dict], yc: list[dict], grants: dict[str, dict], patents: dict[str, int]) -> list[dict]:
    """One entry for each company. Two lists meet only if the name is the same and the place or the age fits too."""
    firms, by_name = [], {}
    for f in raised.values():
        f = f | {"legal": f["name"], "name": _tidy(f["name"]), "yc": None, "website": "", "does": "", "about": ""}
        firms.append(f)
        by_name.setdefault(plain(f["name"]), []).append(f)
    for y in yc:
        same = [f for f in by_name.get(plain(y["name"]), []) if f"{f['state']}," in y["place"] + "," or not y["place"]]
        extra = {"yc": {"batch": y["batch"], "url": y["url"], "team": y["team"]}, "website": y["website"], "does": y["does"][:200], "about": y["about"]}
        if len(same) == 1 and not same[0]["yc"]:
            same[0].update(extra | {"name": y["name"]})
        else:
            parts = [p.strip() for p in y["place"].split(",")]
            firms.append({"cik": "", "slug": y["url"].rsplit("/", 1)[1], "legal": "", "name": y["name"], "city": parts[0], "state": parts[1] if len(parts) > 2 else (parts[-1] if len(parts) > 1 else ""),
                          "industry": "", "founded": 0, "raises": []} | extra)
    for f in firms:
        f["grants"] = grants.get(f"{plain(f['legal'] or f['name'])}|{f['state']}")
        f["website"] = f["website"] or (f["grants"] or {}).get("website", "")
        key = plain(f["legal"] or f["name"])
        # Applicants give no usable place, so a short name proves nothing.
        f["patents"] = patents.get(key, 0) if len(key) >= 6 else 0
    return firms


def _words(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", text.lower()).strip() + " "


def themes(first: dict | None, spreading: dict | None, patented: dict | None, short: dict | None) -> list[dict]:
    """What the layers see rising now, as words that can be looked for in what a company says about itself."""
    out = []
    for r in ((((first or {}).get("papers") or {}).get("keywords") or {}).get("quarter") or {}).get("rising", []):
        out.append({"layer": 1, "name": r["name"], "phrase": r["phrase"], "page": "/layer-1"})
    for r in (((patented or {}).get("keywords") or {}).get("quarter") or {}).get("rising", []):
        out.append({"layer": 1, "name": r["name"], "phrase": r["phrase"], "page": "/layer-1/patents"})
    for t in (spreading or {}).get("topics", []):
        if t["stage"] in ("early", "spreading", "hot"):
            out.append({"layer": 2, "name": t["name"], "phrase": t["phrase"], "page": "/layer-2"})
    for b in (short or {}).get("bottlenecks", []):
        out.append({"layer": 4, "name": b["name"], "phrase": b["name"], "page": "/layer-4"})
    return [t | {"words": _words(t["phrase"])} for t in out if len(t["phrase"]) >= 4]


def match_topics(firms: list[dict], topics: list[dict], most: float = 0.02) -> None:
    """A topic that fits many companies says nothing about one, so it is left out."""
    texts = [(f, _words(f"{f['does']} {f['about']} {(f['grants'] or {}).get('title', '')}")) for f in firms if f["does"] or f["grants"]]
    for f in firms:
        f["topics"] = []
    for t in topics:
        hits = [f for f, text in texts if t["words"] in text or t["words"].rstrip() + "s " in text]
        if hits and len(hits) <= max(3, len(texts) * most):
            for f in hits:
                if t["name"] not in [x["name"] for x in f["topics"]]:
                    f["topics"].append({k: t[k] for k in ("layer", "name", "page")})


def rank(firms: list[dict], named: dict[str, list[int]], today: date) -> list[dict]:
    """The order: how many different signs, with one more for technology, then the newest raise. `named` holds the layers of the company search."""
    since, usual = (today - timedelta(days=RECENT)).isoformat(), {}
    for f in firms:
        if f["raises"]:
            usual.setdefault(f["industry"], []).append(max(r["sold"] for r in f["raises"]))
    for v in usual.values():
        v.sort()
    for f in firms:
        f["raises"].sort(key=lambda r: r["date"], reverse=True)
        f["raised"], f["last"] = sum(r["sold"] for r in f["raises"]), f["raises"][0]["date"] if f["raises"] else ""
        days, all_, best = [date.fromisoformat(r["date"]) for r in f["raises"]], usual.get(f["industry"], []), max((r["sold"] for r in f["raises"]), default=0)
        f["layers"] = sorted({n for n in named.get(plain(f["legal"] or f["name"]), named.get(plain(f["name"]), []))} | {t["layer"] for t in f["topics"]})
        on = {"new": f["last"] >= since, "again": bool(days) and (days[0] - days[-1]).days >= 60, "large": len(all_) >= 20 and bisect_left(all_, best) >= len(all_) * 0.9,
              "yc": bool(f["yc"]), "grant": bool(f["grants"]), "patent": f["patents"] >= 1, "topic": bool(f["topics"]), "layer": bool(named.get(plain(f["legal"] or f["name"])))}
        f["signs"] = [k for k in SIGNS if on[k]]
    # A raise alone can also be a sports league or a chain of clinics, so a sign of technology counts once more.
    return sorted(firms, key=lambda f: (len(f["signs"]) + bool(TECH & set(f["signs"])), f["last"] or f"{year_of((f['yc'] or {}).get('batch', ''))}-01-01", f["raised"], f["name"]), reverse=True)


def name_ids(firms: list[dict], known: dict[str, str]) -> dict[str, str]:
    """Every company keeps its address for good, also when a second list joins it later."""
    taken = set(known.values())
    for f in firms:
        keys = [k for k in (f["cik"] and f"cik:{f['cik']}", f["yc"] and f"yc:{f['yc']['url'].rsplit('/', 1)[1]}") if k]
        have = next((known[k] for k in keys if k in known), None)
        if not have:
            base = re.sub(r"[^a-z0-9]+", "-", f["name"].lower()).strip("-")[:50] or "company"
            have = base if base not in taken else f"{base}-{(f['cik'] or f['state'] or 'x').lower()}"
            n = 2
            while have in taken:
                have, n = f"{base}-{n}", n + 1
        f["id"] = have
        taken.add(have)
        known |= {k: known.get(k, have) for k in keys}
    return known


# ---- the owner's choices --------------------------------------------------

def choices() -> dict:
    return json.loads(CHOICES.read_text())


def change_follow(action: str, names: str) -> str:
    """Follow or stop following. A company that is in none of the lists may be given by its name, or as "Name | website"."""
    given = [n.strip()[:120] for n in names.split(",") if n.strip()]
    if action not in ("follow", "stop", "reset") or not given:
        raise ValueError("Choose follow, stop or reset, and give at least one company")
    if any(not re.search(r"[A-Za-z0-9]", n) or re.search(r"[<>{}\n]", n) for n in given):
        raise ValueError("A company name may only hold plain text")
    data, key = choices(), lambda n: plain(n.split("|")[0].replace("-", " "))
    for n in given:
        for part in ("follow", "stop"):
            data[part] = [x for x in data[part] if key(x) != key(n)]
        if action != "reset":
            data[action].append(n)
    CHOICES.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    return f"{action}: {len(given)}"


def find(firms: list[dict], name: str) -> dict | None:
    """The company with this address or this name. Two firms of one name need the address."""
    text = name.split("|")[0].strip()
    same = [f for f in firms if f["id"] == text.lower()] or [f for f in firms if plain(f["name"]) == plain(text) or f["legal"] and plain(f["legal"]) == plain(text)]
    return same[0] if same else None


def by_hand(name: str) -> dict:
    """A company that only the owner named."""
    text, _, site = (x.strip() for x in name.partition("|"))
    return {"id": re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50], "name": text, "legal": "", "cik": "", "city": "", "state": "", "industry": "", "founded": 0, "raises": [], "yc": None, "website": site, "does": "", "about": "",
            "grants": None, "patents": 0, "topics": [], "raised": 0, "last": "", "layers": [], "signs": []}


# ---- one run ----------------------------------------------------------------

def collect(previous: dict, weeks, cache, patent_counts: dict[str, int], named: dict[str, list[int]], topics: list[dict], listed: set[int], hidden: set[str], today: date, get=fetch, start=fetch_start) -> tuple[list[dict], dict]:
    """All companies in order, and the state of every list. A list that is down keeps its last good copy."""
    at, state = datetime.now(timezone.utc).isoformat(timespec="seconds"), {}

    def keep(name: str, days: int, job):
        old = cache[name] if name in cache else None
        if old and (today - date.fromisoformat(old["at"])).days < days:
            state[name] = {"status": "ok", "checked_at": old["checked_at"]}
            return old["rows"]
        try:
            rows = job()
        except SourceError as e:
            state[name] = {"status": "source_error", "message": str(e)[:200], "checked_at": (old or {}).get("checked_at")}
            return old["rows"] if old else None
        cache[name] = {"at": today.isoformat(), "checked_at": at, "rows": rows}
        state[name] = {"status": "ok", "checked_at": at}
        return rows
    yc, grants = keep("yc", 1, lambda: read_yc(today, get)) or [], keep("sbir", 7, lambda: read_sbir(start)) or {}
    raised = from_raises(weeks, today)
    state["raises"] = {"status": "ok", "checked_at": at} if len(raised) >= 100 else {"status": "source_error", "message": "Fewer than 100 young companies in the stored raises", "checked_at": None}
    firms = [f for f in join(raised, yc, grants, patent_counts) if not (f["cik"] and int(f["cik"]) in listed) and plain(f["name"]) not in hidden]
    match_topics(firms, topics)
    firms = rank(firms, named, today)
    cache["ids"] = name_ids(firms, cache["ids"] if "ids" in cache else {})
    return firms, state


def row(f: dict, profile: dict | None, followed: dict | None) -> dict:
    """The short form for the search page. Empty fields are left out, because there are thousands of rows."""
    out = {"id": f["id"], "name": f["name"], "does": (profile or {}).get("does") or f["does"], "place": ", ".join(x for x in (f["city"], area(f["state"])) if x), "founded": f["founded"] or None, "raised": f["raised"], "last": f["last"],
           "cik": f["cik"], "raises": [[r["date"], r["sold"], r["id"]] for r in f["raises"][:4]], "batch": (f["yc"] or {}).get("batch"), "yc": (f["yc"] or {}).get("url"),
           "site": (profile or {}).get("website") or f["website"], "grants": f["grants"] and {k: f["grants"][k] for k in ("count", "usd", "last", "agency")}, "patents": f["patents"], "topics": f["topics"][:3], "layers": f["layers"], "signs": f["signs"],
           "stage": ((profile or {}).get("stage") or {}).get("name"), "page": bool(profile), "followed": bool(followed)}
    return {k: v for k, v in out.items() if v not in (None, "", 0, [], False)}


def count(rows: list[dict]) -> dict:
    return {"companies": len(rows), "raised": sum(bool(r.get("raises")) for r in rows), "yc": sum(bool(r.get("batch")) for r in rows), "grants": sum(bool(r.get("grants")) for r in rows),
            "signs": dict(Counter(s for r in rows for s in r.get("signs", [])))}
