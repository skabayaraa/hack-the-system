"""
Ил Тод Эзэмшил v2 — тулгалт, цагийн шугам, ДОХИОНЫ хөдөлгүүр.

  python loader.py data/raw                       # түүхий → data/normalized
  python engine.py [--data data/normalized] [--candidates data/candidates.csv]

Гаралт нь эрсдэлийн ХУВЬ БИШ. Горилогч бүрт "Шалгах шаардлагатай: N дохио" ба дохио тус бүрийн
нотолгоо (аль бүртгэлээс, баталгаажсан уу эсвэл шинж үү) гарна. Дохионууд:
  sector_overlap           Салбарын чиглэлийн давхцал
  pre_nomination_transfer  Томилгооны өмнөх өмчлөлийн өөрчлөлт
  round_trip               Шилжүүлээд буцааж авсан / богино хугацаанд дамжуулсан
  declaration_gap          Мэдүүлэг ба бүртгэлийн зөрүү
  new_entity               Томилгооны өмнө шинээр байгуулсан хуулийн этгээд
  opendata_hint            Нээлттэй өгөгдлийн шууд бус холбоос (баталгаажаагүй)
Бүх жин/босго config.json-д.
"""
import argparse
import hashlib
import json
import os
import sys
import re
from collections import defaultdict, deque
from datetime import date, datetime

from loader import load_normalized, position_for, read_candidates
from matching import STATUS_MN, load_config, resolve

HERE = os.path.dirname(os.path.abspath(__file__))

OWNER_ROLES = {"Үүсгэн байгуулагч", "Эцсийн өмчлөгч", "Хувьцаа эзэмшигч"}
EXEC_ROLES = {"Эрх барих этгээд", "Гүйцэтгэх захирал", "Удирдах албан тушаалтан"}
RELATED = {"self", "close", "indirect", "kin_hint"}
FAMILY = {"self", "close", "indirect", "kin_hint"}
LEVEL_RANK = {"self": 6, "close": 5, "indirect": 4, "kin_hint": 3, "business": 2, "none": 0}
LEVEL_MN = {"self": "Горилогч өөрөө", "close": "Ойрын хамаарал (бүртгэлээр)", "indirect": "Дам хамаарал (бүртгэлээр)",
            "kin_hint": "Хамаатан байж болзошгүй (баталгаажаагүй)", "business": "Бизнесийн холбоо (OpenData)",
            "none": "Хамаарал илрээгүй"}
NOM = {"spouse": "эхнэр, нөхөр", "sibling": "ах, эгч, дүү", "child": "хүүхэд", "parent": "эцэг, эх"}
GEN = {"spouse": "эхнэр, нөхрийн", "sibling": "ах, эгч, дүүгийн", "child": "хүүхдийн", "parent": "эцэг, эхийн"}
CLOSE = {"spouse", "sibling", "child", "parent"}

# Илэрсэн зүйл бүрт шинжээчийн хийх дараагийн алхам (зөвлөмж). Яллах биш — нягтлах арга.
RECOMMEND = {
    "role_overlap": "Давхардсан хугацаанд компанийн шийдвэрт оролцсон эсэх, тухайн үеийн хөрөнгө, орлогын мэдүүлгийг (ХОМ) "
                    "болон албан тушаалын хуулийн хориглолтыг шалгах.",
    "conflict_path": "Гэрээг байгуулах шийдвэрт горилогч болон түүний хамаарал бүхий хүн оролцсон эсэхийг шалгах; томилогдвол "
                     "уг компанитай холбоотой шийдвэрээс татгалзах үүргийг (ашиг сонирхлын зөрчлөөс урьдчилан сэргийлэх) тогтоох.",
    "sector_overlap": "Горилогчоос компанийн оролцоо, удирдлагын үүргээ хэрхэн зохицуулах (татгалзах, итгэмжлэлд шилжүүлэх) төлөвлөгөө авах.",
    "pre_nomination_transfer": "Шилжүүлгийн гэрээ, төлбөр бодитоор хийгдсэн эсэх, шилжүүлэн авагчтай ямар холбоотойг тодруулах.",
    "round_trip": "Түр эзэмшигчтэй хийсэн гэрээ, эзэмшлээ эргүүлэн авсан шалтгааныг горилогчоор тайлбарлуулах.",
    "declaration_gap": "Ашиг сонирхлын мэдүүлгийг нөхөж, шинэчлэн гаргуулахыг АТГ-аар дамжуулан хүсэх.",
    "new_entity": "Шинэ компанийн үйл ажиллагаа, төрийн байгууллагатай байгуулсан гэрээ, тендерийг шалгах.",
    "opendata_hint": "Холбоо бодит эсэхийг ураг төрлийн бүртгэл эсвэл горилогчийн тайлбараар батлах; батлагдахаас өмнө дүгнэлтэд ашиглахгүй.",
}

SIGNAL_META = {
    "role_overlap": ("Төрийн албатай давхардсан хугацаа",
                     "Горилогч төрийн албан тушаал хашиж байхдаа энэ албан тушаалын салбарын компанийг эзэмшиж, удирдаж байсан уу?"),
    "conflict_path": ("Ашиг сонирхлын зөрчлийн зам",
                      "Горилогч эсвэл хамаарал бүхий хүний компани энэ албан тушаалын байгууллагаас гэрээ, санхүүжилт авсан уу?"),
    "sector_overlap": ("Албан тушаалын салбартай давхцал",
                       "Холбогдох компани энэ албан тушаалын хариуцах салбарт үйл ажиллагаа явуулдаг уу?"),
    "pre_nomination_transfer": ("Томилгооны өмнөх эзэмшлийн өөрчлөлт",
                                "Нэр дэвшихээс өмнө эзэмшлээ хэн нэгэнд шилжүүлсэн үү?"),
    "round_trip": ("Шилжүүлээд эргүүлэн авсан, түр зуурын эзэмшил",
                   "Эзэмшил өөр хүнд шилжээд эргэж ирсэн, эсвэл хэн нэгэн богино хугацаанд түр эзэмшсэн үү?"),
    "declaration_gap": ("Хөрөнгө орлогын мэдүүлэг ба улсын бүртгэлийн зөрүү",
                        "Ашиг сонирхлын мэдүүлэг улсын бүртгэлтэй таарч байна уу?"),
    "new_entity": ("Томилгооны өмнө шинээр байгуулсан компани",
                   "Нэр дэвшихээс өмнөх жилд холбогдох хүн шинэ компани байгуулсан уу?"),
    "opendata_hint": ("Дам холбоо (нотлогдоогүй)",
                      "Ураг төрлийн бүртгэл байхгүй ч ижил эцгийн нэр, ургийн овог эсвэл ижил хаяг ажиглагдсан уу?"),
}


