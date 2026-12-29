import json, unittest
from datetime import date, datetime, timedelta, timezone

from signal_agent import memo, picks, profile, supervisor
from signal_agent.budget import BudgetExceeded, task_name
from signal_agent.crosscheck import load_prompt
from signal_agent.models import ModelError
from signal_agent.pricing import NEON, OPUS
from tests.test_startups import BODY, DUG, PAGE, SITE, Model, pool, reply, study, view, web

TODAY = date(2026, 12, 31)
NOW = datetime(2026, 12, 31, 13, tzinfo=timezone.utc)
DATA = {"week_through": "2026-12-27", "verdicts_of_two_models": [{"keyword": "Gaia", "real_change": False}],
        "keywords_rising_in_4_weeks": [{"name": "Gaia", "plain": "Stars.", "now": 9, "change": 50, "yoy": None}] + [{"name": f"Arm {i}", "plain": "A robot arm.", "now": 100 + i, "change": 40.5, "yoy": -3} for i in range(12)],
        "shortages": {"running_short": [{"product": "Memory chips", "what_it_is": "Chips that store data", "companies_that_report_the_shortage": 21}], "prices_that_just_began_to_rise": []}}
IDEA = lambda n: {"name": f"Sector {n}", "idea": "Bakers pay. Labor is short.", "check": "Are they paying?", "words": ["robot arms", "bakeries", "ai"]}
PLAN = {"sectors": [IDEA(1), IDEA(2), IDEA(3), {"name": "No words"}], "names": [0, 99]}
FOUND = {"facts": [{"s": 0, "text": "Acme Robotics raised $5 million.", "url": SITE, "quote": "Acme Robotics raised $5 million in seed funding led by Foo Capital"}, {"s": 0, "text": "There are 9,000 bakeries.", "url": SITE, "quote": "robot arms for small bakeries in California and sells them"}, {"s": 9, "text": "x", "url": SITE, "quote": "x"}],
         "companies": [{"s": 1, "name": "Rival Arms", "does": "Robot arms for pizza shops", "website": "https://rival.com", "url": SITE, "quote": "Rival Arms sells robot arms to pizza shops across the country"},
                       {"s": 1, "name": "Ghost Arms", "does": "Robot arms for ghosts", "website": "https://ghost.com", "url": SITE, "quote": "Ghost Arms sells robot arms to every ghost in the world today"}]}


def choice(*picked, **k):
    one = lambda n: {"name": f"Sector {n}", "line": "Bakers buy arms.", "confidence": "medium", "companies": [{"c": c, "why": "Worth a look."} for c in ("c1", "c2", "c3", "c777")],
                     "why": [{"text": "101 papers in 4 weeks.", "facts": [2]}, {"text": "My judgment: bakers will not go back.", "facts": []}, {"text": "The market is 77 billion.", "facts": []}, {"text": "There are 500 papers.", "facts": [2]}], "against": [{"text": "Large firms can copy it.", "facts": []}]}
    return {"headline": "Arms go to work", "sectors": [one(1), one(2), one(3)], "picks": [{"c": c, "why": "It could be large."} for c in picked]} | k


class Facts(unittest.TestCase):
    def test_what_two_models_called_not_real_is_left_out(self):
        rows = picks.signals(DATA)
        self.assertEqual(13, len(rows))
        self.assertNotIn("Gaia", json.dumps(rows))
        self.assertEqual("Research papers on Arm 0 (A robot arm): 100 in 4 weeks, up 40.5%, and down 3% on a year ago.", rows[0]["text"])
        self.assertEqual(("/layer-4", "Memory chips (Chips that store data) are hard to get now: 21 companies report it."), (rows[-1]["url"], rows[-1]["text"]))


class Choosing(unittest.TestCase):
    def pool(self):
        firms = pool()
        return picks.candidates(firms, [IDEA(1), IDEA(2)], [{"name": "Rival Arms", "does": "Arms", "website": "https://rival.com", "url": SITE, "s": 1}, {"name": "No Site", "does": "Arms", "website": "", "url": SITE, "s": 1}], {}, {"same-name"})

    def test_companies_come_from_the_list_and_the_web_once_each(self):
        rows = self.pool()
        names = [r["firm"]["name"] for r in rows]
        self.assertIn("Acme Robotics", names)
        self.assertIn("Rival Arms", names)
        self.assertNotIn("No Site", names)       # nothing leads to it
        self.assertFalse([r for r in rows if r["firm"]["id"] == "same-name"])  # brought before
        self.assertEqual(len(names), len({r["firm"]["id"] for r in rows}))
        self.assertEqual([0, 1], next(r for r in rows if r["firm"]["name"] == "Acme Robotics")["sectors"])
        self.assertEqual([False, True], [next(r for r in rows if r["firm"]["name"] == n)["web"] for n in ("Acme Robotics", "Rival Arms")])

    def test_a_rare_word_counts_more(self):
        self.assertEqual("Acme Robotics", picks.search_list(pool(), ["payroll", "robot arms", "acme"])[0]["name"])

    def test_a_number_needs_its_fact_and_a_judgment_has_none(self):
        facts = [{"n": i + 1, "sector": "", **f} for i, f in enumerate(picks.signals(DATA))]
        out = picks.choose(Model(choice("c2", "c1", "c777")), picks.TEAM[0], facts, [IDEA(1), IDEA(2)], self.pool(), TODAY)
        self.assertEqual([("101 papers in 4 weeks.", "data"), ("Bakers will not go back.", "judgment")], [(r["text"], r["kind"]) for r in out["sectors"][0]["why"]])
        self.assertEqual(["c2", "c1"], [x["c"] for x in out["picks"]])
        self.assertNotIn("c777", json.dumps(out))
        for bad in (choice("c1"), choice("c1", "c2", headline="7 arms"), choice("c1", "c2", sectors=[])):
            with self.assertRaises(ModelError):
                picks.choose(Model(bad), picks.TEAM[0], facts, [IDEA(1), IDEA(2)], self.pool(), TODAY)


