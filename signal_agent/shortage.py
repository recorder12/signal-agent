"""Layer 4: what is running short, and what may run short next.

Three places are read apart from each other, and each counts the same: official numbers (prices, unfilled orders, how full
factories are), companies in their SEC filings, and news and expert reports. One place is enough to be listed, and the site
shows how many of the three agree. There is no list of products: all are measured, and what stands out is shown.
"""
from __future__ import annotations

import hashlib
import html
import io
import json
import re
import time
import urllib.parse
import zipfile
from datetime import date, datetime, timedelta, timezone

from .budget import BudgetExceeded
from .crosscheck import Candidate, load_prompt, quote_exists
from .models import ModelError, Rejected
from .web import SourceError, contact, fetch

BLS = "https://download.bls.gov/pub/time.series/wp/"
M3 = "https://www.census.gov/econ_getzippedfile/?programCode=M3"
G17 = "https://www.federalreserve.gov/releases/g17/ipdisk/utl_sa.txt"
SEC = "https://efts.sec.gov/LATEST/search-index"

YEARS = 10
TOP = 0.95            # higher than 95% of its own last ten years
PRICE_YEAR = 10.0     # percent in a year, and
PRICE_OVER = 5.0      # points more than all commodities together
PRICE_START = 5.0     # percent in three months, for a rise that has just begun
SHOWN_NUMBERS, SHOWN_STARTS, SHOWN = 40, 12, 30
AGREE = 2             # companies, or web sites, before their word counts
DAYS = 100            # one round of quarterly reports
PHRASES = ("supply shortage", "in short supply", "supply constraints", "supply constrained", "capacity constrained", "longer lead times", "extended lead times",
           "sold out", "on allocation", "demand exceeds supply", "demand exceeded supply", "demand exceeds our capacity", "unable to meet demand", "component shortages")
PER_PHRASE, READ_A_RUN, JUDGED_A_RUN, BATCH = 300, 500, 600, 6
NEWS_DAYS, SEARCHED_AGAIN = 45, 7
# Where to look, not what to find, so that one loud subject does not fill the whole list.
AREAS = ("raw materials, metals and chemicals", "electronics, chips and computing equipment", "electricity, fuel and the power grid",
         "medicines, medical supplies and food", "machines, vehicles, transport and building materials", "skilled workers and services")
LOOKED_UP, LOOKUPS_A_WEEK, LOOKUP_DAYS = 10, 14, 28
# Sums of other groups, which would hide where the trouble is.
SUMS = {"MTM", "MXT", "MXD", "MTU", "MDM", "MNM", "TCG", "NDE", "NXA", "DEF", "COG", "CDG", "CNG", "DXT", "DXD", "ODG", "CMS", "ITI"}
GROUPS = {f"{i:02d}" for i in range(1, 16)} | {"30", "31"}  # goods, and transport services


# ---- official numbers ------------------------------------------------------

def rank(values: list[float]) -> float:
    """The share of earlier values that the last one beats."""
    return sum(v < values[-1] for v in values[:-1]) / max(1, len(values) - 1)


def change(v: list[float], n: int, back: int = 0) -> float:
    end = len(v) - 1 - back
    return (v[end] / v[end - n] - 1) * 100


def way(v: list[float]) -> str:
    """Three months against the three before."""
    now, before = change(v, 3), change(v, 3, 3)
    return "easing" if now <= 0 else "worse" if now > before else "steady"


def months(rows: dict[str, float], last: str) -> list[float]:
    """An unbroken row that ends in `last`, oldest first."""
    y, m, out = int(last[:4]), int(last[5:]), []
    while f"{y}-{m:02d}" in rows and len(out) < YEARS * 12 + 13:
        out.append(rows[f"{y}-{m:02d}"])
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[::-1]


