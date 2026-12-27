"""The charts of the weekly report. Code picks the numbers, so a chart can never show something the site does not have.

The same figures are drawn on the site (web/components/Figure.tsx) and in the PDF (below).
"""
from __future__ import annotations

from datetime import date, timedelta

NAMED = ("product", "dataset")
SMOOTH = 13  # weeks


def index(values: list[float]) -> list[float | None]:
    """13-week averages, with the average of the first year as 100. Single weeks are too jumpy to read."""
    base = sum(values[:52]) / 52
    if not base:
        return []
    return [round(sum(values[i - SMOOTH + 1:i + 1]) / SMOOTH / base * 100, 1) for i in range(SMOOTH - 1, len(values))]


def build(layer_1: dict, raised: dict | None = None, hired: dict | None = None, patented: dict | None = None, layer_3: dict | None = None, spread: dict | None = None, short: dict | None = None) -> list[dict]:
    out, papers = [], layer_1["papers"]
    pats = (patented or {}).get("keywords")
    if pats:
        both = [r for r in pats["year"]["rising"] if (r.get("in_papers") or {}).get("weekly") and not r.get("one")]
        panels = []
        for r in sorted(both, key=lambda r: -(r["change"] or 0))[:4]:
            a, b = index(r["weekly"]), index(r["in_papers"]["weekly"])
            if a and b:
                panels.append({"name": r["name"], "series": [{"name": "Patent applications", "values": a}, {"name": "Papers", "values": b}]})
        if panels:
            out.append({"id": "two_sources", "kind": "lines", "title": "Rising in patents and in papers", "panels": panels, "weeks": patented["weeks"][SMOOTH - 1:],
                        "unit": "", "note": "Share of all applications and of all papers. 100 is the average of the first year. 13-week averages. Patents show decisions from about 18 months ago."})
        rows = [r for r in pats["year"]["rising"] if not r.get("one") and r["kind"] != "dataset"][:10]
        if len(rows) >= 3:
            out.append({"id": "patents", "kind": "bars", "title": "Patent applications: largest rises over a year", "unit": "", "ref": "Expected from the year before",
                        "rows": sorted(({"name": r["name"], "value": r["now"], "ref": r["before"]} for r in rows), key=lambda r: -r["value"]),
                        "note": f"Applications published in the 52 weeks through {patented['through']}. They show decisions from about 18 months ago."})
    rows = [r for r in papers["keywords"]["month"]["rising"] if r["kind"] not in NAMED][:10]
    if len(rows) >= 3:
        out.append({"id": "papers", "kind": "bars", "title": "Papers: largest rises in four weeks", "unit": "", "ref": "Expected from the 4 weeks before",
                    "rows": sorted(({"name": r["name"], "value": r["now"], "ref": r["before"]} for r in rows), key=lambda r: -r["value"]),
                    "note": f"Papers on arXiv in the 4 weeks through {papers['through']}. A rise shows interest, not sales."})
    if hired and hired.get("postings"):
        total, *jobs = hired["postings"]["rows"]
        jobs = sorted((r for r in jobs if r["periods"]["month"].get("yoy") is not None), key=lambda r: -r["periods"]["month"]["yoy"])
        rows = jobs[:6] + [total] + jobs[-4:]
        out.append({"id": "jobs", "kind": "bars", "title": "Job postings: change from a year ago", "unit": "%", "ref": None,
                    "rows": [{"name": r["name"], "value": r["periods"]["month"]["yoy"]} for r in rows],
                    "note": f"The six largest rises, all postings, and the four weakest of {len(jobs)} occupations. Four weeks through {hired['postings']['through']}. Source: Indeed Hiring Lab."})
    if hired and hired.get("ai"):
        a = hired["ai"]["AI"]
        end = date.fromisoformat(a["through"])
        out.append({"id": "ai_jobs", "kind": "lines", "title": "US job postings that mention AI", "unit": "%", "panels": [{"name": "", "series": [{"name": "Share of postings", "values": a["weekly"]}]}],
                    "weeks": [(end - timedelta(weeks=i)).isoformat() for i in range(len(a["weekly"]))][::-1], "note": f"Through {a['through']}. Source: Indeed Hiring Lab AI Tracker."})
    if raised and raised.get("highlights"):
        start = (date.fromisoformat(papers["through"]) - timedelta(days=27)).isoformat()
        rows = sorted((h for h in raised["highlights"] if h["date"] >= start), key=lambda h: -h["sold"])[:8]
        if len(rows) >= 3:
            out.append({"id": "raises", "kind": "bars", "title": "Unusual private raises, last four weeks", "unit": "$M", "ref": None,
                        "rows": [{"name": h["name"], "value": round(h["sold"] / 1e6, 1)} for h in rows],
                        "note": f"Filed with the SEC from {start}. Million dollars sold by the filing date."})
    for f in out:
        f["layer"] = 1
    topics = sorted((t for t in (spread or {}).get("topics", []) if t["stage"] in ("early", "spreading", "hot")), key=lambda t: -t["score"])[:8]
    if len(topics) >= 3:
        out.append({"layer": 2, "id": "topics", "kind": "bars", "title": "Topics that rise in expert communities", "unit": "", "ref": None, "rows": [{"name": t["name"], "value": t["score"]} for t in topics],
                    "note": f"Score from 0 to 100, weeks through {spread['through']}. The points are our own judgment and are not proven."})
    sectors = [s for s in ((layer_3 or {}).get("census") or {}).get("sectors", []) if s["code"] not in ("NONAICS", "TOTAL") and s["yoy_3m"] is not None]
    if len(sectors) >= 8:
        rows = sorted(sectors, key=lambda s: -s["yoy_3m"])
        out.append({"layer": 3, "id": "applications", "kind": "bars", "title": "Business applications: change from a year ago", "unit": "%", "ref": None, "rows": [{"name": s["name"], "value": s["yoy_3m"]} for s in rows[:5] + rows[-4:]],
                    "note": f"The five strongest and the four weakest of {len(sectors)} sectors. Three months through {layer_3['census']['latest_month']}. Applications for an employer number, not companies founded. Source: US Census Bureau."})
    firms = sorted((b for b in (short or {}).get("bottlenecks", []) if b["said_by"] >= 2), key=lambda b: -b["said_by"])[:8]
    if len(firms) >= 3:
        out.append({"layer": 4, "id": "shortages", "kind": "bars", "title": "Companies that report a shortage", "unit": "", "ref": None, "rows": [{"name": b["name"], "value": b["said_by"]} for b in firms],
                    "note": f"Number of companies whose filings of the last {short['filings']['days']} days say so. Two models read each passage."})
    dear = sorted({n["series"]: n for b in (short or {}).get("bottlenecks", []) for n in b["numbers"] if n["kind"] == "price"}.values(), key=lambda n: -n["year"])[:8]
    if len(dear) >= 3:
        out.append({"layer": 4, "id": "prices", "kind": "bars", "title": "Producer prices with unusual rises", "unit": "%", "ref": None, "rows": [{"name": n["name"], "value": n["year"]} for n in dear],
                    "note": f"Change in a year through {short['numbers']['prices']['month']}. A price can also rise because of costs, tariffs or weather. Source: US Bureau of Labor Statistics."})
    return out


