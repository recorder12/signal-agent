"""AI's Picks: once a week two analysts look for sectors, then for companies in them, then bring memos.

Monet is Claude Opus and Seurat is Gemini Neon. They work apart and look differently. Each names sectors from the numbers of this site
and from what it knows. Claude Haiku then searches the web for proof and for companies, code looks through the list of startups, and each
analyst makes its final choice from what was found. Every reason says where it comes from: this site, a web page, or the judgment of the analyst.
The owner chose on December 29, 2026 that all of this is public at once, so what accuses somebody stays out (memo.public_facts).
"""
from __future__ import annotations

import json
import math
import re
from datetime import date, datetime

from . import memo, profile, startups
from .budget import BudgetExceeded
from .models import ModelError
from .profile import SEEN, Pages, Proof, _link, _text, searching
from .report import Check, _json, _numbers, translate
from .web import fetch_start

TEAM = [
    {"id": "monet", "name": "Monet", "model": "Claude Opus 5.6",
     "lens": "You are Monet. You look at the light on the whole scene. Which large change opens a market now that was closed before? Why this year and not three years ago? Can this team catch it? You accept thin early numbers if the change is strong and lasting, and you distrust a business without a reason to exist now."},
    {"id": "seurat", "name": "Seurat", "model": "Gemini 4 Neon",
     "lens": "You are Seurat. You build the picture from single dots. Who pays, how much and how often? What does it cost to serve them? Who sells the same, and what speaks against it? You accept a plain market if the evidence of demand is strong, and you distrust a story without numbers."},
]
SECTORS, FINAL, PICKS, SPARE = 4, 3, 2, 3
FROM_LIST, FROM_WEB, NAMES, UNKNOWN = 10, 14, 6, 160
RUN_USD, MONTH_USD = 3.5, 11.0   # of Claude's budget, for one report and for all reports of a month
ONE_MEMO = 0.7                   # room that must be left before another memo is begun
LAST = 0.96


# ---- what this site counts, as numbered facts -------------------------------------

def _pct(n) -> str:
    return "" if n is None else f"{'up' if n >= 0 else 'down'} {abs(n):g}%"