def d(s):
    return date.fromisoformat(s) if s else None


def cap(s):
    return s[:1].upper() + s[1:] if s else s


def low1(s):
    if not s or (len(s) > 1 and s[1].isupper()):
        return s
    return s[:1].lower() + s[1:]


def months(days):
    """Хугацааг уншихад амар хэлбэрт: 18 хоногийн / 4 сарын / 2 жил 6 сарын"""
    m = round(days / 30.4)
    if m < 1:
        return f"{days} хоногийн"
    if m < 12:
        return f"{m} сарын"
    y, r = divmod(m, 12)
    return f"{y} жилийн" if r == 0 else f"{y} жил {r} сарын"

# ---------------------------------------------------------------- монгол хэлний туслахууд
BACK, FRONT = set("аоуяёюы"), set("эөүеи")
MONTH_SUFFIX = {1: "дүгээр", 4: "дүгээр", 9: "дүгээр", 11: "дүгээр"}


def _last_vowel(word):
    for ch in reversed(word.lower()):
        if ch in BACK or ch in FRONT:
            return ch
    return "а"


def _is_abbr(word):
    w = word.strip("«»\"")
    return len(w) >= 2 and w.isupper()


def gen(name):
    """Харьяалахын тийн ялгал: «...ХХК» → «...ХХК-ийн», «Холбоо» → «Холбооны», «малтмал» → «малтмалын»."""
    last = name.split()[-1] if name.split() else name
    if _is_abbr(last):
        return name + "-ийн"
    special = {"яам": "яамны", "газар": "газрын", "төв": "төвийн", "хороо": "хорооны", "алба": "албаны"}
    if last.lower() in special:
        return name[: len(name) - len(last)] + special[last.lower()]
    v = _last_vowel(last)
    back = v in BACK or v == "о" or v == "у"
    if last[-1].lower() in "аэиоөуүяеёю":
        if last[-2:].lower() in ("аа", "оо", "уу", "ээ", "өө", "үү", "ий", "ой", "уй", "ай"):
            return name + ("ны" if back else "ний")
        return name + ("гийн" if not back else "гийн")
    if last[-1].lower() == "н":
        return name + ("ы" if back else "ий")
    return name + ("ын" if back else "ийн")


def acc(name):
    """Заахын тийн ялгал: «...ХХК» → «...ХХК-ийг», «Холбоо» → «Холбоог»."""
    last = name.split()[-1] if name.split() else name
    if _is_abbr(last):
        return name + "-ийг"
    if last[-1].lower() in "аэиоөуүяеёю":
        return name + "г"
    back = _last_vowel(last) in BACK
    return name + ("ыг" if back else "ийг")


def com(name):
    """Хамтын тийн ялгал: «...ХХК» → «...ХХК-тай»."""
    last = name.split()[-1] if name.split() else name
    if _is_abbr(last):
        return name + "-тай"
    v = _last_vowel(last)
    return name + ("той" if v == "о" else "төй" if v == "ө" else "тай" if v in BACK else "тэй")


def mn_date(iso):
    """'2026-06-20' → '2026 оны 6 дугаар сарын 20'"""
    if not iso:
        return ""
    y, m, dd = iso[:10].split("-")
    m = int(m)
    return f"{y} оны {m} {MONTH_SUFFIX.get(m, 'дугаар')} сарын {int(dd)}"


def fmt_mnt(x):
    """1200000000 → '1.2 тэрбум ₮', 450000000 → '450 сая ₮'"""
    if x >= 1e9:
        return f"{x / 1e9:.1f}".rstrip("0").rstrip(".") + " тэрбум ₮"
    return f"{x / 1e6:.0f} сая ₮"


def share_word(x):
    return f"{x:g} хувь" if x is not None else ""


def share_acc(x):
    return f"{x:g} хувийг" if x is not None else ""


def share_gen(x):
    return f"{x:g} хувийн" if x is not None else ""



def addr_key(s):
    return re.sub(r"[\s,\.\-]+", "", (s or "").lower())


def fmt_share(x):
    return f"{x:.0f}%" if x is not None else ""


# ------------------------------------------------------------------ өгөгдөл
class Data:
    def __init__(self, data_dir, cfg=None):
        t = load_normalized(data_dir)
        self.persons = {r["recordId"]: r for r in t["persons"]}
        self.entities = {r["recordId"]: r for r in t["entities"]}
        self.acts = defaultdict(list)
        for a in t["activities"]:
            self.acts[a["recordId"]].append(a)
        mh = (cfg or {}).get("analysis", {}).get("min_holding_days", 0)
        # 0 хоногийн эзэмшил = бүртгэлийн техникийн давхардал (бодит өгөгдөлд хамгийн их тохиолддог)
        self.intervals = [iv for iv in build_intervals(t["relationships"])
                          if not (iv["end"] and (d(iv["end"]) - d(iv["start"])).days < mh)]
        self.kin = t["kinship"]
        self.positions = t["positions"]
        self.decl = {r["personRecordId"]: r for r in t["declarations"]}
        self.employment = defaultdict(list)      # ТАЗ-ийн анкет: горилогчийн төрийн албан дахь ажлын түүх
        for r in t.get("employment", []):
            self.employment[r["personRecordId"]].append(r)
        self.contracts = defaultdict(list)       # төрийн байгууллагын гэрээ: entityId → [гэрээ]
        for r in t.get("contracts", []):
            self.contracts[r["entityId"]].append(r)
        self.events = defaultdict(list)          # хаагдсан, бүртгэлээс хасагдсан, өөрчлөн байгуулагдсан, хориг
        for e in t.get("entity_events", []):
            self.events[e["recordId"]].append(e)
        self.has_kinship = bool(t["kinship"])
        self.has_declarations = bool(t["declarations"])
        rep = os.path.join(data_dir, "_report.json")
        self.report = json.load(open(rep, encoding="utf-8")) if os.path.exists(rep) else {}