def prices(get=fetch) -> tuple[list[dict], list[dict], dict]:
    """(what is unusually dear, what has just begun to rise, facts). Government producer prices for every product it follows."""
    items = {}
    for line in get(BLS + "wp.item").decode("utf-8", "replace").splitlines()[1:]:
        p = [x.strip() for x in line.split("\t")]
        if len(p) >= 3:
            items[p[0] + p[1].replace("-", "")] = p[2]
    data: dict[str, dict[str, float]] = {}
    first = str(date.today().year - YEARS - 2)
    for line in get(BLS + "wp.data.0.Current").decode("latin-1").splitlines()[1:]:
        p = line.split("\t")
        code = p[0].strip()
        # WPU: not adjusted for the season. A year is compared with a year, so the season does not matter.
        if not code.startswith("WPU") or p[1] < first or not p[2].startswith("M") or p[2] == "M13" or not (code[3:5] in GROUPS or code == "WPU00000000"):
            continue
        try:
            data.setdefault(code, {})[f"{p[1]}-{p[2][1:]}"] = float(p[3])
        except ValueError:
            continue  # "-" stands for a month without a price
    if "WPU00000000" not in data or len(data) < 500:
        raise SourceError("The price file had an unknown layout")
    last = max(data["WPU00000000"])
    everything = change(months(data["WPU00000000"], last), 12)
    dear, starts, seen = [], [], 0
    for code, rows in data.items():
        v, name = months(rows, last), items.get(code[3:])
        if code == "WPU00000000" or not name or len(v) < 73 or min(v) <= 0:
            continue
        seen += 1
        year, quarter = [change(v, 12, b) for b in range(len(v) - 13, -1, -1)], [change(v, 3, b) for b in range(len(v) - 4, -1, -1)]
        row = {"series": code, "name": name, "year": round(year[-1], 1), "quarter": round(quarter[-1], 1), "beats": round(rank(year) * 100), "way": way(v), "line": [round(x, 1) for x in v[-37:]]}
        if year[-1] >= PRICE_YEAR and year[-1] >= everything + PRICE_OVER and rank(year) >= TOP:
            dear.append(row)
        elif quarter[-1] >= PRICE_START and rank(quarter) >= TOP and quarter[-1] > change(v, 3, 3):
            starts.append(row | {"beats": round(rank(quarter) * 100)})
    return family(dear, "year"), family(starts, "quarter"), {"month": last, "followed": seen, "all_prices_year": round(everything, 1)}


def family(rows: list[dict], by: str) -> list[dict]:
    """"Metals", "copper" and "copper wire" rise together. The most special product that explains the rise is kept, once."""
    out: list[dict] = []
    for r in sorted(rows, key=lambda r: (-r["beats"], -r[by])):
        if not any(r["series"].startswith(k["series"]) or k["series"].startswith(r["series"]) for k in out):
            out.append(r)
    return out


def orders(get=fetch) -> tuple[list[dict], dict]:
    """Industries with more unfilled orders than usual: how many months of work are waiting."""
    try:
        z = zipfile.ZipFile(io.BytesIO(get(M3)))
        text = z.read(next(n for n in z.namelist() if n.endswith(".csv"))).decode("latin-1").splitlines()
    except (zipfile.BadZipFile, StopIteration, KeyError) as e:
        raise SourceError("The orders file had an unknown layout") from e
    import csv
    part, names, kinds, when, data = "", {}, {}, {}, {}
    for r in csv.reader(text):
        if len(r) == 1:
            part = r[0].strip()
        elif not r or not r[0].isdigit():
            continue
        elif part == "CATEGORIES":
            names[r[0]] = (r[1], r[2])
        elif part == "DATA TYPES":
            kinds[r[0]] = r[1]
        elif part == "TIME PERIODS":
            when[r[0]] = datetime.strptime(r[1], "%b-%Y").strftime("%Y-%m")
        elif part == "DATA" and kinds.get(r[2]) in ("UO", "VS") and r[4] == "1":
            try:
                data.setdefault((names[r[1]][0], kinds[r[2]]), {})[when[r[0]]] = float(r[5])
            except (ValueError, KeyError):
                continue
    title = {code: name for code, name in names.values()}
    if ("MDM", "UO") not in data:
        raise SourceError("The orders file had an unknown layout")
    last, out, seen = max(data[("MDM", "UO")]), [], 0
    for code, name in title.items():
        waiting, sent = months(data.get((code, "UO"), {}), last), months(data.get((code, "VS"), {}), last)
        n = min(len(waiting), len(sent))
        if code in SUMS or n < 73 or min(sent[-n:]) <= 0:
            continue
        seen += 1
        ratio = [a / b for a, b in zip(waiting[-n:], sent[-n:])]
        smooth = [sum(ratio[i - 2:i + 1]) / 3 for i in range(2, n)]
        if smooth[-1] >= 1 and rank(smooth) >= TOP and change(smooth, 12) >= 5:
            out.append({"series": code, "name": name, "months": round(ratio[-1], 2), "year": round(change(smooth, 12), 1), "beats": round(rank(smooth) * 100),
                        "way": way(smooth), "line": [round(x, 2) for x in smooth[-37:]]})
    return sorted(out, key=lambda r: -r["year"]), {"month": last, "followed": seen}