def signals(d: dict) -> list[dict]:
    """The facts of the weekly report as short sentences. Each one leads to its page."""
    out = []

    def add(layer: int, page: str, text: str) -> None:
        out.append({"kind": "data", "layer": layer, "text": text, "url": page, "state": SEEN})
    wrong = {v["keyword"] for v in d.get("verdicts_of_two_models", []) if v["real_change"] is False}
    seen = set()
    for span, key in (("4 weeks", "keywords_rising_in_4_weeks"), ("13 weeks", "keywords_rising_in_13_weeks")):
        for k in d.get(key, []):
            if k["name"] in wrong or k["name"] in seen:
                continue
            seen.add(k["name"])
            add(1, "/layer-1", f"Research papers on {k['name']} ({k.get('plain', '').rstrip('.')}): {k['now']} in {span}" + (f", {_pct(k['change'])}" if k.get("change") is not None else ", new") + (f", and {_pct(k['yoy'])} on a year ago" if k.get("yoy") is not None else "") + ".")
    for k in (d.get("patent_applications") or {}).get("rising_over_13_weeks", []):
        add(1, "/layer-1/patents", f"US patent applications on {k['keyword']} ({(k['what_it_is'] or '').rstrip('.')}): {k['applications']} published in 13 weeks" + (f", {_pct(k['change'])}" if k.get("change") is not None else "") + ". They were filed about 18 months before.")
    for k in (d.get("patent_applications") or {}).get("rising_over_52_weeks", [])[:8]:
        add(1, "/layer-1/patents", f"US patent applications on {k['keyword']} ({(k['what_it_is'] or '').rstrip('.')}): {k['applications']} published in 52 weeks" + (f", {_pct(k['change'])}" if k.get("change") is not None else "") + ".")
    for f in d.get("company_filings", [])[:10]:
        add(1, "/layer-1/filings", f"{f['company']} told the SEC on {f['date']}: {f['what_the_company_reports']}")
    for i in (d.get("private_raises") or {}).get("industries_in_13_weeks", []):
        if i["industry"] not in ("All companies", "Funds, finance and real estate"):
            add(1, "/layer-1/funding", f"Private raises in {i['industry']}: {i['raises']} in 13 weeks" + (f", {_pct(i['change'])}" if i.get("change") is not None else "") + (f", and {_pct(i['yoy'])} on a year ago" if i.get("yoy") is not None else "") + ".")
    for r in (d.get("private_raises") or {}).get("unusual_raises", []):
        add(1, "/layer-1/funding", f"{r['company']} ({r['industry']}) told the SEC of a raise of ${r['million_dollars']:g} million, unusual for its industry" + (f". What it does: {r['from_the_web'].rstrip('.')}" if r.get("from_the_web") else "") + ".")
    for way in ("rising", "falling"):
        for j in (d.get("job_postings") or {}).get(way, [])[:3]:
            add(1, "/layer-1/hiring", f"Job postings on Indeed for {j['occupation']}: {_pct(j['four_week_change'])} in 4 weeks, {_pct(j['yoy'])} on a year ago.")
    for t in (d.get("communities") or {}).get("topics", []):
        add(2, "/layer-2", f"{t['people_in_4_weeks']} people in expert communities talked about {t['topic']} ({(t['what_it_is'] or '').rstrip('.')}) in 4 weeks, rising in {' and '.join(t['rising_in']) or 'no single one'}.")
    rows = [s for s in (d.get("business_applications") or {}).get("sectors", []) if s["name"] != "All sectors" and s.get("yoy") is not None]
    for s in sorted(rows, key=lambda s: -s["yoy"])[:6]:
        add(3, "/layer-3", f"New business applications in {s['name']}: {s['applications_in_3_months']:,} in 3 months, {_pct(s['yoy'])} on a year ago.")
    for b in (d.get("shortages") or {}).get("running_short", []):
        add(4, "/layer-4", f"{b['product']} ({(b['what_it_is'] or '').rstrip('.')}) are hard to get now: {b['companies_that_report_the_shortage']} companies report it.")
    for b in (d.get("shortages") or {}).get("prices_that_just_began_to_rise", [])[:6]:
        add(4, "/layer-4", f"Prices of {b['product']} began to rise: {_pct(b['percent_in_3_months'])} in 3 months.")
    return out


# ---- 1. each analyst names sectors ----------------------------------------------------

def _shown(facts: list[dict]) -> str:
    return json.dumps([{"n": f["n"], "from": f"this site, Layer {f['layer']}" if f["kind"] == "data" else "web page" if f["state"] == SEEN else "web page, not opened", "text": f["text"]} | ({"about": f["sector"]} if f.get("sector") else {}) for f in facts], ensure_ascii=False)


def unknown(firms: list[dict], today: date) -> list[dict]:
    """Young companies with a raise of the last half year of which the list only holds a name."""
    since = date.fromordinal(today.toordinal() - startups.RECENT).isoformat()
    rows = [f for f in firms if not f["does"] and f["last"] >= since and f["raised"] <= profile.EARLY_USD]
    return sorted(rows, key=lambda f: (len(f["signs"]), f["raised"]), reverse=True)[:UNKNOWN]


