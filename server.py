"""
Ил Тод Эзэмшил — дотоод сүлжээний API ба UI сервер (зөвхөн Python стандарт сан).

  python server.py [--port 8765]      → http://127.0.0.1:8765

Хамгаалалт:
  · Зөвхөн 127.0.0.1-д сонсоно (байгууллагын дотоод сүлжээнд reverse proxy + TLS-ээр гаргана).
  · Хүсэлт бүр Bearer токентой; дүрээр (RBAC) шүүнэ; хэрэг харахад зорилго (X-Purpose) заавал.
  · Хандалт бүр гинжин хэштэй audit log-д бичигдэнэ; олноор татах оролдлогыг хааж, сэрэмжлүүлнэ.
  · Хариунд бүтэн нэр, регистр хэзээ ч байхгүй (pseudonymId л).
"""
import argparse
import base64
import hashlib
import hmac
import time
import json
import mimetypes
import os
import sys
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

from governance import DECISIONS, GUEST, PERMS, ROLE_MN, AttachmentVault, AuditLog, Sessions, Store, Users, can, can_see_case
from matching import load_config

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
ATT = os.path.join(HERE, "var", "attachments")
MAGIC = {b"%PDF": ("application/pdf", ".pdf"), b"\x89PNG": ("image/png", ".png"), b"\xff\xd8\xff": ("image/jpeg", ".jpg")}


def _mask(x, pairs):
    if isinstance(x, str):
        for full, m in pairs:
            x = x.replace(full, m)
        return x
    if isinstance(x, list):
        return [_mask(v, pairs) for v in x]
    if isinstance(x, dict):
        return {k: _mask(v, pairs) for k, v in x.items()}
    return x


def vacancy_data(masked=True):
    """Зохиомол сонгон шалгаруулалт. masked=True үед бүх мөрөнд 'masks'-ын далдлалтыг хэрэглэнэ."""
    with open(os.path.join(HERE, "data", "vacancy_demo.json"), encoding="utf-8") as f:
        d = json.load(f)
    masks = d.pop("masks", {})
    d.pop("_note", None)
    d["masked"] = masked
    return _mask(d, sorted(masks.items(), key=lambda kv: -len(kv[0]))) if masked else d


class App:
    def __init__(self, results_path, users_path=None, var_dir=None):
        self.cfg = load_config()
        self.results_path = results_path
        self.users = Users(users_path) if users_path else Users()
        vd = var_dir or os.path.join(HERE, "var")
        self.audit = AuditLog(os.path.join(vd, "audit.jsonl"))
        self.store = Store(os.path.join(vd, "state.json"))
        self.sessions = Sessions(self.users)
        self.vault = AttachmentVault(vd)
        self.vac_fail = {}           # ip → (буруу оролдлого, түгжээ дуусах хугацаа)
        self.audit.anchor()          # эхлэх бүрт гинжийн толгойг бэхэлнэ
        self.reload()

    def open_access(self):
        """Удирдамж: хүнийг таних боломжтой мэдээллийг нотолгоогүйгээр нийтлэхгүй. Тиймээс нэвтрэлтгүй үзэх
        горим зөвхөн туршилтын (SYN) өгөгдөлд ажиллана; бодит өгөгдөлд тохиргооноос үл хамааран унтарна."""
        return bool(self.cfg["security"].get("open_access")) and bool(self.results.get("synthetic"))

    def reload(self):
        with open(self.results_path, encoding="utf-8") as f:
            self.results = json.load(f)
        self.cases = {c["id"]: c for c in self.results["candidates"]}
        eval_p = os.path.join(os.path.dirname(self.results_path), "eval.json")
        self.eval = json.load(open(eval_p, encoding="utf-8")) if os.path.exists(eval_p) else None


def public_case(c, user, full=True):
    """Дүрээс хамааран хариуг багасгана."""
    keep = {k: v for k, v in c.items() if not k.startswith("_")}
    if user["role"] == "candidate":
        for k in ("priority", "riskIndex", "riskBreakdown"):
            keep.pop(k, None)
        keep["match"] = {k: v for k, v in c["match"].items() if k in ("status", "statusText", "pseudonymId")}
    if not full:
        keep = {k: keep[k] for k in ("id", "label", "positionId", "positionName", "organization", "masked",
                                     "headline", "signalCount", "checkRequiredCount", "priority", "riskIndex", "match")
                if k in keep}
    return keep


