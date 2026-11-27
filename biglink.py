"""
Том OpenData файлуудтай ажиллах холболтын зангилаа (Entity Resolution & Multi-Signal Linkage).

  python biglink.py inspect <opendata_хавтас>              # толгой мөр, баганын таарц, утгын ХЭЛБЭР (өгөгдөл биш)
  python biglink.py index   <opendata_хавтас> --db idx.sqlite  # relationships/interests-ийг нэг удаа индекслэх (заавал биш)
  python biglink.py link    <opendata_хавтас> --candidates data/candidates.csv [--db idx.sqlite]
                            [--extra data/raw] [--out data/linked] [--mem]

Санах ойд бүх файлыг ачаалахгүй. Мөр мөрөөр (streaming) уншиж, зөвхөн горилогчтой холбогдох ID-уудын
жижиг олонлогийг санах ойд барина.

  ТАЗ жагсаалт (далдалсан)
     │  mask_key: ('ба',4) ('ху',5)     reg_key: ('цв','0502')
     ▼
  [1] BLOCKING ── persons.csv ──(регистр: 2 үсэг+сүүлийн 4)──┐
                 person_names.csv ──(овог: 2 үсэг+урт; кирилл/латин галиг)──┤→ блок дахь хүмүүс (жижиг)
                                                                          ▼
  [2] НОТОЛГООНЫ ОНОО  нэр/овог (хувилбар бүрээр) × регистр × төрсөн өдөр → posterior, Өндөр/Дунд/Бага
                                                                          ▼
  [3] ХАМААТАН (шинж) ── person_names.csv: ижил эцгийн нэр + ургийн овог ──→ S0 = холбогдсон + шинж
                                                                          ▼
  [4] ӨМЧЛӨЛИЙН ӨРГӨТГӨЛ ── relationships.csv (доош: эзэмшдэг ААН, холдинг; дээш: тэдгээрийн эзэд) ── 3–5 давталт
       (эсвэл --db индексээр SELECT)       interests.csv ── төрөл, хувь, эхэлсэн/дууссан огноо
                                                                          ▼
  [5] КОНТЕКСТ ── entities, activities, addresses(+address_places, soum_district), properties,
                  closures, deregistrations, reorganisations, bans  (зөвхөн цуглуулсан ID-уудаар шүүнэ)
                                                                          ▼
  [6] data/linked/*.csv (хэвшүүлсэн жижиг дэд олонлог) + linkage_nodes.jsonl → engine.py (дохио)

Контекст (салбар, хаяг, үл хөдлөх) нь шинжээчид ҮЗҮҮЛЭХ нотолгоо. Хүний ТАНИЛТЫН магадлалд анхдагчаар
ОРУУЛАХГҮЙ: "уул уурхайн компанитай тул энэ хүн мөн" гэж холбоод дараа нь "уул уурхайн компанитай" гэж
дохио өгвөл тойрог үндэслэл (circular reasoning) болно.
"""
import argparse
import csv
import io
import json
import os
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict

import loader
from matching import load_config
from translit import mask_key, reg_key, script_of, variant

HERE = os.path.dirname(os.path.abspath(__file__))
csv.field_size_limit(2 ** 31 - 1)

# ------------------------------------------------------------------ файлын бүтэц (alias)
A = {
    "id": ["recordid", "id", "personid", "entityid", "personrecordid", "entityrecordid"],
    "statementId": ["statementid"],
    "statementDate": ["statementdate", "date", "decisiondate", "bandate", "registereddate", "огноо"],
    "recordStatus": ["recordstatus"],
    "identifier": ["identifiermasked", "identifier", "identifierid", "регистр", "registercode", "maskedregister"],
    "birthDate": ["birthdate", "dateofbirth", "төрсөнограо", "төрсөногноо"],
    "nationality": ["nationality", "nationalitycode", "иргэншил"],
    "givenName": ["givenname", "firstname", "нэр"],
    "patronymicName": ["patronymicname", "patronymic", "эцгийннэр", "овог"],
    "familyName": ["familyname", "ургийновог", "clan"],
    "fullName": ["fullname"],
    "nameType": ["nametype", "type"],
    "script": ["script", "language", "lang"],
    "name": ["name", "entityname", "нэр"],
    "entityType": ["entitytypedetails", "entitytype", "companytypename"],
    "registerNumber": ["registernumber", "regno"],
    "foundingDate": ["foundingdate", "registrationdate"],
    "dissolutionDate": ["dissolutiondate"],
    "address": ["registeredaddress", "address", "fulladdress", "хаяг"],
    "status": ["status", "төлөв"],
    "subject": ["subject", "subjectid", "subjectrecordid", "entityid"],
    "party": ["interestedparty", "interestedpartyid", "interestedpartyrecordid", "partyid", "ownerid"],
    "role": ["rolename", "role", "interesttype", "type"],
    "share": ["sharepercent", "share", "shareexact", "exact"],
    "relId": ["relationshipid", "relationshiprecordid", "recordid", "statementid"],
    "startDate": ["startdate", "bandate", "эхэлсэногноо"],
    "endDate": ["enddate", "canceldate", "дууссаногноо"],
    "code": ["code", "activitycode", "isic"],
    "licenseOrg": ["licenseorg"],
    "licenseNumber": ["licensenumber"],
    "ownerId": ["ownerid", "recordid", "entityid", "personid", "interestedparty"],
    "placeId": ["placeid", "addressplaceid", "khorooid"],
    "soumId": ["soumdistrictid", "soumid", "districtid"],
    "aimag": ["aimagcity", "aimag", "province", "аймаг"],
    "detail": ["reason", "banreason", "typename", "type", "reorganisationtype", "name", "шалтгаан"],
    "other": ["successorid", "newentityid", "relatedentityid", "successorname"],
    "propertyType": ["propertytype", "type"],
}
FILES = {
    "persons": ["id", "statementDate", "identifier", "birthDate", "nationality", "givenName", "patronymicName",
                "familyName", "fullName"],
    "person_names": ["id", "nameType", "script", "givenName", "patronymicName", "familyName", "fullName"],
    "entities": ["id", "statementDate", "name", "entityType", "registerNumber", "foundingDate", "dissolutionDate",
                 "address", "status"],
    "relationships": ["id", "statementId", "statementDate", "recordStatus", "subject", "party", "role", "share", "status"],
    "interests": ["relId", "role", "share", "startDate", "endDate"],
    "activities": ["id", "code", "name", "licenseOrg", "licenseNumber", "startDate", "endDate", "status"],
    "addresses": ["ownerId", "address", "placeId", "soumId"],
    "address_places": ["placeId", "name", "soumId"],
    "soum_district": ["soumId", "name", "aimag"],
    "properties": ["id", "ownerId", "propertyType", "placeId", "soumId", "startDate", "endDate"],
    "closures": ["id", "statementDate", "detail"],
    "deregistrations": ["id", "statementDate", "detail"],
    "reorganisations": ["id", "statementDate", "detail", "other"],
    "bans": ["id", "startDate", "endDate", "detail"],
}
REQUIRED = {"persons": ["id"], "person_names": ["id"], "relationships": ["subject", "party"], "interests": ["relId"],
            "entities": ["id"], "activities": ["id", "code"]}