def factories(get=fetch) -> tuple[list[dict], dict]:
    """Industries whose factories run fuller than usual."""
    text, names, data = get(G17).decode("latin-1"), {}, {}
    for line in text.splitlines():
        m = re.fullmatch(r'\s*"([A-Z0-9.]+): (.+)"\s*', line)
        if m:
            names[m[1]] = m[2]
            continue
        m = re.fullmatch(r'\s*"([A-Z0-9.]+)"\s+(\d{4})((?:\s+[\d.]+)+)\s*', line)
        if m:
            data.setdefault(m[1], {}).update({f"{m[2]}-{i:02d}": float(x) for i, x in enumerate(m[3].split(), 1)})
    if "B50001" not in data:
        raise SourceError("The factory file had an unknown layout")
    last, out, seen = max(data["B50001"]), [], 0
    for code, rows in data.items():
        v = months(rows, last)
        # Codes with G are single industries. The others are sums.
        if not code.startswith("G") or len(v) < 73:
            continue
        seen += 1
        smooth = [sum(v[i - 2:i + 1]) / 3 for i in range(2, len(v))]
        if smooth[-1] >= 80 and rank(smooth) >= TOP and smooth[-1] - smooth[-13] >= 2:
            out.append({"series": code, "name": re.sub(r"\s*\(?NAICS.*$", "", names.get(code, code)).strip(" ;,"), "full": round(v[-1], 1), "year": round(smooth[-1] - smooth[-13], 1),
                        "beats": round(rank(smooth) * 100), "way": way(smooth), "line": [round(x, 1) for x in smooth[-37:]]})
    return sorted(out, key=lambda r: -r["year"]), {"month": last, "followed": seen}


# ---- companies -------------------------------------------------------------

def hits(phrase: str, span: tuple[date, date], get=fetch, sleep=time.sleep) -> list[dict]:
    """Every filing with these words, up to PER_PHRASE."""
    out: list[dict] = []
    for start in range(0, PER_PHRASE, 100):
        url = f"{SEC}?" + urllib.parse.urlencode({"q": f'"{phrase}"', "forms": "10-K,10-Q,8-K", "dateRange": "custom", "startdt": span[0].isoformat(), "enddt": span[1].isoformat(), "from": start})
        for attempt in range(4):
            sleep(0.3 if not attempt else 4 * 2 ** attempt)
            try:
                found = json.loads(get(url))["hits"]
                break
            except SourceError:
                if attempt == 3:
                    raise
            except (ValueError, KeyError, TypeError) as e:
                raise SourceError("SEC search had an unknown layout") from e
        for h in found["hits"]:
            s, (number, _, name) = h.get("_source", {}), h.get("_id", "").partition(":")
            shown = (s.get("display_names") or [""])[0]
            ticker = re.search(r"\(([A-Z0-9.\-]+(?:, [A-Z0-9.\-]+)*)\)\s*\(CIK", shown)
            if number and name.lower().endswith((".htm", ".html", ".txt")) and s.get("ciks"):
                out.append({"id": f"{number}:{name}", "company": re.sub(r"\s*\([^()]*\)", "", shown).strip(), "ticker": ticker[1].split(",")[0] if ticker else "", "cik": s["ciks"][0], "form": s.get("form", ""),
                            "date": s.get("file_date", ""), "url": f"https://www.sec.gov/Archives/edgar/data/{int(s['ciks'][0])}/{number.replace('-', '')}/{name}"})
        if len(found["hits"]) < 100 or start + 100 >= found["total"]["value"]:
            break
    return out


def passages(raw: str, width: int = 300, most: int = 3) -> list[str]:
    text = re.sub(r"(?is)<(script|style|ix:header).*?</\1>", " ", raw)
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))
    words = re.compile("|".join(r"[\s\-]+".join(map(re.escape, p.split())) for p in PHRASES), re.I)
    out, end = [], -1
    for m in words.finditer(text):
        if m.start() < end:
            continue
        end = m.end() + width
        out.append(text[max(0, m.start() - width):end].strip())
    # Warnings about what could happen come late in a report. What did happen has numbers and past tense, but only a reader can tell.
    return sorted(out, key=lambda p: bool(re.search(r"\b(could|may|might)\b", p)))[:most]


