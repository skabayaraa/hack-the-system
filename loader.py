"""
Бодит өгөгдөл уншигч ба хэвшүүлэгч (loader & normalizer).

  python loader.py <түүхий_хавтас> [--out data/normalized] [--mapping loader_mapping.json]

Түүхий хавтсанд байж болох файлууд (нэрээр нь таньж, баганыг нэрийн хувилбараар нь тааруулна):
  persons / entities / activities / relationships   — OpenData (CSV, TSV, эсвэл BODS JSON/JSONL)
  kinship, declarations                              — нэмэлт эх сурвалж (байхгүй байж болно)
  positions                                          — албан тушаалын салбарын профайл (олон мөр)

Хийдэг зүйл:
  1. Кодчилол (UTF-8 / CP1251), тусгаарлагч (, ; таб) автоматаар таних.
  2. Баганын нэрийг стандарт нэрд буулгах (англи, монгол, BODS хувилбарууд + гараар өгсөн mapping).
  3. Огноо, хувь, төлөв, рольыг нэг хэлбэрт оруулах.
  4. ӨГӨГДӨЛ БАГАСГАХ: бүтэн нэр (fullName) хадгалахгүй; бүтэн регистр ирвэл шууд "жш****0502"
     хэлбэрт далдална; pseudonymId-г нууц түлхүүртэй HMAC-аар үүсгэнэ (түлхүүр солиход шинэчлэгдэнэ).
  5. Шалгалтын тайлан: дутуу багана, хоосон утга, холбоосгүй (dangling) лавлагаа, давхардал.
"""
import argparse
import csv
import glob
import hashlib
import hmac
import io
import json
import os
import sys
import re
import secrets

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- стандарт бүтэц
SCHEMA = {
    "persons": ["recordId", "statementId", "statementDate", "recordStatus", "pseudonymId", "givenName",
                "patronymicName", "familyName", "nationality", "identifierMasked"],
    "entities": ["recordId", "statementId", "statementDate", "recordStatus", "name", "entityTypeDetails",
                 "registerNumber", "foundingDate", "dissolutionDate", "registeredAddress", "status"],
    "activities": ["recordId", "status", "code", "name", "licenseOrg", "licenseNumber", "startDate", "endDate"],
    "relationships": ["recordId", "statementId", "statementDate", "recordStatus", "subject", "interestedParty",
                      "roleName", "status", "sharePercent"],
    "kinship": ["personA", "personB", "relation", "source"],
    "declarations": ["personRecordId", "statementDate", "declaredEntities", "declaredTransfers", "conclusion"],
    "contracts": ["contractId", "agency", "entityId", "date", "amountMNT", "title"],
    # ТАЗ-ийн анкет: горилогчийн төрийн албан дахь ажлын түүх
    "employment": ["personRecordId", "organization", "title", "startDate", "endDate"],
    "positions": ["positionId", "organization", "department", "positionName", "plainSector", "directCodes",
                  "nearCodes", "overseenLicenseOrgs", "nominationDate"],
    "entity_events": ["recordId", "date", "kind", "detail"],
}
REQUIRED = {
    "persons": ["recordId", "givenName"],
    "entities": ["recordId", "name"],
    "activities": ["recordId", "code"],
    "relationships": ["subject", "interestedParty", "statementDate"],
    "kinship": ["personA", "personB", "relation"],
    "declarations": ["personRecordId"],
    "positions": ["organization", "positionName", "directCodes", "nominationDate"],
    "entity_events": ["recordId", "date", "kind"],
    "contracts": ["agency", "entityId"],
    "employment": ["personRecordId", "organization", "startDate"],
}
OPTIONAL_TABLES = {"kinship", "declarations", "entity_events", "contracts", "employment"}