EVENT_MN = {"closures": "Үйл ажиллагаа зогссон / хаагдсан", "deregistrations": "Бүртгэлээс хасагдсан",
            "reorganisations": "Өөрчлөн байгуулагдсан", "bans": "Хориг / хязгаарлалт"}


def k(s):
    return loader.key(s)


class Source:
    """Нэг логик файлын байршил ба баганын таарц."""

    def __init__(self, name, path, header, colmap, delim):
        self.name, self.path, self.header, self.colmap, self.delim = name, path, header, colmap, delim
        self.idx = {c: header.index(src) for c, src in colmap.items()}

    def rows(self, cols, stats=None):
        """Сонгосон багануудын tuple-ийг мөр мөрөөр буцаана (санах ойд нэг мөр л байна)."""
        ix = [self.idx.get(c) for c in cols]
        t0, n = time.time(), 0
        with open(self.path, encoding="utf-8-sig", errors="replace", newline="") as f:
            r = csv.reader(f, delimiter=self.delim)
            next(r, None)
            for row in r:
                n += 1
                yield tuple((row[i] if i is not None and i < len(row) else "") for i in ix)
        if stats is not None:
            s = stats.setdefault(self.name, {"passes": 0, "rows": 0, "sec": 0.0})
            s["passes"] += 1; s["rows"] += n; s["sec"] += round(time.time() - t0, 2)


def open_sources(d, mapping=None):
    mapping = mapping or {}
    files = {os.path.splitext(f)[0]: os.path.join(d, f) for f in os.listdir(d)
             if f.lower().endswith((".csv", ".tsv", ".txt"))}
    out = {}
    for name, cols in FILES.items():
        fname = (mapping.get("files") or {}).get(name)
        path = os.path.join(d, fname) if fname else next((p for st, p in files.items() if k(st) == k(name)), None)
        if not path or not os.path.exists(path):
            continue
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
            sample = f.read(8192)
        try:
            delim = csv.Sniffer().sniff(sample.split("\n", 1)[0], delimiters=",;\t|").delimiter
        except csv.Error:
            delim = ","
        header = next(csv.reader(io.StringIO(sample), delimiter=delim))
        by = {k(h): h for h in header}
        manual = (mapping.get("columns") or {}).get(name, {})
        colmap = {}
        for c in cols:
            if c in manual and manual[c] in header:
                colmap[c] = manual[c]
                continue
            for al in [c.lower()] + A.get(c, []):
                if k(al) in by and by[k(al)] not in colmap.values():
                    colmap[c] = by[k(al)]
                    break
        out[name] = Source(name, path, header, colmap, delim)
    return out


# ------------------------------------------------------------------ inspect (хувийн мэдээлэл харуулахгүй)
def shape(v):
    v = re.sub(r"[а-яөүёА-ЯӨҮЁ]", lambda m: "А" if m[0].isupper() else "а", v)
    v = re.sub(r"[a-zA-Z]", lambda m: "A" if m[0].isupper() else "a", v)
    v = re.sub(r"\d", "9", v)
    v = re.sub(r"[᠀-᢯]", "ᠮ", v)
    return v[:24] + ("…" if len(v) > 24 else "")