def collect(today: date, box, get=fetch, sleep=time.sleep) -> dict:
    """Reads each filing once. `box` keeps its passages and, later, what the models said."""
    if get is fetch and not contact():
        raise SourceError("SEC needs a contact address: add the secret CONTACT_EMAIL")
    listed: dict[str, dict] = {}
    for p in PHRASES:
        listed.update({h["id"]: h for h in hits(p, (today - timedelta(days=DAYS), today), get, sleep)})
    known = set(box["index"]) if "index" in box else set()
    todo, lost = [h for k, h in listed.items() if k not in known], 0
    for h in sorted(todo, key=lambda h: h["date"], reverse=True)[:READ_A_RUN]:
        sleep(0.15)
        try:
            found = passages(get(h["url"]).decode("utf-8", "replace"))
        except SourceError:
            lost += 1
            continue
        box[f"filing:{h['id']}"] = h | {"passages": found}
        known.add(h["id"])
    box["index"] = sorted(known & set(listed))
    return {"found": len(listed), "read": len(box["index"]), "left": len(listed) - len(box["index"]), "unread": lost}


def _json(text: str) -> dict:
    return json.loads(re.search(r"\{.*\}", text, re.S)[0])


def ask(model, rows: list[dict], rules: str) -> dict[str, dict]:
    """What one model reads in a few filings. A quote that is not in the filing is refused."""
    body = json.dumps([{"id": i, "company": r["company"], "filed": r["date"], "passages": r["passages"]} for i, r in enumerate(rows, 1)], ensure_ascii=False)
    out = {}
    try:
        answers = _json(model.ask(rules, f"<filings>\n{body}\n</filings>", 8192).text)["rows"]
        for a in answers:
            # Short numbers, because long filing numbers are easily copied wrong.
            n = int(a["id"]) if str(a.get("id", "")).isdigit() else 0
            if not 1 <= n <= len(rows):
                continue
            r = rows[n - 1]
            good = (a.get("short_now") is True and str(a.get("item", "")).strip() and a.get("side") in ("buyer", "seller")
                    and quote_exists(str(a.get("quote", "")), Candidate("", "", [{"kind": "filing", "text": p} for p in r["passages"]])))
            out[r["id"]] = {"short": True, "item": str(a["item"]).strip()[:60], "side": a["side"], "way": a.get("way") if a.get("way") in ("worse", "steady", "easing") else "steady",
                            "quote": str(a["quote"])[:400]} if good else {"short": False}
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise ModelError("Shortage reply was not valid JSON") from e
    return out


def ask_all(model, rows: list[dict], rules: str) -> dict[str, dict]:
    """An answer that cannot be read is often one that was too long, so the filings are asked about again in halves."""
    try:
        out = ask(model, rows, rules)
        missing = [r for r in rows if r["id"] not in out]
        return out | (ask_all(model, missing, rules) if missing and out else {})
    except Rejected:
        raise
    except ModelError as e:
        if len(rows) == 1:
            print(f"Not judged: {rows[0]['company']}: {str(e)[:120]}", flush=True)
            return {}
        half = len(rows) // 2
        return ask_all(model, rows[:half], rules) | ask_all(model, rows[half:], rules)


def judge(box, first, second) -> dict:
    """Gemini reads all. Claude reads what Gemini would show, without seeing its answer. Both must see a shortage now."""
    rules = load_prompt("shortage_filing")
    mark, count = hashlib.sha256(rules.encode()).hexdigest()[:8], {"read": 0, "short": 0, "failed": 0}
    saved = box["judged"] if "judged" in box else {}
    saved = saved["rows"] if saved.get("rule") == mark else {}
    listed = set(box["index"]) if "index" in box else set()
    saved = {k: v for k, v in saved.items() if k in listed}
    todo = [box[f"filing:{k}"] for k in sorted(listed - set(saved))[:JUDGED_A_RUN]]
    for r in [r for r in todo if not r["passages"]]:
        saved[r["id"]] = None
    todo = [r for r in todo if r["passages"]]
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        try:
            a = ask_all(first, batch, rules)
            maybe = [r for r in batch if a.get(r["id"], {}).get("short")]
            b = ask_all(second, maybe, rules) if maybe else {}
        except BudgetExceeded:
            count["failed"] += len(todo) - i
            break
        except ModelError as e:
            print(f"Not judged: {str(e)[:120]}", flush=True)
            count["failed"] += len(batch)
            continue
        for r in batch:
            x, y = a.get(r["id"]), b.get(r["id"])
            if x is None or x["short"] and y is None:
                count["failed"] += 1
                continue
            both = x["short"] and y["short"]
            saved[r["id"]] = {k: r[k] for k in ("company", "ticker", "cik", "form", "date", "url")} | {k: x[k] for k in ("item", "side", "way", "quote")} if both else None
            count["read"] += 1
            count["short"] += both
    box["judged"] = {"rule": mark, "rows": saved}
    return count