def label(value: float, unit: str) -> str:
    if unit == "%":
        return f"{value:.1f}%"
    return f"${value:,.0f}M" if unit == "$M" else f"{value:,.0f}"


def nice(top: float) -> list[float]:
    """Zero and two to four round steps up to at least `top`."""
    size = 10 ** len(str(int(max(top, 1)))) / 100
    for step in (s * size * m for m in (1, 10) for s in (1, 2, 2.5, 5)):
        if top / step <= 4:
            n = int(-(-top // step))
            return [step * i for i in range(n + 1)]
    return [0, top]


def draw(figure: dict, width: float, font: str, bold: str):
    """The figure for the PDF."""
    from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
    from reportlab.lib import colors
    from reportlab.pdfbase.pdfmetrics import stringWidth

    ink, soft, grid = (colors.HexColor(c) for c in ("#14212b", "#566672", "#d5dde2"))
    hues = [colors.HexColor("#257de0"), colors.HexColor("#f47230")]
    text = lambda x, y, t, anchor="start", size=8, color=ink, name=font: String(x, y, t, fontName=name, fontSize=size, fillColor=color, textAnchor=anchor)

    if figure["kind"] == "bars":
        rows, step = figure["rows"], 16.5
        names = [r["name"] if len(r["name"]) <= 42 else r["name"][:40] + "…" for r in rows]
        left = max(stringWidth(n, font, 8) for n in names) + 10
        head = 16 if figure["ref"] else 2
        height = head + step * len(rows) + 4
        d = Drawing(width, height)
        low, high = min(0, *(r["value"] for r in rows)), max(0, *(max(r["value"], r.get("ref") or 0) for r in rows))
        room = 44
        x0 = left + (room if low < 0 else 0)
        x = lambda v: x0 + (v - low) / ((high - low) or 1) * (width - room - x0)
        if figure["ref"]:
            d.add(Line(left, height - 8, left, height + 0, strokeColor=ink, strokeWidth=1.5))
            d.add(text(left + 6, height - 7, figure["ref"], size=7.5, color=soft))
        for i, (r, n) in enumerate(zip(rows, names)):
            y = height - head - step * (i + 1) + 5
            d.add(text(left - 8, y + 2.5, n, "end"))
            a, b = sorted((x(0), x(r["value"])))
            d.add(Rect(a, y, max(b - a, 0.6), 10, rx=0, fillColor=hues[0], strokeColor=None))
            if r.get("ref") is not None:
                d.add(Line(x(r["ref"]), y - 2.5, x(r["ref"]), y + 12.5, strokeColor=ink, strokeWidth=1.5))
            end = max(b, x(r["ref"])) if r.get("ref") is not None and r["value"] >= 0 else b
            d.add(text(end + 5, y + 2.5, label(r["value"], figure["unit"])) if r["value"] >= 0 else text(a - 5, y + 2.5, label(r["value"], figure["unit"]), "end"))
        d.add(Line(x(0), 3, x(0), height - head, strokeColor=soft, strokeWidth=0.7))
        return d

    panels = figure["panels"]
    columns, gap = min(2, len(panels)), 34
    w, h, title = (width - gap * (columns - 1)) / columns, 68, 16 if panels[0]["name"] else 4
    many = len(panels[0]["series"]) > 1
    head, block = 18 if many else 0, h + title + 22
    lines = -(-len(panels) // columns)
    d = Drawing(width, head + block * lines)
    ticks = nice(max(v for p in panels for s in p["series"] for v in s["values"]))
    if many:
        at = 0
        for s, hue in zip(panels[0]["series"], hues):
            d.add(Line(at, d.height - 6, at + 14, d.height - 6, strokeColor=hue, strokeWidth=2))
            d.add(text(at + 19, d.height - 9, s["name"], color=soft))
            at += 34 + stringWidth(s["name"], font, 8)
    first, last = (date.fromisoformat(figure["weeks"][i]).strftime("%b %Y") for i in (0, -1))
    for i, p in enumerate(panels):
        ox, oy = (i % columns) * (w + gap) + 24, d.height - head - block * (i // columns + 1) + 16
        pw = w - 24 - 34
        y = lambda v: oy + v / ticks[-1] * h
        if p["name"]:
            d.add(text(ox - 24, oy + h + 8, p["name"], name=bold, size=8.5))
        for t in ticks:
            d.add(Line(ox, y(t), ox + pw, y(t), strokeColor=grid, strokeWidth=0.6))
            d.add(text(ox - 5, y(t) - 2.5, f"{t:g}{figure['unit']}", "end", 7, soft))
        ends = []
        for s, hue in zip(p["series"], hues):
            n = len(s["values"]) - 1
            points = [c for k, v in enumerate(s["values"]) for c in (ox + k / n * pw, y(v))]
            d.add(PolyLine(points, strokeColor=hue, strokeWidth=1.8, strokeLineJoin=1, strokeLineCap=1))
            d.add(Circle(points[-2], points[-1], 3, fillColor=hue, strokeColor=colors.white, strokeWidth=1.2))
            ends.append([points[-1], label(s["values"][-1], figure["unit"])])
        ends.sort()
        if len(ends) == 2 and ends[1][0] - ends[0][0] < 9:
            middle = (ends[0][0] + ends[1][0]) / 2
            ends[0][0], ends[1][0] = middle - 4.5, middle + 4.5
        for at, t in ends:
            d.add(text(ox + pw + 6, at - 2.7, t))
        d.add(text(ox, oy - 11, first, size=7, color=soft))
        d.add(text(ox + pw, oy - 11, last, "end", 7, soft))
    return d