def inspect(d, mapping=None):
    srcs = open_sources(d, mapping)
    known = {os.path.basename(s.path) for s in srcs.values()}
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        if not f.lower().endswith((".csv", ".tsv", ".txt")):
            continue
        size = os.path.getsize(p)
        src = next((s for s in srcs.values() if os.path.basename(s.path) == f), None)
        print(f"\n■ {f}  ({size / 1e6:.1f} MB)  → {src.name if src else 'ТАНИГДААГҮЙ'}")
        if not src:
            continue
        print("  Багана:", ", ".join(src.header))
        miss = [c for c in REQUIRED.get(src.name, []) if c not in src.colmap]
        print("  Таарц:", ", ".join(f"{c}←{v}" for c, v in src.colmap.items()) or "—")
        if miss:
            print("  ✖ Заавал байх багана олдсонгүй:", ", ".join(miss), "(bigdata_mapping.json-д заана уу)")
        nbytes, n = 0, 0
        with open(p, encoding="utf-8-sig", errors="replace", newline="") as fh:
            r = csv.reader(fh, delimiter=src.delim)
            next(r, None)
            for row in r:
                n += 1
                nbytes += sum(len(x) for x in row) + len(row)
                if n <= 3:
                    print("  Хэлбэр:", " | ".join(shape(x) for x in row))
                if n >= 2000:
                    break
        if n:
            print(f"  ≈ {int(size / (nbytes / n)):,} мөр (эхний {n} мөрөөр тооцов)")
    unknown = [f for f in os.listdir(d) if f.lower().endswith(".csv") and f not in known]
    if unknown:
        print("\nТанигдаагүй файлууд:", ", ".join(unknown))


# ------------------------------------------------------------------ relationships эх үүсвэр
REL_COLS = ["id", "statementId", "statementDate", "recordStatus", "subject", "party", "role", "share", "status"]
INT_COLS = ["relId", "role", "share", "startDate", "endDate"]


class StreamRels:
    def __init__(self, srcs, stats):
        self.rel, self.int, self.stats = srcs.get("relationships"), srcs.get("interests"), stats

    def find(self, party_in, subject_in):
        if not (party_in or subject_in):
            return []
        i_sub, i_par = REL_COLS.index("subject"), REL_COLS.index("party")
        return [r for r in self.rel.rows(REL_COLS, self.stats) if r[i_par] in party_in or r[i_sub] in subject_in]

    def interests(self, rel_ids):
        if not self.int or not rel_ids:
            return []
        return [r for r in self.int.rows(INT_COLS, self.stats) if r[0] in rel_ids]


class IndexedRels:
    def __init__(self, db, stats):
        self.c = sqlite3.connect(db)
        self.stats = stats
        self.has_int = self.c.execute("SELECT count(*) FROM sqlite_master WHERE name='interests'").fetchone()[0] > 0

    def _q(self, sql, ids):
        ids = list(ids)
        out = []
        for i in range(0, len(ids), 900):
            chunk = ids[i:i + 900]
            out += self.c.execute(sql.format(",".join("?" * len(chunk))), chunk).fetchall()
        return out

    def find(self, party_in, subject_in):
        t0 = time.time()
        cols = ",".join(f'"{c}"' for c in REL_COLS)
        rows = set(self._q(f"SELECT {cols} FROM rel WHERE party IN ({{}})", party_in))
        rows |= set(self._q(f"SELECT {cols} FROM rel WHERE subject IN ({{}})", subject_in))
        s = self.stats.setdefault("relationships(index)", {"passes": 0, "rows": 0, "sec": 0.0})
        s["passes"] += 1; s["rows"] += len(rows); s["sec"] += round(time.time() - t0, 3)
        return list(rows)

    def interests(self, rel_ids):
        if not self.has_int:
            return []
        cols = ",".join(f'"{c}"' for c in INT_COLS)
        return self._q(f"SELECT {cols} FROM interests WHERE relId IN ({{}})", rel_ids)


def build_index(d, db, mapping=None, batch=50_000):
    srcs = open_sources(d, mapping)
    if os.path.exists(db):
        os.remove(db)
    c = sqlite3.connect(db)
    c.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA temp_store=MEMORY;")
    stats = {}
    for name, cols, table in (("relationships", REL_COLS, "rel"), ("interests", INT_COLS, "interests")):
        if name not in srcs:
            continue
        c.execute(f"CREATE TABLE {table} ({','.join(f'{q!r} TEXT' for q in cols)})".replace("'", '"'))
        buf = []
        for r in srcs[name].rows(cols, stats):
            buf.append(r)
            if len(buf) >= batch:
                c.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(cols))})", buf); buf.clear()
        if buf:
            c.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(cols))})", buf)
    c.executescript("CREATE INDEX IF NOT EXISTS i_party ON rel(party); CREATE INDEX IF NOT EXISTS i_subject ON rel(subject);")
    if "interests" in srcs:
        c.execute("CREATE INDEX i_rel ON interests(relId)")
    c.commit()
    c.close()
    return stats


# ------------------------------------------------------------------ [1]+[2] blocking ба оноо
def cand_keys(cands):
    by_name, by_reg = defaultdict(list), defaultdict(list)
    for i, c in enumerate(cands):
        by_name[mask_key(c["surname"])].append(i)
        rk = reg_key(c["register"])
        if rk and len(rk[1]) == 4:
            by_reg[rk].append(i)
    return by_name, by_reg


