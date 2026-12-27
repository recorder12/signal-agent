import json, unittest, urllib.parse
from datetime import date, datetime, timedelta, timezone

from signal_agent import activity, communities as c, spread as sp, supervisor as s, trends
from signal_agent.web import SourceError

NOW = datetime(2026, 12, 29, 11, tzinfo=timezone.utc)
END = date(2026, 12, 21)
WEEKS = trends.weeks_back(END, 0, sp.HISTORY)  # newest first
LISTING = {"communities": [{"id": i, "name": n, "kind": k, "about": "", "url": f"https://{i}.org"} for i, n, k in
                           (("hacker-news", "Hacker News", "hacker-news"), ("robots", "Robots", "discourse"), ("chips", "Chips", "discourse"))],
           "experts": [{"name": "Ann", "field": "AI", "feed": "https://ann.org/feed"}, {"name": "Gone", "field": "AI", "feed": "https://gone.org/feed"}]}
RSS = b"""<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><title>x</title><item><title>On glass weaving</title><link>https://ann.org/1</link>
<pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate><content:encoded>&lt;p&gt;Glass weaving is near.&lt;/p&gt;</content:encoded></item></channel></rss>"""


def people(source, age):
    """How many write about "glass weaving": a slow rise in two places. "Moon coin" is one loud week. "Rust belt" never moves."""
    slow = max(1, 12 - age) if source != "chips" else 1
    return {"glass weaving": slow * (3 if source == "hacker-news" else 1), "moon coin": 60 if source == "hacker-news" and age == 2 else 0, "copper loom": 5}


def read(source, week, start=None):
    age, rows = WEEKS.index(week), []
    for phrase, n in people(source["id"], age).items():
        rows += [{"who": f"{phrase}{i}", "thread": f"{phrase}{i % 7}", "title": f"About {phrase}", "text": f"The {phrase}.", "url": f"https://x.org/{phrase[:4]}{i}"} for i in range(n)]
    rows += [{"who": f"p{i}", "thread": f"t{i}", "title": "", "text": "Hello there.", "url": ""} for i in range(100)]
    return rows, None


def get(url):
    if "gone" in url:
        raise SourceError("gone.org: HTTP 404")
    return RSS


class Reader:
    """Stands for the model: every name is kept, and every page is right."""
    def ask(self, prompt, text, limit=0):
        body = json.loads(text.split("\n")[1])
        rows = [{"phrase": x["phrase"], "keep": True, "name": x["phrase"].capitalize(), "kind": "method", "plain": "x"} if "phrase" in x else {"n": x["n"], "specific": True, "same_page": bool(x["wikipedia"]), "part_of": None} for x in body]
        return type("R", (), {"text": json.dumps({"rows": rows})})


def views(title, weeks):
    return [1000] * (len(weeks) - 8) + [1200 + 60 * i for i in range(8)]


def go(previous=None, weeks=None, meta=None, reader=read, **more):
    return sp.run(previous, weeks={} if weeks is None else weeks, meta={} if meta is None else meta, listing=LISTING, now=NOW, read=reader, get=get,
                  find=lambda n: ("Glass weaving", "craft") if "lass" in n else None, model=Reader(), views=views, projects=lambda p, a, b: 30 if b >= date(2026, 12, 20) else 10, sleep=lambda x: None, **more)


