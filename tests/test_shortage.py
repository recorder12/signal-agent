import io, json, unittest, zipfile
from datetime import date, datetime, timezone

from signal_agent import activity, shortage as sh, supervisor as s
from signal_agent.models import ModelError
from signal_agent.web import SourceError

NOW = datetime(2026, 12, 28, 9, tzinfo=timezone.utc)
MONTHS = [(y, m) for y in range(2013, 2027) for m in range(1, 13) if (y, m) <= (2026, 11)]
NAMES = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def flat(i):
    return 100 + i * 0.1 + (i % 5) * 0.3


def series(kind):
    n = len(MONTHS)
    late = lambda i, start: max(0, i - (n - start))
    return [flat(i) * (1 + {"up": 0.03 * late(i, 10), "start": 0.03 * late(i, 3), "flat": 0}[kind]) for i in range(n)]


def price_file():
    rows = {"WPU00000000": series("flat"), "WPU117": series("up"), "WPU1174": series("up"), "WPU117409": [v * 1.0001 ** i for i, v in enumerate(series("up"))], "WPU0711": series("start"), "WPS117409": series("up"), "WPU571": series("up")}
    rows |= {f"WPU02{i:04d}": series("flat") for i in range(600)}
    return "series_id\tyear\tperiod\tvalue\n" + "\n".join(f"{k}     \t{y}\tM{m:02d}\t{v:.3f}\tP" for k, vs in rows.items() for (y, m), v in zip(MONTHS, vs))


def order_file():
    out = ["CATEGORIES", "cat_idx,cat_code,cat_desc,cat_indent", '1,MDM,"Durable Goods",0', '2,35C,"Electrical Equipment Manufacturing",0', '3,33A,"Farm Machinery, all kinds",0', "", "DATA TYPES", "dt_idx,dt_code,dt_desc,dt_unit", '1,VS,"Shipments",M', '3,UO,"Unfilled",M', '9,US,"Ratio",R',
           "", "TIME PERIODS", "per_idx,per_name"] + [f"{i},{NAMES[m - 1]}-{y}" for i, (y, m) in enumerate(MONTHS, 1)] + ["", "NOTES", "words", "DATA", "per_idx,cat_idx,dt_idx,geo_idx,is_adj,val"]
    for i in range(1, len(MONTHS) + 1):
        for cat, v in ((1, 200), (2, 200 + 10 * max(0, i - 150)), (3, 200)):
            out += [f"{i},{cat},1,1,1,100", f"{i},{cat},3,1,1,{v}", f"{i},{cat},9,1,1,{v / 100:.2f}"]
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("M3-mf.csv", "\n".join(out))
    return z.getvalue()


def factory_file():
    out = []
    for code, name, up in (("B50001", "Total index", 0), ("G3344", "Semiconductor and other electronic component; NAICS=3344", 1), ("G311", "Food", 0)):
        out.append(f'"{code}: {name}"')
        v = [78 + (i % 4) * 0.5 + up * 0.8 * max(0, i - 155) for i in range(len(MONTHS))]
        for y in range(2013, 2027):
            out.append(f'"{code}" {y} ' + " ".join(f"{x:.4f}" for (yy, _), x in zip(MONTHS, v) if yy == y))
    return "\r\n".join(out)


REAL = "During the quarter we were unable to meet demand for our power transformers and lead times grew to four years."
RISK = "We could be affected if supply constraints were to appear."
FILINGS = {f"000{i}-26-1:a{i}.htm": (f"Maker{i} Inc.", REAL if i < 3 else RISK) for i in range(4)}


def get(url):
    if "wp.item" in url:
        return ("group_code\titem_code\titem_name\n" + "\n".join(["11\t7\tElectrical machinery", "11\t74\tTransformers and switchgear", "11\t7409\tPower transformers", "07\t11\tRubber", "57\t1\tTrade"] + [f"02\t{i:04d}\tFood {i}" for i in range(600)])).encode()
    if "wp.data" in url:
        return price_file().encode()
    if "M3" in url:
        return order_file()
    if "g17" in url:
        return factory_file().encode()
    if "efts" in url:
        hits = [{"_id": k, "_source": {"display_names": [f"{n} (M{i}) (CIK 000{i})"], "ciks": [f"000{i}"], "form": "10-Q", "file_date": "2026-11-0" + str(i + 1)}} for i, (k, (n, _)) in enumerate(FILINGS.items())]
        return json.dumps({"hits": {"total": {"value": 4}, "hits": hits if "supply+constraints" in url or "unable" in url else []}}).encode()
    return ("<p>" + next(t for k, (_, t) in FILINGS.items() if url.endswith(k.split(":")[1])) + "</p>").encode()


