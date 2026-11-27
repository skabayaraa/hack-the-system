import contextlib
import io
import json
import os
import tempfile
import unittest

from tests.helpers import ROOT  # noqa: F401
import biglink
import engine
import make_bigdata
from matching import load_config
from translit import mask_key, reg_key, variant

CFG = load_config()


class TranslitTest(unittest.TestCase):
    def test_cyrillic(self):
        v = variant("Мөнх-Эрдэнэ")
        self.assertEqual((v["prefixes"], v["length"]), ({"мө"}, 11))

    def test_latin_variants_cover_ambiguous_vowels(self):
        self.assertIn("цэ", variant("Tsend")["prefixes"])
        self.assertEqual(variant("Tsend")["length"], 4)
        self.assertTrue({"уя", "үя"} <= variant("Uyanga")["prefixes"])
        self.assertEqual(variant("Ganbaatar")["length"], 9)

    def test_mongol_script_not_scored(self):
        v = variant("ᠪᠠᠲᠤ")
        self.assertEqual((v["script"], v["prefixes"]), ("mong", set()))

    def test_masks(self):
        self.assertEqual(mask_key("Ба**"), ("ба", 4))
        self.assertEqual(mask_key("ХУ***"), ("ху", 5))
        self.assertEqual(reg_key("цв****0502"), ("цв", "0502"))
        self.assertEqual(reg_key("УБ90010112"), ("уб", "0112"))
        self.assertEqual(reg_key("жш******"), ("жш", ""))
        self.assertIsNone(reg_key("9f86d081884c7d65"), "хэш хэлбэрийн кодыг харьцуулахгүй")


class ScoreTest(unittest.TestCase):
    cand = {"surname": "Ал***", "name": "ДО**", "register": "жш****1111"}

    def pv(self, *rows):
        return biglink.person_variants([("legal", "", g, p, f, "") for g, p, f in rows])

    def test_full_evidence_high(self):
        post, why, reg = biglink.score(self.cand, self.pv(("Дорж", "Алтан", "")), "жш****1111", "", CFG)
        self.assertGreater(post, 0.99)
        self.assertEqual(biglink.level_mn("linked", post), "Өндөр боломжит таарц")

    def test_latin_only_is_weaker_but_counts(self):
        cy, _, _ = biglink.score(self.cand, self.pv(("Дорж", "Алтан", "")), "жш******", "", CFG)
        la, why, _ = biglink.score(self.cand, self.pv(("Dorj", "Altan", "")), "жш******", "", CFG)
        self.assertGreater(cy, la)
        self.assertGreater(la, 0)
        self.assertTrue(any("латин" in w for w in why))

    def test_tail_conflict_excludes(self):
        post, why, _ = biglink.score(self.cand, self.pv(("Дорж", "Алтан", "")), "жш****9999", "", CFG)
        self.assertEqual(post, 0.0)

    def test_birth_day(self):
        p = self.pv(("Дорж", "Алтан", ""))
        ok, _, _ = biglink.score(self.cand, p, "жш******", "1979-03-11", CFG)
        base, _, _ = biglink.score(self.cand, p, "жш******", "", CFG)
        bad, _, _ = biglink.score(self.cand, p, "жш******", "1979-03-12", CFG)
        self.assertGreater(ok, base)
        self.assertEqual(bad, 0.0)

    def test_mongol_only_names_not_excluding(self):
        lr, excl, note = biglink.field_lr("Ба**", [variant("ᠪᠠᠲᠤ")], "Овог", CFG["matching"]["lr"], CFG["biglink"])
        self.assertEqual((lr, excl), (1.0, False))
        self.assertIn("монгол бичиг", note)