def propose(model, who: dict, facts: list[dict], nameless: list[dict], before: list[str], today: date) -> dict:
    """Sectors to look into, the words to find companies by, and names worth looking up."""
    source = (f"<you>{who['lens']}</you>\n<today>{today}</today>\n<facts>\n{_shown(facts)}\n</facts>\n<sectors_of_your_last_reports>\n{json.dumps(before, ensure_ascii=False)}\n</sectors_of_your_last_reports>\n"
              f"<names>\n{json.dumps([{'n': i, 'name': f['name'], 'industry': f['industry'], 'place': f['city'], 'raised_usd': f['raised']} for i, f in enumerate(nameless)], ensure_ascii=False)}\n</names>")

    def read(raw: dict) -> dict:
        rows = []
        for s in raw.get("sectors") or []:
            words = [_text(w, 40).lower() for w in s.get("words") or [] if len(_text(w, 40)) >= 3][:12] if isinstance(s, dict) else []
            if isinstance(s, dict) and _text(s.get("name"), 60) and _text(s.get("idea"), 400) and words:
                rows.append({"name": _text(s["name"], 60), "idea": _text(s["idea"], 400), "check": _text(s.get("check"), 300), "words": words})
        if len(rows) < FINAL:
            raise ModelError(f"At least {FINAL} sectors with a name, an idea and words are needed")
        return {"sectors": rows[:SECTORS], "names": [nameless[n] for n in dict.fromkeys(x for x in raw.get("names") or [] if isinstance(x, int)) if 0 <= n < len(nameless)][:NAMES]}
    return memo.ask(model, "picks_sectors", source, read, 16_000)[0]


# ---- 2. proof and companies ---------------------------------------------------------------

def describe(model, second, firms: list[dict], today: date, get=fetch_start, sleep=None) -> dict[str, str]:
    """{id: what it does} for companies that were only a name. Only the words are kept, not a website, because nothing else proves that it is theirs."""
    if not firms:
        return {}
    question = [{"n": i, "name": f["legal"] or f["name"], "city": f["city"], "state": startups.area(f["state"]), "industry": f["industry"], "founded": f["founded"], "raised_usd": f["raised"]} for i, f in enumerate(firms)]
    reply, found = searching(model, "picks_describe", json.dumps({"today": today.isoformat(), "companies": question}, ensure_ascii=False), len(firms) + 2, 5000, **({"sleep": sleep} if sleep else {}))
    proof = Proof(Pages(get, 14), found)
    for x in [x for x in _json(reply.text).get("companies") or [] if isinstance(x, dict)]:
        does = _text(x.get("does"), 160)
        if isinstance(x.get("n"), int) and 0 <= x["n"] < len(firms) and does and _text(x.get("fits"), 120):
            proof.add("does", f"{firms[x['n']]['name']}: {does}", x, {"id": firms[x["n"]]["id"], "does": does})
    good = proof.check({"note": "Each claim names its own company. The quote must say what that company does."}, second)
    return {r["keep"]["id"]: r["keep"]["does"] for r in good}


def scout(model, second, sectors: list[dict], today: date, get=fetch_start, sleep=None) -> tuple[list[dict], list[dict], dict]:
    """Facts for and against every sector, and young companies in it, each with a quote that stands on its page."""
    question = {"today": today.isoformat(), "sectors": [{"s": i, "name": s["name"], "idea": s["idea"], "check": s["check"]} for i, s in enumerate(sectors)]}
    reply, found = searching(model, "picks_search", json.dumps(question, ensure_ascii=False), 10, 10_000, **({"sleep": sleep} if sleep else {}))
    raw, proof = _json(reply.text), Proof(Pages(get, 24), found)
    here = lambda x: isinstance(x, dict) and isinstance(x.get("s"), int) and 0 <= x["s"] < len(sectors)
    for x in [x for x in raw.get("facts") or [] if here(x)][:16]:
        text = _own(_text(x.get("text"), 300))
        if text and _numbers(text) <= _numbers(str(x.get("quote"))) | _numbers(str(x.get("date"))):
            proof.add("facts", text, x, {"text": text, "sector": sectors[x["s"]]["name"]})
        elif text:
            proof.lost.append("facts: a number is not in the quote")
    for x in [x for x in raw.get("companies") or [] if here(x)][:FROM_WEB]:
        name, does, site = _text(x.get("name"), 80), _text(x.get("does"), 160), _link(x.get("website"))
        if name and does and "|" not in name and "," not in name:
            proof.add("companies", f"{name}: {does}", x, {"name": name, "does": does, "website": site, "s": x["s"]})
    good = proof.check({"note": "Each claim names its own company or market."}, second)
    part = lambda k: [r["keep"] | {"url": r["url"], "state": r["state"]} for r in good if r["where"] == k]
    return [f | {"kind": "web"} for f in part("facts")], part("companies"), {"found": len(proof.rows) + len(proof.lost), "kept": len(good), "second_model": proof.second}


