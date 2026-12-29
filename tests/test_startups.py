import contextlib, io, json, tempfile, unittest
from datetime import date, datetime, timezone
from pathlib import Path

from signal_agent import admin, companies, memo, profile as p, startups as s, supervisor, tasks
from signal_agent.budget import BudgetExceeded
from signal_agent.crosscheck import load_prompt
from signal_agent.models import ModelError, Reply
from signal_agent.pricing import NEON, OPUS
from signal_agent.web import SourceError

TODAY = date(2026, 12, 28)


def raised(cik, name, sold=5_000_000, day="2026-11-20", state="CA", founded=2024, industry="Other Technology", n=1):
    return {"id": f"000{cik}-26-00000{n}", "date": day, "name": name, "cik": str(cik), "city": "San Francisco", "state": state, "industry": industry, "founded": founded, "sold": sold, "offered": sold, "merger": False}


WEEKS = {"2026-11-16": [raised(1, "Acme Robotics, Inc."), raised(2, "Big Money Inc.", 90_000_000), raised(3, "Tiny Co", 100_000), raised(4, "Old Works Inc.", founded=2009), raised(5, "Sunset Fund LP", industry="Pooled Investment Fund"),
                         raised(6, "Joe's Diner Inc.", industry="Restaurants"), raised(7, "Same Name Inc.", state="TX"), raised(8, "Oak Partners LLC")],
         "2026-05-04": [raised(1, "Acme Robotics, Inc.", 1_000_000, "2026-05-06", n=2)]}


def yc(name, slug, batch="Winter 2025", place="San Francisco, CA, USA", **k):
    return {"name": name, "slug": slug, "batch": batch, "status": "Active", "one_liner": f"{name} makes robot arms", "long_description": "Solid state batteries inside.", "website": f"https://{slug}.com", "all_locations": place, "team_size": 5} | k


YC = [yc("Acme Robotics", "acme"), yc("Same Name", "same"), yc("Older", "older", "Winter 2019"), yc("Dead", "dead", status="Inactive")] + [yc(f"Filler {i}", f"filler-{i}", one_liner="Payroll", long_description="") for i in range(120)]
GRANTS = {"acme robotics|CA": {"count": 2, "usd": 1_200_000, "last": "2026-03-01", "agency": "Department of Energy", "title": "Robot arms", "website": ""}}


def pool(named=None, topics=()):
    read = s.read_yc(TODAY, lambda u: json.dumps(YC).encode())
    firms = s.join(s.from_raises(WEEKS, TODAY), read, GRANTS, {"acme robotics": 3, "tiny": 9})
    s.match_topics(firms, [{"layer": 1, "name": n, "phrase": n, "page": "/layer-1", "words": s._words(n)} for n in topics])
    firms = s.rank(firms, named or {}, TODAY)
    s.name_ids(firms, {})
    return firms


