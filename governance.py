"""
Засаглал ба аюулгүй байдал: хандах эрх (RBAC), гинжин хэштэй audit log, тайлбар/хүсэлтийн сан.

  python governance.py init-demo     # туршилтын хэрэглэгчид (users.json, зөвхөн хэш хадгална)
  python governance.py verify        # audit log-ийн гинж ба бэхэлгээг шалгах
  python governance.py anchor        # гинжийн толгойн хэшийг гадагш хадгалах бэхэлгээ болгох

Дүрүүд:
  analyst     ТАЗ/АТГ-ын эрх олгогдсон шинжээч — зөвхөн өөрт оноосон албан тушаалын хэргүүд
  supervisor  Ахлах шинжээч — бүх хэрэг, тулгалтыг баталгаажуулах, audit харах
  auditor     Дотоод аудитор — хэн юу харсныг (audit) харна, хувь хүний дохиог ХАРАХГҮЙ
  candidate   Горилогч — зөвхөн өөрийн хэрэг, тайлбар/нотлох баримт хавсаргах, хянуулах хүсэлт
"""
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time
import uuid
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
VAR = os.path.join(HERE, "var")

PERMS = {
    "analyst": {"case.list", "case.view", "case.decide", "review.request", "explanation.view"},
    "supervisor": {"case.list", "case.view", "case.decide", "review.request", "explanation.view",
                   "match.confirm", "audit.view", "security.view", "case.all"},
    "auditor": {"audit.view", "security.view", "stats.view"},
    "candidate": {"case.view_own", "explanation.submit", "review.request"},
    "guest": {"case.list", "case.view", "security.view", "audit.view"},   # нээлттэй горим: зөвхөн унших
}
GUEST = {"user": "guest", "role": "guest", "displayName": "Зочин"}
ROLE_MN = {"analyst": "Шинжээч", "supervisor": "Ахлах шинжээч", "auditor": "Дотоод аудитор",
           "candidate": "Горилогч", "guest": "Нээлттэй үзэх"}
DECISIONS = ["Нэмэлт шалгалт шаардлагатай", "Тайлбараар хаагдсан", "Үндэслэлгүй болох нь тогтоогдсон", "Зөрчил нотлогдсон"]


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def now():
    return datetime.now().isoformat(timespec="seconds")


# ------------------------------------------------------------------ хэрэглэгч
class Users:
    def __init__(self, path=os.path.join(HERE, "users.json")):
        self.path = path
        self.users = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else []

    def auth(self, token):
        if not token:
            return None
        h = sha(token)
        for u in self.users:
            if hmac.compare_digest(u["tokenHash"], h):
                return u
        return None


class Sessions:
    """Урт хугацааны токеныг зөвхөн нэвтрэхэд ашиглана; дараа нь богино настай сешн.
    · Идэвхгүй 30 мин, нийт 8 цагийн дараа дуусна.
    · Нэг IP-ээс 5 удаа буруу оролдвол 5 минут түгжинэ (brute force-оос хамгаална)."""

    def __init__(self, users, idle=1800, absolute=28800, max_fail=5, lock_sec=300):
        self.users, self.idle, self.absolute, self.max_fail, self.lock_sec = users, idle, absolute, max_fail, lock_sec
        self.s, self.fails, self.lock = {}, {}, threading.Lock()

    def locked(self, ip):
        n, until = self.fails.get(ip, (0, 0))
        return until > time.time()

    def login(self, token, ip):
        with self.lock:
            if self.locked(ip):
                return None, "locked"
            u = self.users.auth(token)
            if not u:
                n, _ = self.fails.get(ip, (0, 0))
                n += 1
                self.fails[ip] = (n, time.time() + self.lock_sec if n >= self.max_fail else 0)
                return None, "locked" if n >= self.max_fail else "bad"
            self.fails.pop(ip, None)
            sid = secrets.token_urlsafe(32)
            t = time.time()
            self.s[sha(sid)] = {"user": u, "created": t, "seen": t}
            return sid, "ok"

    def get(self, sid):
        if not sid:
            return None
        with self.lock:
            e = self.s.get(sha(sid))
            t = time.time()
            if not e or t - e["seen"] > self.idle or t - e["created"] > self.absolute:
                self.s.pop(sha(sid), None)
                return None
            e["seen"] = t
            return e["user"]

    def logout(self, sid):
        with self.lock:
            self.s.pop(sha(sid or ""), None)


