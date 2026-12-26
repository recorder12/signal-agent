import gzip, json, unittest

from signal_agent.store import MongoDict, pack, unpack


class Collection:
    def __init__(self): self.d = {}
    def find(self, q, p=None): return [{"_id": k} for k in self.d]
    def find_one(self, q, p=None): return self.d.get(q["_id"])
    def replace_one(self, q, doc, upsert): self.d[q["_id"]] = doc


class PackTests(unittest.TestCase):
    def test_old_and_new_forms_are_read_and_old_ones_packed_once(self):
        c, value = Collection(), {"counts": {f"phrase number {i}": i for i in range(3000)}, "papers": 5}
        c.d["w"] = {"_id": "w", "value": gzip.compress(json.dumps(value).encode())}
        store, before = MongoDict(c), len(c.d["w"]["value"])
        self.assertEqual(store["w"], value)
        self.assertEqual((store.compact(), store.compact()), (1, 0))
        self.assertEqual(store["w"], value)
        self.assertLess(len(c.d["w"]["value"]), before)
        self.assertEqual(unpack(pack([1, "ä"])), [1, "ä"])


if __name__ == "__main__":
    unittest.main()
