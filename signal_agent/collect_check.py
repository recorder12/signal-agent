"""Reads each source a little and reports what came back. Uses no model and saves nothing."""
from __future__ import annotations

import sys
import time
from collections import Counter
from datetime import date, timedelta

from . import arxiv, phrases


def main() -> int:
    failed = 0

    def pages(start: date, end: date | None, limit: int):
        t, n, months, late, size, words = time.time(), [], Counter(), 0, 0, Counter()
        for page in arxiv.changed(start, end):
            n.append(len(page))
            for p in page:
                months[p["created"][:7]] += 1
                size += len(p["text"]) + len(p["title"])
                words.update(phrases.extract(p["title"], p["text"]))
                late += p["id"][:4].isdigit() and p["created"][2:4] + p["created"][5:7] > p["id"][:4] and "." in p["id"]
            if len(n) == limit:
                break
        return f"pages {n}, {time.time() - t:.0f}s, bytes {size}, created {months.most_common(8)}, created after id month {late}, phrases {words.most_common(12)}, sample {str(page[0])[:200]}"

    today = date.today()
    for name, job in (("arXiv names", lambda: str(list(arxiv.category_names().items())[:170:8])),
                      ("arXiv last days", lambda: pages(today - timedelta(days=2), None, 4)),
                      ("arXiv two years ago", lambda: pages(date(2024, 12, 2), date(2024, 12, 31), 4)),
                      ("arXiv bulk change", lambda: pages(date(2025, 6, 2), date(2025, 6, 30), 4))):
        try:
            print(f"::notice title={name}::{job()[:1800]}")
        except Exception as e:
            failed = 1
            print(f"::error title={name}::{type(e).__name__}: {e}")
    return failed


if __name__ == "__main__":
    sys.exit(main())