def build_intervals(rows):
    """recordId бүрийн мэдэгдлүүдийг [эхэлсэн, дууссан) сегментүүд болгоно. Хаагдаад дахин нээгдсэн
    (нэг recordId дээр) тохиолдлыг тусдаа сегмент болгож хадгална — round-trip илрүүлэхэд хэрэгтэй."""
    by = defaultdict(list)
    for r in rows:
        by[r["recordId"]].append(r)
    out = []
    for rid, sts in by.items():
        by_date = defaultdict(list)
        for s in sts:
            by_date[s["statementDate"]].append(s)
        def is_cl(r):
            return r["recordStatus"] == "closed" or r["status"] == "Идэвхгүй"

        ordered, open_ = [], False
        for dt in sorted(by_date):
            # Нэг өдөр нээгдэж хаагдсан: нээлттэй байсан бол эхлээд хаагаад дахин нээнэ, эс бөгөөс эхлээд нээнэ
            cl = [r for r in by_date[dt] if is_cl(r)]
            op = [r for r in by_date[dt] if not is_cl(r)]
            ordered += (cl + op) if open_ else (op + cl)
            open_ = not is_cl(ordered[-1])
        cur, k = None, 0
        for s in ordered:
            closing = s["recordStatus"] == "closed" or s["status"] == "Идэвхгүй"
            share = float(s["sharePercent"]) if s["sharePercent"] else None
            if closing:
                if cur:
                    cur["end"] = s["statementDate"]
                    out.append(cur)
                    cur = None
            elif cur is None:
                k += 1
                cur = {"rid": f"{rid}~{k}", "subject": s["subject"], "party": s["interestedParty"],
                       "role": s["roleName"], "share": share, "start": s["statementDate"], "end": None}
            elif share is not None:
                cur["share"] = share
        if cur:
            out.append(cur)
    return out


def active(iv, day):
    return d(iv["start"]) <= day and (iv["end"] is None or d(iv["end"]) > day)


# ------------------------------------------------------------------ хамаарал
def relation_map(root, D, nom, cfg):
    """root-оос хүн бүр хүртэлх хамаарал: {person: (level, path)}"""
    g = defaultdict(list)
    for k in D.kin:
        a, b, r = k["personA"], k["personB"], k["relation"]
        if r == "parent_of":
            g[a].append((b, "child")); g[b].append((a, "parent"))
        else:
            g[a].append((b, r)); g[b].append((a, r))
    out = {root: ("self", [])}
    q = deque([root])
    while q:
        cur = q.popleft()
        path = out[cur][1]
        if len(path) >= 3:
            continue
        for nxt, r in g[cur]:
            if nxt in out:
                continue
            p = path + [r]
            out[nxt] = ("close" if len(p) == 1 and r in CLOSE else "indirect", p)
            q.append(nxt)
    # Баталгаажаагүй шинж: ижил эцгийн нэр + ургийн овог (ах дүү байж болзошгүй)
    me = D.persons.get(root, {})
    pat, fam = (me.get("patronymicName") or "").lower(), (me.get("familyName") or "").lower()
    need_fam = cfg["analysis"].get("kin_hint_requires_family_name", True)
    # Том популяцид эцгийн нэр + ургийн овог олонтаа давхцдаг тул шинжийг зөвхөн горилогч (эсвэл ойрын
    # хүн) нь ямар нэгэн үед оролцож байсан компанид тэр хүн мөн оролцсон үед л тооцно.
    shared = cfg["analysis"].get("kin_hint_requires_shared_company", True)
    touched = {iv["subject"] for iv in D.intervals if iv["party"] in out}
    by_party = defaultdict(set)
    for iv in D.intervals:
        by_party[iv["party"]].add(iv["subject"])
    if pat and (fam or not need_fam):
        for pid, p in D.persons.items():
            if pid in out:
                continue
            if (p.get("patronymicName") or "").lower() == pat and \
                    ((p.get("familyName") or "").lower() == fam if need_fam else True) and \
                    (not shared or by_party[pid] & touched):
                out[pid] = ("kin_hint", ["kin_hint"])
    # Бизнесийн холбоо: нэг ААН-д давхцсан хугацаанд роль эзэмшсэн хүн
    for m in [iv for iv in D.intervals if iv["party"] == root]:
        for iv in D.intervals:
            if iv["subject"] == m["subject"] and iv["party"] != root and iv["party"] in D.persons \
                    and iv["party"] not in out:
                s = max(d(m["start"]), d(iv["start"]))
                e = min(d(m["end"]) if m["end"] else nom, d(iv["end"]) if iv["end"] else nom)
                if s < e:
                    out[iv["party"]] = ("business", ["business"])
    return out


def person_label(pid, relmap, D):
    lvl, path = relmap.get(pid, ("none", []))
    ps = D.persons.get(pid, {}).get("pseudonymId", pid)
    if lvl == "self":
        return "Горилогч", lvl
    if lvl == "business":
        return f"Бизнесийн хамтрагч ({ps})", lvl
    if lvl == "kin_hint":
        return f"Ах, эгч, дүү байж болзошгүй хүн ({ps}, нотлогдоогүй)", lvl
    if lvl == "none":
        return f"Хамаарал тогтоогдоогүй хүн ({ps})", lvl
    return cap(" ".join([GEN[p] for p in path[:-1]] + [NOM[path[-1]]])), lvl


def person_label_gen(pid, relmap):
    lvl, path = relmap.get(pid, ("none", []))
    if lvl in ("close", "indirect"):
        return " ".join(GEN[p] for p in path), lvl
    if lvl == "self":
        return "горилогчийн", lvl
    if lvl == "kin_hint":
        return "ах, эгч, дүү байж болзошгүй хүний", lvl
    return "", lvl


def party_label(pid, day, relmap, D, depth=0):
    """Хувь хүн эсвэл ААН (давхар эзэмшил) — тухайн өдрийн эзэдээр нь тайлбарлана."""
    if pid in D.persons or pid.startswith("mn-person"):
        return person_label(pid, relmap, D)
    name = D.entities.get(pid, {}).get("name", pid)
    best = ("none", "")
    if depth < 3:
        for iv in D.intervals:
            if iv["subject"] == pid and iv["role"] in OWNER_ROLES and active(iv, day):
                if iv["party"] in D.persons:
                    g, lvl = person_label_gen(iv["party"], relmap)
                else:
                    g, lvl = "", party_label(iv["party"], day, relmap, D, depth + 1)[1]
                if LEVEL_RANK[lvl] > LEVEL_RANK[best[0]]:
                    best = (lvl, g)
    lvl, g = best
    return (f"{name} — {g} компани", lvl) if g else (name, lvl)