class InterestsTest(unittest.TestCase):
    def test_interest_periods_become_reopened_intervals(self):
        rel = [("r1", "s1", "2019-01-15", "new", "e", "p", "", "", "")]
        ints = [("r1", "founder", "100", "2019-01-15", "2024-05-01"), ("r1", "founder", "100", "2025-02-01", "")]
        rows = biglink.relationships_rows(rel, ints)
        segs = engine.build_intervals(rows)
        self.assertEqual([(s["start"], s["end"]) for s in segs], [("2019-01-15", "2024-05-01"), ("2025-02-01", None)])
        self.assertEqual(segs[0]["role"], "Үүсгэн байгуулагч")


class EndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.src = os.path.join(cls.tmp, "od")
        with contextlib.redirect_stdout(io.StringIO()):
            make_bigdata.main(["--out", cls.src, "--persons", "600", "--entities", "250", "--rels", "1000"])
        cls.out_s = os.path.join(cls.tmp, "stream")
        cls.nodes, cls.runinfo = biglink.link(cls.src, os.path.join(ROOT, "data", "candidates.csv"), cls.out_s, CFG,
                                          extra=os.path.join(ROOT, "data", "raw"))

    def test_levels(self):
        lv = {n["candidateId"]: n["level"] for n in self.nodes}
        self.assertEqual(lv["cand-1"], "Өндөр боломжит таарц")
        self.assertEqual(lv["cand-3"], "Дунд боломжит таарц")
        self.assertIn(lv["cand-6"], ("Бага боломжит таарц", "Таарц тогтоогдоогүй"))

    def test_signals_match_labels(self):
        labels = json.load(open(os.path.join(ROOT, "data", "labels.json"), encoding="utf-8"))
        out = engine.run(self.out_s, os.path.join(ROOT, "data", "candidates.csv"), CFG)
        for c in out["candidates"]:
            self.assertEqual(sorted(s["key"] for s in c["signals"]), sorted(labels["signals"][c["id"]]), c["id"])

    def test_index_mode_gives_same_subset(self):
        db = os.path.join(self.tmp, "idx.sqlite")
        biglink.build_index(self.src, db)
        out_i = os.path.join(self.tmp, "indexed")
        biglink.link(self.src, os.path.join(ROOT, "data", "candidates.csv"), out_i, CFG, db=db,
                     extra=os.path.join(ROOT, "data", "raw"))
        a = sorted(open(os.path.join(self.out_s, "relationships.csv"), encoding="utf-8").read().splitlines())
        b = sorted(open(os.path.join(out_i, "relationships.csv"), encoding="utf-8").read().splitlines())
        self.assertEqual(a, b)

    def test_only_candidate_neighbourhood_is_kept(self):
        self.assertLess(self.runinfo["memory"]["relationshipRows"], 100, "1000+ холбооноос зөвхөн хэрэгтэйг нь авах ёстой")

    def test_nodes_do_not_leak_names_or_record_ids(self):
        blob = open(os.path.join(self.out_s, "linkage_nodes.jsonl"), encoding="utf-8").read()
        for s in ("Оюунчимэг", "Ганбаатар", "mn-person-SYN0101"):
            self.assertNotIn(s, blob)
        n1 = json.loads(blob.splitlines()[0])
        self.assertFalse(n1["context"]["usedInIdentityScore"])
        self.assertTrue(n1["best"]["pseudonymId"].startswith("PSN-"))

    def test_lifecycle_events_reach_timeline(self):
        out = engine.run(self.out_s, os.path.join(ROOT, "data", "candidates.csv"), CFG)
        c1 = next(c for c in out["candidates"] if c["id"] == "cand-1")
        kinds = {e["kind"] for co in c1["companies"] for e in co["events"]}
        self.assertIn("lifecycle", kinds)

    def test_inspect_shows_shapes_not_values(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            biglink.inspect(self.src)
        txt = buf.getvalue()
        self.assertIn("person_names", txt)
        self.assertNotIn("Дорж", txt)
        self.assertNotIn("жш****1111", txt)


if __name__ == "__main__":
    unittest.main()