def person_variants(rows):
    """Нэрийн мөрүүд → {'patronymicName': [variant...], 'givenName': [...], 'familyName': [...], 'primary': {...}}"""
    out = {"patronymicName": [], "givenName": [], "familyName": [], "scripts": set(), "primary": {}}
    for nt, sc, given, patr, fam, full in rows:
        for f, v in (("givenName", given), ("patronymicName", patr), ("familyName", fam)):
            if v:
                out[f].append({**variant(v), "raw": v})
                out["scripts"].add(script_of(v))
        # хамгийн тохиромжтой үндсэн нэр: кирилл, хууль ёсны
        if script_of(given or patr) == "cyrl" and (not out["primary"] or (nt or "").lower() in ("legal", "individual", "")):
            out["primary"] = {"givenName": given, "patronymicName": patr, "familyName": fam}
    if not out["primary"] and rows:
        _, _, g, p, f, _ = rows[0]
        out["primary"] = {"givenName": g, "patronymicName": p, "familyName": f}
    return out


def field_lr(mask, variants, label, lr, cfg_b):
    """Маскыг нэрийн хувилбаруудтай харьцуулна. Буцаах (lr, хасагдсан эсэх, тайлбар)."""
    pre, ln = mask_key(mask)
    usable = [v for v in variants if v["prefixes"]]
    if not usable:
        skipped = [v["script"] for v in variants if v["script"] == "mong"]
        note = f"{label}: харьцуулах кирилл/латин хувилбар алга" + (" (зөвхөн монгол бичиг — харьцуулаагүй)" if skipped else "")
        return 1.0, False, note
    best, why = 0.0, None
    for v in usable:
        if pre not in v["prefixes"]:
            continue
        f = 1.0 if v["script"] == "cyrl" else cfg_b["latin_factor"]
        if v["length"] == ln:
            x, w = lr["name_prefix_len"] * f, f"{label}: '{pre}' + урт {ln} таарсан ({'кирилл' if f == 1 else 'латин галиг'})"
        else:
            x, w = lr["name_prefix_len"] * lr["name_len_mismatch"] * f, f"{label}: '{pre}' таарсан, урт зөрсөн ({v['length']}≠{ln})"
        if x > best:
            best, why = x, w
    if best == 0:
        return 0.0, True, f"{label}: эхний үсэг зөрсөн"
    return best, False, why


def score(cand, pv, ident, birth, cfg):
    m, b = cfg["matching"], cfg["biglink"]
    lr, why, reg_ev = 1.0, [], False
    for col, field, label in (("surname", "patronymicName", "Овог"), ("name", "givenName", "Нэр")):
        x, excl, w = field_lr(cand[col], pv[field], label, m["lr"], b)
        if excl:
            return 0.0, [w], False
        lr *= x
        why.append(w)
    cq, cp = reg_key(cand["register"]), reg_key(ident)
    if cq and cp:
        if cq[0] != cp[0]:
            return 0.0, ["Регистрийн үсэг зөрсөн"], False
        lr *= m["lr"]["reg_letters"]; why.append("Регистрийн 2 үсэг таарсан"); reg_ev = True
        if cq[1] and cp[1]:
            if cq[1] != cp[1]:
                return 0.0, ["Регистрийн сүүлийн орон зөрсөн"], False
            lr *= m["lr"]["reg_tail4"]; why.append(f"Регистрийн сүүлийн {len(cq[1])} орон таарсан")
        elif cq[1]:
            why.append("Регистрийн сүүлийн орон OpenData-д бүртгэгдээгүй")
    else:
        why.append("Регистрийн хэсэг OpenData-д бүртгэгдээгүй эсвэл хэш хэлбэртэй — харьцуулаагүй")
    # Төрсөн өдөр: регистрийн 5–6-р орон = өдөр (DD). Регистрийн сүүл таарсан бол давхар тооцохгүй.
    bd = re.search(r"(\d{2})$", birth or "")
    if cq and len(cq[1]) == 4 and bd and not (cp and cp[1]):
        if bd.group(1) != cq[1][:2]:
            return 0.0, ["Төрсөн өдөр регистрийн хэсэгтэй зөрсөн"], False
        lr *= b["birth_day_lr"]; why.append("Төрсөн өдөр регистрийн хэсэгтэй таарсан")
    return lr * m["prior"] / (lr * m["prior"] + 1), [w for w in why if w], reg_ev


def level_mn(status, post):
    if status == "linked":
        return "Өндөр боломжит таарц"
    if status == "review":
        return "Дунд боломжит таарц"
    if post >= 0.05:
        return "Бага боломжит таарц"
    return "Таарц тогтоогдоогүй"