# ---- news and expert reports -----------------------------------------------

def search(model, rules: str, question: str, searches: int, sleep=time.sleep) -> tuple[dict, dict[str, str]]:
    try:
        reply, found = model.search(rules, question, searches, 3000)
    except Rejected as e:
        if "HTTP 429" not in str(e):
            raise
        sleep(65)  # The limit is per minute, and pages found in a search count.
        reply, found = model.search(rules, question, searches, 3000)
    return _json(reply.text), found


def site(url: str) -> str:
    return ".".join(urllib.parse.urlsplit(url).netloc.lower().split(".")[-2:])


def news(box, model, today: date, sleep=time.sleep) -> dict:
    """Once a week, one search for each area. Only pages that the search really returned are kept."""
    old = box["news"] if "news" in box else {"at": "", "rows": [], "failed": []}
    todo = AREAS if not old["at"] or (today - date.fromisoformat(old["at"])).days >= SEARCHED_AGAIN else tuple(old["failed"])
    if model is None or not todo:
        return old
    since, rows, failed = (today - timedelta(days=NEWS_DAYS)).isoformat(), [] if todo == AREAS else list(old["rows"]), []
    for area in todo:
        try:
            answer, found = search(model, load_prompt("shortage_news"), json.dumps({"area": area, "today": today.isoformat(), "not_older_than": since}), 4, sleep)
            for a in answer.get("rows") or []:
                if a.get("source") in found and str(a.get("item", "")).strip() and str(a.get("date", "")) >= since and str(a["date"]) <= today.isoformat():
                    rows.append({"item": str(a["item"]).strip()[:60], "says": str(a.get("says", ""))[:200], "way": a.get("way") if a.get("way") in ("worse", "steady", "easing") else "steady",
                                 "kind": a.get("kind") if a.get("kind") in ("news", "expert", "government") else "news", "date": a["date"], "title": found[a["source"]][:140], "url": a["source"]})
        except (ModelError, BudgetExceeded, ValueError, TypeError, KeyError, AttributeError) as e:
            print(f"News about {area}: {type(e).__name__} {str(e)[:120]}", flush=True)
            failed.append(area)
    if len(failed) == len(AREAS):
        return old | {"failed": list(AREAS)}
    box["news"] = new = {"at": today.isoformat() if todo == AREAS else old["at"], "rows": rows, "failed": failed}
    return new


# ---- one product, all places -----------------------------------------------

def _rows(text: str) -> list[dict]:
    """The rows of an answer. If one comma is wrong or the end is missing, the rows that can be read are kept."""
    try:
        return _json(text)["rows"]
    except (ValueError, KeyError, TypeError):
        out = []
        for m in re.finditer(r"\{[^{}]*\"facts\"[^{}]*\}", text):
            try:
                out.append(json.loads(m[0]))
            except ValueError:
                continue
        return out