class Lists(unittest.TestCase):
    def test_only_young_companies_in_the_range_are_taken(self):
        self.assertEqual({"1", "7"}, set(s.from_raises(WEEKS, TODAY)))

    def test_lists_meet_only_if_the_place_fits(self):
        firms = pool()
        acme = [f for f in firms if f["name"] == "Acme Robotics"]
        self.assertEqual(1, len(acme))
        self.assertEqual(("1", "Winter 2025", 6_000_000, 2), (acme[0]["cik"], acme[0]["yc"]["batch"], acme[0]["raised"], acme[0]["grants"]["count"]))
        self.assertEqual(2, len([f for f in firms if f["name"] == "Same Name"]))  # one in Texas, one in San Francisco
        self.assertFalse([f for f in firms if f["name"] in ("Older", "Dead")])

    def test_more_signs_come_first_and_a_common_topic_is_no_sign(self):
        firms = pool({"acme robotics": [4]}, ("Solid state batteries", "Payroll"))
        self.assertEqual("Acme Robotics", firms[0]["name"])
        self.assertEqual(["new", "again", "yc", "grant", "patent", "topic", "layer"], firms[0]["signs"])
        self.assertEqual([1, 4], firms[0]["layers"])
        self.assertFalse([f for f in firms if any(t["name"] == "Payroll" for t in f["topics"])])

    def test_an_address_never_changes(self):
        known = {}
        first = s.name_ids([{"cik": "", "yc": {"url": "https://x/acme"}, "name": "Acme", "state": "CA"}], known)
        firm = {"cik": "1", "yc": {"url": "https://x/acme"}, "name": "Acme Robotics", "state": "CA"}
        other = {"cik": "9", "yc": None, "name": "Acme", "state": "NY"}
        s.name_ids([other, firm], first)
        self.assertEqual(("acme", "acme-9"), (firm["id"], other["id"]))

    def test_sbir_keeps_no_names_of_people(self):
        head = "Company,Award Title,Agency,Award Year,Proposal Award Date,Award Amount,State,Company Website,PI Name,Contact Email"
        rows = [f"Firm {i} Inc,Title,NASA,2026,2026-0{1 + i % 9}-01,150000.0,CA,,Jane Secret,jane@secret.com" for i in range(600)]
        out = s.read_sbir(lambda u, n: "\n".join([head, *rows, "cut line"]).encode())
        self.assertEqual(600, len(out))
        self.assertNotIn("ecret", json.dumps(out))

    def test_a_list_that_is_down_keeps_its_last_copy(self):
        def down(*a):
            raise SourceError("HTTP 503")
        cache = {"yc": {"at": "2026-12-01", "checked_at": "2026-12-01T00:00:00+00:00", "rows": s.read_yc(TODAY, lambda u: json.dumps(YC).encode())}}
        firms, state = s.collect({}, WEEKS, cache, {}, {}, [], {7}, {"acme robotics"}, TODAY, down, down)
        self.assertEqual("source_error", state["yc"]["status"])
        self.assertEqual("source_error", state["sbir"]["status"])
        self.assertTrue(any(f["yc"] for f in firms))
        self.assertFalse([f for f in firms if f["cik"] == "7" or f["name"] == "Acme Robotics"])  # listed on an exchange, and hidden by the owner

    def test_the_owner_chooses(self):
        old, s.CHOICES = s.CHOICES, Path(tempfile.mkdtemp()) / "f.json"
        try:
            s.CHOICES.write_text('{"follow": [], "stop": ["Acme"]}')
            s.change_follow("follow", "Acme, New One | https://new.one")
            self.assertEqual({"follow": ["Acme", "New One | https://new.one"], "stop": []}, s.choices())
            for bad in (("follow", ""), ("sell", "Acme"), ("follow", "<script>")):
                with self.assertRaises(ValueError):
                    s.change_follow(*bad)
            self.assertEqual("https://new.one", s.by_hand("New One | https://new.one")["website"])
        finally:
            s.CHOICES = old


SITE = "https://acme.com"
PAGE = "<html><script>var x = 1</script><body>" + "Acme Robotics builds robot arms for small bakeries in California and sells them by the month. " * 5 + \
       "Acme Robotics raised $5 million in seed funding led by Foo Capital, the company said in May. Jane Doe, chief executive of Acme Robotics, ran the arm team at Big Robot for six years before. " \
       "We want every bakery to have a robot colleague, Jane Doe told the paper. Rival Arms sells robot arms to pizza shops across the country.</body></html>"
FORM = "<x><relatedPersonsList><relatedPersonInfo><relatedPersonName><firstName>Jane</firstName><lastName>Doe</lastName></relatedPersonName><relationship>Executive Officer</relationship><relationship>Director</relationship></relatedPersonInfo></relatedPersonsList></x>"
GOOD = {"found": True, "website": SITE, "does": "Robot arms for bakeries", "problem": {"text": "Bakeries lack staff.", "url": SITE, "quote": "builds robot arms for small bakeries in California and sells them"}, "customers": {},
        "rounds": [{"name": "Seed", "date": "2026-05", "amount_usd": 5_000_000, "lead": "Foo Capital", "investors": ["Foo Capital", "Bar"], "url": SITE, "quote": "Acme Robotics raised $5 million in seed funding led by Foo Capital"},
                   {"name": "Series A", "date": "2026-10", "amount_usd": 30_000_000, "url": SITE, "quote": "Acme Robotics raised $30 million in Series A funding led by Nobody Ventures"}],
        "people": [{"name": "Jane Doe", "role": "Chief executive", "before": "Ran the arm team at Big Robot", "url": SITE, "quote": "Jane Doe, chief executive of Acme Robotics, ran the arm team at Big Robot"}],
        "vision": [{"who": "Jane Doe", "says": "A robot in every bakery", "url": SITE, "quote": "We want every bakery to have a robot colleague"}],
        "rivals": [{"name": "Rival Arms", "why": "Both sell robot arms to food shops", "inferred": True, "url": SITE, "quote": "Rival Arms sells robot arms to pizza shops across the country"}],
        "related": [], "news": [{"date": "2026-05-14", "kind": "raise", "title": "Raises seed round", "url": "https://closed.com/a", "quote": "Acme Robotics today said it raised a seed round", "more": [SITE]},
                                {"date": "2026-06-01", "kind": "customer", "title": "Invented page", "url": "https://not-found.com", "quote": "a page that the search never returned"}], "not_found": ["Revenue"]}