# ------------------------------------------------------------------ компани
def sector_of(acts, pos, cfg):
    if not pos:
        return 0.0, (acts[0]["name"].lower() if acts else ""), False
    direct = [c for c in pos["directCodes"].split(";") if c]
    near = [c for c in pos["nearCodes"].split(";") if c]
    regs = [c for c in pos["overseenLicenseOrgs"].split(";") if c]
    best, desc, lic = 0.0, "", False
    for a in acts:
        s = cfg["sector"]["direct"] if any(a["code"].startswith(c) for c in direct) else \
            cfg["sector"]["near"] if any(a["code"].startswith(c) for c in near) else 0.0
        if s > best:
            best, desc = s, a["name"]
        lic = lic or (a["licenseOrg"] in regs and s > 0)
    if best == 0 and acts:
        desc = acts[0]["name"]
    return best, desc.lower(), lic


def timeline(eid, nom, relmap, D, cfg):
    ivs = [iv for iv in D.intervals if iv["subject"] == eid]
    ent = D.entities[eid]
    events = [{"date": ent["foundingDate"], "kind": "founded", "text": "Улсын бүртгэлд бүртгэгдсэн"}] \
        if ent.get("foundingDate") else []
    dates = sorted({iv["start"] for iv in ivs} | {iv["end"] for iv in ivs if iv["end"]})
    transfers = []
    pre = cfg["analysis"]["pre_nomination_days"]
    for dt in dates:
        day = d(dt)
        before = date.fromordinal(day.toordinal() - 1)
        closes = [iv for iv in ivs if iv["end"] == dt and iv["role"] in OWNER_ROLES]
        opens = [iv for iv in ivs if iv["start"] == dt and iv["role"] in OWNER_ROLES]
        days_before = (nom - day).days
        flag = f"Нэр дэвшихээс {months(days_before)} өмнө" if 0 <= days_before <= pre else None
        for c in closes:
            frm, flvl = party_label(c["party"], before, relmap, D)
            if opens:
                tos = [{"label": lbl, "level": lvl, "share": o["share"]}
                       for o in opens for lbl, lvl in [party_label(o["party"], day, relmap, D)]]
                events.append({"date": dt, "kind": "transfer", "flag": flag, "fromLevel": flvl,
                               "text": f"{frm}: {share_gen(c['share'])} эзэмшлээ шилжүүлсэн" if c["share"] else f"{frm}: эзэмшлээ шилжүүлсэн", "to": tos})
                transfers.append({"date": dt, "daysBefore": days_before, "fromLevel": flvl, "fromLabel": frm,
                                  "fromParty": c["party"], "share": c["share"], "to": tos})
            else:
                events.append({"date": dt, "kind": "left", "flag": flag,
                               "text": f"{frm}: эзэмшлээс гарсан" + (f" ({share_word(c['share'])})" if c["share"] else "")})
        if not closes:
            for o in opens:
                lbl, lvl = party_label(o["party"], day, relmap, D)
                txt = f"{lbl}: {share_acc(o['share'])} эзэмшиж эхэлсэн" if o["share"] else f"{lbl}: эзэмшигч болсон"
                events.append({"date": dt, "kind": "owner", "text": txt, "level": lvl,
                               "flag": flag if lvl != "none" else None})
        for iv in ivs:
            if iv["role"] in OWNER_ROLES:
                continue
            lbl, _ = party_label(iv["party"], day, relmap, D)
            if iv["start"] == dt:
                events.append({"date": dt, "kind": "role", "text": f"{lbl}: «{iv['role']}» үүрэгт томилогдсон"})
            if iv["end"] == dt:
                events.append({"date": dt, "kind": "role", "text": f"{lbl}: «{iv['role']}» үүргээс чөлөөлөгдсөн"})
    for e in D.events.get(eid, []):
        events.append({"date": e["date"], "kind": "lifecycle", "text": e["detail"],
                       "flag": f"Нэр дэвшихээс {months((nom - d(e['date'])).days)} өмнө"
                       if e["date"] and 0 <= (nom - d(e["date"])).days <= pre else None})
    order = {"founded": 0, "owner": 1, "transfer": 1, "left": 1, "role": 2, "lifecycle": 3}
    events.sort(key=lambda e: (e["date"], order[e["kind"]]))
    owners_now = []
    for iv in ivs:
        if iv["role"] in OWNER_ROLES and active(iv, nom):
            lbl, lvl = party_label(iv["party"], nom, relmap, D)
            owners_now.append({"label": lbl, "level": lvl, "share": iv["share"], "since": iv["start"],
                               "party": iv["party"]})
    return ivs, events, transfers, owners_now


