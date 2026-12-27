"""Checks whether the search's own totals can be trusted: long spans against the same span cut into hours. Saves nothing."""
from __future__ import annotations

import sys
import time

from .study import _start, posts
from .web import fetch
from datetime import date, timedelta


def main() -> int:
    for year in (2010, 2013, 2016, 2019, 2022, 2025):
        a = _start(date(year, 3, 1))
        day, week, quarter = 86400, 7 * 86400, 91 * 86400
        g = lambda w, x, y: posts(w, x, y, fetch, time.sleep)
        hours = sum(g("", a + i * 3600, a + (i + 1) * 3600) for i in range(24))
        days = [g("", a + i * day, a + (i + 1) * day) for i in range(7)]
        out = {"day by hours": hours, "day": days[0], "week by days": sum(days), "week": g("", a, a + week), "quarter by weeks": sum(g("", a + i * week, a + (i + 1) * week) for i in range(13)), "quarter": g("", a, a + quarter)}
        for w in ("bitcoin", "docker"):
            out[w + " quarter"] = g(w, a, a + quarter)
            out[w + " by weeks"] = sum(g(w, a + i * week, a + (i + 1) * week) for i in range(13))
        print(f"::notice title=Totals {year}::{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