def web(url, limit=None, timeout=None):
    if "primary_doc" in url:
        return FORM.encode()
    if "closed" in url:
        raise SourceError("HTTP 403")
    return PAGE.encode()


class Budget:
    cap, provider = 20.0, "claude"

    def __init__(self, used=0.0):
        self.used = used

    def spent(self):
        return self.used


class Model:
    def __init__(self, *answers, model="m", unsupported=(), broke=False):
        self.answers, self.model, self.unsupported, self.asked, self.broke, self.budget = list(answers), model, list(unsupported), [], broke, Budget()

    def _next(self, prompt, content):
        self.asked.append((prompt, content))
        if self.broke:
            raise BudgetExceeded("month")
        if prompt in (load_prompt("startup_check"), load_prompt("report_check")):
            return {"unsupported": self.unsupported}
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        return a(content) if callable(a) else a

    def ask(self, prompt, content, room=0):
        return Reply(json.dumps(self._next(prompt, content), ensure_ascii=False), self.model, cost_usd=0.1)

    def search(self, prompt, content, searches=3, room=0):
        return Reply(json.dumps(self._next(prompt, content), ensure_ascii=False), self.model), {SITE: "Acme", "https://closed.com/a": "Closed", "https://acme.com/news": "News"}


def study(answer=GOOD, second=None, firm=None):
    return p.research(firm or pool()[0], Model(answer), second or Model({}), TODAY, web, lambda n: None)