class Counting(unittest.TestCase):
    def test_one_loud_person_is_one_person(self):
        rows = [{"who": "a", "thread": "1", "title": "", "text": "Glass weaving works", "url": ""}] * 9 + [{"who": "b", "thread": "2", "title": "", "text": "glass weavings", "url": ""}]
        self.assertEqual(sp.count(rows)["counts"]["glass weaving"], [2, 2])
        self.assertNotIn("glass weaving", sp.count(rows, 3)["counts"])

    def test_words_of_others_and_code_are_not_counted(self):
        self.assertEqual(c.plain("> glass weaving\nI agree `moon coin`").replace(".", "").strip(), "I agree")

    def test_forum_keeps_posts_on_the_border_of_two_weeks(self):
        # Posts 1 to 120, two an hour apart each; pages of 50 numbers cut the weeks in the middle.
        first = datetime(2026, 12, 14, tzinfo=timezone.utc)
        posts = [{"id": i, "username": f"u{i}", "created_at": (first + timedelta(hours=2.8 * (i - 60))).isoformat(), "topic_id": i, "topic_title": "t", "raw": "x"} for i in range(1, 121) if not 20 < i < 40]
        source = {"name": "F", "url": "https://f.org", "kind": "discourse"}

        def web(url):
            top = int(url.split("before=")[1]) if "before" in url else 120
            return json.dumps({"latest_posts": [p for p in posts if top - 50 < p["id"] <= top][::-1]}).encode()
        new, border = c.discourse(source, "2026-12-14", None, web, lambda x: None)
        old, _ = c.discourse(source, "2026-12-07", border, web, lambda x: None)
        day = lambda p: datetime.fromisoformat(p["created_at"]).date()
        self.assertEqual(len(new), sum(date(2026, 12, 14) <= day(p) < date(2026, 12, 21) for p in posts))
        self.assertEqual(len(old), sum(date(2026, 12, 7) <= day(p) < date(2026, 12, 14) for p in posts))

    def test_busy_hours_are_cut_until_every_post_fits(self):
        def web(url):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            a, b = (int(x.split("=")[-1].split("<")[-1]) for x in q["numericFilters"][0].split(","))
            hits = [{"objectID": str(i), "author": f"a{i}", "created_at_i": i, "comment_text": "x", "story_id": 1} for i in range(a, b)]
            return json.dumps({"nbHits": len(hits), "hits": hits[:1000]}).encode()
        self.assertEqual(len(c.hn_search([(0, 5000)], web, lambda x: None)), 5000)

    def test_feeds(self):
        atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>A</title><link rel="self" href="no"/><link href="https://a.org/1"/><updated>2026-12-01T00:00:00Z</updated><summary>glass</summary></entry></feed>'
        self.assertEqual(c.feed(atom)[0]["url"], "https://a.org/1")
        self.assertIn("Glass weaving is near", c.feed(RSS)[0]["text"])
        self.assertRaises(SourceError, c.feed, b"<html>")


