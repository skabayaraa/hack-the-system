import copy
import json
import os
import unittest

from tests.helpers import ROOT, normalized_dir
import engine
from matching import load_config, resolve


class MatchingTest(unittest.TestCase):
    cfg = load_config()
    people = [
        {"recordId": "a", "pseudonymId": "PSN-A", "patronymicName": "Алтан", "givenName": "Дорж", "identifierMasked": "жш****1111"},
        {"recordId": "b", "pseudonymId": "PSN-B", "patronymicName": "Алтан", "givenName": "Дорж", "identifierMasked": ""},
        {"recordId": "c", "pseudonymId": "PSN-C", "patronymicName": "Алтай", "givenName": "Дорж", "identifierMasked": "жш****9999"},
    ]

    def test_register_tail_links(self):
        r = resolve({"surname": "Ал***", "name": "ДО**", "register": "жш****1111"}, self.people, self.cfg)
        self.assertEqual(r["status"], "linked")
        self.assertEqual(r["best"]["personRecordId"], "a")

    def test_conflicting_tail_excluded(self):
        r = resolve({"surname": "Ал***", "name": "ДО**", "register": "жш****1111"}, self.people, self.cfg)
        self.assertNotIn("c", [c["personRecordId"] for c in r["candidates"]])

    def test_name_only_never_links(self):
        r = resolve({"surname": "Ал***", "name": "ДО**", "register": "жш****5555"}, self.people[1:2], self.cfg)
        self.assertEqual(r["status"], "unresolved")

    def test_two_strong_matches_are_ambiguous(self):
        twins = [dict(self.people[0], recordId="x"), dict(self.people[0], recordId="y")]
        r = resolve({"surname": "Ал***", "name": "ДО**", "register": "жш****1111"}, twins, self.cfg)
        self.assertEqual(r["status"], "ambiguous")


class IntervalTest(unittest.TestCase):
    def test_reopened_record_gives_two_segments(self):
        rows = [
            {"recordId": "r", "statementDate": "2019-01-01", "recordStatus": "new", "status": "Идэвхтэй", "sharePercent": "100",
             "subject": "e", "interestedParty": "p", "roleName": "Үүсгэн байгуулагч"},
            {"recordId": "r", "statementDate": "2024-05-01", "recordStatus": "closed", "status": "Идэвхгүй", "sharePercent": "100",
             "subject": "e", "interestedParty": "p", "roleName": "Үүсгэн байгуулагч"},
            {"recordId": "r", "statementDate": "2025-02-01", "recordStatus": "updated", "status": "Идэвхтэй", "sharePercent": "100",
             "subject": "e", "interestedParty": "p", "roleName": "Үүсгэн байгуулагч"},
        ]
        segs = engine.build_intervals(rows)
        self.assertEqual([(s["start"], s["end"]) for s in segs], [("2019-01-01", "2024-05-01"), ("2025-02-01", None)])