class AttachmentVault:
    """Хавсралтыг AES-256-GCM-ээр шифрлэнэ (`cryptography` сан суусан үед). Сан байхгүй бол шифрлэхгүй
    хадгалж, аюулгүй байдлын самбарт ИЛ тэмдэглэнэ — өөрсдөө шифрлэлт зохиохгүй."""

    def __init__(self, var_dir):
        self.dir = os.path.join(var_dir, "attachments")
        os.makedirs(self.dir, exist_ok=True)
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            kp = os.path.join(var_dir, "attachment.key")
            if not os.path.exists(kp):
                with open(kp, "wb") as f:
                    f.write(AESGCM.generate_key(bit_length=256))
            self.aes = AESGCM(open(kp, "rb").read())
        except ImportError:
            self.aes = None

    @property
    def encrypted(self):
        return self.aes is not None

    def put(self, name, raw):
        data = raw
        if self.aes:
            nonce = secrets.token_bytes(12)
            data = b"ILT1" + nonce + self.aes.encrypt(nonce, raw, name.encode())
        with open(os.path.join(self.dir, name), "wb") as f:
            f.write(data)

    def get(self, name):
        data = open(os.path.join(self.dir, name), "rb").read()
        if data.startswith(b"ILT1"):
            if not self.aes:
                raise RuntimeError("Шифрлэгдсэн хавсралтыг тайлах түлхүүр/сан алга")
            return self.aes.decrypt(data[4:16], data[16:], name.encode())
        return data


def can(user, perm):
    return bool(user) and perm in PERMS.get(user["role"], set())


def can_see_case(user, case):
    if not user:
        return False
    r = user["role"]
    if r in ("supervisor", "guest"):
        return True
    if r == "analyst":
        return "*" in user.get("positions", []) or case.get("positionId") in user.get("positions", [])
    if r == "candidate":
        return user.get("candidateId") == case["id"]
    return False