def ownership_cycles(eid, ivs, nom, relmap, D, cfg):
    """Хамаарал бүхий талын эзэмшил тасраад (гадагш гараад) дахин буцаж ирсэн мөчлөг ба
    богино хугацааны дамжуулагч эзэмшигчийг илрүүлнэ."""
    a = cfg["analysis"]
    owner = [iv for iv in ivs if iv["role"] in OWNER_ROLES]
    dates = sorted({iv["start"] for iv in owner} | {iv["end"] for iv in owner if iv["end"]})
    dates = [x for x in dates if d(x) <= nom]
    state = []
    for dt in dates:
        day = d(dt)
        rel, other = [], []
        for iv in owner:
            if active(iv, day):
                lbl, lvl = party_label(iv["party"], day, relmap, D)
                (rel if lvl in RELATED else other).append((iv, lbl, lvl))
        state.append((dt, rel, other))
    cycles = []
    i = 1
    while i < len(state):
        if state[i - 1][1] and not state[i][1]:
            j = next((k for k in range(i + 1, len(state)) if state[k][1]), None)
            if j is None:
                break
            out_d, back_d = state[i][0], state[j][0]
            gap = (d(back_d) - d(out_d)).days
            if a.get("round_trip_min_gap_days", 0) <= gap <= a["round_trip_max_days"]:
                out_parties = {x[0]["party"] for x in state[i - 1][1]}
                back = state[j][1]
                same = any(x[0]["party"] in out_parties for x in back)
                back_lvl = max((x[2] for x in back), key=lambda l: LEVEL_RANK[l])
                cycles.append({
                    "out": out_d, "back": back_d, "days": gap, "sameParty": same, "backLevel": back_lvl,
                    "from": ", ".join(x[1] for x in state[i - 1][1]),
                    "via": ", ".join(x[1] for x in state[i][2]) or "тодорхойгүй",
                    "to": ", ".join(x[1] for x in back),
                    "hint": back_lvl == "kin_hint",
                })
            i = j
        i += 1
    # дамжуулагч: хамаарал бүхий талаас авч, богино хугацаанд цааш өгсөн хамааралгүй эзэмшигч
    passes = []
    rel_closes = {iv["end"] for iv in owner if iv["end"] and
                  party_label(iv["party"], date.fromordinal(d(iv["end"]).toordinal() - 1), relmap, D)[1] in RELATED}
    for iv in owner:
        if not iv["end"] or iv["start"] not in rel_closes:
            continue
        lbl, lvl = party_label(iv["party"], d(iv["start"]), relmap, D)
        held = (d(iv["end"]) - d(iv["start"])).days
        if lvl not in RELATED and held <= a["pass_through_max_days"]:
            passes.append({"party": lbl, "start": iv["start"], "end": iv["end"], "days": held})
    return cycles, passes


def recency(days, cfg):
    if days < 0:
        return 0.0          # нэр дэвшсэний ДАРААХ үйлдэл: энэ дохионд тооцохгүй (тусад нь тэмдэглэнэ)
    for limit, v in cfg["analysis"]["recency"]:
        if days <= limit:
            return v
    return 0.0


