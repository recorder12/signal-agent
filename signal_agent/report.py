"""The weekly report. Claude writes it from the numbers, code checks every number, Gemini checks every sentence.

A sentence that fails a check is removed, not repaired by guessing.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import figures
from .budget import BudgetExceeded
from .crosscheck import load_prompt
from .models import ModelError

GUIDE = json.loads((Path(__file__).resolve().parent.parent / "web" / "lib" / "guide.json").read_text())  # the site shows the same
ROW = ("name", "plain", "now", "before", "change", "yoy")
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def facts(layer_1: dict, layer_3: dict | None, filed: dict | None = None, raised: dict | None = None, hired: dict | None = None, patented: dict | None = None, spread: dict | None = None, short: dict | None = None) -> dict:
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
            {"product": b["name"], "what_it_is": b["plain"], "seen_in": b["places"], "direction": {"worse": "getting worse"}.get(b["way"], b["way"]), "companies_that_say_so": b["said_by"],
             "numbers": [{k: n[k] for k in ("name", "kind", "year", "quarter", "months", "full") if k in n} for n in b["numbers"][:2]]} for b in short["bottlenecks"][:12]]}
    if spread and spread.get("topics"):
        names = {c["id"]: c["name"] for c in spread["communities"]}
        out["communities"] = {"through": spread["through"], "topics": [
            {"topic": t["name"], "what_it_is": t["plain"], "score_of_100": t["score"], "stage": t["stage"], "score_rising_for_weeks": t["streak"], "rising_in": [names[c] for c in t["joined"]],
             "people_in_4_weeks": t["people"], "experts_who_wrote_about_it": [m["expert"] for m in t["experts"]], "passed_all_four_tests": t["signal"], "several_signs_at_once": t["jackpot"]}
            for t in spread["topics"] if t["stage"] in ("early", "spreading")][:10]}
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
    out["figures_you_can_place"] = [{"id": f["id"], "title": f["title"]} for f in figures.build(layer_1, raised, hired, patented)]
    if layer_3 and layer_3.get("census"):
        out["business_applications"] = {
            "latest_month": layer_3["census"]["latest_month"],
            "sectors": [{"name": s["name"], "applications_in_3_months": s["applications_3m"], "yoy": s["yoy_3m"],
                         "likely_employers_yoy": s["employer_yoy_3m"], "direction_changed": s["direction_changed"]}
                        for s in layer_3["census"]["sectors"] if s["code"] != "NONAICS"]}
    return out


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


def _draft(raw: dict) -> dict:
    try:
        texts = lambda v: [str(x).strip() for x in v if str(x).strip()]
        out = {"headline": str(raw["headline"]).strip(), "summary": texts(raw["summary"]),
               "sections": [{"title": str(s["title"]).strip(), "paragraphs": texts(s["paragraphs"]), "figure": str(s.get("figure") or "")} for s in raw["sections"]],
               "doubts": texts(raw["doubts"]), "watch": texts(raw["watch"])}
    except (KeyError, TypeError) as e:
        raise ModelError("The report had missing parts") from e
    if not out["headline"] or not out["sections"]:
        raise ModelError("The report was empty")
    return out


BACK = re.compile(r"\b(?:this|that|these|those|it|its|they|them|their|both|such)\b", re.I)


def _keep(text: str, keep) -> str:
    """A sentence that points back to a removed one ("Treat that with caution") goes too."""
    out, lost = [], False
    for s in sentences(text):
        lost = not keep(s) or lost and bool(BACK.search(s))
        if not lost:
            out.append(s)
    return " ".join(out)


def _map(report: dict, keep) -> dict:
    """Rebuilds the report with only the sentences for which keep(sentence) is true."""
    clean = lambda texts: [t for t in (_keep(p, keep) for p in texts) if t]
    sections = [s | {"paragraphs": clean(s["paragraphs"])} for s in report["sections"]]
    return report | {"summary": clean(report["summary"]), "sections": [s for s in sections if s["paragraphs"]],
                     "doubts": clean(report["doubts"]), "watch": clean(report["watch"])}


def _all(report: dict) -> list[str]:
    texts = report["summary"] + [p for s in report["sections"] for p in s["paragraphs"]] + report["doubts"] + report["watch"]
    return [s for t in texts for s in sentences(t)]


def place(report: dict, charts: list[dict]) -> dict:
    """Each chart appears once: in the section the writer chose, or after the text."""
    left = {f["id"]: f for f in charts}
    sections = [s | {"figure": s.get("figure", "") if left.pop(s.get("figure", ""), None) else ""} for s in report["sections"]]
    return report | {"sections": sections, "figures": charts, "more_figures": list(left)}


def write(data: dict, writer, checker, now: datetime | None = None, tries: int = 2) -> dict:
    """A draft that fails as a whole is written once more, and the writer is told why. Failed attempts are named in the report."""
    problems: list[str] = []
    for _ in range(tries):
        try:
            return _attempt(data, writer, checker, now, problems)
        except ModelError as e:
            problems.append(str(e)[:300])
            print(f"Attempt failed: {e}", flush=True)
    raise ModelError(" | ".join(problems))


def _attempt(data: dict, writer, checker, now: datetime | None, problems: list[str]) -> dict:
    now = now or datetime.now(timezone.utc)
    source = json.dumps(data, ensure_ascii=False)
    allowed = _numbers(source)
    draft = _draft(_json(writer.ask(load_prompt("report"), f"<facts>\n{source}\n</facts>" + (f"\nYour last draft was refused. Reason: {problems[-1]}. Write it again without this fault." if problems else ""), 8000).text))
    if not _numbers(draft["headline"]) <= allowed:
        raise ModelError(f"The headline \"{draft['headline']}\" has a number that is not in the data")
    removed = [s for s in _all(draft) if not _numbers(s) <= allowed]
    draft = _map(draft, lambda s: _numbers(s) <= allowed)
    rows = [draft["headline"]] + _all(draft)
    checked = True
    try:
        listed = json.dumps([{"n": i, "text": s} for i, s in enumerate(rows)], ensure_ascii=False)
        reply = _json(checker.ask(load_prompt("report_check"), f"<facts>\n{source}\n</facts>\n<sentences>\n{listed}\n</sentences>", 4096).text)
        bad = {r["n"]: str(r.get("why", "")) for r in reply["unsupported"] if isinstance(r, dict) and isinstance(r.get("n"), int)}
    except (ModelError, BudgetExceeded, KeyError, TypeError):
        bad, checked = {}, False
    if 0 in bad:
        raise ModelError(f"The headline \"{draft['headline']}\" is not supported by the data: {bad[0]}")
    wrong = {rows[i] for i in bad if 0 < i < len(rows)}
    for s in removed:
        print(f"Removed, a number is not in the data: {s}")
    for i in bad:
        print(f"Removed, {bad[i]}: {rows[i] if i < len(rows) else i}")
    draft = _map(draft, lambda s: s not in wrong)
    if not draft["summary"] or not draft["sections"]:
        raise ModelError("Too little of the report passed the checks")
    end = date.fromisoformat(data["week_through"])
    year, week, _ = end.isocalendar()
    return {"id": f"{year}-W{week:02d}", "through": data["week_through"], "written_at": now.isoformat(timespec="seconds"), **draft,
            "check": {"second_model": checked, "sentences": len(rows) - 1, "removed": len(removed) + len(wrong), "drafts": len(problems) + 1},
            "tables": {"rising": data["keywords_rising_in_4_weeks"], "falling": data["keywords_falling_in_4_weeks"],
                       "categories": data["categories_rising_in_4_weeks"] + data["categories_falling_in_4_weeks"][::-1]}}


def pdf(report: dict, path: Path) -> None:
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
    ink, soft, line = colors.HexColor("#14212b"), colors.HexColor("#566672"), colors.HexColor("#d5dde2")
    style = lambda name, size, lead, **k: ParagraphStyle(name, fontName=k.pop("fontName", font), fontSize=size, leading=lead, textColor=k.pop("textColor", ink), **k)
    body, small = style("b", 10, 15, spaceAfter=7), style("s", 8, 11.5, textColor=soft)
    h1, h2 = style("h1", 20, 25, fontName=bold, spaceAfter=8), style("h2", 12.5, 16, fontName=bold, spaceBefore=12, spaceAfter=5)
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
    story = [P(f"Signal Agent weekly report, {report['id']}. Data through {report['through']}.", small), Spacer(1, 6), P(report["headline"], h1)]
    story += [P(" ".join(report["summary"]))]
    charts, wide = {f["id"]: f for f in report.get("figures", [])}, letter[0] - 1.8 * inch
    h3 = style("h3", 9.5, 13, fontName=bold, spaceBefore=6, spaceAfter=4)
    chart = lambda f: [P(f["title"], h3), figures.draw(f, wide, font, bold), P(f["note"], small), Spacer(1, 10)]
    for s in report["sections"]:
        story += [KeepTogether([P(s["title"], h2), P(s["paragraphs"][0])])] + [P(p) for p in s["paragraphs"][1:]]
        if s.get("figure") in charts:
            story.append(KeepTogether(chart(charts[s["figure"]])))
    more = [charts[i] for i in report.get("more_figures", [])]
    if more:
        story += [KeepTogether([P("More charts", h2)] + chart(more[0]))] + [KeepTogether(chart(f)) for f in more[1:]]
    for title, key in (("What could make this wrong", "doubts"), ("What to check next", "watch")):
        if report[key]:
            story.append(KeepTogether([P(title, h2), bullets(report[key])]))
    counted = [("Papers, 4 weeks", "now"), ("Change", "change"), ("Year on year", "yoy")]
    story += table("Keywords rising", report["tables"]["rising"], counted) + table("Keywords falling", report["tables"]["falling"], counted)
    story += table("Research fields", report["tables"]["categories"], [("Papers, 4 weeks", "papers_in_4_weeks"), ("Change", "change"), ("Year on year", "yoy")])
    guide = Table([[P(h, style(f"g{i}", 8, 10.5, textColor=soft)) for i, h in enumerate(("Source", "When it is from", "What it shows", "What it does not show"))]]
                  + [[P(g[k], cell) for k in ("name", "when", "shows", "limit")] for g in GUIDE], colWidths=[1.0 * inch, 1.15 * inch, 1.75 * inch, 2.7 * inch], repeatRows=1, hAlign="LEFT")
    guide.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, line), ("LEFTPADDING", (0, 0), (0, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(KeepTogether([P("How to read the sources", h2), P("They do not speak about the same moment."), guide]))
    c = report["check"]
    second = "Gemini checked every sentence" if c["second_model"] else "The second model was unavailable, so sentences were not cross-checked"
    story += [Spacer(1, 14), P(f"Written by Claude from counts made by code. Code checked every number. {second}. Sentences removed by these checks: {c['removed']}. "
                               "Sources: arXiv, USPTO, SEC, Indeed Hiring Lab (CC BY 4.0), US Bureau of Labor Statistics, US Census Bureau. This is not investment advice.", small)]

    def footer(canvas, doc):
        canvas.setFont(font, 8)
        canvas.setFillColor(soft)
        canvas.drawRightString(letter[0] - 0.9 * inch, 0.55 * inch, str(doc.page))

    path.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(path), pagesize=letter, leftMargin=0.9 * inch, rightMargin=0.9 * inch, topMargin=0.85 * inch, bottomMargin=0.9 * inch,
                      title=f"Signal Agent weekly report {report['id']}", author="Signal Agent").build(story, onFirstPage=footer, onLaterPages=footer)