ALIASES = {
    "recordId": ["recordid", "record_id", "id", "personid", "entityid", "бичлэгийндугаар", "дугаар"],
    "statementId": ["statementid", "statement_id", "мэдэгдлийндугаар"],
    "statementDate": ["statementdate", "date", "огноо", "мэдэгдлийногноо", "бүртгэсэногноо"],
    "recordStatus": ["recordstatus", "бичлэгийнтөлөв"],
    "pseudonymId": ["pseudonymid", "pseudonym"],
    "givenName": ["givenname", "firstname", "нэр"],
    "patronymicName": ["patronymicname", "patronymic", "эцэгэхийннэр", "эцгийннэр", "овог"],
    "familyName": ["familyname", "ургийновог", "surname", "clan"],
    "fullName": ["fullname", "бүтэннэр", "овогнэр"],
    "nationality": ["nationality", "иргэншил", "country"],
    "identifierMasked": ["identifiermasked", "identifier", "регистр", "регистрийндугаар", "register", "регистрийндугаар(далдалсан)"],
    "name": ["name", "нэр", "entityname", "companyname", "байгууллагыннэр", "аан-ийннэр", "activityname", "үйлажиллагаа"],
    "entityTypeDetails": ["entitytypedetails", "entitytype", "companytypename", "хэлбэр", "компаниймхэлбэр", "төрөл"],
    "registerNumber": ["registernumber", "регистрийндугаар", "аанрегистр", "regno"],
    "foundingDate": ["foundingdate", "registrationdate", "үүсгэнбайгуулагдсаногноо", "бүртгэгдсэногноо"],
    "dissolutionDate": ["dissolutiondate", "татанбуугдсаногноо"],
    "registeredAddress": ["registeredaddress", "address", "хаяг", "бүртгэлтэйхаяг"],
    "status": ["status", "төлөв", "идэвх"],
    "code": ["code", "activitycode", "isic", "үйлажиллагааныкод", "код"],
    "licenseOrg": ["licenseorg", "тусгайзөвшөөрөлолгогч", "зөвшөөрөлолгосонбайгууллага"],
    "licenseNumber": ["licensenumber", "тусгайзөвшөөрлийндугаар"],
    "startDate": ["startdate", "эхэлсэногноо"],
    "endDate": ["enddate", "дууссаногноо"],
    "subject": ["subject", "subjectid", "entity", "компани", "аан"],
    "interestedParty": ["interestedparty", "partyid", "owner", "ownerid", "эзэмшигч", "оролцогч"],
    "roleName": ["rolename", "role", "interesttype", "үүрэг", "роль", "оролцооныхэлбэр"],
    "sharePercent": ["sharepercent", "share", "shareexact", "хувь", "эзэмшлийнхувь", "хувьцааныхувь"],
    "personA": ["persona", "person_a"], "personB": ["personb", "person_b"],
    "relation": ["relation", "relationship", "хамаарал"], "source": ["source", "эхсурвалж"],
    "personRecordId": ["personrecordid", "personid", "хүнийбичлэг"],
    "declaredEntities": ["declaredentities", "мэдүүлсэнаан"],
    "declaredTransfers": ["declaredtransfers", "мэдүүлсэншилжүүлэг"],
    "conclusion": ["conclusion", "дүгнэлт"],
    "contractId": ["contractid", "гэрээнийдугаар"], "agency": ["agency", "procuringentity", "захиалагч", "байгууллага"],
    "entityId": ["entityid", "supplierid", "нийлүүлэгч"], "amountMNT": ["amountmnt", "amount", "дүн", "гэрээнийдүн"],
    "title": ["title", "гэрээнийнэр", "нэр"],
    "positionId": ["positionid", "албантушаалындугаар"],
    "organization": ["organization", "байгууллага"],
    "department": ["department", "дотооднэгж", "нэгж"],
    "positionName": ["positionname", "албантушаалыннэр", "албантушаал"],
    "plainSector": ["plainsector", "салбар"],
    "directCodes": ["directcodes", "sectorcodes", "шуудкод"],
    "nearCodes": ["nearcodes", "adjacentsectorcodes", "ойролцоокод"],
    "overseenLicenseOrgs": ["overseenlicenseorgs", "хяналтынбайгууллага"],
    "nominationDate": ["nominationdate", "referencedate", "нэрдэвшүүлсэногноо", "лавлахогноо"],
}
# Хүснэгт тус бүрт "нэр" гэх мэт ижил alias өөр утгатай байж болох тул хүснэгтээр хязгаарлана
TABLE_FIELDS_EXTRA = {"persons": ["fullName"]}