# ------------------------------------------------------------------ горилогчийн үнэлгээ
def assess(pid, pos, D, cfg):
    A, S = cfg["analysis"], cfg["signals"]
    nom = d(pos["nominationDate"]) if pos and pos.get("nominationDate") else date.today()
    relmap = relation_map(pid, D, nom, cfg)
    family = {p for p, (lvl, _) in relmap.items() if lvl in FAMILY}
    start = date(nom.year - A["lookback_years"], nom.month, min(nom.day, 28))
    linked, changed = set(), True
    while changed:  # хүн → ААН, ААН → ААН (холдингоор дамжсан)
        changed = False
        for iv in D.intervals:
            if iv["role"] not in OWNER_ROLES or iv["subject"] in linked or iv["subject"] not in D.entities:
                continue
            if d(iv["start"]) > nom or (iv["end"] and d(iv["end"]) < start):
                continue
            if iv["party"] in family or iv["party"] in linked:
                linked.add(iv["subject"]); changed = True
    home_addr = {addr_key(D.entities[e].get("registeredAddress")): e for e in linked
                 if D.entities[e].get("registeredAddress")}
    dc = D.decl.get(pid, {})
    declared = set(filter(None, (dc.get("declaredEntities", "") + ";" + dc.get("declaredTransfers", "")).split(";")))

    sig = {k: {"strength": 0.0, "items": []} for k in SIGNAL_META}
    info = []

    def add(k, v, text, eid, hint=False):
        sig[k]["items"].append({"score": round(v, 2), "text": text, "company": eid, "hint": hint})
        sig[k]["strength"] = max(sig[k]["strength"], v)

    companies, post_nom, paths = [], [], []
    for eid in sorted(linked):
        ent = D.entities[eid]
        name = ent["name"]
        sec, sec_desc, lic = sector_of(D.acts.get(eid, []), pos, A)
        ivs, events, transfers, owners = timeline(eid, nom, relmap, D, cfg)
        cycles, passes = ownership_cycles(eid, ivs, nom, relmap, D, cfg)
        fam_owners = [o for o in owners if o["level"] in FAMILY]
        recent_out = [t for t in transfers if t["fromLevel"] in ("self", "close")
                      and 0 <= t["daysBefore"] <= A["pre_nomination_days"]]
        post_nom += [t for t in transfers if t["fromLevel"] in ("self", "close") and t["daysBefore"] < 0]

        # 1. салбар
        strength = max([A["relation_strength"][o["level"]] for o in owners] + [0.0])
        if strength == 0 and recent_out:
            strength = 0.3
        s_e = sec * strength
        if s_e > 0:
            who = "; ".join(f"{low1(o['label'].split(' — ')[0])}" + (f" — {share_word(o['share'])}" if o["share"] else "")
                            for o in owners if o["level"] != "none") or "саяхныг хүртэл горилогч өөрөө"
            txt = (f"{gen(name)} үйл ажиллагаа ({sec_desc}) нь {gen(pos['plainSector'])} салбарыг хариуцах энэ албан "
                   f"тушаалын чиг үүрэгтэй {'шууд' if sec >= 1 else 'шууд бусаар'} давхцаж байна. Одоогийн эзэмшигч: {who}.")
            if lic:
                txt += " Компанийн тусгай зөвшөөрлийг энэ албан тушаалын хяналтад байдаг байгууллага олгосон."
            add("sector_overlap", s_e, txt, eid, hint=all(o["level"] == "kin_hint" for o in owners if o["level"] != "none"))
        elif pos and sec == 0:
            info.append(f"{gen(name)} үйл ажиллагаа ({sec_desc or 'бүртгэлгүй'}) энэ албан тушаалын салбартай давхцахгүй.")

        # 2. томилгооны өмнөх шилжүүлэг
        for t in transfers:
            if t["fromLevel"] not in ("self", "close"):
                continue
            rec = max(A["recipient_weight"][x["level"]] for x in t["to"])
            v = recency(t["daysBefore"], cfg) * rec
            if v <= 0:
                continue
            tos = "; ".join(f"{low1(x['label'])}" + (f" — {share_word(x['share'])}" if x["share"] else "") for x in t["to"])
            who = "Горилогч" if t["fromLevel"] == "self" else cap(t["fromLabel"])
            add("pre_nomination_transfer", v,
                f"{who} {mn_date(t['date'])}-нд, өөрөөр хэлбэл нэр дэвшихээс {months(t['daysBefore'])} өмнө "
                f"{gen(name)} {share_acc(t['share']) or 'эзэмшлийг'} шилжүүлсэн. Хүлээн авагч: {tos}.", eid,
                hint=all(x["level"] == "kin_hint" for x in t["to"]))

        # 3. round-trip ба дамжуулагч
        for c in cycles:
            v = 1.0 if c["sameParty"] else (0.7 if c["hint"] else 0.9)
            tail = " Эзэмшлийг анхны эзэмшигч эргүүлэн авсан." if c["sameParty"] else ""
            add("round_trip", v,
                f"{name}: {low1(c['from'])} → {low1(c['via'])} ({mn_date(c['out'])}) → {low1(c['to'])} ({mn_date(c['back'])}). "
                f"Түр эзэмшлийн хугацаа {c['days']} хоног.{tail}", eid, hint=c["hint"])
        for p in passes:
            add("round_trip", 0.5 if not cycles else sig["round_trip"]["strength"],
                f"{name}: {low1(p['party'])} эзэмшлийг ердөө {p['days']} хоног ({mn_date(p['start'])} – "
                f"{mn_date(p['end'])}) хадгалаад дараагийн эзэмшигчид шилжүүлсэн. Нэрлэсэн (түр) эзэмшигч байж болзошгүй.", eid)

        # 4. мэдүүлгийн зөрүү
        if D.has_declarations:
            held = bool(fam_owners) or bool(recent_out)
            if held and eid not in declared:
                only_hint = fam_owners and all(o["level"] == "kin_hint" for o in fam_owners) and not recent_out
                who = fam_owners[0]["label"] if fam_owners else "горилогч (сүүлийн 2 жилд эзэмшиж байсан)"
                add("declaration_gap", 0.6 if only_hint else 1.0,
                    f"{acc(name)} хөрөнгө, орлогын мэдүүлэгт (ХОМ) тусгаагүй байна. Эзэмшигч: {low1(who)}.", eid, hint=only_hint)
            elif eid in declared and sec >= 1 and fam_owners and dc.get("conclusion") == "Зөрчилгүй":
                add("declaration_gap", 0.5,
                    f"{acc(name)} мэдүүлэгт тусгасан боловч салбартай давхцалтай уг компанийг хамаарал бүхий этгээд "
                    f"одоо ч эзэмшиж байхад мэдүүлгийн дүгнэлт «Зөрчилгүй» гэж гарсан.", eid)
            elif fam_owners:
                info.append(f"{acc(name)} {low1(fam_owners[0]['label'])} эзэмшдэг бөгөөд мэдүүлэгт тусгасан.")

        # 5. шинэ ААН
        if ent.get("foundingDate"):
            fd = (nom - d(ent["foundingDate"])).days
            if 0 <= fd <= A["new_entity_days"] and fam_owners:
                add("new_entity", 0.6, f"{name} нэр дэвшихээс {months(fd)} өмнө байгуулагдсан бөгөөд "
                                       f"{low1(fam_owners[0]['label'])} эзэмшдэг.", eid)

        # 7. Ашиг сонирхлын зөрчлийн зам: горилогч → (гэр бүл) → компани → албан тушаалын байгууллагын гэрээ
        if pos:
            agencies = {pos["organization"]} | {x for x in pos["overseenLicenseOrgs"].split(";") if x}
            c_from = date(nom.year - A.get("contract_lookback_years", 3), nom.month, min(nom.day, 28))
            holders = [o for o in owners if o["level"] in FAMILY] + \
                      [{"label": "Горилогч", "level": "self", "party": pid, "share": t["share"]} for t in recent_out
                       if t["fromLevel"] == "self" and not any(o["level"] == "self" for o in owners)]
            for k in D.contracts.get(eid, []):
                if k["agency"] not in agencies or not k.get("date") or not (c_from <= d(k["date"]) <= nom):
                    continue
                for o in holders:
                    rel = A.get("conflict_relation", {}).get(o["level"], 0.0)
                    if rel <= 0:
                        continue
                    base = 1.0 if k["agency"] == pos["organization"] else 0.7
                    rec = 1.0 if (nom - d(k["date"])).days <= 365 else 0.7
                    chain = ["Горилогч"] + [NOM[r] for r in relmap.get(o["party"], ("", []))[1] if r in NOM]
                    if o["level"] == "kin_hint":
                        chain.append("ах, эгч, дүү (нотлогдоогүй)")
                    if not o["party"].startswith("mn-person") and o["party"] in D.entities:
                        chain.append(o["label"].split(" — ")[0])
                    chain += [name, k["agency"]]
                    amt = float(k["amountMNT"] or 0)
                    paths.append({"chain": chain, "company": eid, "agency": k["agency"], "amount": amt,
                                  "date": k["date"], "title": k.get("title", "")})
                    add("conflict_path", base * rel * rec,
                        f"{' → '.join(chain)}. {mn_date(k['date'])}-нд {fmt_mnt(amt)}-ийн гэрээ"
                        f"{' («' + k['title'] + '»)' if k.get('title') else ''}. Горилогч томилогдвол энэ байгууллагын "
                        f"шийдвэрт оролцох тул ашиг сонирхлын зөрчил үүсэх эрсдэлтэй.", eid, hint=o["level"] == "kin_hint")
                    break

        # 6. OpenData-гийн шууд бус холбоос
        for o in owners:
            if o["level"] == "kin_hint":
                add("opendata_hint", 0.5, f"{gen(name)} одоогийн эзэмшигч горилогчтой ижил эцгийн нэр, ургийн овогтой "
                                          f"тул ах, эгч, дүү байж болзошгүй. Ураг төрлийн бүртгэлээр нотлогдоогүй.", eid, hint=True)
        for iv in ivs:
            p = iv["party"]
            if p in D.entities and p != eid and p not in linked:
                k = addr_key(D.entities[p].get("registeredAddress"))
                if k and k in home_addr:
                    add("opendata_hint", 0.5, f"{acc(name)} түр эзэмшиж байсан {D.entities[p]['name']} нь "
                                              f"{com(D.entities[home_addr[k]]['name'])} ижил хаягт бүртгэлтэй. "
                                              f"Холбоо нотлогдоогүй.", eid, hint=True)

        for e in events:
            for c in cycles:
                if e["date"] in (c["out"], c["back"]):
                    e["cycle"] = True
        lanes = {}
        for iv in ivs:          # Gantt графикт: эзэмшигч бүрийн [эхэлсэн, дууссан) хугацаа
            if iv["role"] not in OWNER_ROLES:
                continue
            lbl, lvl = party_label(iv["party"], d(iv["start"]), relmap, D)
            ln = lanes.setdefault(iv["party"], {"label": lbl, "level": lvl, "segments": []})
            ln["segments"].append({"start": iv["start"], "end": iv["end"], "share": iv["share"]})
        companies.append({"id": eid, "name": name, "type": ent.get("entityTypeDetails", ""),
                          "lanes": sorted(lanes.values(), key=lambda l: min(s["start"] for s in l["segments"])),
                          "contracts": [{"agency": k["agency"], "amount": float(k["amountMNT"] or 0), "date": k["date"],
                                         "title": k.get("title", "")} for k in D.contracts.get(eid, [])
                                        if pos and k["agency"] in ({pos["organization"]} | set(pos["overseenLicenseOrgs"].split(";")))],
                          "activity": "; ".join(f"{a['code']} {a['name']}" for a in D.acts.get(eid, [])),
                          "sector": "Шууд давхцалтай" if sec >= 1 else "Ойролцоо салбар" if sec > 0 else "Давхцалгүй",
                          "founded": ent.get("foundingDate", ""), "address": ent.get("registeredAddress", ""),
                          "events": events, "ownersNow": [{k: v for k, v in o.items() if k != "party"} for o in owners],
                          "declared": eid in declared, "cycles": cycles, "passThrough": passes})

    for e in D.events.get(pid, []):
        info.append(f"{mn_date(e['date'])}: {e['detail']} (горилогчийн нэр дээр бүртгэлтэй).")
    for t in post_nom:
        info.append(f"{mn_date(t['date'])}: нэр дэвшсэний дараа эзэмшил шилжсэн ({low1(t['fromLabel'])}). "
                    f"Үнэлгээний хугацаанаас гадуур тул тооцоогүй.")

    # 8. Төрийн албатай давхардсан хугацаа (ТАЗ-ийн анкетын ажлын түүх × улсын бүртгэлийн эзэмшил, удирдлага)
    if pos:
        since = date(nom.year - A.get("role_overlap_years", 10), nom.month, min(nom.day, 28))
        for job in D.employment.get(pid, []):
            js = d(job["startDate"])
            je = d(job["endDate"]) if job.get("endDate") else nom
            for iv in D.intervals:
                if iv["party"] != pid or iv["subject"] not in D.entities or                         (iv["role"] not in OWNER_ROLES and iv["role"] not in EXEC_ROLES):
                    continue
                a = max(js, d(iv["start"]), since)
                b = min(je, d(iv["end"]) if iv["end"] else nom, nom)
                if (b - a).days < A.get("role_overlap_min_days", 28):
                    continue
                sec, sec_desc, _ = sector_of(D.acts.get(iv["subject"], []), pos, A)
                if sec <= 0:
                    continue
                cname = D.entities[iv["subject"]]["name"]
                role = "хувьцаа эзэмшигч" if iv["role"] in OWNER_ROLES else "удирдах албан тушаалтан"
                add("role_overlap", sec,
                    f"Горилогч {gen(job['organization'])} {job.get('title') or 'албан хаагч'} байхдаа {mn_date(a.isoformat())} – "
                    f"{mn_date(b.isoformat())} хооронд ({months((b - a).days)}) {gen(cname)} {role} байсан. Компанийн үйл "
                    f"ажиллагаа ({sec_desc}) энэ албан тушаалын чиг үүрэгтэй {'шууд' if sec >= 1 else 'шууд бусаар'} холбоотой.",
                    iv["subject"])

    signals = []
    for k, (title, question) in SIGNAL_META.items():
        s = sig[k]
        if s["strength"] < S["trigger"]:
            continue
        items = sorted(s["items"], key=lambda x: -x["score"])
        hints = [x["hint"] for x in items]
        signals.append({"key": k, "title": title, "question": question, "strength": round(s["strength"], 2),
                        "severity": "Нягтлах шаардлагатай" if s["strength"] >= S["check_required"] else "Анхаарах",
                        "basis": "Нотлогдоогүй таамаг" if all(hints) else "Хэсэгчлэн нотлогдсон" if any(hints) else "Бүртгэлээр нотлогдсон",
                        "recommendation": RECOMMEND[k],
                        "items": [{"text": x["text"], "company": x["company"], "hint": x["hint"]} for x in items]})
    signals.sort(key=lambda s: (-s["strength"], list(SIGNAL_META).index(s["key"])))
    pr = sum(S["priority_weights"][s["key"]] * s["strength"] for s in signals)
    breakdown = [{"key": k, "title": SIGNAL_META[k][0], "weight": round(100 * w),
                  "strength": round(next((x["strength"] for x in signals if x["key"] == k), 0.0), 2),
                  "points": round(100 * w * next((x["strength"] for x in signals if x["key"] == k), 0.0), 1)}
                 for k, w in S["priority_weights"].items()]
    priority = next(lbl for lim, lbl in S["priority_bands"] if pr >= lim)
    n = sum(1 for s in signals if s["severity"] == "Нягтлах шаардлагатай")
    headline = (f"Нягтлах {len(signals)} асуудал" if signals else "Онцгой зөрчил ажиглагдаагүй")

    missing = []
    if not D.has_kinship:
        missing.append("Ураг төрлийн бүртгэл ашиглах боломжгүй байна. Ойрын хамаарлыг зөвхөн нотлогдоогүй шинжээр "
                       "(эцгийн нэр, ургийн овог, хаяг) тэмдэглэв.")
    elif not any(l in ("close", "indirect") for l, _ in relmap.values()):
        missing.append("Ураг төрлийн бүртгэлээс энэ хүний гэр бүлийн мэдээлэл олдсонгүй. Энэ нь гэр бүлийн гишүүн "
                       "байхгүй гэсэн үг биш.")
    if not dc:
        missing.append("Хөрөнгө, орлогын мэдүүлэг (ХОМ) олдсонгүй. Тиймээс мэдүүлэг ба бүртгэлийн зөрүүг тооцоогүй.")
    if not pos:
        missing.append("Албан тушаалын хариуцах салбарын мэдээлэл олдсонгүй. Тиймээс салбартай давхцлыг тооцоогүй.")
    if not linked:
        missing.append("Улсын бүртгэлээс энэ хүнтэй холбогдох компани, байгууллага олдсонгүй.")

    summary = [s["items"][0]["text"] for s in signals[:2]] or \
              ["Холбогдох компаниуд энэ албан тушаалын салбартай давхцахгүй бөгөөд сүүлийн 2 жилд эзэмшил шилжээгүй. "
               "Онцгой зөрчил ажиглагдаагүй."]
    people = [{"label": person_label(p, relmap, D)[0], "level": LEVEL_MN[l], "levelKey": l,
               "pseudonymId": D.persons[p]["pseudonymId"]}
              for p, (l, _) in relmap.items() if p != pid and p in D.persons]
    return {"headline": headline, "signalCount": len(signals), "checkRequiredCount": n, "priority": priority,
            "nominationDate": nom.isoformat(),
            "conflictPaths": paths,
            "nextSteps": [s["recommendation"] for s in signals] or
                         ["Нэмэлт нягталгаа шаардлагагүй. Ердийн журмаар томилгоог үргэлжлүүлнэ."],
            "signals": signals, "summary": summary, "notes": info, "missingData": missing,
            "companies": sorted(companies, key=lambda c: c["name"]), "people": people,
            "declaration": {"date": dc.get("statementDate"), "conclusion": dc.get("conclusion")} if dc else None,
            "_priorityScore": round(pr, 3),
            # Эрсдэлийн индекс (0–100%): шинжээчийн жингийн нийлбэр. Зөрчлийн магадлал БИШ; калибровк хийгдээгүй.
            "riskIndex": round(sum(r["points"] for r in breakdown), 1),
            "riskBreakdown": breakdown,
            "riskIndexNote": "Эрсдэлийн индекс нь илэрсэн зүйлсийн жинлэсэн нийлбэр. Зөрчил, авлигын магадлал биш; "
                             "бодит хэргээр калибровк хийгдээгүй. Зөвхөн шинжээчийн хяналтын дарааллыг тогтооход ашиглана."}