MIN_CELL = 3   # 1–2 бол "<3" гэж нууна (хувь хүнийг ялгаж танихаас сэргийлнэ). 0 бол 0.


def cell(count):
    return {"value": count, "hidden": 0 < count < MIN_CELL}


def public_summary(A):
    """Олон нийтэд: албан тушаал тус бүрийн нэгтгэсэн тоо. Хувь хүн, нэр, маск, дохионы тайлбар БАЙХГҮЙ.
    Бүх тоонд нэг ижил дүрэм: 1–2 → "<3", бусад нь бодит тоо (0 орно). Ингэснээр "Дохиотой" ба
    дохионы төрлийн тоо хоорондоо зөрөхгүй (Дохиотой ≥ аль ч төрлийн тоо)."""
    from engine import SIGNAL_META
    pos = {p["positionId"]: p for p in A.results["positions"]}
    groups = {}
    for c in A.cases.values():
        groups.setdefault(c.get("positionId"), []).append(c)
    rows = []
    for pid, cs in groups.items():
        wf = {c["id"]: A.store.for_case(c["id"]) for c in cs}
        sig = {title: 0 for title, _ in SIGNAL_META.values()}
        for c in cs:
            for s in c.get("signals", []):
                sig[s["title"]] += 1
        closed_cases = 0
        for c in cs:
            latest = {}
            for d_ in wf[c["id"]]["decisions"]:
                latest[d_["signalKey"]] = d_["decision"]
            keys = {s["key"] for s in c.get("signals", [])}
            if keys and all(latest.get(k) in ("Тайлбараар хаагдсан", "Үндэслэлгүй болох нь тогтоогдсон") for k in keys):
                closed_cases += 1
        p = pos.get(pid, {})
        rows.append({
            "position": p.get("positionName", "Тодорхойгүй"), "organization": p.get("organization", ""),
            "stats": {
                "Нэр дэвшигч": cell(len(cs)),
                "Шалгасан": cell(sum(1 for c in cs if c["match"]["status"] in ("linked", "review"))),
                "Анхаарах тэмдэгтэй": cell(sum(1 for c in cs if c.get("signalCount"))),
                "Тайлбар өгсөн": cell(sum(1 for c in cs if wf[c["id"]]["explanations"])),
                "Хаагдсан": cell(closed_cases),
            },
            "signals": [{"title": k, **cell(v)} for k, v in sig.items()],
        })
    return {"updated": A.results.get("generatedAt", "")[:10], "minCell": MIN_CELL, "positions": rows,
            "note": "Хувь хүний мэдээлэл агуулаагүй. Энд гарсан зүйл буруутгал биш."}