class Research(unittest.TestCase):
    def test_a_row_without_proof_is_thrown_away(self):
        out = study()
        self.assertEqual(["Seed"], [r["name"] for r in out["rounds"]])  # the Series A stands on no page
        self.assertEqual((5_000_000, "Foo Capital", ["Bar"], "seen"), tuple(out["rounds"][0][k] for k in ("amount", "lead", "investors", "state")))
        self.assertEqual(("Seed", "2026-05"), (out["stage"]["name"], out["stage"]["date"]))
        self.assertEqual([("Raises seed round", "closed", [SITE])], [(e["title"], e["state"], e["more"]) for e in out["events"]])
        self.assertTrue(out["people"][0]["on_form"])
        self.assertEqual(2, out["check"]["rows"] - out["check"]["kept"])
        self.assertIn("same", out)

    def test_the_second_model_can_refuse_a_row(self):
        out = study(second=Model({}, unsupported=[{"n": 1, "why": "another firm"}]))
        self.assertFalse(out["rounds"])
        self.assertIsNone(out["stage"])
        self.assertTrue(out["check"]["second_model"])
        self.assertFalse(study(second=Model({}, broke=True))["check"]["second_model"])

    def test_a_directory_proves_no_round(self):
        out = study(dict(GOOD, rounds=[dict(GOOD["rounds"][0], url="https://closed.com/a")]))
        self.assertEqual("closed", out["rounds"][0]["state"])
        p.DIRECTORIES.add("closed.com")
        try:
            self.assertFalse(study(dict(GOOD, rounds=[dict(GOOD["rounds"][0], url="https://closed.com/a")]))["rounds"])
            old = p.tidy(out)
            self.assertEqual(([], None), (old["rounds"], old["stage"]))
            self.assertFalse([e for e in old["events"] if "closed.com" in e["url"]])
        finally:
            p.DIRECTORIES.discard("closed.com")

    def test_money_after_the_last_named_round(self):
        out, firm = study(), pool()[0]
        self.assertEqual({"date": "2026-11-20", "sold": 5_000_000}, p.since_then(out, firm))
        self.assertIsNone(p.since_then(out | {"stage": out["stage"] | {"date": "2026-11"}}, firm))
        self.assertFalse(p.early(out | {"stage": None}, firm | {"raised": 34_000_000}))
        self.assertTrue(p.early(out, firm | {"raised": 34_000_000}))
        self.assertTrue(p.early({"stage": {"name": "Convertible Note-II"}}, firm))
        self.assertFalse(p.early({"stage": {"name": "Series B"}}, firm))

    def test_a_copied_form_and_an_unknown_firm(self):
        told = {"kind": "raise", "url": SITE, "state": "seen"}
        out = study() | {"does": "Not stated on any page I read", "events": [told | {"date": "2026-11-20", "title": "Told the SEC it sold $5.0 million of shares or debt"}, told | {"date": "2026-11-21", "title": "Form D reports $5 million sold"}, told | {"date": "2026-05-14", "title": "Raises seed round"}]}
        out = p.tidy(out)
        self.assertEqual(("", ["2026-11-20", "2026-05-14"]), (out["does"], [e["date"] for e in out["events"]]))
        self.assertFalse(p.known_enough(out))
        self.assertTrue(p.known_enough(study()))

    def test_a_newer_round_in_the_news_is_the_stage(self):
        told = {"kind": "raise", "url": SITE, "state": "seen"}
        news = lambda title, **k: p.tidy(study() | {"events": [told | {"date": "2026-11-17", "title": title} | k]})["stage"]["name"]
        self.assertEqual("Series A", news("Acme raises $25M series a led by Foo"))
        self.assertEqual("Seed", news("Acme raises $25M Series A", state="closed"))
        self.assertEqual("Seed", news("Acme raises $25M"))

    def test_which_firm_is_proven(self):
        firm = pool()[0]
        self.assertIn("website", p.identity(firm, [], "https://www.acme.com/about", [], None))
        firm = firm | {"website": ""}
        self.assertIn("Jane Doe", p.identity(firm, [{"name": "Jane Doe"}], SITE, [(SITE, PAGE)], None))
        self.assertIn("amount", p.identity(firm, [], SITE, [(SITE, PAGE)], None))
        self.assertEqual("", p.identity(firm | {"raises": []}, [{"name": "John Roe"}], SITE, [(SITE, PAGE)], None))

    def test_quotes_and_amounts(self):
        text = "The start-up’s arm costs $12.5M, and it's sold in 40 countries by a team of nine people."
        self.assertTrue(p.stands("The start-up's arm costs $12.5M and it’s sold in 40 countries", text))
        self.assertFalse(p.stands("The company has sold its arm in 90 countries and costs less than rivals", text))
        self.assertFalse(p.stands("arm costs", text))
        self.assertTrue(p.holds(12_500_000, text) and p.holds(1_200_000_000, "worth $1.2 billion"))
        self.assertFalse(p.holds(125_000_000, text) or p.holds(None, text) or p.holds(0, "0"))

    def test_two_reports_of_one_event_are_one_row(self):
        out = study() | {"looked": "2026-12-01"}
        fresh = p.merge(out, [{"date": "2026-05-16", "kind": "raise", "title": "Seed round raised by Acme", "url": "https://acme.com/news", "state": "seen", "more": []},
                              {"date": "2026-12-20", "kind": "raise", "title": "Closes Series A of $20 million", "round": "Series A", "amount": 20_000_000, "url": "https://acme.com/b", "state": "seen", "more": []}], [(0, "https://x.com/again")], TODAY)
        self.assertEqual(["Closes Series A of $20 million"], [e["title"] for e in fresh])
        self.assertEqual([SITE, "https://x.com/again", "https://acme.com/news"], out["events"][1]["more"])
        self.assertEqual(("Series A", "2026-12-28"), (out["stage"]["name"], out["looked"]))