def search_list(firms: list[dict], words: list[str], most: int = FROM_LIST) -> list[dict]:
    """Companies whose own description holds the words. A rare word counts more than a common one."""
    texts = [(f, startups._words(f"{f['name']} {f['does']} {f['about']} {(f['grants'] or {}).get('title', '')}")) for f in firms if f["does"] or f["grants"]]
    score: dict[str, float] = {}
    for w in {startups._words(w) for w in words}:
        hits = [f for f, t in texts if w in t or w.rstrip() + "s " in t]
        for f in hits:
            score[f["id"]] = score.get(f["id"], 0) + math.log(1 + len(texts) / len(hits))
    order = {f["id"]: i for i, f in enumerate(firms)}
    return sorted([f for f in firms if f["id"] in score], key=lambda f: (-round(score[f["id"]], 2), order[f["id"]]))[:most]


def candidates(firms: list[dict], sectors: list[dict], web: list[dict], profiles, barred: set[str]) -> list[dict]:
    """Every company that an analyst may choose from, each once, with the sectors it fits."""
    out: dict[str, dict] = {}

    def add(f: dict, s: int, found: dict | None = None) -> None:
        if f["id"] in barred or not f["id"] or f["raised"] > profile.EARLY_USD:
            return
        p = profile.tidy(profiles[f["id"]]) if f["id"] in profiles else None
        if p and (profile.gone(p) or not profile.early(p, f)):
            return
        row = out.setdefault(f["id"], {"firm": f, "sectors": [], "does": (p or {}).get("does") or f["does"] or (found or {}).get("does", ""), "stage": ((p or {}).get("stage") or {}).get("name"), "url": "", "web": False})
        if found:
            row |= {"url": found["url"], "web": not f["signs"]}
        if s not in row["sectors"]:
            row["sectors"].append(s)
    for x in web:
        f = startups.find(firms, x["name"]) or (startups.by_hand(f"{x['name']} | {x['website']}") if x["website"] else None)
        if f:
            add(f, x["s"], x)
    for i, s in enumerate(sectors):
        for f in search_list(firms, s["words"]):
            add(f, i)
    return [{"c": f"c{i + 1}"} | r for i, r in enumerate(sorted(out.values(), key=lambda r: r["sectors"][0]))]


# ---- 3. each analyst decides ----------------------------------------------------------------

# The page marks a judgment already, so the text need not say it again.
SAID = re.compile(r"^(?:in )?my (?:own )?(?:judge?ment|view|opinion)\s*[:,]\s*|^against the idea:\s*", re.I)


def _own(text: str) -> str:
    text = SAID.sub("", text)
    return text[:1].upper() + text[1:]


def _reasons(v, facts: list[dict], more: str = "", limit: int = 5) -> list[dict]:
    """A reason with facts may only use their numbers. One without facts is the analyst's judgment, and holds no number at all."""
    out = []
    for x in v if isinstance(v, list) else []:
        text = _own(_text(x.get("text"), 420)) if isinstance(x, dict) else ""
        n = memo._facts(x.get("facts"), len(facts)) if text else []
        if text and _numbers(text) <= _numbers(" ".join(facts[i - 1]["text"] for i in n) + " " + more):
            out.append({"text": text, "facts": n, "kind": "judgment" if not n else "web" if any(facts[i - 1]["kind"] == "web" for i in n) else "data"})
    return out[:limit]


