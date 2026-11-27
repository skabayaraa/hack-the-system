"""ХУР (Төрийн мэдээлэл солилцооны систем, developer.xyp.gov.mn) гүүр.

Зорилго: ТАЗ өөрийн дотоод жагсаалтын бүтэн регистрээр нэр дэвшигчийн биеийн байцаалтыг баталгаажуулна.
  1. WS100125_checkCitizenRegnum         — регистр үнэн эсэх (Улсын бүртгэлийн ерөнхий газар)
  2. WS100139_getCitizenChangeRegnumInfo — регистр өөрчилсөн түүх: хуучин регистрээр эзэмшсэн
                                           компанийг алдахгүйн тулд
  3. WS100002_mock                       — холболт шалгах (Үндэсний дата төв)

Үр дүнг (`var/xyp_verified.csv`) УБЕГ-тай хийх албан ёсны тохиролд (`biglink.py link --id-map`) ашиглана.

Хамгаалалт:
  * Хуулийн үндэслэл (`--basis`) ба зорилго (`--purpose`) заавал. Нэг удаад `max_per_run`-аас олныг дуудахгүй.
  * Дуудлага бүр хандалтын бүртгэлд (hash гинж) орно. Бүртгэлд регистрийг далдалж бичнэ («ЖШ******01»).
  * Хариунаас зөвхөн шаардлагатай 3 талбарыг хадгална: үнэн эсэх, өөрчилсөн эсэх, хуучин регистр.
    Нэр, хаяг, зураг зэргийг хадгалахгүй.
  * Бодит горим нь ҮДТ-ээс олгосон access token, хувийн түлхүүр (VPN холболтын үед олгоно) шаардана.
    Эдгээр нь репод байхгүй, зөвхөн орчны хувьсагчаар (XYP_ACCESS_TOKEN, XYP_PKEY_PATH) өгнө.
  * Хакатоны демо нь зөвхөн `--mock` (зохиомол хариу, сүлжээнд гарахгүй) горимоор ажиллана.

Ажиллуулах:
    python xyp.py ping --mock
    python xyp.py verify data/xyp_demo_list.csv --mock --purpose "Томилгооны өмнөх шалгалт" --basis "ТАЗ-ийн журам"
"""
import argparse
import base64
import csv
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import governance  # noqa: E402

SERVICES = {
    "ping": "WS100002_mock",
    "check": "WS100125_checkCitizenRegnum",
    "change": "WS100139_getCitizenChangeRegnumInfo",
}
REG_RE = re.compile(r"^[А-ЯЁӨҮ]{2}\d{8}$")


def load_cfg():
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        return json.load(f).get("xyp", {})


def mask_reg(r):
    """Бүртгэлд бичих далдалсан хэлбэр: эхний 2 үсэг + сүүлийн 2 орон."""
    r = (r or "").strip().upper()
    return r[:2] + "*" * max(len(r) - 4, 0) + r[-2:] if len(r) >= 4 else "****"


# ------------------------------------------------------------------ клиентүүд
class MockXyp:
    """Зохиомол хариу. Сүлжээнд гарахгүй. Хакатоны демо, тестэд."""

    mode = "mock"

    def __init__(self, path=os.path.join(HERE, "data", "xyp_mock.json")):
        with open(path, encoding="utf-8") as f:
            self.db = json.load(f)["citizens"]

    def call(self, op, regnum=None):
        if op == SERVICES["ping"]:
            return {"resultCode": 0, "resultMessage": "OK"}
        rec = self.db.get((regnum or "").upper())
        if op == SERVICES["check"]:
            return {"resultCode": 0, "response": {"isValid": bool(rec)}}
        if op == SERVICES["change"]:
            return {"resultCode": 0 if rec else 3,
                    "response": {"oldRegnums": (rec or {}).get("oldRegnums", [])}}
        raise ValueError(op)


class RealXyp:
    """ХУР-ийн SOAP сервис. Толгой: accessToken, timeStamp, signature (хувийн түлхүүрээр гарын үсэг зурна).

    АНХААР: envelope-ийн namespace болон гарын үсгийн мөрийн бүтцийг (`signature_payload`) ҮДТ-ийн
    албан ёсны гарын авлага, холболтын гэрээгээр баталгаажуулж `config.json`-д тохируулна.
    Хакатоны хугацаанд бодит сервист холбогдож шалгаагүй."""

    mode = "real"

    def __init__(self, cfg):
        self.cfg = cfg
        self.token = os.environ.get("XYP_ACCESS_TOKEN")
        self.pkey = os.environ.get("XYP_PKEY_PATH")
        if not (cfg.get("endpoint") and self.token and self.pkey and os.path.exists(self.pkey)):
            raise SystemExit("ХУР-ийн бодит горимд config.json-ийн xyp.endpoint, орчны хувьсагч XYP_ACCESS_TOKEN, "
                             "XYP_PKEY_PATH (ҮДТ-ээс олгосон хувийн түлхүүр) шаардлагатай. Демод --mock ашиглана уу.")

    def _sign(self, ts):
        try:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding
        except ImportError:
            raise SystemExit("Гарын үсэг зурахад `cryptography` сан хэрэгтэй (pip install -r requirements.txt)")
        with open(self.pkey, "rb") as f:
            key = serialization.load_pem_private_key(f.read(), password=None)
        msg = self.cfg.get("signature_payload", "{accessToken}.{timeStamp}").format(accessToken=self.token, timeStamp=ts)
        return base64.b64encode(key.sign(msg.encode(), padding.PKCS1v15(), hashes.SHA256())).decode()

    def call(self, op, regnum=None):
        ts = str(int(time.time()))
        ns = self.cfg.get("namespace", "http://citizen.xyp.gov.mn/")
        body = f"<regnum>{regnum}</regnum>" if regnum else ""
        env = (f'<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ws="{ns}">'
               f"<soapenv:Body><ws:{op}><request>{body}</request></ws:{op}></soapenv:Body></soapenv:Envelope>")
        req = urllib.request.Request(self.cfg["endpoint"], data=env.encode(), method="POST", headers={
            "Content-Type": "text/xml; charset=utf-8", "accessToken": self.token,
            "timeStamp": ts, "signature": self._sign(ts)})
        with urllib.request.urlopen(req, timeout=self.cfg.get("timeout_s", 20)) as r:
            root = ET.fromstring(r.read())
        flat = {el.tag.split("}")[-1]: (el.text or "") for el in root.iter()}
        olds = [el.text for el in root.iter() if el.tag.split("}")[-1] in ("oldRegnum", "regnumOld") and el.text]
        return {"resultCode": int(flat.get("resultCode", "-1") or -1), "resultMessage": flat.get("resultMessage", ""),
                "response": {"isValid": flat.get("isValid", "").lower() in ("true", "1"), "oldRegnums": olds}}