class Following(unittest.TestCase):
    def go(self, answers=(GOOD,), used=0.0, chosen=None, profiles=None, state=None, today=TODAY, limit=3, model=None, budget=None):
        profiles, state, model = {} if profiles is None else profiles, {} if state is None else state, model or Model(*answers)
        did = p.run(pool(), profiles, state, chosen or {"follow": [], "stop": []}, s.find, s.by_hand, model, Model({}), used, budget or Budget(), today, web, lambda n: None, limit)
        return did, profiles, state, model

    def test_only_a_proven_early_company_is_followed(self):
        did, profiles, state, _ = self.go(limit=1)
        self.assertEqual((["Acme Robotics"], {"acme-robotics": {"since": "2026-12-28", "by": "agent"}}), (did["researched"], state["followed"]))
        self.assertEqual("raise", profiles["acme-robotics"]["events"][0]["kind"])
        self.assertIn("Told the SEC", " ".join(e["title"] for e in profiles["acme-robotics"]["events"]))
        late = dict(GOOD, rounds=[dict(GOOD["rounds"][0], name="Series C")])
        self.assertEqual({}, self.go((late,), limit=1)[2]["followed"])
        self.assertEqual((["Acme Robotics"], {}), (lambda r: (r[0]["not_found"], r[2]["followed"]))(self.go(({"found": False, "why": "two firms"},), limit=1)))

    def test_no_company_is_paid_for_twice(self):
        _, profiles, state, model = self.go(({"found": False},), limit=2)
        again = self.go(profiles=profiles, state=state, model=Model({"found": False}), limit=1)[3]
        self.assertNotIn("Acme", again.asked[0][1][:40])

    def test_an_error_is_tried_again_soon(self):
        did, profiles, state, _ = self.go(({"found": True, "rounds": 5, "news": [7]},), limit=1, model=type("Bad", (Model,), {"search": lambda *a: (Reply("{cut", "m"), {})})({}))
        self.assertIn("Acme Robotics", did["failed"][0])
        self.assertNotIn("acme-robotics", self.go(profiles=profiles, state=state, limit=1)[1])
        state["tried"] = {k: v for k, v in state["tried"].items() if k == "acme-robotics"}
        self.assertIn("acme-robotics", self.go(profiles=profiles, state=state, limit=1, today=date(2026, 12, 31))[1])

    def test_the_share_of_the_budget_is_a_wall(self):
        for case in ({"used": p.SHARE_USD}, {"budget": Budget(18.5)}):
            did, _, state, model = self.go(**case)
            self.assertEqual(([], {}), (model.asked, state["followed"]))
            self.assertTrue(did["stopped"])
        self.assertIn("budget", self.go(model=Model({}, broke=True))[0]["stopped"])

    def test_the_owner_comes_first_and_stop_means_stop(self):
        did, profiles, state, _ = self.go(chosen={"follow": ["Outside Firm | https://acme.com"], "stop": ["Acme Robotics"]}, limit=1)
        self.assertEqual("owner", state["followed"]["outside-firm"]["by"])
        self.assertNotIn("acme-robotics", state["followed"])
        self.assertEqual("Outside Firm", did["researched"][0])
        did, _, state, _ = self.go(profiles=profiles, state=state, limit=0)
        self.assertNotIn("outside-firm", state["followed"])

    def test_a_weekly_look_and_an_end(self):
        _, profiles, state, _ = self.go(limit=1)
        quiet = self.go(profiles=profiles, state=state, today=date(2027, 1, 2), limit=0)
        self.assertEqual([], quiet[3].asked)  # five days are too early
        news = {"events": [{"date": "2027-01-03", "kind": "acquired", "title": "Bought by Big Robot", "url": SITE, "quote": "builds robot arms for small bakeries in California and sells"}], "again": [{"n": 0, "url": "https://acme.com/news"}, {"n": 99, "url": SITE}]}
        did, profiles, state, _ = self.go((news,), profiles=profiles, state=state, today=date(2027, 1, 5), limit=0)
        self.assertEqual((1, "Bought by Big Robot", {}), (did["looked"], did["news"][0]["title"], state["followed"]))
        self.assertIn("acquired", did["left"][0])

    def test_nothing_copied_is_published(self):
        _, profiles, state, _ = self.go(limit=1)
        page = p.public(profiles["acme-robotics"], pool()[0], state["followed"]["acme-robotics"])
        self.assertNotIn("robot colleague", json.dumps(page))
        self.assertEqual(6_000_000, sum(r["sold"] for r in page["record"]["raises"]))
        row = s.row(pool()[0], page, {"by": "agent"})
        self.assertEqual((True, True, "Seed", "Robot arms for bakeries"), (row["page"], row["followed"], row["stage"], row["does"]))
        self.assertNotIn("founded", s.row(next(f for f in pool() if f["name"].startswith("Filler")), None, None))