class Bringing(unittest.TestCase):
    def go(self, order, pages=None, room=lambda: True, broke=""):
        firm = lambda i: {"id": i, "name": i, "raised": 0}
        good = study() | {"looked": "x"}

        def write(page, f, who, pick):
            if f["id"] == broke:
                raise ModelError("no")
            return {"memo": f"{f['id']}-memo", "name": f["name"]}
        return picks.bring([(w, {"firm": firm(i), "sector": "S", "why": "y"}) for w, i in order], lambda f: (pages or {}).get(f["id"], good), write, room)

    def test_each_brings_two_and_the_same_company_only_once(self):
        done, out, stopped = self.go([("monet", "a"), ("monet", "b"), ("monet", "c"), ("seurat", "a"), ("seurat", "d"), ("seurat", "e"), ("seurat", "f")])
        self.assertEqual([("monet", "a", "seurat"), ("seurat", "d", ""), ("monet", "b", ""), ("seurat", "e", "")], [(d["by"], d["company"], d["also"]) for d in done])
        self.assertEqual(([], ""), (out, stopped))

    def test_who_fails_the_proof_is_named_and_the_next_one_comes(self):
        good = study() | {"looked": "x"}
        done, out, _ = self.go([("monet", "a"), ("monet", "b"), ("monet", "c"), ("monet", "d"), ("monet", "e")], {"a": {"found": False}, "b": good | {"same": ""}, "c": good | {"stage": {"name": "Series C", "date": "2026-01"}}}, broke="d")
        self.assertEqual(["e"], [d["company"] for d in done])
        self.assertEqual(["a", "b", "c", "d"], [o["name"] for o in out])
        self.assertIn("Series C", out[2]["why"])

    def test_money_stops_it(self):
        left = iter([True, False])
        done, _, stopped = self.go([("monet", "a"), ("monet", "b"), ("seurat", "c")], room=lambda: next(left))
        self.assertEqual(1, len(done))
        self.assertIn("money", stopped)