class ArtifactTest(unittest.TestCase):
    def test_zero_day_holdings_are_ignored(self):
        """Бодит OpenData-д 0 хоногийн эзэмшил (бүртгэлийн давхардал) олон — дохионд оруулахгүй."""
        import csv, tempfile
        from loader import SCHEMA
        dd = tempfile.mkdtemp()
        rows = [("r1", "2024-01-01", "new", "Идэвхтэй"), ("r1", "2024-01-01", "closed", "Идэвхгүй"),
                ("r2", "2024-01-01", "new", "Идэвхтэй"), ("r2", "2024-03-01", "closed", "Идэвхгүй")]
        with open(os.path.join(dd, "relationships.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=SCHEMA["relationships"]); w.writeheader()
            for rid, dt, rs, st in rows:
                w.writerow({"recordId": rid, "statementId": rid + rs, "statementDate": dt, "recordStatus": rs,
                            "subject": "e", "interestedParty": "p", "roleName": "Хувьцаа эзэмшигч", "status": st})
        D = engine.Data(dd, load_config())
        self.assertEqual([iv["rid"].split("~")[0] for iv in D.intervals], ["r2"])


class EngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config()
        cls.data = normalized_dir()
        cls.out = engine.run(cls.data, os.path.join(ROOT, "data", "candidates.csv"), cls.cfg)
        cls.by = {c["id"]: c for c in cls.out["candidates"]}
        cls.labels = json.load(open(os.path.join(ROOT, "data", "labels.json"), encoding="utf-8"))

    def test_signals_match_labels(self):
        for cid, want in self.labels["signals"].items():
            got = sorted(s["key"] for s in self.by[cid]["signals"])
            self.assertEqual(got, sorted(want), cid)

    def test_risk_index_is_explained(self):
        for c in self.out["candidates"]:
            if c["riskIndex"] is None:
                self.assertEqual(c["match"]["status"], "unresolved")
                continue
            self.assertTrue(0 <= c["riskIndex"] <= 100)
            self.assertIn("магадлал биш", c["riskIndexNote"])
            self.assertEqual(sum(r["points"] for r in c["riskBreakdown"]), c["riskIndex"], c["id"])
            self.assertTrue(c["headline"].startswith(("Нягтлах", "Онцгой", "Үнэлгээ")))

    def test_round_trip_same_party(self):
        co = next(x for x in self.by["cand-5"]["companies"] if x["cycles"])
        self.assertTrue(co["cycles"][0]["sameParty"])
        self.assertEqual((co["cycles"][0]["out"], co["cycles"][0]["back"]), ("2024-05-01", "2025-02-01"))

    def test_pass_through_and_kin_hint(self):
        c = self.by["cand-4"]
        co = c["companies"][0]
        self.assertEqual(co["passThrough"][0]["days"], 140)
        hint = next(s for s in c["signals"] if s["key"] == "opendata_hint")
        self.assertEqual(hint["basis"], "Нотлогдоогүй таамаг")

    def test_vacancy_page_numbers_come_from_engine(self):
        """Сонгон шалгаруулалтын хуудасны (data/vacancy_demo.json) хувь, оноо нь хөдөлгүүрийн гаргасантай ижил."""
        demo = json.load(open(os.path.join(ROOT, "data", "vacancy_demo.json"), encoding="utf-8"))
        by_id = self.by
        for cid, v in zip(("cand-7", "cand-8", "cand-9"), demo["candidates"]):
            c = by_id[cid]
            self.assertEqual(c["riskIndex"], v["pct"], cid)
            self.assertEqual(sorted(r["points"] for r in c["riskBreakdown"] if r["points"]),
                             sorted(float(r["pts"]) for r in v["reasons"]), cid)

    def test_role_overlap_from_employment_history(self):
        c = self.by["cand-8"]
        s = next(x for x in c["signals"] if x["key"] == "role_overlap")
        self.assertIn("2021 оны 3 дугаар сарын 1", s["items"][0]["text"])
        self.assertIn("Логистик Плюс ХХК", s["items"][0]["text"])

    def test_conflict_path_through_family_to_ministry_contract(self):
        c1 = self.by["cand-1"]
        p = c1["conflictPaths"][0]
        self.assertEqual(p["chain"][:3], ["Горилогч", "эхнэр, нөхөр", "ах, эгч, дүү"])
        self.assertEqual(p["agency"], "Аж үйлдвэр, эрдэс баялгийн яам")
        self.assertEqual(p["amount"], 1.2e9)
        sig = next(s for s in c1["signals"] if s["key"] == "conflict_path")
        self.assertEqual(sig["severity"], "Нягтлах шаардлагатай")

    def test_contract_with_other_ministry_is_not_a_conflict(self):
        """Горилогч 3-ын эхнэр, нөхрийн компани Боловсролын яамнаас гэрээ авсан ч уул уурхайн албан тушаалд хамаарахгүй."""
        self.assertEqual(self.by["cand-3"]["conflictPaths"], [])

    def test_multi_position(self):
        self.assertEqual(self.by["cand-1"]["positionId"], "POS-MIN-01")
        self.assertEqual(self.by["cand-5"]["positionId"], "POS-EDU-01")

    def test_no_names_or_full_registers_leak(self):
        blob = json.dumps(self.out, ensure_ascii=False)
        for name in ("Оюунчимэг", "Ганбаатар", "Сарантуяа"):
            self.assertNotIn(name, blob)

    def test_missing_kinship_is_reported(self):
        os.rename(os.path.join(self.data, "kinship.csv"), os.path.join(self.data, "kinship.bak"))
        try:
            out = engine.run(self.data, os.path.join(ROOT, "data", "candidates.csv"), self.cfg)
            c1 = out["candidates"][0]
            self.assertTrue(any("Ураг төрлийн бүртгэл ашиглах боломжгүй" in m for m in c1["missingData"]))
        finally:
            os.rename(os.path.join(self.data, "kinship.bak"), os.path.join(self.data, "kinship.csv"))

    def test_thresholds_are_configurable(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["signals"]["trigger"] = 0.95
        out = engine.run(self.data, os.path.join(ROOT, "data", "candidates.csv"), cfg)
        self.assertLess(sum(c["signalCount"] for c in out["candidates"]),
                        sum(c["signalCount"] for c in self.out["candidates"]))


if __name__ == "__main__":
    unittest.main()
