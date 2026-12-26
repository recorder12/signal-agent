"""Layer 1: what is rising in research. Everything new is counted; nothing is picked in advance.

Code finds what rose or fell. A model only cleans names. Two models then judge the largest rises.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timedelta, timezone

from . import papers, phrases, sec, trends
from .budget import BudgetExceeded
from .crosscheck import NO_REASON, NO_RESULT, Candidate, CrossChecker, load_prompt, signal_level
from .models import ModelError
from .web import SourceError

JUDGED, BATCH = 8, 4
SHOWN = {"rising": 25, "falling": 12}
FIELD_SHOWN = {"rising": 10, "falling": 5}
NAMED = ("product", "dataset")  # proper names, not ideas
KINDS = ("method", "material", "device", "system", "application", "problem", *NAMED)


def find_examples(wanted: set[str], recent: list[dict], limit: int = 6) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for p in sorted(recent, key=lambda p: p["created"], reverse=True):
        for phrase in phrases.extract(p["title"], p["text"], wanted) & wanted:
            if len(out.setdefault(phrase, [])) < limit:
                out[phrase].append(p)
    return out


def plain_form(text: str) -> str:
    return " ".join(phrases.singular(w) for w in re.sub(r"[^a-z0-9.+]+", " ", text.lower()).split())


def fits(phrase: str, name: str) -> bool:
    """A name may respell a phrase or expand an abbreviation. It may not say more than was counted."""
    base, short = re.fullmatch(r"\s*(.*?)\s*(?:\(([^()]*)\))?\s*", name).groups()
    target = plain_form(phrase)
    if plain_form(base) == target:
        return True
    letters, words = target.replace(" ", ""), re.findall(r"[a-z0-9]+", base.lower())
    if not words or " " in target and plain_form(short or "") != target:
        return False
    initials = "".join(w[0] for w in words)
    if letters == initials:
        return True
    # "ska mid" for "Square Kilometre Array Mid (SKA-Mid)": the letters must appear in order.
    rest = iter("".join(words))
    return plain_form(short or "") == target and letters[0] == initials[0] and all(c in rest for c in letters)


def spelling(phrase: str, title: str, text: str) -> str:
    """The phrase as a paper writes it, for when no trusted name exists."""
    words = [re.escape(w) for w in phrase.split()]
    found = re.search(r"(?<![A-Za-z0-9])" + r"[\s\-]+".join(words) + r"(?:s|es)?(?![A-Za-z0-9])", f"{title}. {text}", re.I)
    out = found[0] if found else phrase
    return out[:1].upper() + out[1:]


def clean_names(items: list[tuple[str, str, str]], model, cache, size: int = 40, rules: str = "keywords") -> tuple[dict[str, dict], int]:
    """({phrase: {keep, name, kind, plain}}, how many got no answer). A phrase is only ever sent once."""
    prompt = load_prompt(rules)
    # A changed prompt gives new names, so the saved ones belong to one version of it.
    key = lambda phrase: f"{hashlib.sha256(prompt.encode()).hexdigest()[:8]}:{phrase}"
    texts = {p: (title, text) for p, title, text in items}
    known = {p: cache[key(p)] for p in texts if key(p) in cache}
    todo = [p for p in texts if p not in known]
    batches, failed = [todo[i:i + size] for i in range(0, len(todo), size)], 0
    while batches:
        batch = batches.pop(0)
        content = json.dumps([{"phrase": p, "example_title": texts[p][0]} for p in batch], ensure_ascii=False)
        reply = model.ask(prompt, f"<phrases>\n{content}\n</phrases>", 8192).text
        try:
            rows = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.strip()))["rows"]
            rows = [r for r in rows if isinstance(r, dict)]
        except (ValueError, KeyError, TypeError):
            # One bad reply must not stop the rest. Smaller questions usually get through.
            if len(batch) > 5:
                batches += [batch[:len(batch) // 2], batch[len(batch) // 2:]]
            else:
                failed += len(batch)
            continue
        for r in rows:
            p = r.get("phrase")
            if p in batch and isinstance(r.get("keep"), bool):
                name = str(r.get("name") or "")[:80]
                good = bool(name) and fits(p, name)
                row = {"keep": r["keep"], "name": name if good else spelling(p, *texts[p]), "kind": r.get("kind") if r.get("kind") in KINDS else "",
                       # An explanation of a wrong name is wrong too.
                       "plain": str(r.get("plain") or "")[:120] if good else ""}
                known[p] = cache[key(p)] = row
        failed += sum(p not in known for p in batch)
    return known, failed


def label(phrases_seen: set[str], examples: dict[str, list[dict]], model, cache, rules: str = "keywords") -> tuple[dict[str, dict], str]:
    items = [(p, *((examples[p][0]["title"], examples[p][0]["text"]) if examples.get(p) else ("", ""))) for p in sorted(phrases_seen)]
    try:
        if model is None:
            raise ModelError("no model is configured")
        names, failed = clean_names(items, model, cache, rules=rules)
        return names, f"{failed} phrases could not be named and are left out." if failed else ""
    except (ModelError, BudgetExceeded) as e:
        return ({p: {"keep": " " in p, "name": spelling(p, title, text), "kind": "", "plain": ""} for p, title, text in items},
                f"Names were not cleaned: {str(e)[:120]}")


def merge(rows: list[dict], names: dict[str, dict], limit: int) -> list[dict]:
    """Drops ordinary words and joins spellings of one thing. The most used spelling keeps its own numbers.

    Named products and datasets are limited apart, so a wave of new model names cannot push out the methods.
    """
    out: dict[str, dict] = {}
    for r in rows:
        n = names.get(r["phrase"])
        if n is None or not n["keep"]:
            continue
        key = plain_form(re.sub(r"\s*\([^()]*\)\s*$", "", n["name"]))
        if key not in out:
            out[key] = r | {"name": n["name"], "kind": n["kind"], "plain": n["plain"], "also": []}
            continue
        old = out[key]
        if max(r["now"], r["before"]) > max(old["now"], old["before"]):
            out[key] = r | {k: old[k] for k in ("name", "kind", "plain")} | {"also": old["also"] + [old["phrase"]]}
        else:
            old["also"].append(r["phrase"])
    ideas = [r for r in out.values() if r["kind"] not in NAMED][:limit]
    return ideas + [r for r in out.values() if r["kind"] in NAMED][:max(5, limit // 2)]


def arxiv_link(p: dict) -> str:
    return f"https://arxiv.org/abs/{p['id']}"


def summarize(today: date, recent, weeks, names: dict[str, str], model, cache, end: date | None = None, link=arxiv_link, seasonal: bool = False) -> tuple[dict, dict, dict]:
    """Patents are counted the same way, with another last week and other links."""
    end = end or trends.last_full_week(today)
    keys = trends.weeks_back(end, 0, trends.NEEDED)
    missing = [k for k in keys if k not in weeks]
    if missing:
        raise SourceError(f"{len(missing)} weeks are missing from the paper database, first {missing[-1]}")
    data = {k: weeks[k] for k in keys}
    whole = trends.add_up(data, end)[""]
    found = trends.movers(whole, trends.MINIMUM, 4, 60, 30, seasonal=seasonal)
    wanted = {r["phrase"] for p in found.values() for rows in p.values() for r in rows}
    latest = [p for k in trends.weeks_back(end, 0, 4) for p in recent.week(k)]
    examples = find_examples(wanted, latest)
    labels, note = label(wanted, examples, model, cache)
    result = {p: {side: merge(rows, labels, SHOWN[side]) for side, rows in sides.items()} for p, sides in found.items()}
    ordered = sorted(keys)
    for sides in result.values():
        for rows in sides.values():
            for r in rows:
                # Papers per 10,000, so growth of arXiv itself does not look like a trend.
                r["weekly"] = [round(data[k]["counts"].get(r["phrase"], 0) / data[k]["papers"] * 10000, 1) for k in ordered]
                e = examples.get(r["phrase"])
                r["example"] = {"title": e[0]["title"], "url": link(e[0])} if e else None
    return {"through": (end + timedelta(days=6)).isoformat(), "weeks": ordered, "categories": trends.categories(data, end, names),
            "keywords": result, "note": note}, examples, whole


def summarize_fields(today: date, recent, fields, names: dict[str, str], whole: dict, model, cache, end: date | None = None, link=arxiv_link, seasonal: bool = False) -> dict[str, dict]:
    """The same ranking inside each field. `everywhere` tells whether the rise is only there."""
    end = end or trends.last_full_week(today)
    ordered = sorted(trends.weeks_back(end, 0, trends.NEEDED))
    found = {f: trends.movers(s, trends.FIELD_MINIMUM, 3.5, 18, 9, whole, seasonal)
             for f, s in trends.add_up(fields, end, lambda w: w).items()}
    wanted = {f: {r["phrase"] for sides in p.values() for rows in sides.values() for r in rows} for f, p in found.items()}
    latest = [p for k in trends.weeks_back(end, 0, 4) for p in recent.week(k)]
    examples = {f: find_examples(w, [p for p in latest if f in phrases.fields_of(p["category"])], 1) for f, w in wanted.items()}
    any_example = {phrase: rows for box in examples.values() for phrase, rows in box.items()}
    labels, note = label(set().union(*wanted.values()) if wanted else set(), any_example, model, cache)
    weekly = {f: {p: [] for p in w} for f, w in wanted.items()}
    for k in ordered:
        week = fields[k]
        for f, w in weekly.items():
            s = week.get(f) or {"papers": 0, "counts": {}}
            for p, values in w.items():
                values.append(round(s["counts"].get(p, 0) / s["papers"] * 10000, 1) if s["papers"] else 0)
    out = {}
    for f, sides in found.items():
        result = {p: {side: merge(rows, labels, FIELD_SHOWN[side]) for side, rows in s.items()} for p, s in sides.items()}
        for s in result.values():
            for rows in s.values():
                for r in rows:
                    r["weekly"] = weekly[f][r["phrase"]]
                    e = examples[f].get(r["phrase"])
                    r["example"] = {"title": e[0]["title"], "url": link(e[0])} if e else None
        out[f] = {"code": f, "name": names.get(f, f), "through": (end + timedelta(days=6)).isoformat(), "keywords": result, "note": note}
    return out


def gather(row: dict, today: date, examples: dict, search=sec.search, read=sec.evidence) -> Candidate:
    """Evidence for one rising keyword: its counts, papers that use it, and filings that use it."""
    items = [{"kind": "count", "url": "", "text": f"Papers in the last 4 weeks: {row['now']}. Expected from the 4 weeks before: "
              f"{row['before']} ({'none before' if row['change'] is None else str(row['change']) + '%'}). Against the same weeks last year: "
              f"{'no papers then' if row.get('yoy') is None else str(row['yoy']) + '%'}."}]
    for p in examples.get(row["phrase"], [])[:5]:
        items.append({"kind": "paper", "title": p["title"], "text": f"{p['title']}. {p['text'][:600]}", "url": f"https://arxiv.org/abs/{p['id']}"})
    span = (today - timedelta(days=28), today - timedelta(days=1))
    try:
        now, hits = search(row["phrase"], span)
        ago, _ = search(row["phrase"], tuple(d - timedelta(days=364) for d in span))
        items.append({"kind": "count", "url": "", "text": f"Company filings that use the phrase in the last 28 days: {now}. Same days last year: {ago}."})
        items += read(hits, row["phrase"])
    except SourceError as e:
        items.append({"kind": "count", "url": "", "text": f"Company filings could not be read ({str(e)[:60]})."})
    return Candidate(re.sub(r"[^a-z0-9]+", "-", row["phrase"]).strip("-"), row["name"], items)


def judge(candidates: list[Candidate], checker: CrossChecker | None) -> dict[str, dict]:
    out = {}
    for i in range(0, len(candidates), BATCH):
        batch = candidates[i:i + BATCH]
        try:
            if checker is None:
                raise ModelError("Models are not configured")
            results = {r.id: r for r in checker.run(batch)}
        except Exception as e:  # one failed batch must not lose the counted data
            note = str(e)[:160] if isinstance(e, ModelError) else type(e).__name__
            out.update({c.id: {"name": c.theme, "tag": NO_RESULT, "level": "Unconfirmed", "final": None, "opinions": {},
                               "blind": {}, "note": note, "evidence": c.evidence} for c in batch})
            continue
        for c in batch:
            r = results[c.id].to_dict()
            out[c.id] = {"name": c.theme} | {k: r[k] for k in ("tag", "final", "opinions", "note", "blind")} | {
                "level": signal_level(results[c.id], c), "evidence": c.evidence}
    return out


def _rows(reply: str, field: str) -> list[dict]:
    rows = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.strip()))[field]
    return [r for r in rows if isinstance(r, dict) and isinstance(r.get("n"), int)]


def refused(reasons: dict[int, str], judged: list[dict], auditor) -> set[int]:
    """The numbers of the reasons that say more than their evidence."""
    if not reasons:
        return set()
    content = json.dumps([{"n": n, "text": text, "evidence": [e["text"] for e in judged[n]["evidence"]]} for n, text in reasons.items()], ensure_ascii=False)
    return {r["n"] for r in _rows(auditor.ask(load_prompt("supervisor"), f"<reasons>\n{content}\n</reasons>", 2048).text, "unsupported")} & reasons.keys()


def check_reasons(checked: dict[str, dict], auditor, writer) -> tuple[str, bool]:
    """A larger model reads each reason next to its evidence. A refused one is written once more and read again.

    A verdict without a reason that holds is not published: nobody could say what it rests on.
    """
    judged = [r for r in checked.values() if r["final"]]
    if not judged:
        return "", True
    try:
        bad = refused({n: r["final"]["reason"] for n, r in enumerate(judged) if r["final"]["reason"]}, judged, auditor)
        # A reason can also be empty because an older version removed it.
        bad |= {n for n, r in enumerate(judged) if not r["final"]["reason"]}
        new: dict[int, str] = {}
        if bad and writer:
            content = json.dumps([{"n": n, "verdict": {"real_change": judged[n]["final"]["is_signal"], "stage": judged[n]["final"]["stage"]},
                                   "text": judged[n]["final"]["reason"], "evidence": [e["text"] for e in judged[n]["evidence"]]} for n in sorted(bad)], ensure_ascii=False)
            rows = _rows(writer.ask(load_prompt("reason"), f"<refused>\n{content}\n</refused>", 2048).text, "rows")
            new = {r["n"]: str(r.get("reason") or "").strip()[:300] for r in rows if r["n"] in bad and str(r.get("reason") or "").strip()}
            new = {n: text for n, text in new.items() if n not in refused(new, judged, auditor)}
    except (ModelError, BudgetExceeded, ValueError, KeyError, TypeError):
        return "The reasons were not checked.", False
    for n in bad:
        r = judged[n]
        if n in new:
            r["final"] = r["final"] | {"reason": new[n]}
        else:
            r.update(final=None, tag=NO_REASON, level="Unconfirmed", note="No reason for this verdict held up against the evidence.")
    lost = len(bad) - len(new)
    return f"{len(judged)} reasons were read next to their evidence. {len(new)} were written again, and {lost} verdicts were withdrawn.", True


def run(previous: dict | None, *, recent, weeks, meta, names, fields=None, model=None, cache=None, checker=None, now: datetime | None = None,
        update=papers.update, collect=gather, save_fields=None, auditor=None, writer=None) -> dict:
    now = now or datetime.now(timezone.utc)
    previous = previous if previous and previous.get("version") == 2 else {}
    today, at = now.date(), now.isoformat(timespec="seconds")
    out = {"layer": 1, "version": 2, "run_at": at, "sources": {}, "papers": previous.get("papers"),
           "checked": previous.get("checked", {}), "checked_at": previous.get("checked_at"), "audit": previous.get("audit", ""), "audited_with": previous.get("audited_with"), "added": 0}
    try:
        out["added"] = update(today, recent, weeks, meta, fields)
        out["papers"], examples, whole = summarize(today, recent, weeks, names, model, {} if cache is None else cache)
        out["sources"]["papers"] = {"status": "ok", "checked_at": at}
    except SourceError as e:
        out["sources"]["papers"] = {"status": "source_error", "message": str(e)[:200],
                                    "checked_at": previous.get("sources", {}).get("papers", {}).get("checked_at")}
        return out
    out["history"] = meta["state"].get("loaded", "") if "state" in meta else ""
    new_week = (previous.get("papers") or {}).get("through") != out["papers"]["through"] or previous.get("history") != out["history"]
    out["fields"] = previous.get("fields", [])
    if fields is not None and (new_week or not out["fields"]):
        try:
            made = summarize_fields(today, recent, fields, names, whole, model, {} if cache is None else cache)
        except KeyError as e:
            out["papers"]["note"] = f"{out['papers']['note']} Keywords by field are missing: no counts for week {e}.".strip()
        else:
            save_fields(made)
            out["fields"] = [{"code": f, "name": v["name"]} for f, v in sorted(made.items(), key=lambda i: i[1]["name"])]
    # Verdicts change only when a new week closes.
    unfinished = not out["checked"] or any(r["tag"] == NO_RESULT for r in out["checked"].values())
    out["judged_with"] = hashlib.sha256((load_prompt("analyst") + load_prompt("debate")).encode()).hexdigest()[:8]
    if new_week or unfinished or previous.get("judged_with") != out["judged_with"]:
        top = [r for r in out["papers"]["keywords"]["month"]["rising"] if r["kind"] not in NAMED][:JUDGED]
        out["checked"], out["checked_at"] = judge([collect(r, today, examples) for r in top], checker), at
        out["audited_with"] = None
    # Stored verdicts are read again too when the rules for this check change.
    rules = hashlib.sha256((load_prompt("supervisor") + load_prompt("reason")).encode()).hexdigest()[:16]
    if auditor and out["checked"] and out.get("audited_with") != rules:
        out["audit"], done = check_reasons(out["checked"], auditor, writer)
        out["audited_with"] = rules if done else None
    return out
