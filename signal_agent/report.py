"""The weekly report: one chapter for each layer, and one for all four together.

Claude writes each chapter from the numbers of its layer, code checks every number, and Gemini checks every sentence.
A sentence that fails a check is removed, not repaired by guessing. What Claude thinks the facts mean is kept apart, as
"AI's view", with the fact it starts from and a page from the web. A report is never overwritten.
"""
from __future__ import annotations

import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import figures
from .budget import BudgetExceeded
from .crosscheck import load_prompt
from .models import ModelError, Rejected

GUIDE = json.loads((Path(__file__).resolve().parent.parent / "web" / "lib" / "guide.json").read_text())  # the site shows the same
ROW = ("name", "plain", "now", "before", "change", "yoy")
PLAIN = {"year": "percent_in_a_year", "quarter": "percent_in_3_months", "months": "months_of_orders_waiting", "full": "percent_of_factory_capacity_used"}
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def facts(layer_1: dict, layer_3: dict | None, filed: dict | None = None, raised: dict | None = None, hired: dict | None = None, patented: dict | None = None, spread: dict | None = None, short: dict | None = None, listed: dict | None = None) -> dict:
    papers = layer_1["papers"]
    pick = lambda rows, n: [{k: r[k] for k in ROW if r.get(k) is not None} for r in rows[:n]]
    total = next(c for c in papers["categories"] if c["code"] == "ALL")
    big = [c for c in papers["categories"] if "." in c["code"] and c["periods"]["month"]["before"] >= 100]
    big.sort(key=lambda c: c["periods"]["month"]["change"] or 0)
    category = lambda c: {"name": c["name"], "papers_in_4_weeks": c["periods"]["month"]["now"],
                          "change": c["periods"]["month"]["change"], "yoy": c["periods"]["month"]["yoy"]}
    out = {
        "week_through": papers["through"],
        "how_old_each_source_is": [{k: g[k] for k in ("name", "when", "shows", "limit")} for g in GUIDE],
        "all_papers": {p: total["periods"][p] for p in ("week", "month")},
        "keywords_rising_this_week": pick(papers["keywords"]["week"]["rising"], 8),
        "keywords_rising_in_4_weeks": pick(papers["keywords"]["month"]["rising"], 12),
        "keywords_rising_in_13_weeks": pick(papers["keywords"]["quarter"]["rising"], 6),
        "keywords_falling_in_4_weeks": pick(papers["keywords"]["month"]["falling"], 6),
        "categories_rising_in_4_weeks": [category(c) for c in reversed(big[-5:])],
        "categories_falling_in_4_weeks": [category(c) for c in big[:5]],
        "verdicts_of_two_models": [{
            "keyword": r["name"], "tag": r["tag"], "level": r["level"],
            "real_change": r["final"]["is_signal"] if r["final"] else None, "stage": r["final"]["stage"] if r["final"] else None,
            "reasons": {("Gemini", "Claude", "Third opinion")[("primary", "second", "judge").index(k)]: v["reason"] for k, v in r["opinions"].items()},
            "counts": [e["text"] for e in r["evidence"] if e["kind"] == "count"]} for r in layer_1["checked"].values()],
        "failed_sources": [n for l in (layer_1, layer_3 or {"sources": {}}) for n, s in l["sources"].items() if s["status"] != "ok"],
    }
    if filed and filed["highlights"]:
        start = (date.fromisoformat(papers["through"]) - timedelta(days=6)).isoformat()
        out["company_filings"] = [{"company": h["company"], "date": h["date"], "importance": h["importance"], "what_the_company_reports": h["what"]}
                                  for h in filed["highlights"] if h["date"] >= start][:12]
    if patented and patented.get("keywords"):
        out["patent_applications"] = {"published_through": patented["through"]} | {name: [
            {"keyword": r["name"], "what_it_is": r["plain"], "applications": r["now"], "change": r["change"], "yoy": r.get("yoy"), "filed_most_in_the_last_4_weeks": [f"{w['name']}: {w['count']}" for w in r.get("who", [])],
             "same_words_in_papers_over_the_same_period": {"papers": r["in_papers"]["now"], "change": r["in_papers"]["change"]} if r.get("in_papers") else "not rising there"} for r in [r for r in patented["keywords"][period]["rising"] if not r.get("one")][:10]]
            for name, period in (("rising_over_13_weeks", "quarter"), ("rising_over_52_weeks", "year"))}
    if short and short.get("bottlenecks"):
        out["shortages"] = {"note": "Seen in one to three places: official numbers, company filings, news. A price rise alone can also come from costs, tariffs or weather.", "running_short": [
            {"product": b["name"], "what_it_is": b["plain"], "seen_in": b["places"], "companies_that_report_the_shortage": b["said_by"], "pieces_of_evidence_that_say_it_gets": {"worse": v["worse"], "no_direction_given": v["steady"], "easier": v["easing"]} if (v := b.get("voices")) else None,
             "official_numbers": [{PLAIN.get(k, k): n[k] for k in ("name", "kind", "year", "quarter", "months", "full") if k in n} for n in b["numbers"][:2]]} for b in short["bottlenecks"][:12]],
            "prices_that_just_began_to_rise": [{"product": s["name"], "percent_in_3_months": s["quarter"], "percent_in_a_year": s["year"]} for s in short.get("starting", [])[:8]]}
    if spread and spread.get("topics"):
        names = {c["id"]: c["name"] for c in spread["communities"]}
        out["communities"] = {"through": spread["through"], "topics": [
            {"topic": t["name"], "what_it_is": t["plain"], "score_of_100": t["score"], "stage": t["stage"], "score_rising_for_weeks": t["streak"], "rising_in": [names[c] for c in t["joined"]],
             "people_in_4_weeks": t["people"], "experts_who_wrote_about_it": [m["expert"] for m in t["experts"]], "passed_all_four_tests": t["signal"], "several_signs_at_once": t["jackpot"]}
            for t in spread["topics"] if t["stage"] in ("early", "spreading", "hot")][:10],
            "rising_in_single_communities": [{"community": names[c], "keywords": [{"keyword": r["name"], "what_it_is": r["plain"], "people_in_4_weeks": r["now"], "weeks_in_a_row": r["streak"]} for r in rows[:4]]}
                                             for c, rows in (spread.get("rising") or {}).items() if rows],
            "limit": "Our own study could not tell from half a year of talk which topics last. A rise shows what people talk about now."}
    if hired and hired.get("postings"):
        rows = hired["postings"]["rows"]
        brief = lambda r: {"occupation": r["name"], "four_week_change": r["periods"]["month"]["change"], "yoy": r["periods"]["month"]["yoy"], "largest_in_two_years": r["record"]}
        out["job_postings"] = {"through": hired["postings"]["through"], "all": brief(rows[0]), "rising": [brief(r) for r in rows[1:6]], "falling": [brief(r) for r in rows[:-6:-1]]}
    if raised and raised.get("industries"):
        start = (date.fromisoformat(papers["through"]) - timedelta(days=6)).isoformat()
        out["private_raises"] = {
            "industries_in_13_weeks": [{"industry": i["name"], "raises": i["periods"]["quarter"]["count"]["now"], "change": i["periods"]["quarter"]["count"]["change"],
                                        "yoy": i["periods"]["quarter"]["count"].get("yoy")} for i in raised["industries"][:12]],
            "unusual_raises": [{"company": h["name"], "industry": h["industry"], "dollars": f"{h['sold']:,}", "million_dollars": round(h["sold"] / 1e6, 1), "incorporated": h["founded"] or None,
                                "why": h["why"], "from_the_web": h["note"]["does"] if h["note"] and h["note"]["found"] else None} for h in raised["highlights"] if h["date"] >= start][:10]}
    if layer_3 and layer_3.get("census"):
        out["business_applications"] = {
            "latest_month": layer_3["census"]["latest_month"],
            "sectors": [{"name": s["name"], "applications_in_3_months": s["applications_3m"], "yoy": s["yoy_3m"],
                         "likely_employers_yoy": s["employer_yoy_3m"], "direction_changed": s["direction_changed"]}
                        for s in layer_3["census"]["sectors"] if s["code"] != "NONAICS"]}
        out["business_applications"]["covers"] = "The sectors cover the whole United States. Only the list of new companies below covers one state."
        state = layer_3.get("connecticut") or {}
        if state.get("rising"):
            out["business_applications"]["new_companies_in_connecticut"] = {"from": state["from"], "to": state["to"], "rising_industries": [
                {"industry": r["name"], "new_companies": r["now"], "a_year_ago": r["before"], "yoy": r["yoy"]} for r in state["rising"][:6]]}
    if listed and listed.get("companies"):
        out["companies_named_by_the_layers"] = [{"company": c["name"], "ticker": c["ticker"] or None, "layers": c["layers"], "what_it_does": c["does"] or None, "signals": [f"Layer {s['layer']}, {s['kind']}: {s['text']}" for s in c["signals"][:6]]}
                                                for c in listed["companies"][:40] if c["apart"] > 1 or c["layers"] != [1]][:25]
    return out