# ------------------------------------------------------------------ гол урсгал
def verify(rows, client, purpose, basis, cfg, audit=None, user=None):
    """rows: [{"candidateRow": "1", "register": "ЖШ99010101"}] → нэр дэвшигч бүрийн баталгаажуулалт."""
    if not (purpose or "").strip() or not (basis or "").strip():
        raise PermissionError("ХУР-аас мэдээлэл татахад зорилго (--purpose) ба хуулийн үндэслэл (--basis) заавал.")
    limit = cfg.get("max_per_run", 200)
    if len(rows) > limit:
        raise PermissionError(f"Нэг удаад {limit}-аас олон хүнийг дуудахыг хориглоно (бөөн татан авалтаас сэргийлэх).")
    audit = audit or governance.AuditLog()
    user = user or {"user": "xyp-bridge", "role": "analyst"}
    out = []
    for r in rows:
        reg = (r.get("register") or "").strip().upper()
        row = {"candidateRow": r["candidateRow"], "regnumValid": "", "regnumChanged": "", "previousRegnums": "",
               "checkedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "mode": client.mode, "note": ""}
        if not REG_RE.match(reg):
            row["note"] = "Регистрийн хэлбэр буруу — ХУР руу илгээгээгүй"
            out.append(row)
            continue
        for op in (SERVICES["check"], SERVICES["change"]):
            try:
                res = client.call(op, reg)
                ok = res.get("resultCode") == 0
            except Exception as e:  # сүлжээ, сервисийн алдаа
                res, ok = {"error": type(e).__name__}, False
            audit.append(user, "xyp_call", target=f"cand:{r['candidateRow']}", purpose=purpose,
                         result="ok" if ok else "error",
                         detail={"service": op, "regnum": mask_reg(reg), "basis": basis, "mode": client.mode})
            if op == SERVICES["check"]:
                row["regnumValid"] = "1" if ok and res["response"]["isValid"] else "0"
                if row["regnumValid"] == "0":
                    row["note"] = "Регистр баталгаажаагүй — ТАЗ-ийн жагсаалтыг шалгах"
                    break
            else:
                olds = res.get("response", {}).get("oldRegnums", []) if ok else []
                row["regnumChanged"] = "1" if olds else "0"
                row["previousRegnums"] = ";".join(olds)
                if olds:
                    row["note"] = (f"Регистрээ {len(olds)} удаа өөрчилсөн — хуучин регистрээр эзэмшсэн компанийг "
                                   "албан ёсны тохиролд заавал оруулах")
        out.append(row)
    return out


FIELDS = ["candidateRow", "regnumValid", "regnumChanged", "previousRegnums", "checkedAt", "mode", "note"]


def main(argv=None):
    ap = argparse.ArgumentParser(description="ХУР гүүр: нэр дэвшигчийн регистрийг баталгаажуулах")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ping", help="ХУР-тай холболт шалгах (WS100002_mock)")
    p.add_argument("--mock", action="store_true")
    v = sub.add_parser("verify", help="candidateRow,register CSV → баталгаажуулалт")
    v.add_argument("list", help="ТАЗ-ийн дотоод жагсаалт (бүтэн регистртэй, репод хадгалахгүй)")
    v.add_argument("--out", default=os.path.join(governance.VAR, "xyp_verified.csv"))
    v.add_argument("--mock", action="store_true")
    v.add_argument("--purpose", required=True)
    v.add_argument("--basis", required=True)
    a = ap.parse_args(argv)
    cfg = load_cfg()
    client = MockXyp() if a.mock else RealXyp(cfg)
    if a.cmd == "ping":
        print(json.dumps(client.call(SERVICES["ping"]), ensure_ascii=False))
        return
    with open(a.list, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    res = verify(rows, client, a.purpose, a.basis, cfg)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(res)
    n_ok = sum(r["regnumValid"] == "1" for r in res)
    n_ch = sum(r["regnumChanged"] == "1" for r in res)
    print(f"{len(res)} нэр дэвшигч: {n_ok} баталгаажсан, {n_ch} регистрээ өөрчилсөн → {a.out}")
    for r in res:
        if r["note"]:
            print(f"  мөр {r['candidateRow']}: {r['note']}")


if __name__ == "__main__":
    main()