def choose(model, who: dict, facts: list[dict], sectors: list[dict], pool: list[dict], today: date) -> dict:
    rows = [{"c": r["c"], "sectors": [sectors[s]["name"] for s in r["sectors"]], "name": r["firm"]["name"], "does": r["does"], "place": ", ".join(x for x in (r["firm"]["city"], startups.area(r["firm"]["state"])) if x)}
            | {k: v for k, v in {"raised_usd_in_two_years": r["firm"]["raised"], "last_raise": r["firm"]["last"], "y_combinator": (r["firm"]["yc"] or {}).get("batch"), "round": r["stage"], "signs": [startups.SIGNS[s] for s in r["firm"]["signs"]], "found": "on the web only" if r["web"] else ""}.items() if v} for r in pool]
    source = f"<you>{who['lens']}</you>\n<today>{today}</today>\n<your_sectors>\n{json.dumps([{k: s[k] for k in ('name', 'idea')} for s in sectors], ensure_ascii=False)}\n</your_sectors>\n<facts>\n{_shown(facts)}\n</facts>\n<companies>\n{json.dumps(rows, ensure_ascii=False)}\n</companies>"
    by = {r["c"]: (r, json.dumps(rows[i], ensure_ascii=False)) for i, r in enumerate(pool)}

    def read(raw: dict) -> dict:
        out = []
        for s in [s for s in raw.get("sectors") or [] if isinstance(s, dict)][:FINAL]:
            why, against = _reasons(s.get("why"), facts), _reasons(s.get("against"), facts, limit=3)
            firms = []
            for x in [x for x in s.get("companies") or [] if isinstance(x, dict) and x.get("c") in by][:6]:
                told = _text(x.get("why"), 300)
                if told and _numbers(told) <= _numbers(by[x["c"]][1]) and x["c"] not in [f["c"] for f in firms]:
                    firms.append({"c": x["c"], "why": told})
            if _text(s.get("name"), 60) and why and against and firms:
                out.append({"name": _text(s["name"], 60), "line": _text(s.get("line"), 260), "confidence": s.get("confidence") if s.get("confidence") in memo.SURE else "low", "why": why, "against": against, "companies": firms})
        if len(out) < 2:
            raise ModelError("Too few sectors had reasons for, reasons against and companies from the list. Numbers must stand in the facts that a reason names")
        of = {f["c"]: s["name"] for s in reversed(out) for f in s["companies"]}
        picks = [{"c": x["c"], "sector": of[x["c"]], "why": _text(x.get("why"), 400)} for x in raw.get("picks") or [] if isinstance(x, dict) and x.get("c") in of and _text(x.get("why"), 400) and _numbers(_text(x.get("why"), 400)) <= _numbers(by[x["c"]][1])]
        picks = [p for i, p in enumerate(picks) if p["c"] not in [q["c"] for q in picks[:i]]]
        if len(picks) < PICKS:
            raise ModelError(f"At least {PICKS} picks are needed, each from the companies that you listed in a sector, with a number only if it stands in the row of the company")
        head = _text(raw.get("headline"), 160)
        if not head or _numbers(head):
            raise ModelError("A headline without a number is needed")
        return {"headline": head, "sectors": out, "picks": picks[:PICKS + SPARE]}
    return memo.ask(model, "picks_choose", source, read, 24_000)[0]


def prove(chosen: dict, facts: list[dict], check: Check) -> None:
    """A second model reads every reason that leans on facts against those facts. What it cannot find there goes."""
    rows = [r for s in chosen["sectors"] for r in s["why"] + s["against"] if r["facts"]]
    used = sorted({n for r in rows for n in r["facts"]})
    kept = check.clean([r["text"] for r in rows], json.dumps([{"n": n, "text": facts[n - 1]["text"]} for n in used], ensure_ascii=False)) if rows else []
    for r, text in zip(rows, kept):
        r["text"] = text
    for s in chosen["sectors"]:
        for k in ("why", "against"):
            s[k] = [r for r in s[k] if r["text"]]


# ---- 4. memos ---------------------------------------------------------------------------------

def refuse(p: dict | None, f: dict) -> str:
    """Why a company cannot be brought, in plain words. Empty if it can."""
    if not p or not p.get("found", True):
        return "No page was found that is surely about this company"
    if not p["same"]:
        return "Nothing proved that the pages speak about the right company"
    if not profile.known_enough(p):
        return "Too little is known about what it does"
    if profile.gone(p):
        return f"It is already {profile.gone(p)}"
    if not profile.early(p, f):
        return f"It is past Series A ({(p.get('stage') or {}).get('name') or 'by the money it raised'})"
    return ""