CHAPTERS = {
    1: ("Technology", ("all_papers", "keywords_rising_this_week", "keywords_rising_in_4_weeks", "keywords_rising_in_13_weeks", "keywords_falling_in_4_weeks", "categories_rising_in_4_weeks", "categories_falling_in_4_weeks",
                       "verdicts_of_two_models", "company_filings", "patent_applications", "private_raises", "job_postings")),
    2: ("Spread", ("communities",)),
    3: ("Formation", ("business_applications",)),
    4: ("Bottlenecks", ("shortages",)),
}
SOURCES = {1: ("Patents", "Papers", "Company filings", "Private raises", "Job postings"), 2: ("Communities",), 3: ("Business applications",), 4: ("Shortages",)}
# What is compared with the last report: (chapter, where the rows are, what names a row, what else may change)
COMPARED = ((1, ("keywords_rising_in_4_weeks",), "name", ()), (1, ("patent_applications", "rising_over_13_weeks"), "keyword", ()), (1, ("private_raises", "unusual_raises"), "company", ()),
            (2, ("communities", "topics"), "topic", ("stage", "score_of_100")), (3, ("business_applications", "sectors"), "name", ("applications_in_3_months", "yoy")),
            (4, ("shortages", "running_short"), "product", ("companies_that_report_the_shortage",)))


