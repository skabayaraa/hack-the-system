"""ХУР гүүр: зохиомол горимын баталгаажуулалт, хуулийн хамгаалалт, бүртгэлийн далдлалт."""
import csv
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import biglink  # noqa: E402
import governance  # noqa: E402
import xyp  # noqa: E402

ROWS = [{"candidateRow": "1", "register": "ЖШ85031201"}, {"candidateRow": "2", "register": "ЖШ79110502"},
        {"candidateRow": "3", "register": "ЖШ00000000"}, {"candidateRow": "4", "register": "ЖШ-БУРУУ"}]


class XypTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.audit = governance.AuditLog(os.path.join(self.tmp, "audit.jsonl"))
        self.cfg = {"max_per_run": 200}

    def run_verify(self, rows=ROWS):
        return xyp.verify(rows, xyp.MockXyp(), "Томилгооны өмнөх шалгалт", "ТАЗ-ийн журам", self.cfg, self.audit)

    def test_valid_changed_invalid_and_malformed(self):
        r = {x["candidateRow"]: x for x in self.run_verify()}
        self.assertEqual((r["1"]["regnumValid"], r["1"]["regnumChanged"]), ("1", "0"))
        self.assertEqual(r["2"]["previousRegnums"], "ЖШ79110599")
        self.assertIn("хуучин регистр", r["2"]["note"])
        self.assertEqual(r["3"]["regnumValid"], "0")
        self.assertEqual(r["4"]["regnumValid"], "")          # хэлбэр буруу тул ХУР руу илгээгээгүй
        self.assertIn("илгээгээгүй", r["4"]["note"])

    def test_requires_purpose_and_legal_basis(self):
        for p, b in (("", "журам"), ("зорилго", ""), ("  ", "  ")):
            with self.assertRaises(PermissionError):
                xyp.verify(ROWS, xyp.MockXyp(), p, b, self.cfg, self.audit)

    def test_bulk_pull_is_blocked(self):
        self.cfg["max_per_run"] = 2
        with self.assertRaises(PermissionError):
            self.run_verify()

    def test_audit_has_every_call_with_masked_register_only(self):
        self.run_verify()
        with open(self.audit.path, encoding="utf-8") as f:
            text = f.read()
        for r in ROWS:
            self.assertNotIn(r["register"], text)            # бүтэн регистр бүртгэлд үлдэхгүй
        self.assertIn("ЖШ******01", text)
        # 1, 2: 2 дуудлага; 3: зөвхөн шалгах (хүчингүй); 4: дуудлагагүй
        self.assertEqual(len(self.audit.entries()), 5)
        self.assertTrue(self.audit.verify()["ok"])

    def test_real_mode_refuses_without_credentials(self):
        os.environ.pop("XYP_ACCESS_TOKEN", None)
        with self.assertRaises(SystemExit):
            xyp.RealXyp({"endpoint": "https://example.invalid"})

    def test_id_map_drops_unverified_register(self):
        idmap = os.path.join(self.tmp, "idmap.csv")
        ver = os.path.join(self.tmp, "ver.csv")
        with open(idmap, "w", encoding="utf-8", newline="") as f:
            f.write("candidateRow,personRecordId\n1,p-1\n2,p-2\n3,p-3\n")
        with open(ver, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=xyp.FIELDS)
            w.writeheader()
            w.writerows(self.run_verify(ROWS[:3]))
        self.assertEqual(biglink.load_id_map(idmap, ver), {0: "p-1", 1: "p-2"})
        self.assertEqual(len(biglink.load_id_map(idmap)), 3)


if __name__ == "__main__":
    unittest.main()
