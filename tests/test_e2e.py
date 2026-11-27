"""Эхнээс нь дуустал: өгөгдөл → үнэлгээ → сервер → хуудас, API. Хэрэглэгч харах бүх зүйл ажиллаж байгаа эсэх."""
import json
import os
import re
import shutil
import tempfile
import threading
import unittest
import urllib.request

from tests.helpers import ROOT, normalized_dir
import engine
import governance
import server
from matching import load_config


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        res = engine.run(normalized_dir(), os.path.join(ROOT, "data", "candidates.csv"), load_config())
        rp = os.path.join(cls.tmp, "results.json")
        json.dump(res, open(rp, "w", encoding="utf-8"), ensure_ascii=False)
        ins = os.path.join(ROOT, "out", "insights.json")
        if os.path.exists(ins):
            shutil.copy(ins, cls.tmp)
        users = [{"tokenHash": governance.sha(t), "user": u, "role": r, "displayName": u, **x}
                 for t, u, r, _, x in governance.DEMO]
        up = os.path.join(cls.tmp, "users.json")
        json.dump(users, open(up, "w", encoding="utf-8"), ensure_ascii=False)
        cls.srv = server.make_server(rp, 0, up, os.path.join(cls.tmp, "var"))
        server.Handler.app.cfg["security"]["open_access"] = True
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def get(self, path):
        with urllib.request.urlopen(self.base + path) as r:
            return r.status, r.headers, r.read().decode("utf-8")

    def test_pages_and_assets_load(self):
        for path, needle in (("/", 'id="caseList"'), ("/public", 'id="search"'), ("/app.js", "function gantt"),
                             ("/public.js", "/api/insights"), ("/app.css", ".gantt"), ("/public.css", ".ins-grid")):
            code, headers, body = self.get(path)
            self.assertEqual(code, 200, path)
            self.assertIn(needle, body, path)
            self.assertIn("default-src 'self'", headers["Content-Security-Policy"])

    def test_guest_sees_cases_with_gantt_data(self):
        _, _, body = self.get("/api/cases")
        cases = json.loads(body)["cases"]
        self.assertEqual(len(cases), 9)
        _, _, body = self.get("/api/cases/cand-5")
        c = json.loads(body)
        self.assertEqual(c["nominationDate"], "2026-11-01")
        co = next(x for x in c["companies"] if x["cycles"])
        self.assertTrue(co["lanes"])
        self.assertTrue(all(s["start"] for l in co["lanes"] for s in l["segments"]))

    def test_wording_has_no_jargon(self):
        _, _, body = self.get("/api/cases/cand-1")
        for old in ("дохио", "Дохио", "Тулгалт", "бэхэлгээ"):
            self.assertNotIn(old, body)
        for _, _, page in (self.get("/app.js"), self.get("/public.js"), self.get("/public")):
            self.assertNotRegex(page, r"[\"'>]\s*(Дохио|Тулгалт)")

    def test_risk_index_never_public_and_no_full_names(self):
        _, _, pub = self.get("/api/public")
        self.assertNotIn("riskIndex", pub, "нийтийн хэсэгт хувь хүний индекс гарахгүй")
        _, _, body = self.get("/api/cases")
        self.assertFalse(re.search(r"[а-яөү]{2}\d{8}", body), "бүтэн регистр гарах ёсгүй")

    def test_public_insights(self):
        _, _, body = self.get("/api/insights")
        d = json.loads(body)
        if d["tiles"]:
            self.assertIn("conclusion", d)
            self.assertNotIn("mn-person", body)


if __name__ == "__main__":
    unittest.main()