def join(facts: list[dict], names: list[str], model, cache) -> tuple[list[dict], str]:
    """Different words for one product become one row. The model only sorts: it cannot add a fact or drop one unseen.

    What it sorted before is remembered. So a bad answer cannot tear the list apart, and only new words are left alone.
    """
    rules, body = load_prompt("shortage_join"), json.dumps({"earlier_names": names, "facts": [{"n": i, "where": f["where"], "item": f["item"], "note": f.get("note", "")} for i, f in enumerate(facts)]}, ensure_ascii=False)
    key, known = "join:" + hashlib.sha256((rules + body).encode()).hexdigest()[:24], dict(cache["sorted"]) if "sorted" in cache else {}
    rows, why = cache[key] if key in cache else [], ""
    for _ in range(0 if rows or not facts else 2):
        try:
            if model is None:
                raise ModelError("no model is configured")
            rows = [r for r in _rows(model.ask(rules, f"<facts>\n{body}\n</facts>", 12_000).text) if isinstance(r, dict) and isinstance(r.get("facts"), list)]
            if sum(len(r["facts"]) for r in rows) >= 0.8 * len(facts):
                cache[key] = rows
                break
            why = "the answer was not complete"
        except BudgetExceeded:
            why = "the month's limit was reached"
            break
        except ModelError as e:
            why = str(e)[:80]
    used, out = set(), []
    for r in rows:
        mine = [n for n in dict.fromkeys(r["facts"]) if isinstance(n, int) and 0 <= n < len(facts) and n not in used]
        used |= set(mine)
        if mine and str(r.get("name", "")).strip() and r.get("specific") is not False:
            out.append({"name": short_name(str(r["name"])), "plain": str(r.get("plain", ""))[:140], "facts": mine})
            known |= {f"{facts[n]['where']}:{facts[n]['item'].lower()}": [out[-1]["name"], out[-1]["plain"]] for n in mine}
    if rows:
        cache["sorted"] = known
    by = {g["name"]: g for g in out}
    for i, f in enumerate(facts):
        if i in used:
            continue
        name, plain = known.get(f"{f['where']}:{f['item'].lower()}", (f["item"], ""))
        if name not in by:
            by[name] = {"name": name, "plain": plain, "facts": []}
            out.append(by[name])
        by[name]["facts"].append(i)
    return out, f"New names were not joined this time ({why})." if why and key not in cache and facts else ""


def first_name(company: str) -> str:
    words = re.findall(r"[a-z0-9]+", company.lower())
    common = {"the", "american", "general", "first", "united", "national", "advanced", "applied", "global", "us", "new", "international"}
    return " ".join(words[:2] if words and (words[0] in common or len(words[0]) < 4) else words[:1])


def short_name(text: str, limit: int = 60) -> str:
    """Never cut in the middle of a word."""
    text = " ".join(text.split())
    return text if len(text) <= limit else re.sub(r"(?:[\s,;:&(-]+(?:and|or|of|for|the|including|all)?)+$", "", text[:limit + 1].rsplit(" ", 1)[0])


def put_together(groups: list[dict], facts: list[dict]) -> list[dict]:
    out = []
    for g in groups:
        mine = [facts[i] for i in g["facts"]]
        numbers = [f["row"] | {"kind": f["kind"]} for f in mine if f["where"] == "numbers"]
        spoke = sorted((f["row"] for f in mine if f["where"] == "companies"), key=lambda r: r["date"])
        # A company and its own bank or branch are one voice: "Deere & Co" and "Deere John Capital Corp".
        companies = list({first_name(r["company"]): r for r in {r["cik"]: r for r in spoke}.values()}.values())[::-1]
        reports = list({site(f["row"]["url"]): f["row"] for f in sorted((f for f in mine if f["where"] == "news"), key=lambda f: f["row"]["date"])}.values())[::-1]
        places = [n for n, yes in (("numbers", bool(numbers)), ("companies", len(companies) >= AGREE), ("news", len(reports) >= AGREE)) if yes]
        if not places:
            continue
        votes = [numbers[0]["way"]] if numbers else []
        for rows in (companies, reports):
            if rows:
                worse, easing = sum(r["way"] == "worse" for r in rows), sum(r["way"] == "easing" for r in rows)
                # Most texts do not say where it is going. One voice alone is not a direction, and those that say nothing do not vote.
                votes.append("worse" if worse >= 2 and worse > easing else "easing" if easing >= 2 and easing > worse else "steady")
        up, down = votes.count("worse"), votes.count("easing")
        voices = [r["way"] for r in (*numbers, *companies, *reports)]
        # An official name that was cut off once is written again from the full one.
        name = next((r["name"] for r in numbers if r["name"].startswith(g["name"])), g["name"])
        out.append({"name": short_name(name), "plain": g["plain"], "voices": {w: voices.count(w) for w in ("worse", "steady", "easing")}, "places": places, "way": "worse" if up > down else "easing" if down > up else "steady" if not up else "mixed",
                    "numbers": numbers[:6], "companies": companies, "news": reports[:8]})
    strength = lambda b: (len(b["places"]), len(b["companies"]) + len(b["news"]), max([n["beats"] for n in b["numbers"]], default=0), max([n["year"] for n in b["numbers"]], default=0))
    return sorted(out, key=strength, reverse=True)


