import base64
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from urllib.parse import quote

from tests.helpers import ROOT, normalized_dir
import engine
import governance
import server
from matching import load_config


class AuditChainTest(unittest.TestCase):
    def test_full_rewrite_is_caught_by_anchor(self):
        p = os.path.join(tempfile.mkdtemp(), "audit.jsonl")
        log = governance.AuditLog(p)
        u = {"user": "a", "role": "analyst"}
        for i in range(3):
            log.append(u, "case.view", f"cand-{i}")
        external = [log.anchor()]                     # гадагш хадгалсан
        os.remove(p)                                  # халдагч бүх логийг шинээр бичнэ
        for i in range(3):
            log.append(u, "case.view", f"cand-x{i}")
        self.assertTrue(log.verify()["ok"], "дахин бичсэн гинж дотроо зөв харагдана")
        self.assertFalse(log.verify_anchors(external)["ok"], "харин гадаад бэхэлгээ илрүүлнэ")

    def test_sessions_expire_and_lockout(self):
        users = governance.Users(os.path.join(tempfile.mkdtemp(), "none.json"))
        users.users = [{"tokenHash": governance.sha("good"), "user": "a", "role": "analyst", "displayName": "a"}]
        s = governance.Sessions(users, idle=0.05, max_fail=3, lock_sec=60)
        sid, st = s.login("good", "1.1.1.1")
        self.assertEqual(st, "ok")
        self.assertEqual(s.get(sid)["user"], "a")
        import time as _t; _t.sleep(0.1)
        self.assertIsNone(s.get(sid), "идэвхгүй хугацаа дууссан")
        for _ in range(3):
            s.login("bad", "2.2.2.2")
        self.assertEqual(s.login("good", "2.2.2.2")[1], "locked", "зөв токентой ч түгжигдсэн хэвээр")
        self.assertEqual(s.login("good", "3.3.3.3")[1], "ok", "өөр IP-д нөлөөлөхгүй")

    def test_tls_server(self):
        import ssl, threading as th
        tmp = tempfile.mkdtemp()
        res = os.path.join(tmp, "r.json")
        json.dump({"candidates": [], "positions": [], "ethics": "x"}, open(res, "w", encoding="utf-8"))
        srv = server.make_server(res, 0, os.path.join(tmp, "u.json"), os.path.join(tmp, "var"))
        crt, key = server.self_signed(os.path.join(tmp, "var"))
        server.enable_tls(srv, crt, key)
        th.Thread(target=srv.serve_forever, daemon=True).start()
        ctx = ssl.create_default_context(cafile=crt)
        try:
            with urllib.request.urlopen(f"https://localhost:{srv.server_address[1]}/api/config", context=ctx) as r:
                self.assertEqual(r.status, 200)
                self.assertIn("max-age", r.headers.get("Strict-Transport-Security", ""))
        finally:
            srv.shutdown(); server.Handler.tls = False

    def test_vault_roundtrip(self):
        v = governance.AttachmentVault(tempfile.mkdtemp())
        v.put("x.pdf", b"%PDF-secret")
        self.assertEqual(v.get("x.pdf"), b"%PDF-secret")
        if v.encrypted:
            self.assertNotIn(b"secret", open(os.path.join(v.dir, "x.pdf"), "rb").read())

    def test_tamper_is_detected(self):
        p = os.path.join(tempfile.mkdtemp(), "audit.jsonl")
        log = governance.AuditLog(p)
        u = {"user": "a", "role": "analyst"}
        for i in range(3):
            log.append(u, "case.view", f"cand-{i}")
        self.assertTrue(log.verify()["ok"])
        lines = open(p, encoding="utf-8").read().splitlines()
        e = json.loads(lines[1]); e["target"] = "cand-99"
        lines[1] = json.dumps(e, ensure_ascii=False)
        open(p, "w", encoding="utf-8").write("\n".join(lines) + "\n")
        self.assertEqual(log.verify(), {"ok": False, "brokenAt": 2, "entries": 3})


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp()
        res = engine.run(normalized_dir(), os.path.join(ROOT, "data", "candidates.csv"), load_config())
        rp = os.path.join(tmp, "results.json")
        json.dump(res, open(rp, "w", encoding="utf-8"), ensure_ascii=False)
        users = [{"tokenHash": governance.sha(t), "user": u, "role": r, "displayName": u, **x}
                 for t, u, r, _, x in governance.DEMO]
        up = os.path.join(tmp, "users.json")
        json.dump(users, open(up, "w", encoding="utf-8"), ensure_ascii=False)
        cls.srv = server.make_server(rp, 0, up, os.path.join(tmp, "var"))
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.purpose = load_config()["security"]["purposes"][0]
        server.Handler.app.cfg["security"]["open_access"] = False

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    sessions = {}

    def test_vacancy_public_is_masked_and_staff_code_unlocks_with_lockout(self):
        A = server.Handler.app
        A.vac_fail.clear()
        code, d = self.raw("/api/vacancy")
        self.assertEqual(code, 200)
        self.assertTrue(d["masked"])
        text = json.dumps(d, ensure_ascii=False)
        full = json.load(open(os.path.join(ROOT, "data", "vacancy_demo.json"), encoding="utf-8"))["masks"]
        for secret in full:                       # бүтэн нэр, регистр, компанийн нэр нийтэд гарахгүй
            self.assertNotIn(secret, text)
        self.assertNotIn("masks", d)
        code, d = self.raw("/api/vacancy/unlock", {"code": "9088"})
        self.assertEqual((code, d["masked"]), (200, False))
        self.assertEqual(d["candidates"][0]["reg"], "УП85031245")
        for _ in range(5):
            code, _d = self.raw("/api/vacancy/unlock", {"code": "0000"})
        self.assertEqual(code, 401)
        code, _d = self.raw("/api/vacancy/unlock", {"code": "9088"})   # түгжигдсэн үед зөв код ч хүчингүй
        self.assertEqual(code, 429)
        A.vac_fail.clear()

    def raw(self, path, body=None, headers=None):
        req = urllib.request.Request(self.base + path, method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def sid(self, token):
        if token not in self.sessions:
            code, r = self.raw("/api/login", {"token": token})
            assert code == 200, r
            self.sessions[token] = r["session"]
        return self.sessions[token]

    def call(self, path, token=None, body=None, purpose=None):
        if token:
            token = self.sid(token)
        req = urllib.request.Request(self.base + path, method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None)
        if token:
            req.add_header("Authorization", "Bearer " + token)
        if purpose:
            req.add_header("X-Purpose", quote(purpose))
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_public_summary_has_no_personal_data(self):
        code, r = self.raw("/api/public")
        self.assertEqual(code, 200)
        blob = json.dumps(r, ensure_ascii=False)
        for s in ("Ал***", "жш****", "PSN-", "cand-", "mn-person"):
            self.assertNotIn(s, blob)
        for p in r["positions"]:
            for c in list(p["stats"].values()) + p["signals"]:
                self.assertEqual(c["hidden"], 0 < c["value"] < 3, c)
            flagged = p["stats"]["Анхаарах тэмдэгтэй"]["value"]
            self.assertTrue(all(s["value"] <= flagged for s in p["signals"]), "Анхаарах тэмдэгтэй ≥ ангилал бүр")
            self.assertEqual(len(p["signals"]), 7, "0 утгатай төрөл ч харагдана")

    def test_open_access_guest_is_read_only(self):
        app = server.Handler.app
        old = app.cfg["security"].get("open_access")
        app.cfg["security"]["open_access"] = True
        try:
            code, r = self.raw("/api/cases")
            self.assertEqual(code, 200)
            self.assertEqual(len(r["cases"]), 6, "нэвтрээгүй хүн бүх хэргийг харна")
            self.assertEqual(self.raw("/api/cases/cand-1")[0], 200, "зорилго шаардахгүй")
            self.assertEqual(self.raw("/api/cases/cand-1/decisions", {"signalKey": "", "decision": "Зөрчил нотлогдсон"})[0], 403)
            self.assertEqual(self.raw("/api/cases/cand-1/confirm-match", {"decision": "confirm"})[0], 403)
            self.assertEqual(self.raw("/api/cases/cand-1/review-requests", {"signalKey": "", "reason": "x"})[0], 403)
        finally:
            app.cfg["security"]["open_access"] = old

    def test_open_access_never_on_real_data(self):
        app = server.Handler.app
        old_cfg, old_syn = app.cfg["security"].get("open_access"), app.results.get("synthetic")
        app.cfg["security"]["open_access"], app.results["synthetic"] = True, False
        try:
            self.assertEqual(self.raw("/api/cases")[0], 401, "бодит өгөгдөлд нэвтрэлт заавал")
        finally:
            app.cfg["security"]["open_access"], app.results["synthetic"] = old_cfg, old_syn

    def test_requires_login(self):
        server.Handler.app.cfg["security"]["open_access"] = False
        self.assertEqual(self.call("/api/cases")[0], 401)
        self.assertEqual(self.raw("/api/cases", headers={"Authorization": "Bearer demo-supervisor"})[0], 401,
                         "урт хугацааны токеныг шууд ашиглах боломжгүй — зөвхөн сешн")
        self.assertEqual(self.raw("/api/login", {"token": "wrong"})[0], 401)

    def test_analyst_scope_and_purpose(self):
        code, r = self.call("/api/cases", "demo-analyst-min")
        self.assertEqual(code, 200)
        self.assertEqual({c["positionId"] for c in r["cases"]}, {"POS-MIN-01"})
        self.assertEqual(self.call("/api/cases/cand-1", "demo-analyst-min")[0], 428, "зорилгогүй бол нээхгүй")
        self.assertEqual(self.call("/api/cases/cand-1", "demo-analyst-min", purpose=self.purpose)[0], 200)
        self.assertEqual(self.call("/api/cases/cand-5", "demo-analyst-min", purpose=self.purpose)[0], 403)

    def test_auditor_cannot_read_cases(self):
        self.assertEqual(self.call("/api/cases", "demo-auditor")[0], 403)
        code, r = self.call("/api/audit", "demo-auditor")
        self.assertEqual(code, 200)
        self.assertTrue(r["verify"]["ok"])

    def test_candidate_only_own_case_and_no_priority(self):
        code, r = self.call("/api/cases", "demo-candidate-5")
        self.assertEqual([c["id"] for c in r["cases"]], ["cand-5"])
        code, c = self.call("/api/cases/cand-5", "demo-candidate-5")
        self.assertEqual(code, 200)
        self.assertNotIn("priority", c)
        self.assertNotIn("riskIndex", c, "нэр дэвшигчид индекс харуулахгүй")
        self.assertEqual(self.call("/api/cases/cand-1", "demo-candidate-5")[0], 403)

    def test_explanation_with_attachment_type_check(self):
        pdf = base64.b64encode(b"%PDF-1.4 test").decode()
        exe = base64.b64encode(b"MZ\x90\x00 not allowed").decode()
        ok = self.call("/api/cases/cand-5/explanations", "demo-candidate-5",
                       {"signalKey": "round_trip", "text": "Түр зээлийн барьцаа байсан.", "attachments": [{"name": "a.pdf", "data": pdf}]})
        self.assertEqual(ok[0], 200)
        bad = self.call("/api/cases/cand-5/explanations", "demo-candidate-5",
                        {"signalKey": "round_trip", "text": "x", "attachments": [{"name": "a.pdf", "data": exe}]})
        self.assertEqual(bad[0], 400)
        self.assertEqual(self.call("/api/cases/cand-5/explanations", "demo-analyst-edu",
                                   {"signalKey": "", "text": "x"})[0], 403, "шинжээч нэр дэвшигчийн нэрээр тайлбар бичихгүй")

    def test_only_supervisor_confirms_match(self):
        self.assertEqual(self.call("/api/cases/cand-1/confirm-match", "demo-analyst-min", {"decision": "confirm"})[0], 403)
        self.assertEqual(self.call("/api/cases/cand-1/confirm-match", "demo-supervisor", {"decision": "confirm"})[0], 200)

    def test_bulk_access_blocked(self):
        app = server.Handler.app
        old = app.cfg["security"]["bulk_access_max_cases"]
        already = app.audit.recent_case_views("analyst.min", 3600)
        app.cfg["security"]["bulk_access_max_cases"] = len(already | {"cand-2"})
        try:
            self.assertEqual(self.call("/api/cases/cand-2", "demo-analyst-min", purpose=self.purpose)[0], 200)
            self.assertEqual(self.call("/api/cases/cand-3", "demo-analyst-min", purpose=self.purpose)[0], 429)
        finally:
            app.cfg["security"]["bulk_access_max_cases"] = old


if __name__ == "__main__":
    unittest.main()
