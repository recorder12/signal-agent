import io, json, tempfile, unittest, urllib.request, zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import test_layer_1 as base
from signal_agent import activity, papers, patent_words, patents, phrases, supervisor as s, trends, uspto
from signal_agent.web import SourceError

TODAY, NOW = date(2026, 12, 26), datetime(2026, 12, 26, 13, tzinfo=timezone.utc)
quiet = lambda s: None
ONE = """<us-patent-application lang="EN"><us-bibliographic-data-application><publication-reference><document-id><country>US</country><doc-number>2026000{n}</doc-number><kind>{kind}</kind><date>20261224</date></document-id></publication-reference>
<classifications-cpc><main-cpc><classification-cpc><section>H</section><class>10</class><subclass>W</subclass></classification-cpc></main-cpc><further-cpc><classification-cpc><section>A</section><class>01</class><subclass>B</subclass></classification-cpc></further-cpc></classifications-cpc>
<invention-title id="t">GLASS CORE &amp; SUBSTRATE</invention-title><us-parties><us-applicants><us-applicant><addressbook><orgname>Acme Co., Ltd.</orgname></addressbook></us-applicant></us-applicants><inventors><inventor><last-name>Private</last-name></inventor></inventors></us-parties>
</us-bibliographic-data-application><abstract><p>A glass core substrate comprising <b>vias</b>.</p></abstract></us-patent-application>"""


def zipped(n, extra=""):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("x.xml", "".join('<?xml version="1.0"?>' + ONE.replace("{n}", f"{i:04d}").replace("{kind}", "A1") for i in range(n)) + extra)
    return raw.getvalue()


class SourceTests(unittest.TestCase):
    def test_read_file(self):
        rows = uspto.read_file("u", lambda u: zipped(1200, ONE.replace("{n}", "9999").replace("{kind}", "A9")))
        self.assertEqual((len(rows), rows[0]), (1200, {"id": "US20260000000A1", "created": "2026-12-24", "category": "H10W", "title": "GLASS CORE & SUBSTRATE",
                                                      "text": "A glass core substrate comprising vias .", "who": "Acme Co., Ltd."}))
        for bad in (b"no zip", zipped(5)):
            with self.assertRaises(SourceError):
                uspto.read_file("u", lambda u: bad)

    def test_newest_copy_of_a_file(self):
        f = lambda day, name, at: {"fileDataFromDate": day, "fileName": name, "fileReleaseDate": at, "fileDownloadURI": name}
        bag = json.dumps({"bulkDataProductBag": [{"productFileBag": {"fileDataBag": [f("2026-12-24", "b.zip", "2"), f("2026-12-24", "a.zip", "1"), f("2026-12-17", "c.zip", "1"), f("2025-01-01", "d.zip", "1")]}}]}).encode()
        self.assertEqual(uspto.files(date(2026, 12, 1), TODAY, lambda u: bag), [("2026-12-17", "c.zip"), ("2026-12-24", "b.zip")])
        with self.assertRaises(SourceError):
            uspto.files(TODAY, TODAY, lambda u: b"{}")

    def test_the_key_stays_with_uspto(self):
        request = urllib.request.Request("https://api.uspto.gov/x", headers={"X-API-KEY": "secret"})
        go = lambda to: uspto._KeepKeyHome().redirect_request(request, None, 302, "", {}, to).headers
        self.assertNotIn("secret", go("https://files.example/x").values())
        self.assertIn("secret", go("https://api.uspto.gov/y").values())

    def test_class_names(self):
        names = {"PROCESSES OR MEANS, e.g. BATTERIES, FOR THE DIRECT CONVERSION OF ENERGY": "Processes or means for the direct conversion of energy",
                 "DIAGNOSIS; SURGERY; IDENTIFICATION (analysing G01N)": "Diagnosis; surgery", "WIRELESS COMMUNICATION NETWORKS (broadcast (x) y)": "Wireless communication networks"}
        self.assertEqual([uspto.short_title(k) for k in names], list(names.values()))