# ------------------------------------------------------------------ гол урсгал
def load_id_map(path, xyp=None):
    """Албан ёсны тулгалт: ТАЗ (бүтэн регистртэй) ба УБЕГ хуулийн дагуу тохирсон аргаар гаргасан
    `candidateRow,personRecordId` файл. Олон нийтийн далдалсан жагсаалтаас таах шаардлагагүй болно.
    `xyp` (xyp.py verify-ийн гаралт) өгвөл ХУР-аар регистр нь баталгаажаагүй мөрийг хасна."""
    if not path:
        return {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        m = {int(r["candidateRow"]) - 1: r["personRecordId"].strip() for r in csv.DictReader(f) if r.get("personRecordId")}
    if xyp:
        with open(xyp, encoding="utf-8-sig", newline="") as f:
            bad = {int(r["candidateRow"]) - 1 for r in csv.DictReader(f) if r.get("regnumValid") != "1"}
        m = {i: v for i, v in m.items() if i not in bad}
    return m


def link(d, candidates_path, out_dir, cfg, db=None, extra=None, mapping=None, id_map=None, xyp=None):
    t_all = time.time()
    stats, timing = {}, {}
    srcs = open_sources(d, mapping)
    for need in ("persons", "relationships", "entities"):
        if need not in srcs:
            raise SystemExit(f"'{need}' файл олдсонгүй ({d})")
    cands = loader.read_candidates(candidates_path)
    by_name, by_reg = cand_keys(cands)
    name_src = srcs.get("person_names")
    given_pre = [mask_key(c["name"])[0] for c in cands]
    official = load_id_map(id_map, xyp)
    official_pids = set(official.values())

    def given_ok(i, gv):   # нэрийн угтвар зөрвөл блокт оруулахгүй (санах ойг ~30 дахин багасгана)
        return not gv["prefixes"] or given_pre[i] in gv["prefixes"]

    # [1a] persons: регистрийн блок + үндсэн мэдээлэл (зөвхөн блок дахь хүмүүст)
    t = time.time()
    P_COLS = ["id", "identifier", "birthDate", "nationality", "givenName", "patronymicName", "familyName", "fullName", "statementDate"]
    pinfo, block = {}, defaultdict(set)
    inline_names = defaultdict(list)
    for r in srcs["persons"].rows(P_COLS, stats):
        pid, ident = r[0], r[1]
        rk = reg_key(ident)
        hits = set(by_reg.get(rk, [])) if rk else set()
        if r[5]:                  # persons.csv өөрөө овогтой бол түүгээр ч блоклоно
            v, gv = variant(r[5]), variant(r[4])
            for pre in v["prefixes"]:
                hits |= {i for i in by_name.get((pre, v["length"]), []) if given_ok(i, gv)}
        if hits or pid in official_pids:
            for i in hits:
                block[i].add(pid)
            pinfo[pid] = r
            if r[4] or r[5]:
                inline_names[pid].append(("legal", "", r[4], r[5], r[6], r[7]))
    timing["1a persons (регистрийн блок)"] = round(time.time() - t, 2)

    # [1b] person_names: овгийн блок (кирилл + латин галиг) + блок дахь хүмүүсийн нэр
    t = time.time()
    names = defaultdict(list, {k_: list(v) for k_, v in inline_names.items()})
    N_COLS = ["id", "nameType", "script", "givenName", "patronymicName", "familyName", "fullName"]
    if name_src:
        for r in name_src.rows(N_COLS, stats):
            pid = r[0]
            v = variant(r[4])
            hits = set()
            for pre in v["prefixes"]:
                hits |= set(by_name.get((pre, v["length"]), []))
                if v["script"] == "latn":                        # галигийн урт тодорхой бус
                    for (p2, ln), idx in by_name.items():
                        if p2 == pre:
                            hits |= set(idx)
            if hits:
                gv = variant(r[3])
                hits = {i for i in hits if given_ok(i, gv)}
            if hits or pid in pinfo:
                names[pid].append(r[1:])
                for i in hits:
                    block[i].add(pid)
    timing["1b person_names (овгийн блок)"] = round(time.time() - t, 2)

    # нэрээр л блоклогдсон хүмүүсийн регистр (persons-ийн 2 дахь давталт, зөвхөн хэрэгтэй үед)
    t = time.time()
    need = {p for s in block.values() for p in s} - set(pinfo)
    if need:
        for r in srcs["persons"].rows(P_COLS, stats):
            if r[0] in need:
                pinfo[r[0]] = r
    timing["1c persons (нэрээр блоклогдсоны регистр)"] = round(time.time() - t, 2)

    # [2] оноо
    t = time.time()
    m = cfg["matching"]
    pv_cache = {p: person_variants(names.get(p, [])) for p in pinfo}
    nodes, linked_pids = [], {}
    for i, c in enumerate(cands):
        if i in official and official[i] in pinfo:
            best = {"personRecordId": official[i], "confidence": 1.0, "registerEvidence": True,
                    "criteria": ["Албан ёсны тулгалт (ТАЗ ↔ УБЕГ, бүтэн регистрээр)"]}
            linked_pids[official[i]] = f"cand-{i + 1}"
            nodes.append({"candidateId": f"cand-{i + 1}", "masked": c, "status": "linked",
                          "level": "Баталгаатай таарц (албан ёсны)", "posterior": 1.0, "best": best,
                          "alternatives": [], "block": {"nameKey": "", "regKey": "", "size": 0}})
            continue
        scored = []
        for pid in block.get(i, ()):
            if pid not in pinfo:
                continue
            post, why, reg_ev = score(c, pv_cache[pid], pinfo[pid][1], pinfo[pid][2], cfg)
            if post > 0:
                scored.append({"personRecordId": pid, "confidence": round(post, 6), "criteria": why, "registerEvidence": reg_ev})
        scored.sort(key=lambda s: -s["confidence"])
        strong = [s for s in scored if s["confidence"] >= m["review"] and (s["registerEvidence"] or not m["require_register_evidence"])]
        status = "unresolved" if not strong else "ambiguous" if len(strong) > 1 else \
            "linked" if strong[0]["confidence"] >= m["auto_link"] else "review"
        best = strong[0] if len(strong) == 1 else None
        if best:
            linked_pids[best["personRecordId"]] = f"cand-{i + 1}"
        top = scored[0]["confidence"] if scored else 0.0
        nodes.append({"candidateId": f"cand-{i + 1}", "masked": c, "status": status,
                      "level": level_mn(status, top), "posterior": best["confidence"] if best else top,
                      "best": best, "alternatives": scored[1:4] if best else scored[:4],
                      "block": {"nameKey": "%s/%d" % mask_key(c["surname"]), "regKey": "/".join(reg_key(c["register"]) or ()),
                                "size": len(block.get(i, ()))}})
    timing["2 нотолгооны оноо"] = round(time.time() - t, 2)

    # [3] хамаатан байж болзошгүй (ижил эцгийн нэр + ургийн овог) — баталгаажаагүй шинж
    t = time.time()
    kin_keys = {}
    for pid in linked_pids:
        p = pv_cache[pid]["primary"]
        if p.get("patronymicName") and p.get("familyName"):
            kin_keys[(p["patronymicName"].lower(), p["familyName"].lower())] = pid
    hints = defaultdict(set)   # зөвхөн контекстэд тоолно; өргөтгөлийн эх болгохгүй (хуурамч шинж олон)
    if kin_keys and name_src:
        for r in name_src.rows(N_COLS, stats):
            kk = (r[4].lower(), r[5].lower())
            if kk in kin_keys and r[0] not in linked_pids:
                hints[kin_keys[kk]].add(r[0])
    timing["3 хамаатны шинж"] = round(time.time() - t, 2)

    # [4] өмчлөлийн өргөтгөл
    t = time.time()
    rels = IndexedRels(db, stats) if db else StreamRels(srcs, stats)
    seeds = set(linked_pids)
    xt = loader.load_raw(extra)[0] if extra else None
    if xt and xt["kinship"]:
        # Албан ёсны ураг төрлийн бүртгэл байвал гэр бүлийн гишүүдийн (3 шат хүртэл) компанийг ч хайна
        g = defaultdict(set)
        for kr in xt["kinship"]:
            g[kr["personA"]].add(kr["personB"]); g[kr["personB"]].add(kr["personA"])
        frontier = set(seeds)
        for _ in range(3):
            frontier = {n for p in frontier for n in g[p]} - seeds
            seeds |= frontier
    down, up, linked_ent, seen_up = set(seeds), set(), set(), set()
    rel_rows = {}
    i_sub, i_par = REL_COLS.index("subject"), REL_COLS.index("party")
    up_depth = {}
    for _ in range(cfg["biglink"]["max_passes"]):
        if not down and not up:
            break
        res = rels.find(down, up)
        nd, nu = set(), set()
        for r in res:
            rel_rows[(r[0], r[1], r[2], r[3], r[6])] = r
            if r[i_par] in down and r[i_sub] not in linked_ent:
                linked_ent.add(r[i_sub]); nd.add(r[i_sub]); nu.add(r[i_sub]); up_depth[r[i_sub]] = 0
            if r[i_sub] in up:
                p = r[i_par]
                dep = up_depth.get(r[i_sub], 0) + 1
                if p not in seeds and p not in linked_ent and p not in seen_up and dep <= cfg["biglink"]["up_depth"]:
                    nu.add(p); up_depth[p] = dep
        seen_up |= up
        down, up = nd, nu - seen_up
    rel_ids = {r[0] for r in rel_rows.values()} | {r[1] for r in rel_rows.values() if r[1]}
    ints = rels.interests(rel_ids)
    timing["4 өмчлөлийн өргөтгөл"] = round(time.time() - t, 2)

    # [5] контекст файлуудыг ID-аар шүүх
    t = time.time()
    ent_ids = {r[i_sub] for r in rel_rows.values()} | {r[i_par] for r in rel_rows.values()}
    person_ids = set(seeds) | {r[i_par] for r in rel_rows.values()}
    ents = {}
    for r in srcs["entities"].rows(FILES["entities"], stats):
        if r[0] in ent_ids and (r[0] not in ents or r[1] >= ents[r[0]][1]):
            ents[r[0]] = r
    ent_ids = set(ents)
    person_ids -= ent_ids
    acts = [r for r in srcs["activities"].rows(FILES["activities"], stats) if r[0] in ent_ids] if "activities" in srcs else []
    addr, places, soums = {}, {}, {}
    if "addresses" in srcs:
        for r in srcs["addresses"].rows(FILES["addresses"], stats):
            if r[0] in ent_ids or r[0] in person_ids:
                addr.setdefault(r[0], r)
    if "address_places" in srcs:
        places = {r[0]: r for r in srcs["address_places"].rows(FILES["address_places"], stats)}
    if "soum_district" in srcs:
        soums = {r[0]: r for r in srcs["soum_district"].rows(FILES["soum_district"], stats)}

    def addr_text(oid, fallback=""):
        a = addr.get(oid)
        if not a:
            return fallback
        place = places.get(a[2])
        soum = soums.get(a[3] or (place[2] if place else ""))
        parts = [a[1], place[1] if place else "", soum[1] if soum else "", soum[2] if soum else ""]
        return ", ".join(x for x in parts if x) or fallback

    events = []
    for fname in ("closures", "deregistrations", "reorganisations", "bans"):
        if fname not in srcs:
            continue
        for r in srcs[fname].rows(FILES[fname], stats):
            if r[0] in ent_ids or r[0] in person_ids:
                det = r[2] if fname != "bans" else (r[3] + (f" (дуусах: {r[2]})" if r[2] else ""))
                if fname == "reorganisations" and len(r) > 3 and r[3]:
                    det += f"; холбогдох: {ents[r[3]][2] if r[3] in ents else r[3]}"
                events.append({"recordId": r[0], "date": loader.norm_date(r[1]), "kind": fname,
                               "detail": f"{EVENT_MN[fname]}" + (f": {det}" if det else "")})
    props = defaultdict(list)
    if "properties" in srcs:
        for r in srcs["properties"].rows(FILES["properties"], stats):
            if r[1] in seeds:
                props[r[1]].append({"type": r[2], "start": loader.norm_date(r[5]), "end": loader.norm_date(r[6]),
                                    "district": (soums.get(r[4] or (places.get(r[3]) or ("", "", ""))[2]) or ("", "", ""))[1]})
    # хүмүүсийн нэр, регистр (хамтран эзэмшигчид ч орно)
    need_p = person_ids - set(pinfo)
    if need_p:
        for r in srcs["persons"].rows(P_COLS, stats):
            if r[0] in need_p:
                pinfo[r[0]] = r
                if r[4] or r[5]:
                    names[r[0]].append(("legal", "", r[4], r[5], r[6], r[7]))
    need_n = person_ids - set(names)
    if need_n and name_src:
        for r in name_src.rows(N_COLS, stats):
            if r[0] in need_n:
                names[r[0]].append(r[1:])
    timing["5 контекст файлууд"] = round(time.time() - t, 2)

    # [6] хэвшүүлсэн дэд олонлог бичих
    t = time.time()
    pkey = loader._pseudonym_key()
    T = {n: [] for n in loader.SCHEMA}
    for pid in sorted(person_ids & set(pinfo)):
        r = pinfo[pid]
        pr = (pv_cache.get(pid) or person_variants(names.get(pid, [])))["primary"]
        T["persons"].append({"recordId": pid, "statementId": "", "statementDate": loader.norm_date(r[8]), "recordStatus": "new",
                             "pseudonymId": loader.pseudonym(pid, pkey), "givenName": pr.get("givenName", ""),
                             "patronymicName": pr.get("patronymicName", ""), "familyName": pr.get("familyName", ""),
                             "nationality": r[3], "identifierMasked": loader.mask_register(r[1]) if reg_key(r[1]) else ""})
    for eid, r in ents.items():
        T["entities"].append({"recordId": eid, "statementId": "", "statementDate": loader.norm_date(r[1]), "recordStatus": "new",
                              "name": r[2], "entityTypeDetails": r[3], "registerNumber": r[4],
                              "foundingDate": loader.norm_date(r[5]), "dissolutionDate": loader.norm_date(r[6]),
                              "registeredAddress": addr_text(eid, r[7]), "status": loader.norm_status(r[8])})
    for r in acts:
        T["activities"].append(dict(zip(["recordId", "code", "name", "licenseOrg", "licenseNumber", "startDate", "endDate", "status"],
                                        [r[0], loader.norm_isic(r[1]), r[2], r[3], r[4], loader.norm_date(r[5]), loader.norm_date(r[6]), r[7]])))
    T["relationships"] = relationships_rows(rel_rows.values(), ints)
    T["entity_events"] = events
    if xt:
        for n in ("positions", "kinship", "declarations", "contracts", "employment"):
            T[n] = xt[n]
    report = {"source": os.path.abspath(d), "counts": {n: len(v) for n, v in T.items()}, "warnings": [], "errors": []}
    if not T["kinship"]:
        report["warnings"].append("Ураг төрлийн бүртгэл байхгүй — зөвхөн OpenData-гийн баталгаажаагүй шинж ашиглана.")
    loader.write_normalized(T, report, out_dir)
    for n in nodes:
        pid = n["best"]["personRecordId"] if n["best"] else None
        if n["best"]:
            n["best"] = {**{k_: v for k_, v in n["best"].items() if k_ != "personRecordId"},
                         "pseudonymId": loader.pseudonym(pid, pkey)}
        n["alternatives"] = [{"pseudonymId": loader.pseudonym(a["personRecordId"], pkey), "confidence": a["confidence"],
                              "level": level_mn("x", a["confidence"])} for a in n["alternatives"]]
        if pid:
            my_ents = {r[i_sub] for r in rel_rows.values() if r[i_par] == pid}
            n["context"] = {
                "usedInIdentityScore": False,
                "entities": len(my_ents),
                "activityCodes": sorted({a[1] for a in acts if a[0] in my_ents}),
                "districts": sorted({addr_text(e).split(", ")[-2] for e in my_ents if addr_text(e).count(", ") >= 1}),
                "properties": dict(Counter(p["type"] for p in props.get(pid, []))),
                "events": [e["detail"] for e in events if e["recordId"] == pid or e["recordId"] in my_ents],
                "sameFatherAndClanInRegistry": len(hints.get(pid, ())),
            }
        n["masked"] = {"surname": n["masked"]["surname"], "name": n["masked"]["name"], "register": n["masked"]["register"]}
    with open(os.path.join(out_dir, "linkage_nodes.jsonl"), "w", encoding="utf-8") as f:
        for n in nodes:
            f.write(json.dumps(n, ensure_ascii=False) + "\n")
    timing["6 бичих"] = round(time.time() - t, 2)
    timing["нийт"] = round(time.time() - t_all, 2)
    run = {"timing": timing, "scans": stats,
           "memory": {"blockedPersons": len(pinfo), "relationshipRows": len(rel_rows), "entities": len(ents),
                      "seeds": len(seeds), "kinHintsCounted": sum(len(v) for v in hints.values())}}
    with open(os.path.join(out_dir, "_run.json"), "w", encoding="utf-8") as f:
        json.dump(run, f, ensure_ascii=False, indent=2)
    return nodes, run


def relationships_rows(rel_rows, ints):
    """relationships + interests → хэвшүүлсэн мөрүүд (new/closed). interests байвал хугацаа, хувь, төрлийг
    тэндээс; байхгүй бол relationships-ийн статусыг ашиглана."""
    by_rel = defaultdict(list)
    for r in ints:
        by_rel[r[0]].append(r)
    out, seen = [], set()
    for r in rel_rows:
        rid, sid, sdate, rstat, subj, party, role, share, status = r
        its = by_rel.get(rid) or by_rel.get(sid) or []
        if its:
            for _, typ, sh, start, end in its:
                key = (rid, typ, start, end)
                if key in seen:
                    continue
                seen.add(key)
                base = {"recordId": f"{rid}#{loader.key(typ) or 'x'}", "subject": subj, "interestedParty": party,
                        "roleName": loader.norm_role(typ), "sharePercent": loader.norm_share(sh)}
                out.append({**base, "statementId": sid, "statementDate": loader.norm_date(start) or loader.norm_date(sdate),
                            "recordStatus": "new", "status": "Идэвхтэй"})
                if end:
                    out.append({**base, "statementId": sid + "-end", "statementDate": loader.norm_date(end),
                                "recordStatus": "closed", "status": "Идэвхгүй"})
        else:
            st = loader.norm_status(status) or "Идэвхтэй"
            rs = loader.key(rstat)
            out.append({"recordId": rid, "statementId": sid, "statementDate": loader.norm_date(sdate),
                        "recordStatus": rs if rs in ("new", "updated", "closed") else ("closed" if st == "Идэвхгүй" else "new"),
                        "subject": subj, "interestedParty": party, "roleName": loader.norm_role(role),
                        "status": st, "sharePercent": loader.norm_share(share)})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["inspect", "index", "link"])
    ap.add_argument("src")
    ap.add_argument("--candidates", default=os.path.join(HERE, "data", "candidates.csv"))
    ap.add_argument("--out", default=os.path.join(HERE, "data", "linked"))
    ap.add_argument("--db")
    ap.add_argument("--extra", help="positions/declarations/kinship байгаа хавтас (жишээ нь data/raw)")
    ap.add_argument("--mapping", default=os.path.join(HERE, "bigdata_mapping.json"))
    ap.add_argument("--mem", action="store_true", help="санах ойн оргил хэрэглээг хэмжих (удаашруулна)")
    ap.add_argument("--id-map", help="албан ёсны тулгалтын CSV (candidateRow,personRecordId)")
    ap.add_argument("--xyp", help="xyp.py verify-ийн гаралт: ХУР-аар баталгаажаагүй регистрийг хасна")
    a = ap.parse_args()
    mapping = json.load(open(a.mapping, encoding="utf-8")) if a.mapping and os.path.exists(a.mapping) else None
    if a.cmd == "inspect":
        return inspect(a.src, mapping)
    if a.cmd == "index":
        st = build_index(a.src, a.db or "ilt_index.sqlite", mapping)
        print("Индекс бэлэн:", a.db or "ilt_index.sqlite", st)
        return
    if a.mem:
        import tracemalloc
        tracemalloc.start()
    nodes, run = link(a.src, a.candidates, a.out, load_config(), a.db, a.extra, mapping, a.id_map, a.xyp)
    if a.mem:
        run["memory"]["peakMB"] = round(tracemalloc.get_traced_memory()[1] / 1e6, 1)
    for n in nodes:
        print(f"{n['candidateId']}: {n['masked']['surname']} {n['masked']['name']} {n['masked']['register']} → "
              f"{n['level']} ({n['posterior']:.3f}), блок {n['block']['size']}")
    print("Хугацаа:", json.dumps(run["timing"], ensure_ascii=False))
    print("Санах ойд:", json.dumps(run["memory"], ensure_ascii=False))
    print(f"Дэд олонлог: {a.out}  →  python engine.py --data {a.out}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows консол
    main()