def run(data_dir, candidates_path, cfg):
    D = Data(data_dir, cfg)
    rows = read_candidates(candidates_path)
    persons = list(D.persons.values())
    out = []
    for i, row in enumerate(rows, 1):
        pos = position_for(row, D.positions)
        res = resolve(row, persons, cfg)
        best = res["best"]
        ok = res["status"] in ("linked", "review")
        item = {"id": f"cand-{i}", "label": f"Горилогч {i}", "positionId": pos["positionId"] if pos else None,
                "positionName": row["positionName"], "organization": row["organization"],
                "masked": {"surname": row["surname"], "name": row["name"], "register": row["register"]},
                "applicationStatus": row.get("status", ""),
                "match": {"status": res["status"], "statusText": STATUS_MN[res["status"]],
                          "confidence": best["confidence"] if best else (res["candidates"][0]["confidence"] if res["candidates"] else 0),
                          "pseudonymId": best["pseudonymId"] if ok else None,
                          "criteria": best["criteria"] if best else (res["candidates"][0]["criteria"] if res["candidates"] else []),
                          "others": max(0, len(res["candidates"]) - 1),
                          "needsConfirmation": ok}}
        if ok:
            item.update(assess(best["personRecordId"], pos, D, cfg))
        else:
            item.update({"headline": "Үнэлгээ хийгээгүй", "signalCount": 0, "checkRequiredCount": 0, "riskIndex": None,
                         "priority": "—", "signals": [], "notes": [], "companies": [], "people": [],
                         "missingData": [], "declaration": None,
                         "summary": ["Улсын бүртгэлээс энэ хүнтэй найдвартай тохирох бичлэг олдсонгүй. Зөвхөн нэрийн "
                                     "тохирол хангалтгүй тул буруу хүнийг сэжиглэхгүйн үүднээс үнэлгээ хийгээгүй."]})
        out.append(item)
    cfg_hash = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12]
    # Бүх компани, хүн туршилтын (SYN) бол synthetic=True. Бодит өгөгдөлд нээлттэй горим автоматаар унтарна.
    synthetic = all(e.get("name", "").startswith("SYN") or e["recordId"].startswith("mn-le-SYN") for e in D.entities.values()) and         all(p["recordId"].startswith("mn-person-SYN") or p["recordId"].startswith("mn-person-N") for p in D.persons.values())
    return {"generatedAt": datetime.now().isoformat(timespec="seconds"), "configVersion": cfg_hash,
            "synthetic": synthetic,
            "source": os.path.basename(candidates_path), "positions": D.positions, "candidates": out,
            "dataReport": {"counts": D.report.get("counts", {}), "warnings": D.report.get("warnings", [])},
            "ethics": "Энэхүү мэдээлэл нь хэнийг ч буруутгах, зөрчил тогтоох үндэслэл болохгүй. Нээлттэй өгөгдөлд "
                      "тулгуурласан урьдчилсан дүн шинжилгээ бөгөөд эрх бүхий байгууллагын хяналтын ажлыг эрэмбэлэхэд "
                      "зориулагдсан. Эцсийн дүгнэлтийг горилогчийн тайлбарыг сонссоны дараа эрх бүхий албан тушаалтан гаргана."}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(HERE, "data", "normalized"))
    ap.add_argument("--candidates", default=os.path.join(HERE, "data", "candidates.csv"))
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--config", default=None)
    a = ap.parse_args()
    cfg = load_config(a.config)
    payload = run(a.data, a.candidates, cfg)
    show = (cfg.get("display") or {}).get("positions")
    if show:   # вэбэд харуулах жишээ албан тушаал (тест, eval бүх өгөгдлөөр ажилладаг)
        payload["candidates"] = [c for c in payload["candidates"] if c["positionId"] in show]
        payload["positions"] = [p for p in payload["positions"] if p["positionId"] in show]
        for i, c in enumerate(payload["candidates"], 1):
            c["label"] = f"Горилогч {i}"
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "results.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    for c in payload["candidates"]:
        print(f"{c['label']} [{c['positionId']}]: {c['masked']['surname']} {c['masked']['name']} | "
              f"{c['match']['status']} ({c['match']['confidence']:.3f}) | {c['headline']} | дараалал: {c['priority']}")
        for s in c["signals"]:
            print(f"   · {s['severity']}: {s['title']} ({s['basis']})")
    return payload


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows консол
    main()