def look_up(rows: list[dict], box, model, today: date, sleep=time.sleep) -> dict:
    """Why it is short, who supplies it, and what may run short next. The web is searched, and every claim needs a page that was found."""
    week, count = f"{today.isocalendar()[0]}-{today.isocalendar()[1]}", {"searched": 0, "failed": 0}
    spent = box["lookups"] if "lookups" in box else {}
    done = spent.get("n", 0) if spent.get("week") == week else 0
    for r in rows:
        r["note"] = None
    # A price alone does not prove a shortage, so nobody is asked why there is one.
    for r in [r for r in rows if r["places"] != ["numbers"]][:LOOKED_UP]:
        key = "why:" + re.sub(r"[^a-z0-9]+", " ", r["name"].lower()).strip()
        note = box[key] if key in box else None
        if model and (note is None or (today - date.fromisoformat(note["at"])).days >= LOOKUP_DAYS) and done < LOOKUPS_A_WEEK:
            done += 1
            try:
                known = {"product": r["name"], "what_it_is": r["plain"], "today": today.isoformat(), "companies_that_said_so": [f"{c['company']} ({c['side']}): {c['item']}" for c in r["companies"][:8]],
                         "reports": [n["title"] for n in r["news"][:5]]}
                a, found = search(model, load_prompt("shortage_why"), json.dumps(known, ensure_ascii=False), 4, sleep)
                link = lambda x: {"title": found[x["source"]][:140], "url": x["source"]} if x.get("source") in found else None
                note = {"at": today.isoformat(), "why": str(a.get("why", ""))[:300] if link(a) else "", "source": link(a),
                        "suppliers": [{"company": str(s["company"])[:60], "ticker": str(s["ticker"])[:20], "does": str(s.get("does", ""))[:120], "source": link(s)} for s in a.get("suppliers") or [] if link(s) and s.get("company") and s.get("ticker")][:6],
                        "next": [{"item": str(n["item"])[:60], "because": str(n.get("because", ""))[:200], "source": link(n)} for n in a.get("next") or [] if link(n) and n.get("item")][:3]}
                box[key] = note
                count["searched"] += 1
            except BudgetExceeded:
                break
            except (ModelError, Rejected, ValueError, TypeError, KeyError, AttributeError) as e:
                print(f"{r['name']} could not be looked up: {type(e).__name__} {str(e)[:120]}", flush=True)
                count["failed"] += 1
        r["note"] = note
    box["lookups"] = {"week": week, "n": done}
    return count


def solvers(rows: list[dict], known: list[dict], first, second, cache) -> str:
    """Startups and technologies of Layer 1 that could ease a shortage. Both models must say so, and neither can add a name."""
    for r in rows:
        r["solvers"] = []
    if not rows or not known:
        return ""
    rules = load_prompt("shortage_solve")
    body = json.dumps({"shortages": [{"n": i, "name": r["name"], "what": r["plain"]} for i, r in enumerate(rows)], "candidates": [{"n": i, "name": k["name"], "what": k["what"]} for i, k in enumerate(known)]}, ensure_ascii=False)
    pairs = []
    try:
        for who, model in (("a", first), ("b", second)):
            key = f"solve:{who}:" + hashlib.sha256((rules + body).encode()).hexdigest()[:24]
            if key not in cache:
                if model is None:
                    raise ModelError("no model is configured")
                cache[key] = _json(model.ask(rules, f"<lists>\n{body}\n</lists>", 6000).text)["rows"]
            pairs.append({(p.get("shortage"), p.get("candidate")): str(p.get("how", ""))[:160] for p in cache[key]})
    except (ModelError, BudgetExceeded, ValueError, KeyError, TypeError, AttributeError) as e:
        return f"Startups and technologies were not matched ({type(e).__name__})."
    for (s, k), how in pairs[0].items():
        if (s, k) in pairs[1] and isinstance(s, int) and isinstance(k, int) and 0 <= s < len(rows) and 0 <= k < len(known):
            rows[s]["solvers"].append(known[k] | {"how": how})
    return ""