FILE_KEYS = [
    ("contracts", ["contract", "гэрээ", "tender", "procurement", "худалданавах"]),
    ("employment", ["employment", "ажлынтүүх", "анкет"]),
    ("relationships", ["relationship", "ownership", "эзэмш", "interest"]),
    ("activities", ["activit", "үйлажил", "isic"]),
    ("declarations", ["declaration", "мэдүүлэг"]),
    ("positions", ["position", "албантушаал"]),
    ("kinship", ["kinship", "ураг", "family"]),
    ("persons", ["person", "хүн", "people", "individual"]),
    ("entities", ["entit", "company", "companies", "аан", "legal"]),
]

ROLE_MAP = {
    "үүсгэнбайгуулагч": "Үүсгэн байгуулагч", "founder": "Үүсгэн байгуулагч",
    "эцсийнөмчлөгч": "Эцсийн өмчлөгч", "beneficialowner": "Эцсийн өмчлөгч", "ultimatebeneficialowner": "Эцсийн өмчлөгч",
    "хувьцааэзэмшигч": "Хувьцаа эзэмшигч", "shareholding": "Хувьцаа эзэмшигч", "shareholder": "Хувьцаа эзэмшигч",
    "votingrights": "Хувьцаа эзэмшигч",
    "эрхбарихэтгээд": "Эрх барих этгээд", "director": "Эрх барих этгээд", "boardmember": "Эрх барих этгээд",
    "seniormanagingofficial": "Эрх барих этгээд", "appointmentofboard": "Эрх барих этгээд",
    "otherinfluenceorcontrol": "Эрх барих этгээд", "boardchair": "Эрх барих этгээд",
    "shareholderormember": "Хувьцаа эзэмшигч", "хувьцааэзэмшигчгишүүн": "Хувьцаа эзэмшигч",
    "executive": "Эрх барих этгээд", "governingbody": "Эрх барих этгээд", "гүйцэтгэхудирдлага": "Эрх барих этгээд",
}
ACTIVE = {"идэвхтэй", "active", "1", "true", "yes", "тийм", "new", "updated"}
INACTIVE = {"идэвхгүй", "inactive", "closed", "0", "false", "no", "үгүй", "dissolved", "татанбуугдсан"}


def key(s):
    return re.sub(r"[\s_\-\.\(\)/]+", "", (s or "").strip().lower())


# ---------------------------------------------------------------- хэвшүүлэх туслахууд
def norm_date(s):
    s = (s or "").strip()
    if not s:
        return ""
    m = re.match(r"^(\d{4})[-./](\d{1,2})[-./](\d{1,2})", s)
    if m:
        return f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}"
    m = re.match(r"^(\d{1,2})[-./](\d{1,2})[-./](\d{4})", s)
    if m:
        return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
    return "?" + s


def norm_share(s):
    s = (s or "").strip().replace("%", "").replace(",", ".")
    if not s:
        return ""
    try:
        v = float(s)
    except ValueError:
        return ""
    return f"{v:g}"


ISIC_SECTIONS = [(3, "A"), (9, "B"), (33, "C"), (35, "D"), (39, "E"), (43, "F"), (47, "G"), (53, "H"), (56, "I"),
                 (63, "J"), (66, "K"), (68, "L"), (75, "M"), (82, "N"), (84, "O"), (85, "P"), (88, "Q"), (93, "R"),
                 (96, "S"), (98, "T"), (99, "U")]


def norm_isic(code):
    """'0510' → 'B05.10' (Улсын бүртгэлийн OpenData 4 оронтой ISIC ашигладаг). Үсэгтэй бол хэвээр."""
    c = (code or "").strip().replace(".", "")
    if re.fullmatch(r"\d{2,4}", c):
        div = int(c[:2])
        sec = next((l for lim, l in ISIC_SECTIONS if div <= lim), "")
        return f"{sec}{c[:2]}" + (f".{c[2:]}" if len(c) > 2 else "")
    return (code or "").strip()


