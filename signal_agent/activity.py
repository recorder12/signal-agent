"""The public record of what the agents did. Newest first."""
from __future__ import annotations

import json
from pathlib import Path

KEEP = 300


def append(path: Path, events: list[dict]) -> None:
    old = json.loads(path.read_text()) if path.exists() else []
    path.write_text(json.dumps((events + old)[:KEEP], indent=1, ensure_ascii=False) + "\n")


def layer_3_events(before: dict | None, after: dict) -> list[dict]:
    before, at, events = before or {}, after["run_at"], []

    def add(kind: str, title: str, detail: str = "") -> None:
        events.append({"at": at, "layer": 3, "kind": kind, "title": title, "detail": detail})

    names = {"census": "Census", "connecticut": "Connecticut registry"}
    for source, state in after["sources"].items():
        if state["status"] != "ok":
            add("error", f"{names[source]} could not be read", "Last good data is still shown.")
    if after["sources"]["census"]["status"] == "ok":
        month = after["census"]["latest_month"]
        old_month = (before.get("census") or {}).get("latest_month")
        if month == old_month:
            add("check", "Checked Census, no new month", f"Latest data is still {month}.")
        else:
            changed = [s["name"] for s in after["census"]["sectors"]
                       if s["direction_changed"] and s["code"] != "TOTAL"]
            add("change", f"New Census data for {month}",
                f"Direction changed: {', '.join(changed)}." if changed else "No sector changed direction.")
    if after["sources"]["connecticut"]["status"] == "ok" and after["connecticut"]["rising"]:
        top = after["connecticut"]["rising"][0]
        old = (before.get("connecticut") or {}).get("to")
        if after["connecticut"]["to"] != old:
            add("change", "New Connecticut comparison",
                f"Largest rise: {top['name']}, {top['before']} to {top['now']} new companies.")
        else:
            add("check", "Checked Connecticut registry", "Same three months as the last run.")
    return events


def layer_1_events(before: dict | None, after: dict) -> list[dict]:
    before, at, events = before or {}, after["run_at"], []

    def add(kind: str, title: str, detail: str = "") -> None:
        events.append({"at": at, "layer": 1, "kind": kind, "title": title, "detail": detail})

    if after["sources"]["papers"]["status"] != "ok":
        add("error", "arXiv could not be read", "Last good data is still shown.")
        return events
    papers = after["papers"]
    if (before.get("papers") or {}).get("through") != papers["through"]:
        top = [r["name"] for r in papers["keywords"]["week"]["rising"][:5]]
        total = next(c for c in papers["categories"] if c["code"] == "ALL")["periods"]["week"]["now"]
        add("change", f"New week of papers, through {papers['through']}",
            f"{total:,} papers. Rising: {', '.join(top)}." if top else f"{total:,} papers. No keyword rose more than chance explains.")
    else:
        add("check", "Checked arXiv", f"{after['added']:,} papers read. The open week is counted when it ends.")
    if after["checked_at"] == at:
        tags: dict[str, int] = {}
        for r in after["checked"].values():
            tags[r["tag"]] = tags.get(r["tag"], 0) + 1
        real = sum(bool(r["final"] and r["final"]["is_signal"]) for r in after["checked"].values())
        add("error" if set(tags) == {"No result"} else "check", f"Two models judged {len(after['checked'])} rising keywords",
            f"{real} judged a real change. " + ", ".join(f"{k}: {n}" for k, n in tags.items()) + ".")
    return events


def report_events(report: dict) -> list[dict]:
    return [{"at": report["written_at"], "layer": 0, "kind": "change", "title": f"Weekly report: {report['headline']}",
             "detail": f"Week through {report['through']}."}]


def pick_events(report: dict) -> list[dict]:
    names = {"monet": "Monet", "seurat": "Seurat"}
    return [{"at": report["written_at"], "layer": 0, "agent": "AI's Picks", "kind": "change", "title": f"{names[p['by']]} brought a memo on {p['name']}", "detail": f"Sector: {p['sector']}."} for p in report["picks"]]


def filing_events(before: dict | None, after: dict) -> list[dict]:
    at, events = after["run_at"], []

    def add(kind: str, title: str, detail: str = "") -> None:
        events.append({"at": at, "layer": 1, "agent": "Filings", "kind": kind, "title": title, "detail": detail})

    if after["sources"]["filings"]["status"] != "ok":
        add("error", "SEC filings could not be read", "Last good data is still shown.")
    seen = {h["id"] for h in (before or {}).get("highlights", [])}
    new = [h for h in after["highlights"] if h["id"] not in seen]
    for h in [h for h in new if h["importance"] == "high"][:5]:
        add("change", f"{h['company']}: {h['what']}", f"{h['form']} filed {h['date']}.")
    c, j = after["collected"], after["judged"]
    add("check", f"Read {c['new']:,} new company filings", f"{j['read']:,} had a keyword and were judged. {len(new)} new highlights.")
    if j["failed"]:
        add("error", f"{j['failed']:,} filings could not be judged", "The next run tries them again.")
    if j["left"]:
        add("check", f"{j['left']:,} filings are still waiting to be judged", "They are next in line.")
    return events