class CountTests(unittest.TestCase):
    def test_stock_words_end_a_phrase_but_real_names_stay(self):
        p = patent_words.tidy({"title": "HIGH BANDWIDTH MEMORY", "text": "A neural processing unit configured to cool said plurality of wafers."})
        found = phrases.extract(p["title"], p["text"])
        self.assertTrue({"bandwidth memory", "neural processing unit", "wafer"} <= found, found)
        self.assertFalse(any({"configured", "said", "plurality"} & set(f.split()) for f in found))

    def test_two_spellings_of_a_company_are_one(self):
        self.assertEqual(*(patents.who_filed({"who": w}) for w in ("Taiwan Semiconductor Manufacturing Company, Ltd.", "TAIWAN SEMICONDUCTOR MANUFACTURING CO., LTD.")))

    def test_a_yearly_wave_is_not_a_rise(self):
        side = lambda n: [__import__("collections").Counter({"gate stack": n}), 1000]
        sums = {"month": {"now": side(100), "before": side(30), "year_ago": side(150)}}
        find = lambda **k: [r["phrase"] for r in trends.movers(sums, trends.MINIMUM, 4, 9, 9, **k)["month"]["rising"]]
        self.assertEqual((find(), find(seasonal=True)), (["gate stack"], []))

    def rows(self):
        """Every week: 1,200 applications. Glass core rises in the last four."""
        out = []
        for w in range(papers.YEARS_BACK + 1):
            day = trends.monday(TODAY) - timedelta(weeks=w) + timedelta(days=3)
            out += [{"id": f"US{w}-{i}A1", "created": day.isoformat(), "category": "H10W" if i < 100 else "A61K", "who": "ACME CO., LTD." if i % 2 else "Acme Co., Ltd.",
                     "title": "Glass core" if i < (40 if w < 4 else 5) else f"Item{i % 7}", "text": "."} for i in range(1200)]
        return out

    def test_load_run_and_supervise(self):
        rows = self.rows()
        def published(a, b=None, *x):
            for d in sorted({r["created"] for r in rows}):
                if a.isoformat() <= d <= (b or TODAY).isoformat():
                    yield [r for r in rows if r["created"] == d]
        box = {"recent": base.Recent(), "weeks": {}, "meta": {}, "fields": {}}
        self.assertTrue(patents.load(TODAY, Path(tempfile.mkdtemp()), box, published, workers=1))
        saved = {}
        # Papers: glass core doubles in the last four weeks.
        research = {k: {"papers": 1000, "counts": {"glass core": 10 if i < 4 else 5}} for i, k in enumerate(trends.weeks_back(trends.last_full_week(TODAY), 0, trends.NEEDED))}
        go = lambda before, pub=published: patents.run(before, **box, names=patents.OWN_NAMES, paper_weeks=research, save_fields=saved.update, now=NOW, published=pub)
        out = go(None)
        self.assertEqual(out["sources"]["patents"]["status"], "ok", out["sources"])
        r = out["keywords"]["month"]["rising"][0]
        self.assertEqual((out["through"], r["phrase"], r["now"], r["who"], r["in_papers"]), ("2026-12-24", "glass core", 160, [{"name": "Acme Co., Ltd.", "count": 160}], {"now": 40, "change": 100.0, "weekly": [50.0] * 100 + [100.0] * 4}))
        self.assertTrue(r["example"]["url"].startswith("https://patents.google.com/patent/US"))
        self.assertEqual((saved["H01L"]["name"], saved["H01L"]["through"]), (patents.OWN_NAMES["H01L"], "2026-12-24"))
        self.assertEqual(out["companies"]["quarter"][0]["now"], 13 * 1200)
        self.assertTrue(r["one"])  # all of them come from Acme
        self.assertFalse(any(x["one"] for side in out["keywords"]["year"].values() for x in side))
        json.dumps(out)
        self.assertEqual([e["kind"] for e in activity.patent_events(None, out)], ["check"])
        self.assertEqual([e["title"] for e in activity.patent_events(out, go(out))], ["No new patent applications"])

        def look(data, real=1200, b=box):
            n = s.Notes()
            s.check_patents(n, data, b, lambda day: real)
            return [x["status"] for x in n.rows]
        self.assertEqual(look(out), [s.PASS] * 3)
        self.assertEqual(look(out, 2000)[:2], [s.FAIL] * 2)
        self.assertEqual(look(out, b=None)[1], s.UNKNOWN)

        def down(*a):
            raise SourceError("HTTP 503")
            yield
        bad = go(out, down)
        self.assertEqual((bad["sources"]["patents"]["status"], bad["keywords"]), ("source_error", out["keywords"]))
        box["meta"]["state"] = box["meta"]["state"] | {"words": "old"}
        self.assertEqual(go(out)["sources"]["patents"]["status"], "source_error")


if __name__ == "__main__":
    unittest.main()