def changes(now: dict, before: dict | None) -> dict[int, dict]:
    """What is new, gone or different since the last report. Counted by code, so the writer cannot imagine a change."""
    out: dict[int, dict] = {n: {"compared_with": before["week_through"] if before else "This is the first report of this kind, so there is nothing to compare with."} for n in CHAPTERS}
    if not before:
        return out

    def rows(data: dict, path: tuple[str, ...], name: str) -> dict | None:
        for p in path:
            data = data.get(p) if isinstance(data, dict) else None
        return {r[name]: r for r in data} if isinstance(data, list) else None
    for chapter, path, name, watched in COMPARED:
        a, b = rows(now, path, name), rows(before, path, name)
        if a is None:
            continue
        if b is None:
            out[chapter][path[-1]] = "Not in the last report, so all of it is new."
            continue
        found = {"new": [n for n in a if n not in b][:12], "gone": [n for n in b if n not in a][:12],
                 "different": [{name: n} | {k: {"before": b[n][k], "now": a[n][k]} for k in watched if b[n].get(k) != a[n].get(k) and k in b[n]} for n in a if n in b and any(b[n].get(k) != a[n].get(k) and k in b[n] for k in watched)][:12]}
        out[chapter][path[-1]] = {k: v for k, v in found.items() if v} or "No change."
    return out


def chapter_facts(data: dict, number: int) -> dict:
    return {"week_through": data["week_through"], "how_old_each_source_is": [g for g in data["how_old_each_source_is"] if g["name"] in SOURCES[number]],
            **{k: data[k] for k in CHAPTERS[number][1] if k in data}, "changes_since_the_last_report": data.get("changes", {}).get(number) or data.get("changes", {}).get(str(number))}


def _numbers(text: str) -> set[str]:
    # 1,200 and 1200 are one number, and so are 30.0 and 30.
    return {f"{float(n.replace(',', '')):g}" for n in NUMBER.findall(text)}


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\d\"“])", text.strip()) if s]


def _json(text: str) -> dict:
    # A model sometimes writes a line before or after the JSON.
    start, end = text.find("{"), text.rfind("}")
    try:
        data = json.loads(text[start:end + 1])
    except ValueError as e:
        raise ModelError(f"Reply was not valid JSON ({len(text)} letters, ends with {text[-40:]!r})") from e
    if not isinstance(data, dict):
        raise ModelError("Reply was not a JSON object")
    return data


def _texts(v) -> list[str]:
    return [str(x).strip() for x in v if str(x).strip()]


BACK = re.compile(r"\b(?:this|that|these|those|it|its|they|them|their|both|such)\b", re.I)


def _keep(text: str, keep) -> str:
    """A sentence that points back to a removed one ("Treat that with caution") goes too."""
    out, lost = [], False
    for s in sentences(text):
        lost = not keep(s) or lost and bool(BACK.search(s))
        if not lost:
            out.append(s)
    return " ".join(out)


def texts(report: dict) -> list[str]:
    """Every text that is checked against the data. Views are left out, because they are Claude's own."""
    out = list(report.get("summary", []))
    for c in report.get("chapters", []):
        out += c["updates"] + c["changes"] + [i["because"] for i in c["insights"]]
    out += [x["text"] for x in report.get("trends", [])] + [i["because"] for i in report.get("insights", [])] + [c["why"] for c in report.get("companies", [])]
    out += [p for s in report.get("sections", []) for p in s["paragraphs"]]  # reports before December 27, 2026
    return out + report.get("doubts", []) + report.get("watch", [])