def view(stance, **k):
    return {"stance": stance, "confidence": "low", "line": f"We {stance}.", "for": [{"text": "Good team", "facts": [1, 2]}, {"text": "No proof given", "facts": []}], "against": [{"text": "Strong rival", "facts": [3, 999]}], "must_be_true": ["It works"], "change_my_mind": ["A customer"], "questions": ["Price?"]} | k


def reply(stance):
    return {"accept": [{"point": "The rival", "facts": [3]}], "dispute": [{"point": "Team is weak", "answer": "It ran the arm team", "facts": [2]}], "stance": stance, "confidence": "medium", "line": f"Finally {stance}.", "changed": False, "why": "The rival is real."}


BODY = {"summary": ["Acme Robotics makes robot arms for bakeries [1].", "It is the best company in the world."], "company": ["It sold 77 million arms [1]."], "funding": ["It raised a Seed round of $5.0 million [3]."], "market": []}
DUG = {"facts": [{"topic": "market", "text": "The company says it sells arms in California.", "url": SITE, "quote": "robot arms for small bakeries in California and sells them"}, {"topic": "market", "text": "There are 9,000 bakeries.", "url": SITE, "quote": "robot arms for small bakeries in California and sells them"}], "not_found": ["Price"]}


class Memo(unittest.TestCase):
    def write(self, opus=None, neon=None, ko=None):
        firm = pool()[0]
        have = study() | {"looked": "2026-12-28"}
        return memo.write(have, firm, Model(DUG), opus or Model(view("invest"), reply("watch"), BODY, model=OPUS), neon or Model(view("pass"), reply("pass"), model=NEON), Model({}), ko, datetime(2026, 12, 28, tzinfo=timezone.utc), web, lambda n: None)

    def test_both_partners_stand_side_by_side(self):
        m = self.write()
        self.assertEqual([("Claude Opus 5.6", OPUS, "invest", "watch", True), ("Gemini 4 Neon", NEON, "pass", "pass", False)],
                         [(x["who"], x["model"], x["first"]["stance"], x["final"]["stance"], x["final"]["changed"]) for x in m["partners"]])
        self.assertFalse(m["agree"])
        a = m["partners"][0]["first"]
        self.assertEqual((1, [3]), (len(a["for"]), a["against"][0]["facts"]))  # no point without a fact, and no fact that does not exist

    def test_each_reads_the_other_only_after_the_first_view(self):
        opus, neon = Model(view("invest"), reply("watch"), BODY, model=OPUS), Model(view("pass"), reply("pass"), model=NEON)
        self.write(opus, neon)
        self.assertNotIn("other_view", opus.asked[0][1] + neon.asked[0][1])
        self.assertIn("We pass.", opus.asked[1][1])
        self.assertIn("We invest.", neon.asked[1][1])
        self.assertEqual(opus.asked[0][1], neon.asked[0][1])

    def test_facts_need_numbers_and_sources(self):
        m = self.write()
        self.assertEqual(["summary"], list(m["parts"])[:1])
        self.assertEqual(1, len(m["parts"]["summary"]))
        self.assertNotIn("company", m["parts"])
        self.assertGreaterEqual(m["check"]["removed"], 2)
        self.assertEqual((2, 1), (m["check"]["facts_found"], m["check"]["facts_kept"]))  # 9,000 is not in the quote
        self.assertIn("Told the SEC on 2026-11-20 that it had sold $5.0 million", " ".join(f["text"] for f in m["facts"]))
        self.assertIn("Price", m["missing"])

    def test_a_missing_partner_means_no_memo(self):
        with self.assertRaises(BudgetExceeded):
            self.write(neon=Model({}, broke=True))
        with self.assertRaises(ModelError):
            self.write(neon=Model({"stance": "maybe"}))

    def test_a_second_memo_never_replaces_the_first(self):
        self.assertEqual("acme-2026-12-28-r2", memo.new_id("acme", TODAY, {"acme-2026-12-28"}))

    def test_private_tasks_keep_no_example_and_can_be_tested(self):
        class C:
            def update_one(self, *a, **k):
                raise AssertionError("stored")
        for t in ("startup_check", "memo_research", "memo_view", "memo_reply", "memo"):
            tasks.Examples(C()).add(t, "claude", {"content": "secret"})
            self.assertIn(t, admin.MADE_UP)
        self.assertEqual({"claude": OPUS, "gemini": NEON}, tasks.TASKS["memo_view"]["models"])