def norm_role(s):
    return ROLE_MAP.get(key(s), (s or "").strip())


def norm_status(s):
    k = key(s)
    if k in ACTIVE:
        return "Идэвхтэй"
    if k in INACTIVE:
        return "Идэвхгүй"
    return (s or "").strip()


def mask_register(s):
    """Бүтэн регистр ирвэл далдална: 2 үсэг + **** + сүүлийн 4 орон. Аль хэдийн далдалсан бол хэвээр."""
    s = (s or "").strip().lower()
    if not s or "*" in s:
        return s
    if re.match(r"^[а-яөүё]{2}\d{8}$", s):
        return s[:2] + "****" + s[-4:]
    return s[:2] + "*" * max(0, len(s) - 2)


def _pseudonym_key():
    k = os.environ.get("ILT_PSEUDONYM_KEY")
    if k:
        return k.encode()
    path = os.path.join(HERE, "var", "pseudonym.key")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip().encode()


def pseudonym(record_id, k):
    return "PSN-" + hmac.new(k, record_id.encode(), hashlib.sha256).hexdigest()[:6].upper()


# ---------------------------------------------------------------- файл унших
# Хуучин Windows-1251 монгол фонтууд Ө/Ү үсгийг Є/Ї-ээр орлуулдаг байсан
LEGACY_MN = str.maketrans({"Є": "Ө", "є": "ө", "Ї": "Ү", "ї": "ү"})


def read_text(path):
    raw = open(path, "rb").read()
    try:
        return raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("cp1251").translate(LEGACY_MN), "cp1251 (Є→Ө, Ї→Ү)"
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace"), "utf-8?"


def read_table(path):
    text, enc = read_text(path)
    sample = text[:4096]
    try:
        delim = csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
    except csv.Error:
        delim = "\t" if path.lower().endswith(".tsv") else ","
    return list(csv.DictReader(io.StringIO(text), delimiter=delim)), enc


def map_columns(table, headers, manual=None):
    """Толгой мөрийг стандарт талбарт буулгана. Буцаах: {стандарт: эх_багана}, танигдаагүй баганууд."""
    manual = manual or {}
    by_key = {key(h): h for h in headers if h}
    out = {}
    for field in SCHEMA[table] + TABLE_FIELDS_EXTRA.get(table, []):
        if field in manual and manual[field] in headers:
            out[field] = manual[field]
            continue
        for alias in [field.lower()] + ALIASES.get(field, []):
            if key(alias) in by_key:
                out[field] = by_key[key(alias)]
                break
    # "нэр" нь хүний хүснэгтэд givenName, ААН-д name — давхар тааруулахаас сэргийлнэ
    used = set()
    for f in list(out):
        if out[f] in used:
            del out[f]
        else:
            used.add(out[f])
    unknown = [h for h in headers if h and h not in used]
    return out, unknown


def detect_table(path):
    n = key(os.path.basename(path))
    for table, keys in FILE_KEYS:
        if any(key(k) in n for k in keys):
            return table
    return None


# ---------------------------------------------------------------- BODS JSON
def _first(lst, pred=lambda x: True):
    for x in lst or []:
        if pred(x):
            return x
    return None


def _ref(v):
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        return v.get("describedByPersonStatement") or v.get("describedByEntityStatement") or v.get("recordId") or ""
    return ""