# ------------------------------------------------------------------ audit log
class AuditLog:
    """Мөр бүр өмнөх мөрийн хэшийг агуулна. Нэг мөр засах/устгахад гинж тасарч verify() илрүүлнэ."""

    def __init__(self, path=os.path.join(VAR, "audit.jsonl")):
        self.path = path
        self.lock = threading.Lock()
        os.makedirs(os.path.dirname(path), exist_ok=True)

    def _last(self):
        if not os.path.exists(self.path):
            return 0, "0" * 64
        last = None
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    last = line
        if not last:
            return 0, "0" * 64
        e = json.loads(last)
        return e["seq"], e["hash"]

    def append(self, user, action, target=None, purpose=None, result="ok", detail=None):
        with self.lock:
            seq, prev = self._last()
            e = {"seq": seq + 1, "ts": now(), "user": user["user"] if user else "anonymous",
                 "role": user["role"] if user else None, "action": action, "target": target,
                 "purpose": purpose, "result": result, "detail": detail, "prevHash": prev}
            e["hash"] = sha(prev + json.dumps(e, ensure_ascii=False, sort_keys=True))
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
            return e

    def entries(self):
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]

    def verify(self):
        prev = "0" * 64
        entries = self.entries()
        for i, e in enumerate(entries, 1):
            body = {k: v for k, v in e.items() if k != "hash"}
            if e.get("prevHash") != prev or e.get("seq") != i or \
                    sha(prev + json.dumps(body, ensure_ascii=False, sort_keys=True)) != e.get("hash"):
                return {"ok": False, "brokenAt": i, "entries": len(entries)}
            prev = e["hash"]
        return {"ok": True, "entries": len(entries)}

    # Гинж нь дотроо засварыг илрүүлдэг ч БҮХ лог-ийг дахин бичвэл илрэхгүй. Үүнээс хамгаалж гинжийн
    # толгойн хэшийг тогтмол "бэхэлгээ" болгон гадагш (АТГ, имэйл, цаасан тэмдэглэл) гаргана.
    def _anchor_key(self):
        kp = os.path.join(os.path.dirname(self.path), "anchor.key")
        if not os.path.exists(kp):
            with open(kp, "w") as f:
                f.write(secrets.token_hex(32))
        return open(kp).read().strip().encode()

    def anchor(self):
        seq, h = self._last()
        a = {"seq": seq, "hash": h, "ts": now()}
        a["mac"] = hmac.new(self._anchor_key(), f"{seq}|{h}|{a['ts']}".encode(), hashlib.sha256).hexdigest()
        with open(self.path.replace(".jsonl", "_anchors.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(a) + "\n")
        return a

    def anchors(self):
        p = self.path.replace(".jsonl", "_anchors.jsonl")
        if not os.path.exists(p):
            return []
        with open(p, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]

    def verify_anchors(self, external=None):
        """Бэхэлгээ бүрийн seq дээрх хэш одоогийн логтой таарах ёстой. external — гадагш хадгалсан
        бэхэлгээнүүд (тэдгээрийг халдагч засах боломжгүй)."""
        by_seq = {e["seq"]: e["hash"] for e in self.entries()}
        key = self._anchor_key()
        bad = []
        for a in (external if external is not None else self.anchors()):
            mac = hmac.new(key, f"{a['seq']}|{a['hash']}|{a['ts']}".encode(), hashlib.sha256).hexdigest()
            if a["seq"] and (by_seq.get(a["seq"]) != a["hash"] or not hmac.compare_digest(mac, a["mac"])):
                bad.append(a["seq"])
        return {"ok": not bad, "checked": len(external if external is not None else self.anchors()), "mismatch": bad}

    def recent_case_views(self, user_name, window_sec):
        cutoff = time.time() - window_sec
        seen = set()
        for e in self.entries():
            if e["user"] == user_name and e["action"] == "case.view" and e["result"] == "ok":
                if datetime.fromisoformat(e["ts"]).timestamp() >= cutoff:
                    seen.add(e["target"])
        return seen


# ------------------------------------------------------------------ тайлбар, хүсэлт, шийдвэр
class Store:
    def __init__(self, path=os.path.join(VAR, "state.json")):
        self.path = path
        self.lock = threading.Lock()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):
            self._save({"explanations": [], "reviewRequests": [], "decisions": [], "matchConfirmations": {}})

    def _load(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def _save(self, s):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def add(self, kind, rec):
        with self.lock:
            s = self._load()
            rec = {"id": uuid.uuid4().hex[:10], "at": now(), **rec}
            s[kind].append(rec)
            self._save(s)
            return rec

    def confirm_match(self, case_id, rec):
        with self.lock:
            s = self._load()
            s["matchConfirmations"][case_id] = {"at": now(), **rec}
            self._save(s)
            return s["matchConfirmations"][case_id]

    def for_case(self, case_id):
        s = self._load()
        return {"explanations": [x for x in s["explanations"] if x["caseId"] == case_id],
                "reviewRequests": [x for x in s["reviewRequests"] if x["caseId"] == case_id],
                "decisions": [x for x in s["decisions"] if x["caseId"] == case_id],
                "matchConfirmation": s["matchConfirmations"].get(case_id)}

    def stats(self):
        s = self._load()
        return {k: len(v) for k, v in s.items()}


# ------------------------------------------------------------------ CLI
DEMO = [
    ("demo-analyst-min", "analyst.min", "analyst", "Шинжээч (уул уурхай)", {"positions": ["POS-MIN-01"]}),
    ("demo-analyst-edu", "analyst.edu", "analyst", "Шинжээч (боловсрол)", {"positions": ["POS-EDU-01"]}),
    ("demo-analyst-road", "analyst.road", "analyst", "Шинжээч (зам тээвэр)", {"positions": ["POS-ROAD-01"]}),
    ("demo-supervisor", "supervisor", "supervisor", "Ахлах шинжээч", {}),
    ("demo-auditor", "auditor", "auditor", "Дотоод аудитор", {}),
    ("demo-candidate-1", "candidate.1", "candidate", "Горилогч 1", {"candidateId": "cand-1"}),
    ("demo-candidate-5", "candidate.5", "candidate", "Горилогч 5", {"candidateId": "cand-5"}),
    ("demo-candidate-road", "candidate.road", "candidate", "Горилогч 1 (Зам тээврийн яам)", {"candidateId": "cand-7"}),
]

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows консол
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "init-demo":
        users = [{"tokenHash": sha(tok), "user": u, "role": r, "displayName": n, **extra}
                 for tok, u, r, n, extra in DEMO]
        with open(os.path.join(HERE, "users.json"), "w", encoding="utf-8") as f:
            json.dump(users, f, ensure_ascii=False, indent=2)
        print(f"users.json: {len(users)} туршилтын хэрэглэгч (токены зөвхөн SHA-256 хэш хадгалагдсан). "
              f"Токенуудыг README.md-ээс харна уу.")
    elif cmd == "verify":
        log = AuditLog()
        print("Гинж:", log.verify(), "| Бэхэлгээ:", log.verify_anchors())
    elif cmd == "anchor":
        a = AuditLog().anchor()
        print("Энэ мөрийг гадагш (АТГ, имэйл) хадгална уу:")
        print(json.dumps(a))
    else:
        print(__doc__)