class Whole(unittest.TestCase):
    def test_a_report_shows_only_what_it_used_and_names_its_sources(self):
        firms = pool()
        models = {"monet": Model(PLAN, choice("c1", "c2"), model=OPUS), "seurat": Model(PLAN, choice("c2", "c1"), model=NEON), "search": Model({"companies": []}, FOUND, FOUND), "check": Model({"unsupported": []})}
        told = []
        r = picks.research(models, DATA, firms, {}, [], TODAY, web, lambda n: None, told.append)
        self.assertEqual(["Monet", "Seurat"], [a["name"] for a in r["analysts"]])
        a = r["analysts"][0]
        self.assertEqual([{"text": "Research papers on Arm 1 (A robot arm): 101 in 4 weeks, up 40.5%, and down 3% on a year ago.", "url": "/layer-1", "state": "seen", "kind": "data", "n": 1}], a["facts"])
        self.assertEqual([1], a["sectors"][0]["why"][0]["facts"])
        self.assertNotIn("Ghost Arms", json.dumps(models["monet"].asked[1][1]))   # its quote stands on no page
        self.assertNotIn("9,000", models["monet"].asked[1][1])
        self.assertIn("Acme Robotics raised $5 million.", models["monet"].asked[1][1])
        self.assertNotIn("Seurat", models["monet"].asked[0][1] + models["monet"].asked[1][1])  # they work apart
        self.assertNotIn("lens", json.dumps(r["analysts"]))
        done = picks.finish(r, [], [], "", "2026-12-27", None, NOW, {"2026-12-31"})
        self.assertEqual("2026-12-31-r2", done["id"])
        self.assertNotIn("order", done["analysts"][0])

    def test_a_broken_run_does_not_pay_twice(self):
        work, models = {}, {"monet": Model(PLAN, choice("c1", "c2"), model=OPUS), "seurat": Model(PLAN, {"nothing": 1}, model=NEON), "search": Model({"companies": []}, FOUND, FOUND), "check": Model({"unsupported": []})}
        with self.assertRaises(ModelError):
            picks.research(models, DATA, pool(), {}, [], TODAY, web, lambda n: None, work=work)
        quiet = {"monet": Model({}), "seurat": Model(choice("c2", "c1"), model=NEON), "search": Model({}), "check": Model({"unsupported": []})}
        r = picks.research(quiet, DATA, pool(), {}, [], TODAY, web, lambda n: None, work=work)
        self.assertEqual((0, 1, 0, 2), (len(quiet["monet"].asked), len(quiet["seurat"].asked), len(quiet["search"].asked), len(r["analysts"])))

    def test_a_public_memo_leaves_accusations_out_and_says_so(self):
        dug = {"facts": [{"topic": "risk", "text": "The founder was accused of theft.", "url": SITE, "quote": "robot arms for small bakeries in California and sells them"}], "not_found": ["Price"]}
        make = lambda **k: memo.write(study() | {"looked": "x"}, pool()[0], Model(dug), Model(view("invest"), reply("watch"), BODY, model=OPUS), Model(view("pass"), reply("pass"), model=NEON), Model({}), None, NOW, web, lambda n: None, team=picks.TEAM, **k)
        self.assertIn("accused of theft", json.dumps(make()["facts"]))
        m = make(public=True)
        self.assertNotIn("accused", json.dumps(m["facts"]) + json.dumps(m["parts"]))
        self.assertIn("left out here", m["missing"][0])
        self.assertEqual(["Monet", "Seurat"], [x["analyst"] for x in m["partners"]])

    def test_each_analyst_gets_its_own_way_of_looking(self):
        opus, neon = Model(view("invest"), reply("watch"), BODY, model=OPUS), Model(view("pass"), reply("pass"), model=NEON)
        memo.write(study() | {"looked": "x"}, pool()[0], Model(DUG), opus, neon, Model({}), None, NOW, web, lambda n: None, team=picks.TEAM)
        self.assertTrue(opus.asked[0][1].startswith("<you>You are Monet"))
        self.assertTrue(neon.asked[1][1].startswith("<you>You are Seurat"))
        self.assertNotIn("<you>", opus.asked[2][1])  # the part without opinions


class Followed(unittest.TestCase):
    def test_a_pick_stays_followed_unless_the_owner_stops_it(self):
        good = {"acme-robotics": study() | {"looked": TODAY.isoformat(), "stage": {"name": "Series C", "date": "2026-12", "url": SITE, "state": "seen"}, "rounds": [{"name": "Series C", "date": "2026-12", "url": SITE, "state": "seen", "amount": None, "lead": "", "investors": []}]}}
        for stop, want in (([], {"acme-robotics": {"since": "2026-12-31", "by": "analyst"}}), (["Acme Robotics"], {})):
            state = {}
            profile.run(pool(), dict(good), state, {"follow": [], "stop": stop}, picks.startups.find, picks.startups.by_hand, None, None, 0, None, TODAY, web, lambda n: None, picked={"acme-robotics": "2026-12-31", "gone": "2026-01-01"})
            self.assertEqual(want, state["followed"])


class Checks(unittest.TestCase):
    def test_the_supervisor_counts_for_itself(self):
        at = NOW.isoformat(timespec="seconds")
        r = {"id": "2026-12-31", "written_at": at, "picks": [{"company": "acme", "name": "Acme"}], "analysts": [{"facts": [{"n": 1, "text": "101 papers"}], "sectors": [{"why": [{"text": "101 papers rose.", "facts": [1], "kind": "data"}], "against": [{"text": "It is early.", "facts": [], "kind": "judgment"}]}]}]}
        calls = [{"task": task_name(load_prompt(t)), "model": m, "at": (NOW + timedelta(minutes=5)).isoformat(timespec="seconds")} for t in ("picks_sectors", "picks_choose") for m in (OPUS, NEON)]
        young = {"run_at": (NOW + timedelta(days=1)).isoformat(), "followed": [{"id": "acme"}]}

        def look(r=r, calls=calls, kept={"2026-12-31"}, young=young):
            n = supervisor.Notes()
            supervisor.check_picks(n, [r], kept, calls, young)
            return [x["status"] for x in n.rows]
        self.assertEqual(["pass"] * 4, look())
        self.assertEqual("fail", look(calls=calls[1:])[0])
        self.assertEqual("fail", look(kept={"2026-12-31", "2026-12-24"})[1])
        self.assertEqual("fail", look(young=young | {"followed": []})[3])
        r["analysts"][0]["sectors"][0]["against"][0]["text"] = "It is 5 years early."
        self.assertEqual("fail", look()[2])


if __name__ == "__main__":
    unittest.main()