def from_layer_1(papers: dict | None, raised: dict | None, patented: dict | None) -> list[dict]:
    """Names that Layer 1 already shows, with where to read more."""
    out = [{"kind": "startup", "name": h["name"], "what": h["note"]["does"], "href": "/layer-1/funding", "url": h["note"]["sources"][0]["url"]}
           for h in (raised or {}).get("highlights", []) if h.get("note") and h["note"].get("found") and h["note"].get("sources")]
    for kind, data, href in (("patents", (patented or {}).get("keywords"), "/layer-1/patents"), ("papers", ((papers or {}).get("papers") or {}).get("keywords"), "/layer-1")):
        seen = set()
        for span in ("year", "quarter", "month"):
            for r in ((data or {}).get(span) or {}).get("rising", []):
                if r["name"] not in seen and r.get("plain"):
                    seen.add(r["name"])
                    out.append({"kind": kind, "name": r["name"], "what": r["plain"], "href": href, "url": None})
    return out[:220]


# ---- the run ---------------------------------------------------------------

def run(previous: dict | None, box, *, lite=None, haiku=None, sonnet=None, known: list[dict] | None = None, now: datetime | None = None, get=fetch, sleep=time.sleep) -> dict:
    now, previous = now or datetime.now(timezone.utc), previous or {}
    today, at, before = now.date(), now.isoformat(timespec="seconds"), previous.get("sources", {})
    out: dict = {"run_at": at, "sources": {}}

    def part(name: str, job):
        try:
            made = job()
            out["sources"][name] = {"status": "ok", "checked_at": at}
            box[f"last:{name}"] = made
            return made
        except SourceError as e:
            out["sources"][name] = {"status": "source_error", "message": str(e)[:200], "checked_at": before.get(name, {}).get("checked_at")}
            return box[f"last:{name}"] if f"last:{name}" in box else None  # the last good numbers, with their month
    dear, starts, price = part("prices", lambda: list(prices(get))) or ([], [], None)
    waiting, order = part("orders", lambda: list(orders(get))) or ([], None)
    full, factory = part("factories", lambda: list(factories(get))) or ([], None)
    filed = part("companies", lambda: collect(today, box, get, sleep))
    judged = judge(box, lite, haiku) if lite and haiku else {"read": 0, "short": 0, "failed": 0}
    said = [r for r in (box["judged"]["rows"].values() if "judged" in box else ()) if r]
    read = news(box, haiku, today, sleep)
    out["sources"]["news"] = {"status": "source_error", "message": "The search did not answer", "checked_at": before.get("news", {}).get("checked_at")} if len(read["failed"]) == len(AREAS) or not read["at"] else {"status": "ok", "checked_at": read["at"]}

    facts = [{"where": "numbers", "kind": k, "item": r["name"], "note": n, "row": r} for k, n, rows in (("price", "producer price", dear[:SHOWN_NUMBERS]), ("orders", "industry with unfilled orders", waiting), ("factories", "industry with full factories", full)) for r in rows]
    facts += [{"where": "companies", "kind": "filing", "item": r["item"], "note": r["quote"][:160], "row": r} for r in sorted(said, key=lambda r: (r["date"], r["url"]))]
    facts += [{"where": "news", "kind": r["kind"], "item": r["item"], "note": r["says"][:160], "row": r} for r in read["rows"]]
    groups, note = join(facts, [b["name"] for b in previous.get("bottlenecks", [])], sonnet, box) if facts else ([], "")
    rows = put_together(groups, facts)[:SHOWN]
    # Shortages do not end all on one day. If most of them are gone, the sorting failed, and the last good list stays.
    strong = lambda bs: {b["name"] for b in bs if b["places"] != ["numbers"]}
    old = strong(previous.get("bottlenecks", []))
    if len(old) >= 4 and len(old & strong(rows)) < len(old) / 3 and note:
        return out | {k: previous[k] for k in previous if k not in ("run_at", "sources", "note")} | {"note": f"{note} The list of the last good run is shown."}
    looked = look_up(rows, box, haiku, today, sleep)
    doubt = solvers(rows, known or [], lite, haiku, box)
    was = {b["name"]: b for b in previous.get("bottlenecks", [])}
    for r in rows:
        r["since"] = was.get(r["name"], {}).get("since", today.isoformat())
        r["said_by"], r["companies"] = len(r["companies"]), r["companies"][:30]
    return out | {"bottlenecks": rows, "starting": starts[:SHOWN_STARTS], "numbers": {"prices": price, "orders": order, "factories": factory},
                  "filings": {"found": (filed or {}).get("found", 0), "left": (filed or {}).get("left", 0), "days": DAYS} | judged, "news": {"at": read["at"], "pages": len(read["rows"]), "failed": read["failed"]},
                  "looked_up": looked, "note": " ".join(x for x in (note, doubt) if x)}