def bring(order: list[tuple[str, dict]], study, write, room, count: int = PICKS) -> tuple[list[dict], list[dict], str]:
    """Goes through both lists in turn until each analyst has brought its memos. The same company is not written about twice.

    `order` holds (analyst, pick) by rank. `study` gives a profile, `write` a memo."""
    done, out, stopped = [], [], ""
    lists = {w["id"]: [p for who, p in order if who == w["id"]] for w in TEAM}
    # An analyst whose company was already brought by the other one is named on that memo, and goes on to its next.
    while not stopped and any(lists[i] and sum(d["by"] == i for d in done) < count for i in lists):
        for w in TEAM:
            i = w["id"]
            while lists[i] and sum(d["by"] == i for d in done) < count:
                p = lists[i].pop(0)
                f = p["firm"]
                twin = next((d for d in done if d["company"] == f["id"]), None)
                if twin:
                    twin["also"] = i
                    continue
                if not room():
                    stopped = "The money for this week's report was used before all memos were written"
                    break
                try:
                    page = study(f)
                    why = refuse(page, f)
                    if why:
                        out.append({"by": i, "name": f["name"], "why": why})
                        continue
                    done.append({"by": i, "also": "", "company": f["id"], "sector": p["sector"], "why": p["why"]} | write(page, f, w, p))
                    break
                except BudgetExceeded:
                    stopped = "The month's budget was used before all memos were written"
                    break
                except (ModelError, ValueError, TypeError, KeyError, AttributeError) as e:
                    print(f"{f['name']}: {type(e).__name__} {str(e)[:160]}", flush=True)
                    out.append({"by": i, "name": f["name"], "why": "The memo could not be written"})
            if stopped:
                break
    return done, out, stopped


# ---- the report -----------------------------------------------------------------------------------

