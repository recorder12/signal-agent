import json, unittest, urllib.parse

from signal_agent import lasting, study


class Study(unittest.TestCase):
    def test_halves_do_not_share_a_topic(self):
        a, b = ({w for w, _ in study.topics(p)} for p in ("practice", "sealed"))
        self.assertFalse(a & b)
        self.assertGreater(len(b), 50)

    def test_look(self):
        def get(url):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            a, b = (int(x.split("=")[-1].split("<")[-1]) for x in q["numericFilters"][0].split(","))
            if q["hitsPerPage"] == ["0"]:
                return json.dumps({"nbHits": 10 if "query" in q else 1000}).encode()
            hits = [{"objectID": str(a), "author": "ann", "created_at_i": a, "comment_text": "foo", "story_id": 1, "story_title": "Foo is here"},
                    {"objectID": f"{a}b", "author": f"b{a}", "created_at_i": a, "comment_text": "foo", "story_id": 2, "story_title": "Other"}]
            return json.dumps({"nbHits": 2, "hits": hits}).encode()
        r = study.look("foo", "2020-01-06", get, lambda x: None)
        self.assertEqual([r[k][0] for k in ("people", "threads", "aside", "fresh")], [2, 2, 1, 2])
        self.assertEqual((r["fresh"][4], r["people"][1], r["posts_1"]), (1, 0, 40))

    def test_lasted_looks_at_the_share_not_the_number(self):
        volume = {f"{y}-{m:02d}": 100 if y < 2022 else 300 for y in range(2019, 2025) for m in range(1, 13)}
        row = {"from": "2020-01-06", "posts_1": 50}
        self.assertFalse(study.lasted(row | {"posts_3": 100}, volume))
        self.assertTrue(study.lasted(row | {"posts_3": 160}, volume))

    def test_grade_counts_both_kinds_of_mistake(self):
        volume = {f"{y}-{m:02d}": 1000 for y in range(2019, 2025) for m in range(1, 13)}
        row = lambda name, people, fresh, later: {"words": name, "from": "2020-01-06", "people": people, "fresh": fresh, "posts_1": 100, "posts_3": later}
        rows = [row("quiet, people return", [4] * 52, [4] + [0] * 51, 200), row("loud, nobody returns", [300] * 4 + [5] * 48, [300] * 4 + [5] * 48, 10)]
        out = study.grade(rows, volume, lasting.rule())
        self.assertEqual([(r["stayed"], r["said_26"]) for r in out["rows"]], [(True, True), (False, False)])
        self.assertEqual(out["ages"]["26"]["rule"]["right"], 2)


if __name__ == "__main__":
    unittest.main()