class Handler(BaseHTTPRequestHandler):
    app: App = None
    server_version = "ILT/2"

    def log_message(self, *a):
        pass

    # ---------------------------------------------------------- туслах
    def send(self, code, body=None, ctype="application/json; charset=utf-8"):
        if body is None and not isinstance(code, int):
            code, body = 200, code
        data =body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                         "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; "
                         "frame-ancestors 'none'")
        if ctype.startswith("application/json"):
            self.send_header("Cache-Control", "no-store")
        else:
            self.send_header("Cache-Control", "no-cache")   # HTML/CSS/JS засвар шууд харагдана
        if getattr(self, "tls", False):
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        self.end_headers()
        self.wfile.write(data)

    def err(self, code, msg):
        self.send(code, {"error": msg})

    def user(self):
        h = self.headers.get("Authorization", "")
        u = self.app.sessions.get(h[7:].strip() if h.startswith("Bearer ") else "")
        if not u and self.app.open_access():
            return GUEST          # нээлттэй горим: нэвтрээгүй хүн зөвхөн уншина
        return u

    def body(self, limit=4_000_000):
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            raise ValueError("Хүсэлт хэт том")
        return json.loads(self.rfile.read(n) or b"{}")

    def purpose(self):
        return unquote(self.headers.get("X-Purpose", "")).strip()

    # ---------------------------------------------------------- GET
    def do_GET(self):
        path = urlparse(self.path).path
        if not path.startswith("/api/"):
            return self.static(path)
        u = self.user()
        A = self.app
        if path == "/api/config":
            return self.send({"purposes": A.cfg["security"]["purposes"], "decisions": DECISIONS,
                              "openAccess": A.open_access(), "synthetic": bool(A.results.get("synthetic")),
                              "ethics": A.results["ethics"]})
        if path == "/api/public":
            return self.send(public_summary(A))
        if path == "/api/vacancy":        # сонгон шалгаруулалтын демо: олон нийтэд ДАЛДАЛСАН хувилбар
            return self.send(vacancy_data(masked=True))
        if path == "/api/sectors":        # бодит өгөгдөл: салбар тус бүрийн нэгтгэсэн хэв маяг
            sp = os.path.join(os.path.dirname(A.results_path), "sector_insights.json")
            return self.send(json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else {"rows": []})
        if path == "/api/insights":       # бодит өгөгдөл дээрх НЭГТГЭСЭН дүн (хувь хүний мэдээлэлгүй)
            ip = os.path.join(os.path.dirname(A.results_path), "insights.json")
            return self.send(json.load(open(ip, encoding="utf-8")) if os.path.exists(ip) else {"tiles": []})
        if not u:
            A.audit.append(None, "auth.fail", path, result="denied")
            return self.err(401, "Нэвтрэх шаардлагатай")
        if path == "/api/me":
            return self.send({"user": u["user"], "role": u["role"], "roleName": ROLE_MN[u["role"]],
                              "displayName": u["displayName"], "permissions": sorted(PERMS[u["role"]]),
                              "candidateId": u.get("candidateId")})
        if path == "/api/cases":
            if not (can(u, "case.list") or can(u, "case.view_own")):
                A.audit.append(u, "case.list", result="denied")
                return self.err(403, "Энэ дүрд хэргийн жагсаалт харах эрх байхгүй")
            items = [public_case(c, u, full=False) for c in A.cases.values() if can_see_case(u, c)]
            for it in items:
                it["matchConfirmation"] = A.store.for_case(it["id"])["matchConfirmation"]
            A.audit.append(u, "case.list", detail={"count": len(items)})
            pos = {p["positionId"]: p for p in A.results["positions"]}
            return self.send({"cases": items, "positions": [pos[k] for k in sorted({i["positionId"] for i in items
                                                                                      if i["positionId"] in pos})]})
        m = re.fullmatch(r"/api/cases/([\w-]+)", path)
        if m:
            return self.view_case(u, m[1])
        m = re.fullmatch(r"/api/attachments/([0-9a-f]{64})", path)
        if m:
            return self.attachment(u, m[1])
        if path == "/api/audit":
            if not can(u, "audit.view"):
                A.audit.append(u, "audit.view", result="denied")
                return self.err(403, "Audit харах эрх байхгүй")
            A.audit.append(u, "audit.view")
            return self.send({"entries": A.audit.entries()[-200:][::-1], "verify": A.audit.verify()})
        if path == "/api/security":
            if not can(u, "security.view"):
                return self.err(403, "Эрх байхгүй")
            ents = A.audit.entries()
            alerts = [e for e in ents if e["action"] in ("bulk_access.blocked", "auth.fail", "auth.locked") or e["result"] == "denied"]
            A.audit.append(u, "security.view")
            anchors = A.audit.anchors()
            return self.send({"chain": A.audit.verify(), "anchors": {**A.audit.verify_anchors(),
                                                                       "last": anchors[-1] if anchors else None},
                              "attachmentsEncrypted": A.vault.encrypted, "alerts": alerts[-50:][::-1], "store": A.store.stats(),
                              "eval": A.eval, "configVersion": A.results.get("configVersion"),
                              "generatedAt": A.results.get("generatedAt"),
                              "dataReport": A.results.get("dataReport"),
                              "controls": [
                                  "Зөвхөн pseudonymId — бүтэн нэр, регистр хадгалагдахгүй, харагдахгүй",
                                  "Дүрд суурилсан хандалт (RBAC): шинжээч зөвхөн өөрийн албан тушаалын хэрэг",
                                  "Хэрэг нээх бүрт зорилго заавал бүртгэнэ; хандалтын хяналтын бүртгэлийг засварлах боломжгүй",
                                  f"Олноор татах хамгаалалт: {A.cfg['security']['bulk_access_window_min']} минутад "
                                  f"{A.cfg['security']['bulk_access_max_cases']}-аас олон хэрэг нээвэл хаана",
                                  "Мэдээллийн тохирлыг ахлах шинжээч батлах хүртэл 'хараахан батлагдаагүй' гэж тэмдэглэнэ",
                                  "Нэр дэвшигч өөрийн хэрэгтэй танилцаж, тайлбар/нотлох баримт хавсаргана",
                                  "Богино настай сешн (идэвхгүй 30 мин / нийт 8 цаг); 5 буруу оролдлогод 5 мин түгжинэ",
                                  "Хандалтын бүртгэлийн баталгаажуулах түлхүүрийг гадагш хадгална (бүртгэлийг бүхэлд нь сольсон ч илэрнэ)",
                                  "Хавсралт AES-256-GCM шифрлэлттэй" if A.vault.encrypted else
                                  "⚠ Хавсралт шифрлэгдээгүй — `pip install cryptography` суулгавал автоматаар шифрлэнэ"]})
        return self.err(404, "Олдсонгүй")

    def view_case(self, u, cid):
        A = self.app
        c = A.cases.get(cid)
        if not c:
            return self.err(404, "Хэрэг олдсонгүй")
        if not (can(u, "case.view") or can(u, "case.view_own")) or not can_see_case(u, c):
            A.audit.append(u, "case.view", cid, result="denied")
            return self.err(403, "Энэ хэрэгт хандах эрх байхгүй")
        purpose = {"candidate": "Өөрийн мэдээлэлтэй танилцах", "guest": "Нээлттэй үзэх"}.get(u["role"]) or self.purpose()
        if u["role"] not in ("candidate", "guest") and purpose not in A.cfg["security"]["purposes"]:
            A.audit.append(u, "case.view", cid, purpose=purpose or None, result="denied", detail="зорилго заагаагүй")
            return self.err(428, "Хэрэг нээх зорилгоо сонгоно уу")
        sec = A.cfg["security"]
        if u["role"] in ("analyst",):
            seen = A.audit.recent_case_views(u["user"], sec["bulk_access_window_min"] * 60)
            if cid not in seen and len(seen) >= sec["bulk_access_max_cases"]:
                A.audit.append(u, "bulk_access.blocked", cid, purpose=purpose, result="denied",
                               detail={"viewedInWindow": len(seen)})
                return self.err(429, "Богино хугацаанд хэт олон хэрэг нээсэн тул хандалтыг түр хаалаа. Ахлах шинжээчид мэдэгдсэн.")
        A.audit.append(u, "case.view", cid, purpose=purpose)
        out = public_case(c, u)
        out["workflow"] = A.store.for_case(cid)
        return self.send(out)

    def attachment(self, u, h):
        A = self.app
        meta = None
        for c in A.cases.values():
            for e in A.store.for_case(c["id"])["explanations"]:
                for a in e.get("attachments", []):
                    if a["sha256"] == h:
                        meta, case = a, c
        if not meta or not (can(u, "explanation.view") or u["role"] == "candidate") or not can_see_case(u, case):
            A.audit.append(u, "attachment.get", h[:12], result="denied")
            return self.err(403, "Эрх байхгүй")
        A.audit.append(u, "attachment.get", case["id"], detail=meta["name"])
        return self.send(200, A.vault.get(h + meta["ext"]), meta["type"])

    # ---------------------------------------------------------- POST
    def do_POST(self):
        path = urlparse(self.path).path
        A = self.app
        ip = self.client_address[0]
        if path == "/api/vacancy/unlock":   # ажилтны код → далдлалгүй хувилбар (буруу 5 удаа → 5 мин түгжинэ)
            now_t = time.time()
            fails, until = A.vac_fail.get(ip, (0, 0))
            if until > now_t:
                A.audit.append(None, "vacancy.locked", detail={"ip": ip}, result="denied")
                return self.err(429, "Олон удаа буруу оролдсон тул 5 минут түгжигдлээ")
            try:
                code = str(self.body(1_000).get("code") or "").strip()
            except (ValueError, json.JSONDecodeError):
                return self.err(400, "Буруу хүсэлт")
            want = A.cfg["security"].get("vacancy_code_sha256", "")
            got = hashlib.sha256(("ilt-vacancy:" + code).encode()).hexdigest()
            if want and hmac.compare_digest(want, got):
                A.vac_fail.pop(ip, None)
                A.audit.append({"user": "vacancy-staff", "role": "analyst"}, "vacancy.unlock", detail={"ip": ip})
                return self.send(vacancy_data(masked=False))
            fails += 1
            A.vac_fail[ip] = (0, now_t + 300) if fails >= 5 else (fails, 0)
            A.audit.append(None, "vacancy.fail", detail={"ip": ip}, result="denied")
            return self.err(401, "Код буруу байна")
        if path == "/api/login":
            try:
                tok = (self.body(10_000).get("token") or "").strip()
            except (ValueError, json.JSONDecodeError):
                return self.err(400, "Буруу хүсэлт")
            sid, st = A.sessions.login(tok, ip)
            if st == "ok":
                u = A.sessions.get(sid)
                A.audit.append(u, "auth.login", detail={"ip": ip})
                return self.send({"session": sid, "idleMinutes": A.sessions.idle // 60})
            A.audit.append(None, "auth.locked" if st == "locked" else "auth.fail", detail={"ip": ip}, result="denied")
            return self.err(429 if st == "locked" else 401,
                            "Олон удаа буруу оролдсон тул 5 минут түгжигдлээ" if st == "locked" else "Нэвтрэх код буруу байна")
        u = self.user()
        if path == "/api/logout":
            A.audit.append(u, "auth.logout")
            A.sessions.logout(self.headers.get("Authorization", "")[7:].strip())
            return self.send({"ok": True})
        if not u:
            A.audit.append(None, "auth.fail", path, result="denied")
            return self.err(401, "Нэвтрэх шаардлагатай")
        m = re.fullmatch(r"/api/cases/([\w-]+)/(explanations|review-requests|decisions|confirm-match)", path)
        if not m:
            return self.err(404, "Олдсонгүй")
        cid, kind = m[1], m[2]
        c = A.cases.get(cid)
        if not c or not can_see_case(u, c):
            A.audit.append(u, kind, cid, result="denied")
            return self.err(403, "Энэ хэрэгт хандах эрх байхгүй")
        try:
            b = self.body()
        except (ValueError, json.JSONDecodeError) as e:
            return self.err(400, str(e))
        sig_keys = {s["key"] for s in c.get("signals", [])} | {""}
        if kind == "explanations":
            if not can(u, "explanation.submit"):
                A.audit.append(u, kind, cid, result="denied")
                return self.err(403, "Зөвхөн нэр дэвшигч тайлбар хавсаргана")
            text = (b.get("text") or "").strip()
            if not text or len(text) > 5000 or b.get("signalKey", "") not in sig_keys:
                return self.err(400, "Тайлбар хоосон, хэт урт эсвэл асуудал буруу сонгогдсон")
            try:
                atts = [self.save_attachment(a) for a in (b.get("attachments") or [])[:5]]
            except ValueError as e:
                A.audit.append(u, "explanation.submit", cid, result="denied", detail=str(e))
                return self.err(400, str(e))
            rec = A.store.add("explanations", {"caseId": cid, "signalKey": b.get("signalKey", ""), "text": text,
                                               "attachments": atts, "by": u["user"], "role": u["role"]})
            A.audit.append(u, "explanation.submit", cid, detail={"attachments": len(atts)})
            return self.send(rec)
        if kind == "review-requests":
            if not can(u, "review.request"):
                return self.err(403, "Эрх байхгүй")
            reason = (b.get("reason") or "").strip()
            if not reason or len(reason) > 2000 or b.get("signalKey", "") not in sig_keys:
                return self.err(400, "Шалтгаан хоосон эсвэл буруу")
            rec = A.store.add("reviewRequests", {"caseId": cid, "signalKey": b.get("signalKey", ""), "reason": reason,
                                                 "by": u["user"], "role": u["role"], "status": "Нээлттэй"})
            A.audit.append(u, "review.request", cid)
            return self.send(rec)
        if kind == "decisions":
            if not can(u, "case.decide"):
                return self.err(403, "Эрх байхгүй")
            if b.get("decision") not in DECISIONS or b.get("signalKey", "") not in sig_keys:
                return self.err(400, "Шийдвэр буруу")
            rec = A.store.add("decisions", {"caseId": cid, "signalKey": b.get("signalKey", ""),
                                            "decision": b["decision"], "note": (b.get("note") or "")[:2000],
                                            "by": u["user"], "role": u["role"]})
            A.audit.append(u, "case.decide", cid, detail={"signal": rec["signalKey"], "decision": rec["decision"]})
            return self.send(rec)
        if kind == "confirm-match":
            if not can(u, "match.confirm"):
                A.audit.append(u, "match.confirm", cid, result="denied")
                return self.err(403, "Мэдээллийн тохирлыг зөвхөн ахлах шинжээч батална")
            if b.get("decision") not in ("confirm", "reject"):
                return self.err(400, "decision: confirm|reject")
            rec = A.store.confirm_match(cid, {"decision": b["decision"], "note": (b.get("note") or "")[:1000],
                                              "by": u["user"]})
            A.audit.append(u, "match.confirm", cid, detail=b["decision"])
            return self.send(rec)

    def save_attachment(self, a):
        sec = self.app.cfg["security"]
        try:
            raw = base64.b64decode(a.get("data", ""), validate=True)
        except ValueError:
            raise ValueError("Хавсралт буруу кодлогдсон")
        if len(raw) > sec["attachment_max_bytes"]:
            raise ValueError("Хавсралтын хэмжээ 2 МБ-аас хэтэрсэн байна")
        kind = next((v for k, v in MAGIC.items() if raw.startswith(k)), None)
        if not kind or kind[0] not in sec["attachment_types"]:
            raise ValueError("Зөвхөн PDF, PNG, JPEG хэлбэрийн файл хавсаргана уу")
        h = hashlib.sha256(raw).hexdigest()
        self.app.vault.put(h + kind[1], raw)
        name = re.sub(r"[^\w\-. ]", "_", a.get("name") or "file")[:120]
        return {"name": name, "type": kind[0], "ext": kind[1], "size": len(raw), "sha256": h}

    # ---------------------------------------------------------- статик
    def static(self, path):
        if path in ("/", ""):
            path = "/app.html"
        elif path == "/public":
            path = "/public.html"
        elif path == "/vacancy":
            path = "/vacancy.html"
        full = os.path.normpath(os.path.join(WEB, path.lstrip("/")))
        if not full.startswith(WEB) or not os.path.isfile(full):
            return self.err(404, "Олдсонгүй")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self.send(200, f.read(), ctype)


def make_server(results_path, port=8765, users_path=None, var_dir=None):
    Handler.app = App(results_path, users_path, var_dir)
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def self_signed(var_dir):
    """Демо/дотоод сүлжээнд зориулсан өөрөө гарын үсэг зурсан сертификат (localhost, 127.0.0.1).
    Үйлдвэрлэлд байгууллагын сертификатыг --cert/--key-ээр өгнө."""
    import datetime
    import ipaddress
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    crt, key = os.path.join(var_dir, "tls.crt"), os.path.join(var_dir, "tls.key")
    if os.path.exists(crt) and os.path.exists(key):
        return crt, key
    os.makedirs(var_dir, exist_ok=True)
    k = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now)
            .not_valid_after(now + datetime.timedelta(days=365))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"),
                                                        x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
            .sign(k, hashes.SHA256()))
    with open(key, "wb") as f:
        f.write(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()))
    with open(crt, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    return crt, key


def enable_tls(srv, cert, key):
    import ssl
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert, key)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    Handler.tls = True
    return srv


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows консол
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--results", default=os.path.join(HERE, "out", "results.json"))
    ap.add_argument("--tls", action="store_true", help="HTTPS (сертификат байхгүй бол өөрөө гарын үсэгтэйг үүсгэнэ)")
    ap.add_argument("--cert")
    ap.add_argument("--key")
    a = ap.parse_args()
    srv = make_server(a.results, a.port)
    scheme = "http"
    if a.tls or a.cert:
        cert, key = (a.cert, a.key) if a.cert else self_signed(os.path.join(HERE, "var"))
        enable_tls(srv, cert, key)
        scheme = "https"
    print(f"Ил Тод Эзэмшил: {scheme}://127.0.0.1:{a.port}")
    srv.serve_forever()
