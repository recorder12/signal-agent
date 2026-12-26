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

    names = {"papers": "arXiv", "filings": "SEC filings", "discovery": "arXiv phrase search"}
    for source, state in after["sources"].items():
        if state["status"] != "ok":
            add("error", f"{names[source]} could not be read", "Last good data is still shown.")
    if after.get("checked_at") != at:
        return events
    theme = {t["id"]: t["name"] for t in after["themes"]}
    old = {k: (v["tag"], v["level"]) for k, v in before.get("checked", {}).items()}
    checked = after["checked"]
    for cid, r in checked.items():
        if r["final"] and r["final"]["is_signal"] and old.get(cid) != (r["tag"], r["level"]):
            add("change", f"{theme[cid]}: {r['level'].lower()} signal", f"{r['tag']}. {r['final']['reason']}")
    failed = sum(r["tag"] == "No result" for r in checked.values())
    if failed:
        add("error", f"{failed} themes could not be judged", "The counts are still shown.")
    signals = sum(bool(r["final"] and r["final"]["is_signal"]) for r in checked.values())
    add("check", f"Checked {len(theme)} technology themes",
        f"{len(checked)} moved enough to be judged. {signals} judged to be a real change.")
    unproven = sum(r["tag"] == "No verified quote" for r in checked.values())
    if unproven:
        add("check", f"{unproven} themes had no verified quote", "They are not shown as signals.")
    new = [p["phrase"] for p in (after.get("discovery") or {}).get("phrases", [])]
    seen = {p["phrase"] for p in (before.get("discovery") or {}).get("phrases", [])}
    if after["sources"].get("discovery", {}).get("status") == "ok" and set(new) - seen:
        add("change", "New phrases are rising in papers", ", ".join([p for p in new if p not in seen][:5]) + ".")
    return events