class Run(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.weeks, cls.meta = {}, {}
        cls.out = go(None, cls.weeks, cls.meta)
        cls.by = {t["phrase"]: t for t in cls.out["topics"]}

    def test_slow_rise_in_two_places_is_found(self):
        t = self.by["glass weaving"]
        self.assertEqual((t["stage"], sorted(t["joined"]), t["expert_count"]), ("early", ["hacker-news", "robots"], 1))
        self.assertTrue(t["jackpot"])
        self.assertEqual((t["gates"], t["signal"]), ({"appeared": True, "lasted": None, "crossed": True, "built": True}, False))  # no rule for lasting has been proven
        self.assertGreaterEqual(t["streak"], 7)
        self.assertEqual(t["score"], sum(t["parts"].values()))
        self.assertLess(t["history"][0], t["history"][-1])

    def test_one_loud_week_is_not_a_signal(self):
        t = self.by.get("moon coin")
        self.assertTrue(t is None or not t["signal"] and t["stage"] != "early", t)

    def test_each_community_lists_its_own_rises(self):
        self.assertEqual([r["phrase"] for r in self.out["rising"]["robots"]], ["glass weaving"])
        self.assertEqual(self.out["rising"]["chips"], [])
        self.assertEqual(self.out["rising"]["robots"][0]["example"]["title"], "About glass weaving")
        self.assertEqual(json.dumps(self.out).count("glass weaving0"), 0)  # no member's name is published

    def test_silent_expert_is_shown_as_an_error(self):
        self.assertEqual([e["status"] for e in self.out["experts"]], ["ok", "source_error"])

    def test_a_lost_community_does_not_make_topics_fall(self):
        def broken(source, week, start=None):
            if source["id"] == "robots":
                raise SourceError("down")
            return read(source, week)
        weeks, meta = dict(self.weeks), dict(self.meta) | {"weeks:robots": self.meta["weeks:robots"][:-1]}
        again = go(self.out, weeks, meta, broken)
        self.assertEqual(again["sources"]["robots"]["status"], "source_error")
        self.assertEqual(again["topics"], self.out["topics"])
        self.assertTrue(any(e["kind"] == "error" for e in activity.spread_events(self.out, again)))

    def test_nothing_is_read_twice_and_new_rules_read_again(self):
        calls = []
        go(self.out, self.weeks, self.meta, lambda *a: calls.append(a) or read(*a))
        self.assertEqual(calls, [])
        go(self.out, dict(self.weeks), dict(self.meta) | {"rules": "old"}, lambda *a: calls.append(a) or read(*a))
        self.assertEqual(len(calls), 3 * sp.HISTORY)

    def test_time_limit_stops_and_goes_on_later(self):
        weeks, meta, t = {}, {}, iter(range(0, 10 ** 9, 600))
        states = sp.collect(NOW.date(), LISTING["communities"], weeks, meta, read, lambda: next(t))
        self.assertLess(states["hacker-news"]["weeks"], 5)
        self.assertEqual(go(None, weeks, meta)["sources"]["hacker-news"]["weeks"], sp.HISTORY)

    def test_events(self):
        titles = [e["title"] for e in activity.spread_events(None, self.out)]
        self.assertTrue(any("several signs" in t for t in titles), titles)
        later = self.out | {"topics": [t for t in self.out["topics"] if t["phrase"] != "glass weaving"]}
        self.assertIn("Glass weaving no longer passes the tests", [e["title"] for e in activity.spread_events(self.out, later)])


class SecondLook(unittest.TestCase):
    def table(self, series):
        t = sp.Table.__new__(sp.Table)
        t.ids, t.length, t.data = ["a"], len(series), {"a": [{"people": 100, "counts": {"x": [n, n]}} for n in series]}
        return t

    def test_what_was_always_there_is_not_new(self):
        self.assertFalse(sp.is_new(self.table([20] * 36 + [30] * 4), "x"))
        self.assertTrue(sp.is_new(self.table([1] * 30 + [2, 3, 3, 4, 4, 5, 5, 6, 7, 8]), "x"))
        self.assertTrue(sp.is_new(self.table([0] * 36 + [5] * 4), "x"))

    def test_no_answer_trusts_no_page(self):
        rows, note = sp.look_twice([{"name": "Skydive"}], None, {})
        self.assertFalse(rows[0]["same_page"])
        self.assertIn("left out", note)

    def test_one_story_is_one_row_even_when_names_point_at_each_other(self):
        row = lambda n, score, story: {"n": n, "name": f"t{n}", "score": score, "people": 1, "story": story}
        out = sp.one_story([row(0, 40, None), row(1, 70, 0), row(2, 10, 1), row(3, 50, 4), row(4, 30, 3), row(5, 5, None)])
        self.assertEqual([(r["name"], r["also"]) for r in out], [("t1", ["t0", "t2"]), ("t3", ["t4"]), ("t5", [])])


class Recount(unittest.TestCase):
    def test_supervisor_and_agent_agree_on_numbers_in_names(self):
        for text in ("256-bit ECC fell", "256 bit ECC fell", "the 256-bit-ECC key"):
            self.assertEqual("256 bit ecc" in sp.phrases.extract("", text), bool(s.recount("256 bit ecc", [{"title": "", "text": text}])), text)

    def test_both_ways_of_counting_agree_on_many_spellings(self):
        texts = ["I run Qwen4-35B-A3B at home", "I run Qwen4 35B at home", "I run Qwen4-35B at home", "a post-quantum curve", "the post quantum curves", "GPT-6.3 Astra is out", "uses P-256 curves",
                 "language-model agents work", "language model agent works", "a robot-dog walks", "robot dogs walk", "ML-KEM is slow", "on-policy training", "based on policy", "world-model-2 is here", "Gemini Neon wins"]
        names = set().union(*(sp.phrases.extract("", t) for t in texts))
        wrong = [(n, t) for n in names for t in texts if (n in sp.phrases.extract("", t)) != bool(s.recount(n, [{"title": "", "text": t}]))]
        self.assertEqual(wrong, [])


class Polite(unittest.TestCase):
    def test_a_throttled_site_is_asked_again_later(self):
        waits, answers = [], [SourceError("lobste.rs: HTTP 429 Throttled"), b"[]"]

        def web(url):
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        c.lobsters({"url": "https://l.org"}, "2026-12-14", None, web, waits.append)
        self.assertEqual(waits, [4, 90])

    def test_row_without_a_writer_is_skipped(self):
        web = lambda url: json.dumps({"nbHits": 1, "hits": [{"objectID": "1", "created_at_i": 5, "story_id": 2}]}).encode()
        self.assertEqual(c.hn_search([(0, 9)], web, lambda x: None), [])


class Rules(unittest.TestCase):
    def test_public_that_knows_is_hot(self):
        up = [1.0] * 28 + [1, 2, 2, 2, 3, 3, 4, 4, 5, 5, 6, 7]
        n = sp.score({"a": up}, {"a": [int(x) for x in up]}, {"a": 4}, 3, [90_000] * 40)
        self.assertEqual((n["parts"]["public"], sp.stage([40, 50, 60, 70], n)), (0, "hot"))

    def test_untested_gate_is_not_a_pass(self):
        class T:
            ids, length = ["a"], 40
            people = lambda self, s, p: [2] * 32 + [9] * 8
            threads = people
            share = people
        self.assertIsNone(sp.gates(T(), "x", {"joined": ["a"]}, None)["built"])


class Supervisor(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(json.dumps(go()))
        true = dict(zip(self.data["weeks"][-4:], self.data["topics"][0]["views"][-4:]))
        # The search for the words, answered from the same made-up world.
        def web(url):
            if "algolia" in url:
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
                a, b = (int(x.split("=")[-1].split("<")[-1]) for x in q["numericFilters"][0].split(","))
                week = datetime.fromtimestamp(a, timezone.utc).date().isoformat()
                rows, _ = read({"id": "hacker-news"}, week)
                hits = [{"objectID": f"{week}{i}", "author": r["who"], "created_at_i": a + 5, "title": r["title"], "comment_text": r["text"], "story_id": 1} for i, r in enumerate(rows)]
                return json.dumps({"nbHits": 9, "hits": hits}).encode()
            if "wikipedia" in url:
                return json.dumps({"query": {"pages": {"1": {"pageviews": true}}}}).encode()
            return RSS
        self.web = web
        self.feeds = c.sources
        c.sources = lambda: LISTING
        self.addCleanup(lambda: setattr(c, "sources", self.feeds))
        self.data["experts"] = [e for e in self.data["experts"] if e["status"] == "ok"]

    def check(self):
        n = s.Notes()
        s.check_spread(n, self.data, self.web, lambda x: None, lambda rows, k: rows[:k])
        return {r["check"]: (r["status"], r["detail"]) for r in n.rows}

    def test_true_numbers_pass(self):
        rows = self.check()
        self.assertEqual({v[0] for v in rows.values()}, {s.PASS}, rows)

    def test_false_numbers_fail(self):
        self.data["rising"]["hacker-news"][0]["now"] += 50
        self.data["topics"][0]["score"] += 5
        self.data["topics"][0]["views"][-1] += 9000
        self.data["sources"]["robots"]["status"] = "source_error"
        rows = self.check()
        good = [k for k, v in rows.items() if v[0] == s.PASS]
        self.assertEqual(good, ["Experts really wrote about it"], rows)


if __name__ == "__main__":
    unittest.main()