def parse_bods(path):
    """BODS 0.2–0.4 мэдэгдлүүдийг persons/entities/relationships мөр болгоно."""
    text, _ = read_text(path)
    text = text.strip()
    if text.startswith("["):
        stmts = json.loads(text)
    else:
        stmts = [json.loads(line) for line in text.splitlines() if line.strip()]
    out = {"persons": [], "entities": [], "relationships": []}
    for s in stmts:
        rtype = s.get("recordType") or {"personStatement": "person", "entityStatement": "entity",
                                        "ownershipOrControlStatement": "relationship"}.get(s.get("statementType"))
        det = s.get("recordDetails") or s
        sid = s.get("statementId") or s.get("statementID") or ""
        rid = s.get("recordId") or sid
        sdate = norm_date(s.get("statementDate") or (s.get("publicationDetails") or {}).get("publicationDate", ""))
        rstat = s.get("recordStatus") or "new"
        if rtype == "person":
            nm = _first(det.get("names"), lambda n: n.get("type") in (None, "legal", "individual")) or {}
            ident = _first(det.get("identifiers")) or {}
            nat = _first(det.get("nationalities")) or {}
            out["persons"].append({"recordId": rid, "statementId": sid, "statementDate": sdate, "recordStatus": rstat,
                                   "givenName": nm.get("givenName", ""), "patronymicName": nm.get("patronymicName", ""),
                                   "familyName": nm.get("familyName", ""), "fullName": nm.get("fullName", ""),
                                   "nationality": nat.get("code", ""), "identifierMasked": ident.get("id", "")})
        elif rtype == "entity":
            addr = _first(det.get("addresses"), lambda a: a.get("type") in (None, "registered")) or {}
            ident = _first(det.get("identifiers")) or {}
            et = det.get("entityType")
            out["entities"].append({"recordId": rid, "statementId": sid, "statementDate": sdate, "recordStatus": rstat,
                                    "name": det.get("name", ""),
                                    "entityTypeDetails": (et.get("details") or et.get("type", "")) if isinstance(et, dict) else (et or ""),
                                    "registerNumber": ident.get("id", ""), "foundingDate": det.get("foundingDate", ""),
                                    "dissolutionDate": det.get("dissolutionDate", ""),
                                    "registeredAddress": addr.get("address", ""), "status": ""})
        elif rtype == "relationship":
            subj, party = _ref(det.get("subject")), _ref(det.get("interestedParty"))
            for i, it in enumerate(det.get("interests") or [{}]):
                sh = it.get("share") or {}
                share = sh.get("exact", sh.get("maximum", sh.get("minimum", "")))
                base = {"recordId": f"{rid}#{i}", "subject": subj, "interestedParty": party,
                        "roleName": it.get("type", ""), "sharePercent": "" if share == "" else str(share)}
                start = norm_date(it.get("startDate", "")) or sdate
                out["relationships"].append({**base, "statementId": sid, "statementDate": start,
                                             "recordStatus": "new", "status": "Идэвхтэй"})
                if it.get("endDate") or rstat == "closed":
                    out["relationships"].append({**base, "statementId": sid + "-end",
                                                 "statementDate": norm_date(it.get("endDate", "")) or sdate,
                                                 "recordStatus": "closed", "status": "Идэвхгүй"})
    return out


# ---------------------------------------------------------------- гол урсгал
def normalize_rows(table, rows, colmap, pkey, report):
    out = []
    for i, r in enumerate(rows, 2):
        row = {f: (r.get(colmap[f]) if f in colmap else r.get(f, "")) or "" for f in SCHEMA[table]}
        row = {f: v.strip() if isinstance(v, str) else v for f, v in row.items()}
        missing = [f for f in REQUIRED[table] if not row.get(f)]
        if missing:
            report["warnings"].append(f"{table}: {i}-р мөр хоосон талбартай ({', '.join(missing)}) — алгасав")
            continue
        for f in ("statementDate", "foundingDate", "dissolutionDate", "startDate", "endDate", "nominationDate"):
            if f in row:
                row[f] = norm_date(row[f])
                if row[f].startswith("?"):
                    report["warnings"].append(f"{table}: {i}-р мөр '{f}' огноог таньсангүй: {row[f][1:]}")
                    row[f] = ""
        if table == "persons":
            row["identifierMasked"] = mask_register(row["identifierMasked"])
            row["pseudonymId"] = pseudonym(row["recordId"], pkey)
        if table == "relationships":
            row["roleName"] = norm_role(row["roleName"])
            row["sharePercent"] = norm_share(row["sharePercent"])
            row["status"] = norm_status(row["status"]) or "Идэвхтэй"
            rs = key(row["recordStatus"])
            row["recordStatus"] = rs if rs in ("new", "updated", "closed") else \
                ("closed" if row["status"] == "Идэвхгүй" else "new")
            if not row["recordId"]:
                row["recordId"] = "rel-" + hashlib.sha1(
                    f"{row['subject']}|{row['interestedParty']}|{row['roleName']}".encode()).hexdigest()[:10]
        if table == "entities" or table == "activities":
            row["status"] = norm_status(row["status"])
        if table == "positions" and not row["positionId"]:
            row["positionId"] = "POS-" + hashlib.sha1(
                f"{row['organization']}|{row['positionName']}".encode()).hexdigest()[:6].upper()
        out.append(row)
    return out


