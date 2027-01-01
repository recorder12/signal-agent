"""An investment memo about one startup, written when the owner asks for it.

Evidence first: what the profile holds, what public records say, and one more search for what decides the case. Then Claude Opus
and Gemini Neon read the same numbered facts, write their views apart, answer each other once, and give a final view.
Nobody makes them agree: both views stand side by side. A memo is private, so nothing of it may be printed: the logs of this repository are public.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone

from .budget import BudgetExceeded
from .crosscheck import load_prompt
from .models import ModelError
from .profile import CLOSED, SEEN, Pages, Proof, _day, _text, form_url, searching
from .report import Check, _json, _numbers, translate
from .web import fetch_start

STANCES, SURE = ("invest", "watch", "pass"), ("low", "medium", "high")
PARTS = {"summary": "In short", "company": "The company", "problem": "Problem and product", "market": "Market", "why_now": "Why now", "team": "Team", "traction": "Traction", "funding": "Funding so far", "competition": "Competition", "risks": "Risks"}
TOPICS = {"market", "traction", "competition", "technology", "risk", "team", "product", "funding"}


# ---- evidence ----------------------------------------------------------------

def money(n) -> str:
    return f"${n / 1e6:,.1f} million" if n >= 1e6 else f"${n:,.0f}"


def known(p: dict, f: dict | None) -> list[dict]:
    """Everything the site already holds about the company, one fact each."""
    out = []

    def add(topic: str, text: str, url: str, state: str = SEEN, when: str = "", kind: str = "web") -> None:
        if text:
            out.append({"topic": topic, "text": text, "date": when, "url": url, "state": state, "kind": kind})
    name = p["name"]
    if p["does"]:
        add("product", f"{name}: {p['does']}.", p["website"], CLOSED)
    for k, topic in (("problem", "product"), ("customers", "traction")):
        if p.get(k):
            add(topic, p[k]["text"], p[k]["url"], p[k]["state"])
    for r in p["rounds"]:
        add("funding", f"Raised a round called {r['name']}" + (f" of {money(r['amount'])}" if r.get("amount") else "") + (f", led by {r['lead']}" if r.get("lead") else "") + (f", with {', '.join(r['investors'][:6])}" if r.get("investors") else "") + ".", r["url"], r["state"], r["date"])
    for x in p["people"]:
        add("team", f"{x['name']} is {x['role']}." + (f" Before: {x['before']}." if x["before"] else "") + (" Also named in the company's SEC form." if x.get("on_form") else ""), x["url"], x["state"])
    for x in p["vision"]:
        add("product", f"{x['who']} says: {x['says']}", x["url"], x["state"], x["date"])
    for x in p["rivals"]:
        add("competition", f"{x['name']} is a competitor{' in the judgment of an AI' if x.get('inferred') else ''}: {x['why']}", x["url"], x["state"])
    for x in p["related"]:
        add("traction", f"{x['name']}: {x['how']}", x["url"], x["state"])
    for e in p["events"][:14]:
        add("news", f"{e['title']}.", e["url"], e["state"], e["date"])
    if f:
        for r in f["raises"][:5]:
            add("funding", f"Told the SEC on {r['date']} that it had sold {money(r['sold'])} of shares or debt.", form_url(f["cik"], r["id"]), SEEN, r["date"], "record")
        if f["founded"]:
            add("team", f"Incorporated in {f['founded']}, by its SEC form.", form_url(f["cik"], f["raises"][0]["id"]) if f["raises"] else "", SEEN, "", "record")
        if f["yc"]:
            add("team", f"Went through Y Combinator, batch {f['yc']['batch']}" + (f", and had {f['yc']['team']} people when the directory was read." if f["yc"].get("team") else "."), f["yc"]["url"], SEEN, "", "record")
        if f["grants"]:
            g = f["grants"]
            add("technology", f"Won {g['count']} US small business research award{'s' if g['count'] > 1 else ''} of {money(g['usd'])} since 2023, the last from the {g['agency']} on {g['last']}: {g['title']}.", "https://www.sbir.gov/portfolio", SEEN, g["last"], "record")
        if f["patents"]:
            add("technology", f"{f['patents']} US patent application{'s' if f['patents'] > 1 else ''} under this name published in the last weeks that this site keeps.", "", SEEN, "", "record")
        for t in f["topics"]:
            add("why now", f"Its own description names {t['name']}, which this site sees rising in Layer {t['layer']}.", f"https://www.byeonggeon.com/agents{t['page']}", SEEN, "", "signal")
    return out


def dig(p: dict, facts: list[dict], model, second, today: date, get=fetch_start, sleep=None) -> tuple[list[dict], list[str], dict]:
    """One more search for what decides the case. The same proof as for the profile."""
    question = {"company": {k: p[k] for k in ("name", "does", "website")}, "today": today.isoformat(), "known": [f["text"] for f in facts], "not_found_so_far": p["not_found"]}
    reply, found = searching(model, "memo_research", json.dumps(question, ensure_ascii=False), 10, 9000, **({"sleep": sleep} if sleep else {}))
    raw = _json(reply.text)
    proof = Proof(Pages(get, 20), found)
    for x in [x for x in raw.get("facts") or [] if isinstance(x, dict)][:18]:
        text, topic = _text(x.get("text"), 320), x.get("topic") if x.get("topic") in TOPICS else "product"
        # A number that is not in the quote was not read on the page.
        if text and _numbers(text) <= _numbers(str(x.get("quote"))) | _numbers(str(x.get("date"))):
            proof.add("facts", text, x, {"topic": topic, "text": text, "date": _day(x.get("date")), "kind": "web"})
        elif text:
            proof.lost.append("facts: a number is not in the quote")
    good = proof.check({k: p[k] for k in ("name", "does", "website")}, second)
    return ([r["keep"] | {"url": r["url"], "state": r["state"], "title": r["title"]} for r in good], [_text(x, 200) for x in raw.get("not_found") or [] if _text(x, 200)][:12],
            {"found": len(proof.rows) + len(proof.lost), "kept": len(good), "second_model": proof.second})


# Words of a dispute. In a memo that everybody can read at once, such a line could harm a person who cannot answer.
DISPUTE = re.compile(r"\b(?:accus\w*|alleg\w*|fraud\w*|arrest\w*|convict\w*|indict\w*|lawsuits?|sued|suing|misconduct|harass\w*|embezzl\w*|bankrupt\w*)\b", re.I)


def public_facts(facts: list[dict], gaps: list[str]) -> tuple[list[dict], list[str]]:
    """For a memo that is public at once. Nothing is hidden silently: the reader learns that something was left out."""
    good = [f for f in facts if not DISPUTE.search(f["text"])]
    note = ["A legal dispute or an accusation was found. It is left out here because this memo is public. Look into court records."] if len(good) < len(facts) else []
    return good, note + [g for g in gaps if not DISPUTE.search(g)]


# ---- the two partners ------------------------------------------------------------

def _facts(v, most: int) -> list[int]:
    return sorted({n for n in v if isinstance(n, int) and 1 <= n <= most}) if isinstance(v, list) else []


def _points(v, keys: tuple[str, ...], most: int, limit: int) -> list[dict]:
    """A point without a fact behind it is not taken."""
    out = []
    for x in v if isinstance(v, list) else []:
        if isinstance(x, dict) and all(_text(x.get(k), 500) for k in keys) and _facts(x.get("facts"), most):
            out.append({k: _text(x[k], 500) for k in keys} | {"facts": _facts(x["facts"], most)})
    return out[:limit]


def _lines(v, limit: int) -> list[str]:
    return [_text(x, 300) for x in v if _text(x, 300)][:limit] if isinstance(v, list) else []


def _stance(raw: dict) -> dict:
    if raw.get("stance") not in STANCES or raw.get("confidence") not in SURE or not _text(raw.get("line"), 400):
        raise ModelError("The view had no clear stance")
    return {"stance": raw["stance"], "confidence": raw["confidence"], "line": _text(raw["line"], 400)}


def ask(model, prompt: str, body: str, read, room: int = 12_000):
    """A view that cannot be read is asked for once more."""
    problem = ""
    for _ in range(2):
        try:
            reply = model.ask(load_prompt(prompt), body + problem, room)
            return read(_json(reply.text)), reply
        except ModelError as e:
            problem = f"\nYour last answer could not be used: {str(e)[:160]}. Answer again with only the JSON."
            last = e
    raise last


def view(model, source: str, most: int) -> tuple[dict, str, float]:
    def read(raw: dict) -> dict:
        out = _stance(raw) | {"for": _points(raw.get("for"), ("text",), most, 5), "against": _points(raw.get("against"), ("text",), most, 5), "must_be_true": _lines(raw.get("must_be_true"), 4),
                              "change_my_mind": _lines(raw.get("change_my_mind"), 4), "questions": _lines(raw.get("questions"), 6)}
        if len(out["for"]) < 1 or len(out["against"]) < 1:
            raise ModelError("The view needs reasons for and against, each with the numbers of facts")
        return out
    out, reply = ask(model, "memo_view", source, read)
    return out, reply.model, reply.cost_usd


def answer(model, source: str, own: dict, other: dict, most: int) -> tuple[dict, float]:
    def read(raw: dict) -> dict:
        out = _stance(raw) | {"accept": _points(raw.get("accept"), ("point",), most, 3), "dispute": _points(raw.get("dispute"), ("point", "answer"), most, 3), "why": _text(raw.get("why"), 400)}
        return out | {"changed": out["stance"] != own["stance"]}  # counted, not told
    out, reply = ask(model, "memo_reply", f"{source}\n<your_view>\n{json.dumps(own, ensure_ascii=False)}\n</your_view>\n<other_view>\n{json.dumps(other, ensure_ascii=False)}\n</other_view>", read)
    return out, reply.cost_usd


# ---- the text ------------------------------------------------------------------------

CITED = re.compile(r"\s*\[([\d,\s]+)\]\s*\.?\s*$")


def body(model, checker, facts: list[dict], source: str) -> tuple[dict, dict]:
    """The factual part. Each sentence names its facts, its numbers stand in those facts, and a second model reads it against them."""
    raw, _ = ask(model, "memo", source, lambda r: r if any(isinstance(r.get(k), list) and r[k] for k in PARTS) else (_ for _ in ()).throw(ModelError("The memo was empty")), 9000)
    rows, removed = [], 0
    for k in PARTS:
        for s in _lines(raw.get(k), 6):
            m = CITED.search(s)
            n = _facts([int(x) for x in re.findall(r"\d+", m[1])], len(facts)) if m else []
            text = CITED.sub("", s).strip()
            text = text if text.endswith((".", "!", "?")) else text + "."
            allowed = _numbers(" ".join(f"{facts[i - 1]['text']} {facts[i - 1]['date']} {facts[i - 1]['date'].replace('-', ' ')}" for i in n))
            if n and _numbers(text) <= allowed:
                rows.append({"part": k, "text": text, "facts": n})
            else:
                removed += 1
    check = Check(checker)
    kept = check.clean([r["text"] for r in rows], source)
    out = {k: [r | {"text": t} for r, t in zip(rows, kept) if t and r["part"] == k] for k in PARTS}
    return {k: [{"text": r["text"], "facts": r["facts"]} for r in v] for k, v in out.items() if v}, {"sentences": len(rows) + removed, "removed": removed + check.removed, "second_model": check.second}


def write(p: dict, f: dict | None, searcher, opus, neon, checker, translator, now: datetime | None = None, get=fetch_start, sleep=None, team: list[dict] | None = None, public: bool = False) -> dict:
    """The whole memo. `opus` and `neon` are the two partners. If one of them cannot answer there is no memo, because the talk is the point."""
    now, today = now or datetime.now(timezone.utc), (now or datetime.now(timezone.utc)).date()
    first = known(p, f)
    more, gaps, dug = dig(p, first, searcher, checker, today, get, sleep)
    told, missing = first + more, list(dict.fromkeys(gaps + p["not_found"]))
    if public:
        told, missing = public_facts(told, missing)
    facts, missing = [{"n": i + 1, **x} for i, x in enumerate(told)], missing[:14]
    shown = [{"n": x["n"], "topic": x["topic"], "text": x["text"]} | ({"date": x["date"]} if x["date"] else {}) | ({"source": "public record"} if x["kind"] == "record" else {"source": "signal"} if x["kind"] == "signal" else {}) | ({"check": "not opened"} if x["state"] == CLOSED else {}) for x in facts]
    source = f"<company>{p['name']}</company>\n<today>{today}</today>\n<facts>\n{json.dumps(shown, ensure_ascii=False)}\n</facts>\n<not_found>\n{json.dumps(missing, ensure_ascii=False)}\n</not_found>"
    mine = [f"<you>{w['lens']}</you>\n{source}" for w in team] if team else [source, source]
    a, a_name, _ = view(opus, mine[0], len(facts))
    b, b_name, _ = view(neon, mine[1], len(facts))
    a2, _ = answer(opus, mine[0], a, b, len(facts))
    b2, _ = answer(neon, mine[1], b, a, len(facts))
    parts, check = body(opus, checker, facts, source)
    out = {"company": p["id"], "name": p["name"], "does": p["does"], "website": p["website"], "stage": p.get("stage"), "written_at": now.isoformat(timespec="seconds"), "facts": facts, "missing": missing, "parts": parts,
           "partners": [{"who": "Claude Opus 5.6", "model": a_name, "first": a, "final": a2}, {"who": "Gemini 4 Neon", "model": b_name, "first": b, "final": b2}],
           "agree": a2["stance"] == b2["stance"], "check": check | {"facts_found": dug["found"], "facts_kept": dug["kept"]}, "same": p.get("same", "")}
    for x, w in zip(out["partners"], team or []):
        x["analyst"] = w["name"]
    out["ko"] = translate(words(out), translator) if translator else {}
    return out


def words(m: dict) -> list[str]:
    """Every text a reader sees, for the Korean version."""
    out = [m["does"]] + [r["text"] for v in m["parts"].values() for r in v] + m["missing"] + [f["text"] for f in m["facts"]]
    for x in m["partners"]:
        a, b = x["first"], x["final"]
        out += [a["line"], b["line"], b["why"]] + [r["text"] for r in a["for"] + a["against"]] + a["must_be_true"] + a["change_my_mind"] + a["questions"] + [r["point"] for r in b["accept"]] + [t for r in b["dispute"] for t in (r["point"], r["answer"])]
    return list(dict.fromkeys(x for x in out if x))


def new_id(company: str, today: date, taken: set[str]) -> str:
    base, n = f"{company}-{today.isoformat()}", 1
    while (base if n == 1 else f"{base}-r{n}") in taken:
        n += 1
    return base if n == 1 else f"{base}-r{n}"


__all__ = ["BudgetExceeded", "new_id", "write"]
