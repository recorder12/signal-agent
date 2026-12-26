"""Reads every Layer 1 source once and reports what came back. Uses no model and saves nothing."""
from __future__ import annotations

import sys
from datetime import date

from . import arxiv, layer_1, sec


def main() -> int:
    today, failed = date.today(), 0
    theme = next(t for t in layer_1.THEMES if t["id"] == "silicon-photonics")
    span = arxiv.window(today, 28)

    def themes():
        out = layer_1.papers(today)
        top = sorted(out["themes"].items(), key=lambda r: -abs(r[1]["z"]))[:12]
        picked = [t["id"] for t in layer_1.pick(layer_1.THEMES, out["themes"], {})]
        return f"{out['from']} to {out['to']}, {out['total']} papers, judged {picked}, top {top}"

    def week():
        out = layer_1.discover(today, {})
        return f"{out['papers']} papers, {[(p['phrase'], p['papers'], p['usual']) for p in out['phrases']]}"

    def filing():
        total, hits = sec.search(theme["filings"], span)
        found = sec.evidence(hits, theme["filings"], 2)
        return f"{total} filings, {len(hits)} listed, {len(found)} passages, first {[(f['title'], f['text'][:160]) for f in found[:1]]}"

    def paper():
        total, rows = arxiv.query(f"{arxiv.phrases(theme['papers'])} AND {arxiv.dates(*span)}", 0, 3)
        return f"{total} papers, all arXiv {arxiv.count(None, span)}, newest {rows[0]['date']} {rows[0]['title'][:80]}"

    for name, job in (("arXiv theme", paper), ("SEC", filing), ("arXiv themes", themes), ("arXiv phrases", week)):
        try:
            print(f"::notice title={name}::{job()}")
        except Exception as e:
            failed = 1
            print(f"::error title={name}::{type(e).__name__}: {e}")
    return failed


if __name__ == "__main__":
    sys.exit(main())
