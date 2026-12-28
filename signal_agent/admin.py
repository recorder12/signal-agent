"""What the owner can change from the Admin page. The page only starts this job. Every rule stands here, not in the page.

A new prompt goes live only if exactly this text was tested on real questions and still answers in the form that the code reads.
The monthly caps cannot be changed here.
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

from .budget import BudgetExceeded, task_name
from .crosscheck import PROMPTS, load_prompt
from .models import ModelError
from .tasks import CHOICES, TASKS, choices, digest

ROOT = Path(__file__).resolve().parent.parent
OTHER = {"models": "signal_agent/models.json", "companies": "signal_agent/company_review.json", "keywords": "signal_agent/filing_topics.json"}
SECRET = re.compile(r"sk-ant-|AIza[\w-]{20}|gh[pousr]_\w{20}|github_pat_|mongodb(\+srv)?://", re.I)
SHOWN = 6000          # characters of a question or an answer that the page gets
# Made-up questions for the two tasks whose real ones hold the words of community members.
MADE_UP = {
    "community_words": '<phrases>\n[{"phrase": "vector database", "example_title": "Show: a small vector database in Rust"}, {"phrase": "last year", "example_title": "What I learned last year"}, {"phrase": "passkey", "example_title": "Passkey support for my home server"}]\n</phrases>',
    "topics": '<topics>\n[{"n": 0, "name": "Vector database", "what": "A database that finds similar items", "example": "A small vector database in Rust", "communities": ["Hacker News", "Lobsters"], "wikipedia": "Vector database: Type of database that uses vectors"}, {"n": 1, "name": "Signal", "what": "", "example": "Lost signal on my board", "communities": ["KiCad", "Hacker News"], "wikipedia": "Signal: Variation that carries information"}, {"n": 2, "name": "Passkey", "what": "A sign-in without a password", "example": "Passkeys at home", "communities": ["Hacker News"], "wikipedia": "WebAuthn: Web standard for sign-in"}]\n</topics>'}


def path_of(name: str) -> str:
    if name in OTHER:
        return OTHER[name]
    if name in TASKS:
        return f"prompts/{name}.md"
    raise ValueError("This is not something that can be changed here")


def check_text(name: str, text: str) -> str:
    """The text as it will be saved, or a ValueError that says what is wrong."""
    if name not in TASKS:
        raise ValueError("There is no such task")
    text = text.replace("\r\n", "\n").strip() + "\n"
    old = load_prompt(name)
    if not 80 <= len(text) <= 20_000:
        raise ValueError("The prompt must have between 80 and 20,000 characters")
    if SECRET.search(text):
        raise ValueError("The prompt looks as if it holds a key. This repository is public")
    if task_name(text) != task_name(old):
        raise ValueError("Keep the first line as it is. The receipts of the model companies are found by it")
    if text.strip() == old.strip():
        raise ValueError("The text is the same as now")
    return text


def shape(answer: str) -> dict | None:
    """The form of a JSON answer: its fields, and the fields that every row of a list has."""
    found = re.search(r"\{.*\}", answer, re.S)
    try:
        data = json.loads(found[0]) if found else None
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    out = {}
    for k, v in data.items():
        rows = [set(r) for r in v if isinstance(r, dict)] if isinstance(v, list) else []
        out[k] = sorted(set.intersection(*rows)) if rows else type(v).__name__
    return out


def fits(old: str, new: str) -> str:
    """Empty if the code can read the new answer as it reads the old one. Else what is missing."""
    a, b = shape(old), shape(new)
    if a is None:
        return "" if new.strip() else "The answer was empty."
    if b is None:
        return "The new answer is not the JSON that the code reads."
    for k, v in a.items():
        if k not in b:
            return f"The field “{k}” is missing."
        if isinstance(v, list) and isinstance(b[k], list) and set(v) - set(b[k]):
            return f"Rows of “{k}” miss {', '.join(sorted(set(v) - set(b[k])))}."
        if isinstance(v, list) and b[k] not in ("list",) and not isinstance(b[k], list):
            return f"The field “{k}” is no longer a list."
    return ""


def test(name: str, text: str, examples, model_for, wanted: dict[str, str] | None = None) -> dict:
    """The old and the new prompt on the same questions. `model_for(provider, model or None)` gives the model to ask."""
    text, now, out, spent = check_text(name, text), load_prompt(name), [], 0.0
    providers = [p for p in ("gemini", "claude") if TASKS[name].get(p)] or ["gemini", "claude"]
    for provider in providers:
        rows = [{"kind": "ask", "content": MADE_UP[name], "more": [8192], "answer": "", "model": "", "prompt": ""}] if name in MADE_UP else examples.get(name, provider)
        # A long question or a web search costs more, so one is enough.
        rows = rows[-1:] if TASKS[name].get("search") or rows and len(rows[-1]["content"]) > 60_000 else rows
        for e in rows:
            model = model_for(provider, (wanted or {}).get(provider) or None, e["model"] or None)

            def ask(prompt):
                reply = getattr(model, e["kind"])(prompt, e["content"], *e["more"])
                return reply[0] if e["kind"] == "search" else reply
            row = {"provider": provider, "model": model.model, "question": e["content"][:SHOWN], "made_up": name in MADE_UP, "before": "", "after": "", "problem": ""}
            try:
                if e["prompt"] == digest(now) and e["model"] == model.model:
                    row["before"] = e["answer"]
                else:
                    reply = ask(now)
                    row["before"], spent = reply.text, spent + reply.cost_usd
                reply = ask(text)
                row["after"], spent = reply.text, spent + reply.cost_usd
                row["problem"] = fits(row["before"], row["after"])
            except BudgetExceeded:
                row["problem"] = "The monthly budget does not allow this test."
            except ModelError as err:
                row["problem"] = f"The model gave no answer: {str(err)[:160]}"
            out.append(row | {"before": row["before"][:SHOWN], "after": row["after"][:SHOWN]})
    if not out:
        return {"ok": False, "message": "No real question of this task is kept yet. One is kept the next time its agent asks it.", "rows": [], "cost": 0.0, "digest": digest(text)}
    good = all(not r["problem"] for r in out)
    return {"ok": good, "message": "The answers have the right form. Read them, then decide." if good else "This prompt cannot go live, because the code could not use an answer.", "rows": out, "cost": round(spent, 4), "digest": digest(text)}


def apply(name: str, text: str, tested) -> str:
    text = check_text(name, text)
    key = f"{name}:{digest(text)}"
    if key not in tested or not tested[key]["ok"]:
        raise ValueError("Exactly this text has not passed a test yet")
    (PROMPTS / f"{name}.md").write_text(text, encoding="utf-8")
    return f"The new prompt of “{TASKS[name]['name']}” is live from the next run."


def set_model(name: str, provider: str, model: str, now: datetime) -> str:
    if name not in TASKS or provider not in ("claude", "gemini"):
        raise ValueError("There is no such task")
    data = choices()
    if model == "auto":
        if provider not in data.get(name, {}):
            raise ValueError("The agent already decides by itself")
        data[name].pop(provider)
        said = "The agent decides again by itself"
    elif model in TASKS[name].get(provider, []):
        if data.get(name, {}).get(provider, {}).get("model") == model:
            raise ValueError("This model is already chosen")
        data.setdefault(name, {})[provider] = {"model": model, "since": now.isoformat(timespec="seconds")}
        said = f"{model} is used from the next run"
    else:
        raise ValueError(TASKS[name].get("fixed") or "This model is not offered for the task")
    CHOICES.write_text(json.dumps({t: c for t, c in sorted(data.items()) if c}, indent=1) + "\n")
    return f"{said} for “{TASKS[name]['name']}”."


def git(*args: str) -> str:
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        raise ValueError("Git does not know this version")
    return done.stdout


def restore(name: str, sha: str, run=git) -> str:
    """Goes back to a version that was live before. It worked then, so it needs no new test."""
    path = path_of(name)
    if not re.fullmatch(r"[0-9a-f]{40}", sha) or sha not in run("log", "--format=%H", "--", path).split():
        raise ValueError("This version was never live")
    old = run("show", f"{sha}:{path}")
    if old == (ROOT / path).read_text(encoding="utf-8"):
        raise ValueError("This version is live now")
    if path.endswith(".json"):
        json.loads(old)
    (ROOT / path).write_text(old, encoding="utf-8")
    return f"The version of {run('show', '-s', '--format=%cs', sha).strip()} is live again."
