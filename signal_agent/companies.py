"""Company search: every company that a layer names, in one list, with what each layer said about it.

Code collects and joins. A company is shown at once as "not reviewed", and BK can approve or hide it with a form.
"""
from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .budget import BudgetExceeded
from .crosscheck import load_prompt
from .models import ModelError
from .web import SourceError, fetch

TICKERS = "https://www.sec.gov/files/company_tickers.json"
REVIEW = Path(__file__).with_name("company_review.json")
KEEP_DAYS = 180
RISE = 20          # percent more patent applications than before
YOUNG = 2          # years since it was incorporated
MAKER_DAYS = 28
ENDINGS = {"inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "llc", "lp", "plc", "gmbh", "ag", "nv", "sa", "se", "ab", "publ", "kk", "the", "de", "nj", "sd", "kabushiki", "kaisha", "lc", "pbc", "adr"}
# Names under which a firm files patents, and the name it is listed under.
SAME = {"google": "alphabet", "microsoft technology licensing": "microsoft", "toyota jidosha": "toyota motor", "telefonaktiebolaget lm ericsson": "ericsson lm telephone", "ericsson": "ericsson lm telephone",
        "dell products": "dell technologies", "beijing xiaomi mobile software": "xiaomi", "tsmc": "taiwan semiconductor manufacturing", "amd": "advanced micro devices", "ibm": "international business machines", "samsung": "samsung electronics", "interdigital patent": "interdigital", "interdigital patent holdings": "interdigital"}
# Where shares trade outside the US: Wikidata's number of the exchange, its name, and the ending of the ticker. The home market of a firm comes before London and Frankfurt.
WIKIDATA = "https://www.wikidata.org/w/api.php?format=json&"
EXCHANGES = {"Q495372": ("Korea Exchange", "KR"), "Q491503": ("KOSDAQ", "KR"), "Q548621": ("Taiwan Stock Exchange", "TW"), "Q5598539": ("Taipei Exchange", "TW"), "Q217475": ("Tokyo Stock Exchange", "JP"),
             "Q496672": ("Hong Kong Stock Exchange", "HK"), "Q739514": ("Shanghai Stock Exchange", "CN"), "Q517750": ("Shenzhen Stock Exchange", "CN"), "Q819468": ("Xetra", "DE"), "Q2385849": ("Euronext Paris", "FR"),
             "Q478720": ("Euronext Amsterdam", "NL"), "Q1146518": ("Euronext Brussels", "BE"), "Q661834": ("SIX Swiss Exchange", "CH"), "Q1019992": ("Nasdaq Stockholm", "SE"), "Q936563": ("Borsa Italiana", "IT"),
             "Q617426": ("Madrid Stock Exchange", "ES"), "Q638740": ("National Stock Exchange of India", "IN"), "Q638398": ("Bombay Stock Exchange", "IN"), "Q818723": ("Toronto Stock Exchange", "CA"),
             "Q732670": ("Australian Securities Exchange", "AU"), "Q171240": ("London Stock Exchange", "UK"), "Q151139": ("Frankfurt Stock Exchange", "DE")}
# Listed, but Wikidata does not say so. Each one was looked up by hand.
KNOWN = {"macronix international": {"ticker": "2337.TW", "exchange": "Taiwan Stock Exchange", "url": "https://finance.yahoo.com/quote/2337.TW/"}}
TELLS_SEC = {"Raise", "New company", "Filing"}  # These firms report to the SEC, so its own list is the answer.
MISS_DAYS = 7


def plain(name: str) -> str:
    name = re.sub(r"\([^()]*\)|/[A-Za-z]{2,3}/?(?=\s|$)", " ", name)
    words = re.findall(r"[a-z0-9]+", re.sub(r"(?<=\b[a-z])\.(?=[a-z]\b)|['’]", "", name.lower()))
    while len(words) > 1 and words[-1] in ENDINGS:
        words.pop()
    if len(words) > 1 and words[0] == "the":
        words.pop(0)
    out = " ".join(words)
    return SAME.get(out, out)


class Listed:
    """The SEC's own list of listed companies: number, ticker and name."""

    def __init__(self, raw: bytes):
        try:
            rows = list(json.loads(raw).values())
            self.by_cik = {}
            for r in rows:  # the first row of a company is its main share
                self.by_cik.setdefault(int(r["cik_str"]), (r["ticker"], r["title"]))
            self.by_ticker = {r["ticker"]: int(r["cik_str"]) for r in rows}
            self.by_name: dict[str, int] = {}
            for cik, (_, title) in self.by_cik.items():
                self.by_name.setdefault(plain(title), cik)
            # "Alibaba Group" is "Alibaba Group Holding" in the list. A shorter name counts only if it fits one company.
            short: dict[str, set[int]] = {}
            for cik, (_, title) in self.by_cik.items():
                words = plain(title).split()
                while len(words) > 1 and words[-1] in ("holding", "holdings"):
                    words.pop()
                    short.setdefault(" ".join(words), set()).add(cik)
            for name, ciks in short.items():
                if len(ciks) == 1:
                    self.by_name.setdefault(name, *ciks)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise SourceError("The SEC list of companies had an unknown layout") from e
        if len(self.by_cik) < 3:
            raise SourceError("The SEC list of companies was nearly empty")

    def find(self, name: str, ticker: str = "", cik: str | int | None = None) -> int | None:
        if cik and int(cik) in self.by_cik:
            return int(cik)
        if plain(name) in self.by_name:
            return self.by_name[plain(name)]
        symbol = re.sub(r"^.*:\s*|\.US$", "", ticker.strip().upper())
        found = self.by_ticker.get(symbol)
        # A ticker from the web can be wrong or foreign, so the name must fit too.
        return found if found and plain(self.by_cik[found][1]).split()[:1] == plain(name).split()[:1] else None


def look_abroad(name: str, get=fetch) -> dict | None:
    """The listing of a company outside the US, as Wikidata states it. The name must be the same, not only alike."""
    try:
        ask = lambda **q: json.loads(get(WIKIDATA + urllib.parse.urlencode(q)))
        ids = [x["id"] for x in ask(action="wbsearchentities", search=plain(name), language="en", type="item", limit=10)["search"]]
        if not ids:
            return None
        found = ask(action="wbgetentities", ids="|".join(ids), props="labels|aliases|claims", languages="en")["entities"]
        for q in ids:
            e = found[q]
            names = [x["value"] for x in [*e.get("labels", {}).values(), *(a for group in (e.get("aliases") or {}).values() for a in group)]]
            if plain(name) not in {plain(n) for n in names} or "P576" in e["claims"]:  # P576: the firm no longer exists
                continue
            now = {}
            for c in e["claims"].get("P414", []):  # P414: stock exchange, P249: ticker, P582: until
                more = c.get("qualifiers", {})
                codes = [t["datavalue"]["value"] for t in more.get("P249", []) if "datavalue" in t]
                if "datavalue" in c["mainsnak"] and codes and "P582" not in more and c.get("rank") != "deprecated":
                    now.setdefault(c["mainsnak"]["datavalue"]["value"]["id"], codes[0])
            for number, (exchange, ending) in EXCHANGES.items():
                if number in now:
                    return {"ticker": f"{now[number]}.{ending}", "exchange": exchange, "url": f"https://www.wikidata.org/wiki/{q}"}
        return None
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise SourceError("Wikidata answered in an unknown layout") from e


def abroad(rows: list[dict], cache, today: date, get=fetch) -> tuple[list[dict], str]:
    """The SEC list holds only US listings. The other companies are looked up on the exchanges of other countries."""
    out, error = [], ""
    for c in rows:
        if c["cik"] or {s["kind"] for s in c["signals"]} & TELLS_SEC:
            out.append(c)
            continue
        key = plain(c["name"])
        note = cache[f"abroad:{key}"] if f"abroad:{key}" in cache else None
        found = KNOWN.get(key) or (note or {}).get("found")
        if key not in KNOWN and not error and (note is None or (today - date.fromisoformat(note["at"])).days >= (MAKER_DAYS if found else MISS_DAYS)):
            try:
                found = look_abroad(c["name"], get)
                cache[f"abroad:{key}"] = {"at": today.isoformat(), "found": found}
            except SourceError as e:
                error = str(e)
        out.append(c | {"listed": True, "ticker": found["ticker"], "exchange": found["exchange"], "listing": found["url"]} if found else c)
    return out, error


def makers(topics: list[dict], model, cache, today: date) -> list[dict]:
    """Who stands behind a topic of Layer 2, such as the firm that makes a product. Only with a page that says so."""
    out = []
    for t in topics:
        key = f"maker:{t['phrase']}"
        note = cache[key] if key in cache else None
        if model and (note is None or (today - date.fromisoformat(note["at"])).days >= MAKER_DAYS):
            try:
                reply, found = model.search(load_prompt("maker"), json.dumps({"topic": t["name"], "what_it_is": t["plain"]}, ensure_ascii=False), 2, 1000)
                a = json.loads(re.search(r"\{.*\}", reply.text, re.S)[0])
                rows = [{"company": str(c["company"])[:80], "ticker": str(c.get("ticker") or "")[:20], "url": c["source"]} for c in a.get("companies") or [] if c.get("company") and c.get("source") in found]
                note = cache[key] = {"at": today.isoformat(), "rows": rows[:3]}
            except BudgetExceeded:
                model = None
            except (ModelError, ValueError, KeyError, TypeError, AttributeError) as e:
                print(f"No maker for {t['name']}: {type(e).__name__} {str(e)[:100]}", flush=True)
        out += [r | {"topic": t} for r in (note or {}).get("rows", [])]
    return out


def signals(filed: dict | None, raised: dict | None, patented: dict | None, made: list[dict], short: dict | None, today: date) -> list[dict]:
    """One row for each thing a layer says about a company."""
    out = []

    def add(layer: int, kind: str, company: str, text: str, when: str, url: str, page: str, ticker: str = "", cik=None, does: str = "", listed: bool = False) -> None:
        out.append({"company": company, "ticker": ticker, "cik": cik, "does": does, "listed": listed,
                    "signal": {"layer": layer, "kind": kind, "text": text[:260], "date": when, "url": url, "page": page}})
    for h in (filed or {}).get("highlights", []):
        number = re.search(r"/data/(\d+)/", h["url"])
        add(1, "Filing", h["company"], h["what"], h["date"], h["url"], "/layer-1/filings", h.get("ticker") or "", number and number[1])
    for h in (raised or {}).get("highlights", []):
        note = h["note"] if h.get("note") and h["note"].get("found") else None
        url = note["sources"][0]["url"] if note and note.get("sources") else ""
        does = note["does"] if note else ""
        add(1, "Raise", h["name"], f"Told the SEC it sold ${h['sold'] / 1e6:,.1f} million of shares or debt. {h['industry']}.", h["date"], url, "/layer-1/funding", does=does)
        if h.get("founded") and int(h["founded"]) >= today.year - YOUNG:
            add(3, "New company", h["name"], f"Incorporated in {h['founded']} and already raising an unusual amount.", h["date"], url, "/layer-1/funding", does=does)
    for r in ((patented or {}).get("companies") or {}).get("quarter", []):
        if (r.get("change") or 0) >= RISE and (r.get("yoy") or 0) > 0:
            add(1, "Patents", r["name"], f"{r['now']:,} patent applications in 13 weeks, {r['change']:+.1f}% on the 13 weeks before and {r['yoy']:+.1f}% on a year ago.", patented["through"], "", "/layer-1/patents")
    seen = set()
    for span in ("quarter", "year"):
        for r in (((patented or {}).get("keywords") or {}).get(span) or {}).get("rising", []):
            for w in [] if r.get("one") else r.get("who", [])[:2]:
                if w["count"] >= 3 and (r["name"], w["name"]) not in seen:
                    seen.add((r["name"], w["name"]))
                    add(1, "Patent keyword", w["name"], f"Among the largest filers on {r['name']}, which is rising: {w['count']} applications in four weeks.", patented["through"], "", "/layer-1/patents")
    for m in made:
        t = m["topic"]
        add(2, "Community topic", m["company"], f"Behind {t['name']}, a topic that expert communities talk about more: score {t['score']} of 100.", m.get("at") or today.isoformat(), m["url"], "/layer-2", m["ticker"])
    for b in (short or {}).get("bottlenecks", []):
        for c in b["companies"]:
            add(4, "Shortage", c["company"], f"{'Cannot make enough' if c['side'] == 'seller' else 'Cannot get enough'}: {b['name']}. “{c['quote'][:170]}”", c["date"], c["url"], "/layer-4", c["ticker"], c.get("cik"), listed=bool(c["ticker"]))
        note = b.get("note") or {}
        for s in note.get("suppliers", []):
            add(4, "Supplier", s["company"], f"Makes {b['name'].lower() if not b['name'][:2].isupper() else b['name']}, which {'is' if not b['name'].endswith('s') else 'are'} running short.", note["at"], s["source"]["url"], "/layer-4", s["ticker"], does=s.get("does", ""), listed=True)
        for s in b.get("solvers", []):
            if s["kind"] == "startup":
                add(4, "Could ease a shortage", s["name"], f"{b['name']}: {s['how']}", short["run_at"][:10], s["url"] or "", "/layer-4")
    return out


def review() -> dict:
    return json.loads(REVIEW.read_text())


def change_review(action: str, names: str) -> str:
    """Several names or tickers, separated by commas."""
    given = [n.strip() for n in names.split(",") if n.strip()]
    if action not in ("approve", "hide", "reset") or not given:
        raise ValueError("Choose approve, hide or reset, and give at least one company")
    data = review()
    for n in given:
        key = plain(n)
        for part in ("approved", "hidden"):
            data[part] = [x for x in data[part] if plain(x) != key]
        if action != "reset":
            data["approved" if action == "approve" else "hidden"].append(n)
    REVIEW.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    return f"{action}: {', '.join(given)}"


def choose(rows: list[dict], choice: dict) -> list[dict]:
    """The owner's choices: hidden companies leave the list, approved ones are marked."""
    gone, good = ({plain(n) for n in choice[k]} | {f"${n.upper()}" for n in choice[k]} for k in ("hidden", "approved"))
    keys = lambda c: {plain(c["name"]), c["id"].replace("-", " ")} | ({f"${c['ticker'].upper()}"} if c["ticker"] else set())
    return [c | {"review": "approved" if keys(c) & good else "new"} for c in rows if not keys(c) & gone]


def _key(s: dict) -> tuple:
    """Counts change every week, so the new one replaces the old one."""
    return s["layer"], s["kind"], "" if s["kind"] == "Patents" else s["url"] or s["text"].split(":")[0]


def join(rows: list[dict], listed: Listed | None, before: list[dict], today: date, choice: dict) -> list[dict]:
    """One entry for each company. Older signals stay for half a year, so a company can meet the layers at different times."""
    book: dict[str, dict] = {}
    since = (today - timedelta(days=KEEP_DAYS)).isoformat()

    def entry(name: str, ticker: str, cik) -> dict:
        number = listed.find(name, ticker, cik) if listed else (int(cik) if cik else None)
        main = listed.by_cik.get(number) if listed and number else None
        key = plain(main[1]) if main else plain(name)
        e = book.setdefault(key, {"id": key.replace(" ", "-"), "names": [], "ticker": "", "cik": None, "does": "", "listed": False, "signals": {}})
        if main:
            e["ticker"], e["cik"], e["listed"] = main[0], number, True
        elif not e["ticker"] and ticker:
            e["ticker"] = ticker
        return e
    for old in before:
        e = entry(old["name"], old["ticker"], old["cik"])
        e["does"], e["listed"], e["first"] = old["does"], e["listed"] or old["listed"], old["first"]
        e["names"].append(old["name"])
        for s in old["signals"]:
            if s["date"] >= since:
                e["signals"][_key(s)] = s | {"now": False}
    for r in rows:
        e = entry(r["company"], r["ticker"], r["cik"])
        e["names"].append(r["company"])
        e["does"] = r["does"] or e["does"]
        e["listed"] = e["listed"] or r["listed"]
        s = r["signal"]
        e["signals"][_key(s)] = s | {"now": True}
    out = []
    for key, e in book.items():
        if not e["signals"]:
            continue
        found = sorted(e["signals"].values(), key=lambda s: (s["layer"], s["date"]), reverse=True)
        names = [re.sub(r"\s*/[A-Za-z]{2,3}/?$", "", n) for n in e["names"]]
        tidy = [n for n in names if n != n.upper()] or [n.title() if len(n) > 5 else n for n in names]
        layers = sorted({s["layer"] for s in found})
        # A raise and the year of incorporation stand in one SEC form, so together they are one source.
        apart = len({1 if s["kind"] == "New company" else s["layer"] for s in found})
        out.append({"id": e["id"], "name": min(tidy, key=len), "ticker": e["ticker"], "cik": e["cik"], "listed": e["listed"], "does": e["does"], "first": e.get("first") or today.isoformat(),
                    "layers": layers, "apart": apart, "signals": found[:12]})
    return sorted(choose(out, choice), key=lambda c: (-c["apart"], -len({s["kind"] for s in c["signals"]}), -len(c["signals"]), c["name"].lower()))


def run(previous: dict | None, *, filed=None, raised=None, patented=None, spreading=None, short=None, model=None, cache=None, now: datetime | None = None, get=fetch) -> dict:
    now, previous = now or datetime.now(timezone.utc), previous or {}
    at, today, cache = now.isoformat(timespec="seconds"), now.date(), {} if cache is None else cache
    try:
        listed, source = Listed(get(TICKERS)), {"status": "ok", "checked_at": at}
        cache["listed"] = {str(k): list(v) for k, v in listed.by_cik.items()}
    except SourceError as e:
        source = {"status": "source_error", "message": str(e)[:200], "checked_at": previous.get("sources", {}).get("listed", {}).get("checked_at")}
        listed = None
        if "listed" in cache:  # the last good list
            listed = Listed(json.dumps({k: {"cik_str": k, "ticker": v[0], "title": v[1]} for k, v in cache["listed"].items()}).encode())
    topics = [t for t in (spreading or {}).get("topics", []) if t["stage"] in ("early", "spreading", "hot")]
    rows = signals(filed, raised, patented, makers(topics, model, cache, today), short, today)
    found, error = abroad(join(rows, listed, previous.get("companies", []), today, review()), cache, today, get)
    other = {"status": "ok", "checked_at": at} if not error else {"status": "source_error", "message": error[:200], "checked_at": previous.get("sources", {}).get("abroad", {}).get("checked_at")}
    return {"run_at": at, "sources": {"listed": source, "abroad": other}, "signals": len(rows), "companies": found}
