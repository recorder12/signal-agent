"""Tries possible new sources once and reports what came back. Uses no model and saves nothing."""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone

from . import communities as c, store
from .web import fetch

FORUMS = ["https://labautomation.io", "https://forum.image.sc", "https://discuss.pytorch.org", "https://forum.kicad.info", "https://community.openenergymonitor.org", "https://forum.opencores.org", "https://discuss.ai.google.dev", "https://forum.qiskit.org", "https://forum.arduino.cc"]
FEEDS = ["https://karpathy.bearblog.dev/feed/", "https://www.righto.com/feeds/posts/default", "https://www.blopig.com/blog/feed/", "https://evjang.com/feed.xml", "https://www.writingruxandrabio.com/feed", "https://eugeneyan.com/rss/",
         "https://huyenchip.com/feed.xml", "https://www.ben-evans.com/benedictevans?format=rss", "https://thezvi.wordpress.com/feed/", "https://www.zach.be/feed", "https://www.lesswrong.com/feed.xml?view=curated"]


def forums() -> str:
    out = []
    for url in FORUMS:
        time.sleep(1)
        try:
            d = json.loads(fetch(url + "/about.json"))["about"]["stats"]
            posts = json.loads(fetch(url + "/posts.json"))["latest_posts"]
            out.append(f"{url} people/30d {d.get('participating_users_30_days')} posts/30d {d.get('posts_30_days')} read {len(posts)}")
        except Exception as e:
            out.append(f"{url} {str(e)[:70]}")
    return " | ".join(out)


def feeds() -> str:
    out = []
    for url in FEEDS:
        try:
            rows = c.feed(fetch(url))
            out.append(f"{url} {len(rows)} newest {max(r['at'] for r in rows)}")
        except Exception as e:
            out.append(f"{url} {str(e)[:70]}")
    return " | ".join(out)


def odd_rows() -> str:
    a, found, bad, empty = int(datetime(2026, 6, 22, tzinfo=timezone.utc).timestamp()), 0, [], []
    for i in range(84 * 2):
        time.sleep(0.3)
        x = a + i * 3600
        d = json.loads(fetch(f"https://hn.algolia.com/api/v1/search_by_date?tags=(story,comment)&hitsPerPage=1000&attributesToHighlight=none&attributesToRetrieve=author,created_at_i,title,story_id&numericFilters=created_at_i%3E%3D{x},created_at_i%3C{x + 3600}"))
        if "nbHits" not in d:
            empty.append(str(d)[:150])
            continue
        found += len(d["hits"])
        bad += [h for h in d["hits"] if "author" not in h or "created_at_i" not in h]
    return f"{found} rows, {len(bad)} without author or time {bad[:3]}, {len(empty)} other answers {empty[:2]}"


def past() -> str:
    meta = store.MongoDict(store.connect().community_meta)
    return json.dumps(meta["backtest_counts"], separators=(",", ":"))


def main() -> int:
    failed = 0
    for name, job in (("Forums", forums), ("Feeds", feeds), ("Hacker News", odd_rows), ("Past topics", past)):
        try:
            text = " ".join(job().split())
            for i in range(0, min(len(text), 12000), 3000):
                print(f"::notice title={name}::{text[i:i + 3000]}")
        except Exception as e:
            failed = 1
            print(f"::error title={name}::{type(e).__name__}: {str(e)[:500]}")
    return failed


if __name__ == "__main__":
    sys.exit(main())