def _all(report: dict) -> list[str]:
    return [s for t in texts(report) for s in sentences(t)]


class Check:
    """Numbers are checked by code and meaning by a second model. It counts what was taken out."""

    def __init__(self, checker):
        self.checker, self.sentences, self.removed, self.second = checker, 0, 0, True

    def clean(self, rows: list[str], source: str, headline: str = "") -> list[str]:
        """The same rows without unsupported sentences. An empty text means that nothing was left."""
        allowed = _numbers(source)
        listed = [s for r in rows for s in sentences(r)]
        wrong = {s for s in listed if not _numbers(s) <= allowed}
        for s in wrong:
            print(f"Removed, a number is not in the data: {s}")
        ask = ([headline] if headline else []) + [s for s in listed if s not in wrong]
        try:
            body = json.dumps([{"n": i, "text": s} for i, s in enumerate(ask)], ensure_ascii=False)
            reply = _json(self.checker.ask(load_prompt("report_check"), f"<facts>\n{source}\n</facts>\n<sentences>\n{body}\n</sentences>", 4096).text)
            bad = {r["n"]: str(r.get("why", "")) for r in reply["unsupported"] if isinstance(r, dict) and isinstance(r.get("n"), int)}
        except (ModelError, BudgetExceeded, KeyError, TypeError):
            bad, self.second = {}, False
        if headline and 0 in bad:
            raise ModelError(f"The headline \"{headline}\" is not supported by the data: {bad[0]}")
        for i, why in bad.items():
            if 0 <= i < len(ask):
                print(f"Removed, {why}: {ask[i]}")
                wrong.add(ask[i])
        self.sentences += len(listed)
        self.removed += sum(s in wrong for s in listed)
        return [_keep(r, lambda s: s not in wrong) for r in rows]


def _twice(job, tries: int = 2):
    """A draft that fails as a whole is written once more, and the writer is told why."""
    problems: list[str] = []
    for _ in range(tries):
        try:
            return job(f"\nYour last draft was refused. Reason: {problems[-1]}. Write it again without this fault." if problems else "")
        except ModelError as e:
            problems.append(str(e)[:300])
            print(f"Attempt failed: {e}", flush=True)
    raise ModelError(" | ".join(problems))


def _title(text, source: str) -> str:
    text = str(text).strip()
    if not text:
        raise ModelError("The headline was empty")
    if not _numbers(text) <= _numbers(source):
        raise ModelError(f"The headline \"{text}\" has a number that is not in the data")
    return text


def chapter(number: int, data: dict, writer, check: Check) -> dict:
    source = json.dumps(chapter_facts(data, number), ensure_ascii=False)

    def job(again: str) -> dict:
        raw = _json(writer.ask(load_prompt("report_chapter"), f"<layer>{number}: {CHAPTERS[number][0]}</layer>\n<facts>\n{source}\n</facts>{again}", 5000).text)
        try:
            title, updates, changed = _title(raw["title"], source), _texts(raw["updates"]), _texts(raw["changes"])
        except (KeyError, TypeError) as e:
            raise ModelError("The chapter had missing parts") from e
        rows = check.clean(updates + changed, source, title)
        out = {"layer": number, "name": CHAPTERS[number][0], "title": title, "updates": [r for r in rows[:len(updates)] if r], "changes": [r for r in rows[len(updates):] if r], "insights": []}
        if not out["updates"]:
            raise ModelError("Too little of the chapter passed the checks")
        return out
    return _twice(job)


def views(facts_: dict, text: list[str], searcher, check: Check, sleep=None) -> list[dict]:
    """What the facts may mean, in Claude's own judgment. Each view names its fact, and its background needs a page that was found."""
    if searcher is None:
        return []
    source = json.dumps(facts_, ensure_ascii=False)
    question = f"<facts>\n{source}\n</facts>\n<chapter>\n{json.dumps(text, ensure_ascii=False)}\n</chapter>"
    try:
        try:
            reply, found = searcher.search(load_prompt("report_views"), question, 3, 3000)
        except Rejected as e:
            if "HTTP 429" not in str(e):
                raise
            (sleep or time.sleep)(65)  # The limit is per minute, and pages found in a search count.
            reply, found = searcher.search(load_prompt("report_views"), question, 3, 3000)
        rows = [r for r in _json(reply.text)["views"] if str(r.get("view", "")).strip() and str(r.get("because", "")).strip()][:3]
    except (ModelError, BudgetExceeded, KeyError, TypeError, AttributeError) as e:
        print(f"No views: {type(e).__name__} {str(e)[:150]}", flush=True)
        return []
    allowed, out = _numbers(source), []
    because = check.clean([str(r["because"]).strip() for r in rows], source)
    for r, reason in zip(rows, because):
        # A number from the web cannot be checked by code, so views and backgrounds carry none of their own.
        view, back = (_keep(str(r.get(k, "")).strip(), lambda s: _numbers(s) <= allowed) for k in ("view", "background"))
        if view and reason:
            out.append({"view": view, "because": reason} | ({"background": back, "source": {"title": found[r["source"]][:140], "url": r["source"]}} if back and r.get("source") in found else {}))
    return out