def load_raw(src, manual_mapping=None):
    """Түүхий хавтас эсвэл файлуудыг уншиж {table: rows}, тайлан буцаана."""
    manual_mapping = manual_mapping or {}
    pkey = _pseudonym_key()
    report = {"source": os.path.abspath(src), "files": [], "warnings": [], "errors": [], "counts": {}}
    collected = {t: [] for t in SCHEMA}
    paths = sorted(glob.glob(os.path.join(src, "*"))) if os.path.isdir(src) else [src]
    for path in paths:
        ext = os.path.splitext(path)[1].lower()
        if ext in (".json", ".jsonl"):
            try:
                parsed = parse_bods(path)
            except (ValueError, KeyError) as e:
                report["errors"].append(f"{os.path.basename(path)}: BODS JSON уншиж чадсангүй ({e})")
                continue
            for t, rows in parsed.items():
                colmap = {f: f for f in SCHEMA[t]}
                collected[t] += normalize_rows(t, rows, colmap, pkey, report)
            report["files"].append({"file": os.path.basename(path), "table": "BODS",
                                    "rows": sum(len(v) for v in parsed.values())})
            continue
        if ext not in (".csv", ".tsv", ".txt"):
            if ext in (".xlsx", ".xls"):
                report["errors"].append(f"{os.path.basename(path)}: Excel файлыг CSV (UTF-8) болгож хадгална уу")
            continue
        table = detect_table(path)
        if not table:
            report["warnings"].append(f"{os.path.basename(path)}: аль хүснэгт болохыг танисангүй — алгасав")
            continue
        rows, enc = read_table(path)
        headers = list(rows[0].keys()) if rows else []
        colmap, unknown = map_columns(table, headers, manual_mapping.get(table))
        miss = [f for f in REQUIRED[table] if f not in colmap]
        info = {"file": os.path.basename(path), "table": table, "encoding": enc, "rows": len(rows),
                "mapped": colmap, "unmapped": unknown}
        report["files"].append(info)
        if miss:
            report["errors"].append(f"{info['file']} ({table}): заавал байх багана олдсонгүй — {', '.join(miss)}. "
                                    f"loader_mapping.json-д гараар зааж өгнө үү.")
            continue
        collected[table] += normalize_rows(table, rows, colmap, pkey, report)
    validate(collected, report)
    return collected, report


def validate(t, report):
    for name in SCHEMA:
        report["counts"][name] = len(t[name])
        if not t[name] and name not in OPTIONAL_TABLES:
            report["errors"].append(f"'{name}' хүснэгт олдсонгүй")
    if not t["kinship"]:
        report["warnings"].append("Ураг төрлийн бүртгэл (kinship) байхгүй — ойрын хамаарлыг зөвхөн OpenData-гийн "
                                  "баталгаажаагүй шинжээр (эцгийн нэр, ургийн овог, хаяг) тэмдэглэнэ.")
    if not t["declarations"]:
        report["warnings"].append("АТГ-ын мэдүүлэг (declarations) байхгүй — 'мэдүүлгийн зөрүү' дохиог тооцохгүй.")
    persons = {r["recordId"] for r in t["persons"]}
    ents = {r["recordId"] for r in t["entities"]}
    dangling = set()
    for r in t["relationships"]:
        if r["subject"] not in ents:
            dangling.add(("subject", r["subject"]))
        if r["interestedParty"] not in persons and r["interestedParty"] not in ents:
            dangling.add(("party", r["interestedParty"]))
    if dangling:
        report["warnings"].append(f"relationships: {len(dangling)} лавлагаа persons/entities-д олдсонгүй "
                                  f"(жишээ: {', '.join(sorted(v for _, v in dangling)[:3])})")
    for name in ("persons", "entities"):
        seen, dup = set(), 0
        for r in t[name]:
            k = (r["recordId"], r.get("statementId"))
            dup += k in seen
            seen.add(k)
        if dup:
            report["warnings"].append(f"{name}: {dup} давхардсан мэдэгдэл")
    roles = {r["roleName"] for r in t["relationships"]}
    known = set(ROLE_MAP.values())
    odd = sorted(roles - known)
    if odd:
        report["warnings"].append(f"Танигдаагүй роль: {', '.join(odd[:5])} — эзэмшлийн роль гэж тооцохгүй")