def funding_events(before: dict | None, after: dict) -> list[dict]:
    at, events = after["run_at"], []

    def add(kind: str, title: str, detail: str = "") -> None:
        events.append({"at": at, "layer": 1, "agent": "Funding", "kind": kind, "title": title, "detail": detail})

    if after["sources"]["raises"]["status"] != "ok":
        add("error", "SEC raises could not be read", "Last good data is still shown.")
        return events
    seen = {h["id"] for h in (before or {}).get("highlights", [])}
    new = [h for h in after["highlights"] if h["id"] not in seen]
    for h in new[:4]:
        does = f" {h['note']['does']}" if h["note"] and h["note"]["found"] else ""
        add("change", f"{h['name']} raised ${h['sold'] / 1e6:,.1f} million", f"{h['industry']}, filed {h['date']}.{does}")
    left = after["collected"]["left"]
    add("check", f"Read {after['collected']['new']:,} new private raises", f"{len(new)} are unusual for their industry." + (f" {left} days are left to read." if left else ""))
    return events


def spread_events(before: dict | None, after: dict) -> list[dict]:
    at, before, events = after["run_at"], before or {}, []

    def add(kind: str, title: str, detail: str = "") -> None:
        events.append({"at": at, "layer": 2, "agent": "Layer 2", "kind": kind, "title": title, "detail": detail})

    names = {c["id"]: c["name"] for c in after["communities"]}
    for key, s in after["sources"].items():
        if s["status"] != "ok":
            add("error", f"{names[key]} could not be read", s.get("message", "")[:120])
    if after.get("loading"):
        add("check", "Reading the past year of each community", ", ".join(f"{names[k]} {s['weeks']} weeks" for k, s in after["sources"].items()) + ".")
        return events
    old = {t["phrase"]: t for t in before.get("topics", [])}
    for t in after["topics"]:
        was, where = old.get(t["phrase"], {}), " and ".join(names[c] for c in t["joined"][:3])
        if t["jackpot"] and not was.get("jackpot"):
            add("change", f"{t['name']}: several signs at once", f"Score {t['score']}. Rising in {where}, named by {t['expert_count']} experts, and the public is just starting to look.")
        elif t["signal"] and not was.get("signal"):
            add("change", f"{t['name']} passed all four tests", f"Score {t['score']}. Rising in {where}.")
    shown = {t["phrase"]: t for t in after["topics"]}
    for phrase, t in old.items():
        now = shown.get(phrase, {})
        if (t["signal"] or t["jackpot"]) and not (now.get("signal") or now.get("jackpot")):
            add("change", f"{t['name']} no longer passes the tests", f"Score {now['score']}, {t['score']} before." if now else "It is not followed any more.")
    if after.get("through") != before.get("through"):
        early = [t["name"] for t in after["topics"] if t["stage"] == "early"]
        add("check", f"Communities counted through {after['through']}", f"{len(early)} topics rise slowly" + (f": {', '.join(early[:5])}." if early else "."))
    if not events:
        add("check", "No new week yet", "Experts' blogs were checked again.")
    return events


def company_events(before: dict | None, after: dict) -> list[dict]:
    old = {c["id"]: c["apart"] for c in (before or {}).get("companies", [])}
    new = [c for c in after["companies"] if c["id"] not in old]
    met = [c["name"] for c in after["companies"] if c["apart"] > 1 and old.get(c["id"], 0) < c["apart"]]
    add = lambda kind, title, detail="": {"at": after["run_at"], "layer": 0, "agent": "Companies", "kind": kind, "title": title, "detail": detail}
    out = [add("error", {"listed": "The SEC list of companies could not be read", "abroad": "Listings outside the US could not be read"}[k], s.get("message", "")[:120]) for k, s in after["sources"].items() if s["status"] != "ok"]
    if met:
        out.append(add("change", f"{len(met)} {'company is' if len(met) == 1 else 'companies are'} now named by more than one layer", ", ".join(met[:6]) + "."))
    return out + ([add("check", f"{len(after['companies'])} companies in the search", f"{len(new)} are new.")] if new or not out else [])