class Model:
    def __init__(self, agree=True):
        self.agree, self.calls = agree, 0

    def ask(self, rules, text, limit=0):
        self.calls += 1
        body = json.loads(text.split("\n")[1])
        if "<filings>" in text:
            rows = [{"id": r["id"], "short_now": self.agree and "unable" in r["passages"][0], "item": "power transformers", "side": "seller", "way": "worse", "quote": "unable to meet demand for our power transformers"} for r in body]
        elif "<facts>" in text:
            f = body["facts"]
            rows = [{"name": "Power transformers", "plain": "Change the voltage of electricity.", "specific": True, "facts": [x["n"] for x in f if "ransformer" in x["item"] or "Electrical" in x["item"]] + [999]}]
        else:
            rows = [{"shortage": 0, "candidate": 0, "how": "makes more of them"}, {"shortage": 0, "candidate": 77, "how": "x"}]
        return type("R", (), {"text": json.dumps({"rows": rows})})

    def search(self, rules, question, searches, limit):
        q = json.loads(question)
        found = {"https://a.com/1": "Transformers late", "https://b.org/2": "Grid waits", "https://www.a.com/3": "Again"}
        if "area" in q:
            rows = [{"item": "Transformers", "says": "Waiting", "way": "worse", "kind": "news", "date": "2026-12-10", "source": u} for u in (*found, "https://made-up.com")] + [{"item": "Transformers", "date": "2025-01-01", "source": "https://a.com/1"}]
            answer = {"rows": rows if "electricity" in q["area"] else []}
        else:
            answer = {"why": "Grids grow", "source": "https://b.org/2", "suppliers": [{"company": "Good Co", "ticker": "NYSE: GC", "source": "https://a.com/1"}, {"company": "Invented", "ticker": "X", "source": "https://no.com"}],
                      "next": [{"item": "Grain-oriented steel", "because": "Cores need it", "source": "https://a.com/1"}, {"item": "Unproven", "because": "x", "source": ""}]}
        return type("R", (), {"text": json.dumps(answer)}), found


KNOWN = [{"kind": "startup", "name": "CoilWorks", "what": "Builds transformers", "href": "/layer-1/funding", "url": None}]


def go(box=None, previous=None, web=get, **models):
    return sh.run(previous, {} if box is None else box, known=KNOWN, now=NOW, get=web, sleep=lambda x: None, **({"lite": Model(), "haiku": Model(), "sonnet": Model()} | models))


class Numbers(unittest.TestCase):
    def test_prices(self):
        dear, starts, facts = sh.prices(get)
        self.assertEqual([r["name"] for r in dear], ["Power transformers"])  # one row for the whole family, and trade is left out
        self.assertEqual([r["name"] for r in starts], ["Rubber"])
        self.assertEqual((facts["month"], dear[0]["beats"]), ("2026-11", 100))

    def test_orders_and_factories(self):
        rows, facts = sh.orders(get)
        self.assertEqual([r["name"] for r in rows], ["Electrical Equipment Manufacturing"])
        self.assertEqual(rows[0]["months"], 3.7)
        self.assertEqual([r["name"] for r in sh.factories(get)[0]], ["Semiconductor and other electronic component"])

    def test_unknown_layout_is_an_error(self):
        for job in (sh.prices, sh.orders, sh.factories):
            self.assertRaises(SourceError, job, lambda u: b"<html>moved</html>")