def latest(rows):
    """Нэг recordId-ийн хамгийн сүүлийн мэдэгдлийг үлдээнэ (persons, entities)."""
    best = {}
    for r in rows:
        k = r["recordId"]
        if k not in best or (r["statementDate"] or "") >= (best[k]["statementDate"] or ""):
            best[k] = r
    return list(best.values())


def write_normalized(tables, report, out):
    os.makedirs(out, exist_ok=True)
    for name, rows in tables.items():
        if name in ("persons", "entities"):
            rows = latest(rows)
        with open(os.path.join(out, name + ".csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=SCHEMA[name], extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
    with open(os.path.join(out, "_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)


def load_normalized(d):
    """Хөдөлгүүрт: хэвшүүлсэн CSV-үүдийг уншина. Нэмэлт хүснэгт байхгүй бол хоосон."""
    out = {}
    for name in SCHEMA:
        p = os.path.join(d, name + ".csv")
        if os.path.exists(p):
            with open(p, encoding="utf-8-sig") as f:
                out[name] = list(csv.DictReader(f))
        else:
            out[name] = []
    return out


# ---------------------------------------------------------------- горилогчийн жагсаалт (se.csc.gov.mn)
CAND_FIELDS = {"surname": ["Овог"], "name": ["Нэр"], "register": ["Регистрийн дугаар", "Регистр"],
               "organization": ["Байгууллага"], "department": ["Дотоод нэгж"],
               "positionName": ["Албан тушаалын нэр", "Албан тушаал"], "status": ["Төлөв"]}


def read_candidates(path):
    rows, _ = read_table(path)
    out = []
    for r in rows:
        by_key = {key(k): v for k, v in r.items() if k}
        c = {f: next((by_key.get(key(a), "") for a in al if key(a) in by_key), "").strip()
             for f, al in CAND_FIELDS.items()}
        if c["surname"]:
            out.append(c)
    return out


def position_for(cand, positions):
    """Горилогчийн мөрийг албан тушаалын профайлтай тааруулна (байгууллага + албан тушаалын нэр)."""
    for p in positions:
        if key(p["positionName"]) == key(cand["positionName"]) and \
                (not cand["organization"] or key(p["organization"]) == key(cand["organization"])):
            return p
    return None


def main():
    ap = argparse.ArgumentParser(description="Бодит OpenData экспортыг хэвшүүлэх")
    ap.add_argument("src", help="түүхий файлуудын хавтас эсвэл нэг файл")
    ap.add_argument("--out", default=os.path.join(HERE, "data", "normalized"))
    ap.add_argument("--mapping", help="гараар заасан баганын mapping (JSON)")
    a = ap.parse_args()
    manual = json.load(open(a.mapping, encoding="utf-8")) if a.mapping else None
    tables, report = load_raw(a.src, manual)
    write_normalized(tables, report, a.out)
    print("Уншсан файлууд:")
    for f in report["files"]:
        print(f"  · {f['file']} → {f['table']} ({f['rows']} мөр)"
              + (f"; танигдаагүй багана: {', '.join(f['unmapped'])}" if f.get("unmapped") else ""))
    print("Тоо:", ", ".join(f"{k} {v}" for k, v in report["counts"].items()))
    for w in report["warnings"]:
        print("  ⚠", w)
    for e in report["errors"]:
        print("  ✖", e)
    print(f"Хэвшүүлсэн өгөгдөл: {a.out}")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows консол
    raise SystemExit(main())