class Jobs(unittest.TestCase):
    def test_the_log_of_a_memo_names_nothing(self):
        """The logs are public. Whatever happens, neither the name nor the reason may be printed."""
        from signal_agent import run
        kept = {}

        class Memos:
            def update_one(self, q, u, upsert=False):
                kept.setdefault(q["_id"], {}).update(u["$set"])
        db = type("Db", (), {"memos": Memos(), "startup_lists": None, "startups": None})()
        event = Path(tempfile.mkdtemp()) / "e.json"
        event.write_text(json.dumps({"inputs": {"action": "write", "company": "Secret Firm", "request": "r1"}}))
        old = run.need_database, run.Models, run.startup_pool, run.os.environ.get("GITHUB_EVENT_PATH")

        def boom(*a):
            print("Secret Firm")
            raise ValueError("Secret Firm has no page")
        run.need_database, run.startup_pool, run.os.environ["GITHUB_EVENT_PATH"] = lambda: db, boom, str(event)
        run.Models = lambda d: type("M", (), {"ready": True, "full": True})()
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                self.assertEqual(1, run.run_memo())
        finally:
            run.need_database, run.Models, run.startup_pool = old[:3]
            run.os.environ.pop("GITHUB_EVENT_PATH") if old[3] is None else run.os.environ.update(GITHUB_EVENT_PATH=old[3])
        self.assertNotIn("Secret", out.getvalue())
        self.assertEqual(("failed", "Secret Firm"), (kept["request:r1"]["status"], kept["request:r1"]["asked"]))
        self.assertIn("no page", kept["request:r1"]["message"])


class Checks(unittest.TestCase):
    def data(self, **k):
        _, profiles, state, _ = Following().go(limit=1)
        page = p.public(profiles["acme-robotics"], pool()[0], state["followed"]["acme-robotics"]) | {"looked": datetime.now(timezone.utc).date().isoformat()}
        rows = [s.row(f, None, None) for f in pool() if f["cik"] == "1"]
        return {"run_at": "x", "slots": 50, "did": {"stopped": ""}, "companies": rows, "followed": [{"id": "acme-robotics", "name": "Acme Robotics", "page": True, "by": "agent"}]} | k, {"acme-robotics": page}, profiles

    def look(self, sold=5_000_000, body=PAGE, **k):
        data, pages, kept = self.data(**k)
        n = supervisor.Notes()
        form = f"<entityName>Acme Robotics, Inc.</entityName><totalAmountSold>{sold}</totalAmountSold>"
        supervisor.check_startups(n, data, pages, kept, lambda u, *a: (form if "primary_doc" in u else body).encode())
        return {r["check"]: r["status"] for r in n.rows}

    def test_the_supervisor_looks_for_itself(self):
        self.assertEqual({"pass"}, set(self.look().values()))
        self.assertEqual("fail", self.look(sold=1)["Raises match the SEC"])
        self.assertEqual("fail", self.look(followed=[{"id": "x", "name": "X", "page": False, "by": "agent"}])["The follow list is right"])

    def test_memos_need_the_receipts_of_both(self):
        at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        first = lambda t: tasks.task_name(load_prompt(t))
        calls = [{"task": first(t), "model": m, "at": at} for t in ("memo_view", "memo_reply") for m in (OPUS, NEON)]
        doc = {"_id": "acme-1", "at": at, "public": False}
        for c, public, want in ((calls, set(), ["pass", "pass"]), (calls[:-1], set(), ["fail", "pass"]), (calls, {"acme-1"}, ["pass", "fail"])):
            n = supervisor.Notes()
            supervisor.check_memos(n, [doc], c, public)
            self.assertEqual(want, [r["status"] for r in n.rows])
            self.assertNotIn("acme", json.dumps(n.rows))


if __name__ == "__main__":
    unittest.main()