def together(data: dict, chapters: list[dict], writer, check: Check) -> dict:
    """The last chapter: what the four layers show when they are read side by side, and which companies fit."""
    known = {c["company"]: c for c in data.get("companies_named_by_the_layers", [])}
    facts_ = {"week_through": data["week_through"], "how_old_each_source_is": data["how_old_each_source_is"], "chapters": [{k: c[k] for k in ("layer", "name", "title", "updates", "changes")} for c in chapters],
              "layers": {f"Layer {n}": chapter_facts(data, n) | {"how_old_each_source_is": []} for n in CHAPTERS}, "companies_named_by_the_layers": list(known.values())}
    source = json.dumps(facts_, ensure_ascii=False)

    def job(again: str) -> dict:
        raw = _json(writer.ask(load_prompt("report"), f"<facts>\n{source}\n</facts>{again}", 6000).text)
        try:
            title, summary, doubts, watch = _title(raw["headline"], source), _texts(raw["summary"]), _texts(raw["doubts"]), _texts(raw["watch"])
            trends = [{"title": str(x["title"]).strip(), "text": str(x["text"]).strip(), "layers": sorted({n for n in x["layers"] if n in CHAPTERS})} for x in raw["trends"] if str(x["text"]).strip()]
            firms = [{"name": x["name"], "why": str(x["why"]).strip()} for x in raw["companies"] if x.get("name") in known and str(x.get("why", "")).strip()]
        except (KeyError, TypeError, AttributeError) as e:
            raise ModelError("The last chapter had missing parts") from e
        parts = [summary, [x["text"] for x in trends], [x["why"] for x in firms], doubts, watch]
        rows, cut = check.clean([r for p in parts for r in p], source, title), []
        for p in parts:
            cut.append(rows[:len(p)])
            rows = rows[len(p):]
        good = lambda items, key, texts_: [i | {key: x} for i, x in zip(items, texts_) if x and _numbers(i.get("title", "")) <= _numbers(source)]
        out = {"headline": title, "summary": [x for x in cut[0] if x], "trends": good(trends, "text", cut[1]), "doubts": [x for x in cut[3] if x], "watch": [x for x in cut[4] if x],
               "companies": [f | {"ticker": known[f["name"]]["ticker"], "layers": known[f["name"]]["layers"], "signals": known[f["name"]]["signals"]} for f in good(firms, "why", cut[2])]}
        if not out["summary"] or not out["trends"]:
            raise ModelError("Too little of the report passed the checks")
        return out
    return _twice(job) | {"insights": [], "facts": facts_}


def write(data: dict, writer, checker, searcher=None, now: datetime | None = None, sleep=None) -> dict:
    """Four chapters, then the one that reads them together. A chapter that cannot be written says so, and the others go on."""
    now, check, chapters, lost = now or datetime.now(timezone.utc), Check(checker), [], []
    for n, (name, keys) in CHAPTERS.items():
        if not any(data.get(k) for k in keys):
            lost.append({"layer": n, "name": name, "why": "This layer had no data this week."})
            continue
        try:
            c = chapter(n, data, writer, check)
            c["insights"] = views(chapter_facts(data, n), c["updates"] + c["changes"], searcher, check, sleep)
            chapters.append(c)
        except ModelError as e:
            lost.append({"layer": n, "name": name, "why": f"It did not pass the checks: {str(e)[:160]}"})
    if not chapters:
        raise ModelError("No chapter could be written: " + " | ".join(x["why"] for x in lost))
    last = together(data, chapters, writer, check)
    facts_ = last.pop("facts")
    last["insights"] = views({k: facts_[k] for k in ("week_through", "chapters", "companies_named_by_the_layers")}, [last["headline"], *last["summary"], *(x["text"] for x in last["trends"])], searcher, check, sleep)
    end = date.fromisoformat(data["week_through"])
    year, week, _ = end.isocalendar()
    return {"id": f"{year}-W{week:02d}", "through": data["week_through"], "written_at": now.isoformat(timespec="seconds"), **last, "chapters": chapters, "missing": lost,
            "check": {"second_model": check.second, "sentences": check.sentences, "removed": check.removed},
            "tables": {"rising": data["keywords_rising_in_4_weeks"], "falling": data["keywords_falling_in_4_weeks"],
                       "categories": data["categories_rising_in_4_weeks"] + data["categories_falling_in_4_weeks"][::-1]}}