def startup_events(before: dict | None, after: dict) -> list[dict]:
    did, old = after["did"], ((before or {}).get("count") or {}).get("companies")
    add = lambda kind, title, detail="": {"at": after["run_at"], "layer": 0, "agent": "Startups", "kind": kind, "title": title, "detail": detail}
    names = {"yc": "The Y Combinator list", "sbir": "The list of research grants", "raises": "The stored raises"}
    out = [add("error", f"{names[k]} could not be read", s.get("message", "")[:120]) for k, s in after["sources"].items() if s["status"] != "ok"]
    out += [add("change", f"{n['name']}: {n['title']}", f"Dated {n['date']}.") for n in did["news"][:8]]
    if did["researched"]:
        out.append(add("change", f"{len(did['researched'])} {'startup' if len(did['researched']) == 1 else 'startups'} researched", ", ".join(did["researched"][:8]) + "."))
    n = after["count"]["companies"]
    return out + ([add("check", f"{n:,} startups in the search", f"{len(after['followed'])} are followed.")] if old != n or not out else [])


def shortage_events(before: dict | None, after: dict) -> list[dict]:
    at, events, old = after["run_at"], [], {b["name"]: b for b in (before or {}).get("bottlenecks", [])}

    def add(kind: str, title: str, detail: str = "") -> None:
        events.append({"at": at, "layer": 4, "agent": "Layer 4", "kind": kind, "title": title, "detail": detail})

    for name, s in after["sources"].items():
        if s["status"] != "ok":
            add("error", f"The {name} source could not be read", s.get("message", "")[:120])
    new = [b for b in after["bottlenecks"] if b["name"] not in old and len(b["places"]) >= 2]
    for b in new[:3]:
        add("change", f"{b['name']} is running short", f"Seen in {' and '.join(b['places'])}." )
    for b in after["bottlenecks"]:
        was = old.get(b["name"])
        if was and was["way"] == "worse" and b["way"] == "easing" and len(b["places"]) >= 2:
            add("change", f"The shortage of {b['name']} is easing")
    failed = after["filings"].get("failed", 0)
    if failed:
        add("check", f"{failed} filings could not be judged", "They are asked about again in the next run.")
    for name in [n for n, b in old.items() if len(b["places"]) >= 2 and n not in {x["name"] for x in after["bottlenecks"]}][:3]:
        add("change", f"{name} is not listed any more", "Its evidence ended, or it is now part of another row.")
    if not events:
        add("check", "Shortages checked", f"{len(after['bottlenecks'])} are followed, and nothing important changed.")
    return events


def hiring_events(before: dict | None, after: dict) -> list[dict]:
    at, before, events = after["run_at"], before or {}, []

    def add(kind: str, title: str, detail: str = "") -> None:
        events.append({"at": at, "layer": 1, "agent": "Hiring", "kind": kind, "title": title, "detail": detail})

    for key, name in (("postings", "Indeed job postings"), ("ai", "Indeed AI share"), ("openings", "Government job openings")):
        if after["sources"][key]["status"] != "ok":
            add("error", f"{name} could not be read", "Last good data is still shown." if after[key] else "")
    p, old = after["postings"], before.get("postings") or {}
    if p and p["through"] != old.get("through"):
        for r in [r for r in p["rows"][1:] if r["record"]][:4]:
            m = r["periods"]["month"]
            add("change", f"{r['name']} job postings: largest four-week {r['record']} in two years", f"{m['change']:+.1f}% against the four weeks before.")
        add("check", f"New Indeed data through {p['through']}", f"{len(p['rows']) - 1} occupations compared.")
    o = after["openings"]
    if o and o["month"] != (before.get("openings") or {}).get("month"):
        add("check", f"New job openings for {o['month']}", f"{o['rows'][0]['openings']:,} open jobs.")
    if not events:
        add("check", "No new hiring data", "Both sources were checked.")
    return events


def patent_events(before: dict | None, after: dict) -> list[dict]:
    at, before, events = after["run_at"], before or {}, []

    def add(kind: str, title: str, detail: str = "") -> None:
        events.append({"at": at, "layer": 1, "agent": "Patents", "kind": kind, "title": title, "detail": detail})

    if after["sources"]["patents"]["status"] != "ok":
        add("error", "Patent applications could not be read", "Last good data is still shown." if after.get("keywords") else "")
    elif after["through"] != before.get("through"):
        for r in [r for r in after["keywords"]["month"]["rising"] if r["kind"] not in ("product", "dataset") and not r.get("one")][:3]:
            add("change", f"{r['name']} rises in patent applications", f"{r['now']:,} in four weeks, {r['before']:,.0f} expected.")
        total = next(c for c in after["categories"] if c["code"] == "ALL")["periods"]["week"]["now"]
        add("check", f"Counted {total:,} new patent applications", f"Published {after['through']}.")
    else:
        add("check", "No new patent applications", "USPTO publishes them on Thursdays.")
    return events