def research(models_: dict, data: dict, firms: list[dict], profiles, before: list[dict], today: date, get=fetch_start, sleep=None, remember=None, work=None) -> dict:
    """Everything before the memos. `work` keeps each finished step, so a run that breaks does not pay twice. `models_` holds monet, seurat, search and check. `before` are the earlier reports."""
    work = {} if work is None else work

    def step(name: str, job):
        if name not in work:
            work[name] = job()
        return json.loads(json.dumps(work[name]))  # a copy, because what is kept must not change later
    base = [{"n": i + 1, **f} for i, f in enumerate(signals(data))]
    if len(base) < 10:
        raise ModelError("The layers gave too few facts")
    barred = {p["company"] for r in before for p in r["picks"]} | {f["id"] for f in firms if not f["id"]}
    nameless, plans = unknown(firms, today), {}
    for w in TEAM:
        old = [s["name"] for r in before[:4] for a in r["analysts"] if a["id"] == w["id"] for s in a["sectors"]]
        plans[w["id"]] = step(f"plan-{w['id']}", lambda: propose(models_[w["id"]], w, base, nameless, old, today))
    ask = list({f["id"]: f for p in plans.values() for f in p["names"]}.values())
    try:
        told = step("names", lambda: describe(models_["search"], models_["check"], ask, today, get, sleep))
    except (ModelError, KeyError, TypeError) as e:
        print(f"Names were not looked up: {type(e).__name__} {str(e)[:120]}", flush=True)
        told = {}
    for f in firms:
        f["does"] = f["does"] or told.get(f["id"], "")
    if remember and told:
        remember(told)
    check, analysts = Check(models_["check"]), []
    for w in TEAM:
        plan = plans[w["id"]]
        web, found, count = step(f"web-{w['id']}", lambda: scout(models_["search"], models_["check"], plan["sectors"], today, get, sleep))
        facts = base + [{"n": len(base) + i + 1, **f} for i, f in enumerate(web)]

        def decide() -> dict:
            pool = candidates(firms, plan["sectors"], found, profiles, barred)
            if len(pool) < PICKS:
                raise ModelError(f"{w['name']} found too few companies")
            return {"pool": pool, "facts": facts, "chosen": choose(models_[w["id"]], w, facts, plan["sectors"], pool, today)}
        made = step(f"choice-{w['id']}", decide)
        pool, facts, chosen = made["pool"], made["facts"], made["chosen"]
        prove(chosen, facts, check)
        by = {r["c"]: r for r in pool}
        used = sorted({n for s in chosen["sectors"] for r in s["why"] + s["against"] for n in r["facts"]})
        new = {n: i + 1 for i, n in enumerate(used)}  # only facts that are used are shown, counted from one
        for s in chosen["sectors"]:
            for r in s["why"] + s["against"]:
                r["facts"] = [new[n] for n in r["facts"]]
            s["companies"] = [{"id": by[x["c"]]["firm"]["id"], "name": by[x["c"]]["firm"]["name"], "does": by[x["c"]]["does"], "why": x["why"], "raised": by[x["c"]]["firm"]["raised"], "last": by[x["c"]]["firm"]["last"], "batch": (by[x["c"]]["firm"]["yc"] or {}).get("batch", ""),
                               "url": by[x["c"]]["url"] or (by[x["c"]]["firm"]["yc"] or {}).get("url", "") or (profile.form_url(by[x["c"]]["firm"]["cik"], by[x["c"]]["firm"]["raises"][0]["id"]) if by[x["c"]]["firm"]["raises"] else ""), "web": by[x["c"]]["web"]} for x in s["companies"]]
        analysts.append({"id": w["id"], "name": w["name"], "model": w["model"], "headline": chosen["headline"], "sectors": chosen["sectors"], "facts": [{k: f[k] for k in ("text", "url", "state", "kind")} | {"n": new[f["n"]]} for f in facts if f["n"] in new],
                         "looked_at": {"companies": len(pool), "sectors": [s["name"] for s in plan["sectors"]], **count}, "order": [{"firm": by[p["c"]]["firm"], "sector": p["sector"], "why": p["why"]} for p in chosen["picks"]]})
    return {"analysts": analysts, "described": len(told), "check": {"sentences": check.sentences, "removed": check.removed, "second_model": check.second}}


def words(r: dict) -> list[str]:
    """Every text a reader sees, for the Korean version."""
    out = []
    for a in r["analysts"]:
        out += [a["headline"]] + [f["text"] for f in a["facts"]]
        for s in a["sectors"]:
            out += [s["name"], s["line"]] + [x["text"] for x in s["why"] + s["against"]] + [t for c in s["companies"] for t in (c["does"], c["why"])]
    out += [t for p in r["picks"] for t in (p["why"], p["does"], *[v["line"] for v in p["views"]])] + [x["why"] for x in r["dropped"]] + ([r["stopped"]] if r["stopped"] else [])
    return list(dict.fromkeys(x for x in out if x))


def brief(m: dict) -> dict:
    """What the report shows of a memo."""
    return {"memo": m["id"], "name": m["name"], "does": m["does"], "stage": m["stage"] and {k: m["stage"][k] for k in ("name", "date")},
            "views": [{"analyst": w["id"], "first": x["first"]["stance"], "final": x["final"]["stance"], "confidence": x["final"]["confidence"], "line": x["final"]["line"]} for w, x in zip(TEAM, m["partners"])]}


def finish(found: dict, picks: list[dict], dropped: list[dict], stopped: str, through: str, translator, now: datetime, taken: set[str]) -> dict:
    for a in found["analysts"]:
        a.pop("order", None)
    out = {"id": memo.new_id("week", now.date(), {f"week-{t}" for t in taken}).removeprefix("week-"), "written_at": now.isoformat(timespec="seconds"), "through": through, **found, "picks": picks, "dropped": dropped, "stopped": stopped}
    out["ko"] = translate(words(out), translator) if translator else {}
    return out


