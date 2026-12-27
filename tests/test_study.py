import json, unittest, urllib.parse

from signal_agent import study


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
        self.assertEqual((r["fresh"][4], r["people"][1], r["year_1"]), (1, 0, 10000))


if __name__ == "__main__":
    unittest.main()