def new_id(base: str, taken: set[str]) -> str:
    """A report is never overwritten. A second one for the same week is called r2."""
    n = 1
    while (base if n == 1 else f"{base}-r{n}") in taken:
        n += 1
    return base if n == 1 else f"{base}-r{n}"


# ---- Korean ----------------------------------------------------------------

def _words(report: dict) -> list[str]:
    """Every text a reader sees, once."""
    out = [report["headline"], *texts(report)]
    for c in report["chapters"]:
        out += [c["title"]] + [x for i in c["insights"] for x in (i["view"], i.get("background", ""))]
    out += [x for i in report["insights"] for x in (i["view"], i.get("background", ""))] + [x["title"] for x in report["trends"]] + [s for c in report["companies"] for s in c["signals"]]
    out += [f[k] for f in report.get("figures", []) for k in ("title", "note")] + [f["ref"] for f in report.get("figures", []) if f.get("ref")] + [x["why"] for x in report["missing"]]
    return list(dict.fromkeys(x for x in out if x))


def korean(report: dict, model, size: int = 3000) -> dict[str, str]:
    return translate(_words(report), model, size)


def translate(todo: list[str], model, size: int = 3000) -> dict[str, str]:
    """{English: Korean}. A translation that changed a number is refused, and that text stays English."""
    out: dict[str, str] = {}

    def ask(part: list[str]) -> None:
        try:
            rows = _json(model.ask(load_prompt("report_korean"), "<texts>\n" + json.dumps([{"n": n, "text": x} for n, x in enumerate(part)], ensure_ascii=False) + "\n</texts>", 8000).text)["rows"]
            for r in rows:
                text = part[r["n"]] if isinstance(r.get("n"), int) and 0 <= r["n"] < len(part) else None
                ko = str(r.get("ko", "")).strip()
                # Small numbers may appear, because "four weeks" is written with a digit in Korean.
                if text and re.search(r"[가-힣]", ko) and _numbers(text) <= _numbers(ko) and all(float(n) <= 60 for n in _numbers(ko) - _numbers(text)):
                    out[text] = ko
                elif text:
                    print(f"Translation refused: {text[:80]}", flush=True)
        except (ModelError, KeyError, TypeError, ValueError) as e:
            print(f"Not translated: {type(e).__name__} {str(e)[:120]}", flush=True)
            if len(part) > 1:  # often one text broke the answer for all
                ask(part[:len(part) // 2])
                ask(part[len(part) // 2:])
    try:
        for _ in range(2):
            part: list[str] = []
            for x in [x for x in todo if x not in out] + [None]:
                if part and (x is None or sum(map(len, part)) + len(x) > size):
                    ask(part)
                    part = []
                part.append(x)
    except BudgetExceeded:
        print("::warning title=Korean::The month's limit was reached", flush=True)
    print(f"::notice title=Korean::{len(out)} of {len(todo)} texts", flush=True)
    return out


LABELS = {
    "en": {"head": "Signal Agent weekly report, {id}. Data through {through}.", "layer": "Layer {n}: {name}", "updates": "What was updated", "changes": "What changed", "view": "AI's view", "because": "Based on", "background": "Background",
           "all": "All four layers together", "trends": "Trends worth watching", "companies": "Companies that fit", "layers": "Layers {x}", "missing": "Not in this report", "doubts": "What could make this wrong", "watch": "What to check next",
           "view_note": "This is Claude's own reading of the facts, not a fact and not a forecast.", "firm_note": "They appear because the layers name them. This is not advice to invest.",
           "guide": "How to read the sources", "guide_note": "They do not speak about the same moment.", "up": "Keywords rising", "down": "Keywords falling", "fields": "Research fields", "columns": ("Papers, 4 weeks", "Change", "Year on year"),
           "source": ("Source", "When it is from", "What it shows", "What it does not show"),
           "end": "Written by Claude from counts made by code. Code checked every number. {second} Sentences removed by these checks: {removed}. Sources: arXiv, USPTO, SEC, Indeed Hiring Lab (CC BY 4.0), US Bureau of Labor Statistics, US Census Bureau, Federal Reserve, and public communities. This is not investment advice.",
           "second": ("Gemini checked every sentence that states a fact.", "The second model was unavailable, so sentences were not cross-checked.")},
    "ko": {"head": "Signal Agent 주간 보고서, {id}. {through}까지의 자료.", "layer": "Layer {n}: {name}", "updates": "업데이트", "changes": "달라진 점", "view": "AI의 해석", "because": "근거", "background": "배경",
           "all": "네 층을 함께 보면", "trends": "눈여겨볼 흐름", "companies": "맞는 기업", "layers": "Layer {x}", "missing": "이번에 빠진 것", "doubts": "틀릴 수 있는 이유", "watch": "다음에 확인할 것",
           "view_note": "사실이나 예측이 아니라, Claude가 자료를 읽고 낸 해석입니다.", "firm_note": "층에 이름이 나온 회사들입니다. 투자 권유가 아닙니다.",
           "guide": "출처 읽는 법", "guide_note": "출처마다 말하는 시점이 다릅니다.", "up": "늘어난 키워드", "down": "줄어든 키워드", "fields": "연구 분야", "columns": ("논문 수, 4주", "변화", "1년 전 대비"),
           "source": ("출처", "언제의 자료인가", "보여주는 것", "보여주지 않는 것"),
           "end": "코드가 센 숫자로 Claude가 썼고, 모든 숫자는 코드가 다시 확인했습니다. {second} 이 과정에서 지운 문장: {removed}개. 한국어는 영어 보고서를 AI가 옮긴 것입니다. 출처: arXiv, USPTO, SEC, Indeed Hiring Lab (CC BY 4.0), US Bureau of Labor Statistics, US Census Bureau, Federal Reserve, 공개 커뮤니티. 투자 권유가 아닙니다.",
           "second": ("사실을 말하는 문장은 Gemini가 모두 확인했습니다.", "두 번째 모델을 쓸 수 없어 문장을 교차 확인하지 못했습니다.")}}


def pdf(report: dict, path: Path, lang: str = "en") -> None:
    from html import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import KeepTogether, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    # DejaVu has the Greek letters and signs that turn up in names of research topics.
    font, bold = "Helvetica", "Helvetica-Bold"
    folder = Path("/usr/share/fonts/truetype/dejavu")
    if (folder / "DejaVuSans.ttf").exists():
        pdfmetrics.registerFont(TTFont("Body", folder / "DejaVuSans.ttf"))
        pdfmetrics.registerFont(TTFont("BodyBold", folder / "DejaVuSans-Bold.ttf"))
        font, bold = "Body", "BodyBold"
    if lang == "ko":
        folder = Path("/usr/share/fonts/truetype/nanum")
        pdfmetrics.registerFont(TTFont("Korean", folder / "NanumGothic.ttf"))
        pdfmetrics.registerFont(TTFont("KoreanBold", folder / "NanumGothicBold.ttf"))
        font, bold = "Korean", "KoreanBold"
    L, words = LABELS[lang], report.get("ko", {}) if lang == "ko" else {}
    say = lambda text: words.get(text, text)
    ink, soft, line = colors.HexColor("#14212b"), colors.HexColor("#566672"), colors.HexColor("#d5dde2")
    style = lambda name, size, lead, **k: ParagraphStyle(name, fontName=k.pop("fontName", font), fontSize=size, leading=lead, textColor=k.pop("textColor", ink), **k)
    body, small = style("b", 10, 15, spaceAfter=7), style("s", 8, 11.5, textColor=soft)
    h1, h2 = style("h1", 20, 25, fontName=bold, spaceAfter=8), style("h2", 12.5, 16, fontName=bold, keepWithNext=1, spaceBefore=12, spaceAfter=5)
    cell, head = style("c", 8.3, 11), style("ch", 8, 10.5, textColor=soft, alignment=2)
    right = style("cr", 8.3, 11, alignment=2)
    P = lambda t, s=body: Paragraph(escape(str(t)), s)
    sign = lambda v: "–" if v is None else f"{v:+,.1f}%"

    def table(title: str, rows: list[dict], columns: list[tuple[str, str]]) -> list:
        if not rows:
            return []
        data = [[P("", head)] + [P(label, head) for label, _ in columns]]
        for r in rows:
            data.append([P(r["name"], cell)] + [P(sign(r.get(k)) if k in ("change", "yoy") else f"{r[k]:,}", right) for _, k in columns])
        t = Table(data, colWidths=[3.05 * inch] + [1.15 * inch] * 3, repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, line), ("LEFTPADDING", (0, 0), (0, -1), 0), ("RIGHTPADDING", (-1, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        return [KeepTogether([P(title, h2), t])]

    bullets = lambda items: ListFlowable([ListItem(P(i), leftIndent=14) for i in items], bulletType="bullet", bulletFontSize=6, leftIndent=14)
    story = [P(L["head"].format(id=report["id"], through=report["through"]), small), Spacer(1, 6), P(say(report["headline"]), h1), P(" ".join(map(say, report["summary"])))]
    charts, wide = {f["id"]: f for f in report.get("figures", [])}, letter[0] - 1.8 * inch
    part = style("part", 15, 20, fontName=bold, keepWithNext=1, spaceBefore=18, spaceAfter=4)
    h3 = style("h3", 9.5, 13, fontName=bold, keepWithNext=1, spaceBefore=6, spaceAfter=4)
    aside = style("a", 9.5, 14, leftIndent=12, spaceAfter=5)
    chart = lambda f: KeepTogether([P(say(f["title"]), h3), figures.draw(f | ({"ref": say(f["ref"])} if f.get("ref") else {}), wide, font, bold), P(say(f["note"]), small), Spacer(1, 10)])

    def seen(rows: list[dict]) -> list:
        """Views are set apart, so nobody takes them for facts."""
        if not rows:
            return []
        parts = [P(L["view"], h3), P(L["view_note"], small), Spacer(1, 4)]
        for i in rows:
            parts.append(P(say(i["view"]), aside))
            parts.append(P(f"{L['because']}: {say(i['because'])}", style("a2", 8.5, 12.5, leftIndent=12, textColor=soft, spaceAfter=2)))
            if i.get("background"):
                link = f'<link href="{escape(i["source"]["url"], quote=True)}" color="#1769d2">{escape(i["source"]["title"])}</link>'
                parts.append(Paragraph(f"{L['background']}: {escape(say(i['background']))} {link}", style("a3", 8.5, 12.5, leftIndent=12, textColor=soft, spaceAfter=8)))
        return parts
    story.append(P(L["all"], part))
    if report["trends"]:
        story.append(P(L["trends"], h2))
        for x in report["trends"]:
            story.append(KeepTogether([P(say(x["title"]), h3), P(say(x["text"])), P(L["layers"].format(x=", ".join(map(str, x["layers"]))), small)]))
    story += seen(report["insights"])
    if report["companies"]:
        story += [P(L["companies"], h2), P(L["firm_note"], small), Spacer(1, 4)]
        for c in report["companies"]:
            story.append(KeepTogether([P(c["name"] + (f" ({c['ticker']})" if c["ticker"] else ""), h3), P(say(c["why"])), P(L["layers"].format(x=", ".join(map(str, c["layers"]))), small)]))
    for c in report["chapters"]:
        story += [P(L["layer"].format(n=c["layer"], name=c["name"]), part), P(say(c["title"]), h2)]
        for key in ("updates", "changes"):
            if c[key]:
                story += [KeepTogether([P(L[key], h3), P(say(c[key][0]))])] + [P(say(p)) for p in c[key][1:]]
        story += seen(c["insights"]) + [chart(charts[i]) for i in c.get("figures", []) if i in charts]
    if report["missing"]:
        story.append(KeepTogether([P(L["missing"], h2), bullets([f"{L['layer'].format(n=x['layer'], name=x['name'])}. {say(x['why'])}" for x in report["missing"]])]))
    for key in ("doubts", "watch"):
        if report[key]:
            story.append(KeepTogether([P(L[key], h2), bullets(list(map(say, report[key])))]))
    counted = list(zip(L["columns"], ("now", "change", "yoy")))
    story += table(L["up"], report["tables"]["rising"], counted) + table(L["down"], report["tables"]["falling"], counted)
    story += table(L["fields"], report["tables"]["categories"], [(L["columns"][0], "papers_in_4_weeks"), *counted[1:]])
    if lang == "en":  # the guide is a page of the site, in English
        guide = Table([[P(h, style(f"g{i}", 8, 10.5, textColor=soft)) for i, h in enumerate(L["source"])]]
                      + [[P(g[k], cell) for k in ("name", "when", "shows", "limit")] for g in GUIDE], colWidths=[1.0 * inch, 1.15 * inch, 1.75 * inch, 2.7 * inch], repeatRows=1, hAlign="LEFT")
        guide.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, line), ("LEFTPADDING", (0, 0), (0, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story.append(KeepTogether([P(L["guide"], h2), P(L["guide_note"]), guide]))
    c = report["check"]
    story += [Spacer(1, 14), P(L["end"].format(second=L["second"][0 if c["second_model"] else 1], removed=c["removed"]), small)]

    def footer(canvas, doc):
        canvas.setFont(font, 8)
        canvas.setFillColor(soft)
        canvas.drawRightString(letter[0] - 0.9 * inch, 0.55 * inch, str(doc.page))

    path.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(path), pagesize=letter, leftMargin=0.9 * inch, rightMargin=0.9 * inch, topMargin=0.85 * inch, bottomMargin=0.9 * inch,
                      title=f"Signal Agent weekly report {report['id']}", author="Signal Agent").build(story, onFirstPage=footer, onLaterPages=footer)