class Run(unittest.TestCase):
    def setUp(self):
        self.box = {}
        self.out = go(self.box)
        self.row = self.out["bottlenecks"][0]

    def test_three_places_agree(self):
        r = self.row
        self.assertEqual((r["name"], r["places"], r["way"], r["said_by"]), ("Power transformers", ["numbers", "companies", "news"], "worse", 3))
        self.assertEqual({sh.site(n["url"]) for n in r["news"]}, {"a.com", "b.org"})  # two pages of one site are one voice

    def test_only_found_pages_are_shown(self):
        n = self.row["note"]
        self.assertEqual(([x["company"] for x in n["suppliers"]], [x["item"] for x in n["next"]]), (["Good Co"], ["Grain-oriented steel"]))
        self.assertNotIn("made-up", json.dumps(self.out))

    def test_candidates_come_from_layer_1(self):
        self.assertEqual([x["name"] for x in self.row["solvers"]], ["CoilWorks"])
        self.assertEqual(go(haiku=Refuses())["bottlenecks"][0]["solvers"], [])

    def test_both_models_must_agree(self):
        r = go(haiku=Model(agree=False))["bottlenecks"][0]
        self.assertEqual((r["places"], r["said_by"]), (["numbers", "news"], 0))

    def test_a_company_and_its_bank_are_one_voice(self):
        self.assertEqual(sh.first_name("DEERE & CO"), sh.first_name("DEERE JOHN CAPITAL CORP"))
        self.assertNotEqual(sh.first_name("Applied Materials"), sh.first_name("APPLIED ENERGETICS, INC."))

    def test_unreadable_answer_is_asked_again_in_halves(self):
        class Short(Model):
            def ask(self, rules, text, limit=0):
                if len(json.loads(text.split("\n")[1])) > 1:
                    raise ModelError("cut off")
                return super().ask(rules, text, limit)
        rows = [{"id": str(i), "company": "c", "date": "d", "passages": [REAL]} for i in range(5)]
        self.assertEqual(sum(a["short"] for a in sh.ask_all(Short(), rows, "r").values()), 5)

    def test_invented_quote_is_refused(self):
        row = {"id": "x", "company": "c", "date": "d", "passages": ["Nothing here is short at all."]}
        self.assertEqual(sh.ask(Model(), [row | {"passages": ["We are unable to meet demand for bolts."]}], "r"), {"x": {"short": False}})

    def test_second_run_reads_and_asks_nothing_again(self):
        models = {k: Model() for k in ("lite", "haiku", "sonnet")}
        seen = []
        again = go(self.box, self.out, lambda u: seen.append(u) or get(u), **models)
        self.assertFalse([u for u in seen if "Archives" in u])
        self.assertEqual((models["lite"].calls, models["haiku"].calls), (0, 0))
        self.assertEqual(again["bottlenecks"][0]["name"], self.row["name"])

    def test_a_broken_answer_does_not_tear_the_list_apart(self):
        class Broken(Model):
            def ask(self, rules, text, limit=0):
                return type("R", (), {"text": '{"rows": [{"name": "Half'}) if "<facts>" in text else super().ask(rules, text, limit)
        self.box.update({k: v for k, v in self.box.items()})
        for k in [k for k in self.box if k.startswith("join:")]:
            del self.box[k]
        again = go(self.box, self.out, sonnet=Broken())["bottlenecks"][0]
        self.assertEqual((again["name"], again["places"]), (self.row["name"], self.row["places"]))

    def test_readable_rows_of_a_damaged_answer_are_kept(self):
        self.assertEqual([r["name"] for r in sh._rows('{"rows": [{"name": "A", "facts": [1]}, {"name": "B" "facts": [2]}, {"name": "C", "facts": [3]}, {"na')], ["A", "C"])

    def test_one_voice_is_not_a_direction(self):
        say = lambda *ways: [{"where": "news", "row": {"url": f"https://s{i}.com/a", "date": "2026-12-01", "way": w}} for i, w in enumerate(ways)]
        way = lambda *ways: sh.put_together([{"name": "X", "plain": "", "facts": list(range(len(ways)))}], say(*ways))[0]["way"]
        self.assertEqual((way("worse", "steady", "steady"), way("worse", "worse", "steady", "steady", "steady"), way("easing", "easing", "worse")), ("steady", "worse", "easing"))

    def test_names_are_not_cut_inside_a_word(self):
        self.assertEqual(sh.short_name("Printed circuit assemblies, loaded boards, modules and consumer electronics"), "Printed circuit assemblies, loaded boards, modules")

    def test_a_cut_name_is_made_whole_again(self):
        full = {"name": "Bare printed circuit boards, all kinds", "way": "worse", "beats": 90, "year": 5}
        b = sh.put_together([{"name": "Bare printed circ", "plain": "", "facts": [0]}], [{"where": "numbers", "kind": "price", "row": full}])[0]
        self.assertEqual(b["name"], full["name"])

    def test_lost_source_keeps_the_last_good_numbers(self):
        def web(url):
            if "wp.data" in url:
                raise SourceError("down")
            return get(url)
        again = go(self.box, self.out, web)
        self.assertEqual((again["sources"]["prices"]["status"], again["numbers"]["prices"]["month"]), ("source_error", "2026-11"))
        self.assertIn("numbers", again["bottlenecks"][0]["places"])
        self.assertTrue(any(e["kind"] == "error" for e in activity.shortage_events(self.out, again)))

    def test_without_models_numbers_still_show(self):
        out = go(lite=None, haiku=None, sonnet=None)
        self.assertEqual({b["places"][0] for b in out["bottlenecks"]}, {"numbers"})
        self.assertIn("not joined", out["note"])


class Refuses(Model):
    def ask(self, rules, text, limit=0):
        if "<lists>" in text:
            return type("R", (), {"text": '{"rows": []}'})
        return super().ask(rules, text, limit)


class Supervisor(unittest.TestCase):
    def check(self, out):
        vals = dict(zip([f"{y}-{m:02d}" for y, m in MONTHS], [v * 1.0001 ** i for i, v in enumerate(series("up"))]))
        bls = lambda url, body: {"Results": {"series": [{"data": [{"year": k[:4], "period": "M" + k[5:], "value": str(v)} for k, v in vals.items()]}]}}
        n = s.Notes()
        s.check_shortage(n, out, get, lambda rows, k: rows[:k], bls)
        return {r["check"]: r["status"] for r in n.rows}

    def test_true_passes_and_false_fails(self):
        out = json.loads(json.dumps(go()))
        self.assertEqual(set(self.check(out).values()), {s.PASS})
        b = out["bottlenecks"][0]
        next(n for n in b["numbers"] if n["kind"] == "price")["year"] += 3
        next(n for n in b["numbers"] if n["kind"] == "orders")["months"] = 9
        b["companies"][0]["quote"] = "words that nobody wrote in the filing"
        b["news"] = b["news"][:1]
        self.assertEqual({k for k, v in self.check(out).items() if v == s.PASS}, {"Every source was read"})


if __name__ == "__main__":
    unittest.main()
