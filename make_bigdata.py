"""
OpenData-гийн ОЛОН ФАЙЛТАЙ бүтцээр синтетик өгөгдөл үүсгэнэ (зохиомол, "SYN").
data/raw доторх 6 хувилбарыг шигтгээд, эргэн тойронд нь санамсаргүй "шуугиан" хүмүүс, ААН нэмнэ.

  python make_bigdata.py --out data/big_small                       # тестэд (~2000 хүн)
  python make_bigdata.py --out <том_хавтас> --persons 300000 --entities 150000 --rels 1200000   # хурдны хэмжилт

Файлууд: persons, person_names (кирилл + латин галиг + монгол бичиг), entities, addresses, address_places,
soum_district, activities, relationships (зөвхөн subject/party), interests (төрөл, хувь, эхэлсэн/дууссан),
properties, closures, deregistrations, reorganisations, bans.
"""
import argparse
import csv
import os
import random
import sys

import loader
from engine import build_intervals

HERE = os.path.dirname(os.path.abspath(__file__))
LAT = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "ye", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "i",
       "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "ө": "ö", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
       "ү": "ü", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "y", "ь": "i",
       "э": "e", "ю": "yu", "я": "ya", "-": "-"}
TYPE = {"Үүсгэн байгуулагч": "founder", "Эцсийн өмчлөгч": "beneficialOwner", "Эрх барих этгээд": "director",
        "Хувьцаа эзэмшигч": "shareholding"}
PATR = ["Батболд", "Ганбаатар", "Дорж", "Энхбаяр", "Мөнхбат", "Сүхбаатар", "Баатар", "Төмөр", "Очир", "Лхагва",
        "Цэрэн", "Нямдорж", "Ганзориг", "Батсүх", "Пүрэв", "Даваа", "Бямба", "Жаргал", "Алтан", "Болд", "Цэнд",
        "Эрдэнэ", "Мягмар", "Наран", "Оюун", "Сайхан", "Тэмүүжин", "Хүрэл", "Чулуун", "Баяр", "Энх", "Дашдондог"]
GIVEN = ["Анударь", "Болормаа", "Ганзул", "Дэлгэрмаа", "Номин", "Оюунчимэг", "Сарантуяа", "Түвшин", "Хулан", "Цэцэг",
         "Батбаяр", "Билгүүн", "Ганбат", "Мөнх-Эрдэнэ", "Тэмүүлэн", "Хонгор", "Энхтөр", "Эрдэм", "Бат", "Дорж",
         "Солонго", "Энхжаргал", "Нямсүрэн", "Баярсайхан", "Төгөлдөр", "Ганболд", "Уянга", "Ганбаатар", "Золбоо"]
CLANS = ["SYN-Боржигон", "SYN-Хиад", "SYN-Тайчууд", "SYN-Олхонуд", "SYN-Хонгирад", "SYN-Горлос", "SYN-Уриангхай",
         "SYN-Мангуд", "SYN-Сартуул", "SYN-Хорчин", "SYN-Баарин", "SYN-Жалайр", "SYN-Хасаг", ""]
LETTERS = ["уб", "уа", "уд", "ук", "ус", "ун", "ея", "чб", "чд", "шз", "цв", "ух", "пэ", "кк", "мө", "нө", "дж"]
CODES = [("B05.10", "Чулуун нүүрс олборлолт"), ("B07.29", "Өнгөт металлын хүдэр"), ("B08.12", "Хайрга, элс"),
         ("C10.71", "Талх нарийн боов"), ("F41.20", "Барилга угсралт"), ("G47.11", "Жижиглэн худалдаа"),
         ("H49.41", "Ачаа тээвэр"), ("I56.10", "Ресторан"), ("J58.11", "Ном хэвлэл"), ("K64.20", "Холдинг"),
         ("M70.22", "Зөвлөх үйлчилгээ"), ("P85.59", "Сургалт"), ("Q86.10", "Эмнэлэг"), ("R90.01", "Урлаг")]
SOUMS = [("SD01", "Сүхбаатар дүүрэг", "Улаанбаатар"), ("SD02", "Баянгол дүүрэг", "Улаанбаатар"),
         ("SD03", "Хан-Уул дүүрэг", "Улаанбаатар"), ("SD04", "Баянзүрх дүүрэг", "Улаанбаатар"),
         ("SD05", "Чингэлтэй дүүрэг", "Улаанбаатар"), ("SD06", "Налайх дүүрэг", "Улаанбаатар"),
         ("SD07", "Багануур дүүрэг", "Улаанбаатар"), ("SD08", "Дархан сум", "Дархан-Уул")]


def lat(s):
    out = "".join(LAT.get(ch, ch) for ch in s.lower())
    return out[:1].upper() + out[1:]


class W:
    def __init__(self, d, name, header):
        self.f = open(os.path.join(d, name + ".csv"), "w", newline="", encoding="utf-8")
        self.w = csv.writer(self.f)
        self.w.writerow(header)

    def row(self, *r):
        self.w.writerow(r)

    def close(self):
        self.f.close()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "data", "big_small"))
    ap.add_argument("--persons", type=int, default=2000)
    ap.add_argument("--entities", type=int, default=1000)
    ap.add_argument("--rels", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    os.makedirs(a.out, exist_ok=True)
    raw, _ = loader.load_raw(os.path.join(HERE, "data", "raw"))

    P = W(a.out, "persons", ["recordId", "statementId", "statementDate", "recordStatus", "nationality", "birthDate", "identifierMasked"])
    N = W(a.out, "person_names", ["recordId", "nameType", "script", "fullName", "familyName", "givenName", "patronymicName"])
    E = W(a.out, "entities", ["recordId", "statementId", "statementDate", "recordStatus", "name", "entityType",
                              "registerNumber", "foundingDate", "dissolutionDate"])
    AD = W(a.out, "addresses", ["recordId", "type", "address", "placeId"])
    AP = W(a.out, "address_places", ["placeId", "name", "soumDistrictId"])
    SD = W(a.out, "soum_district", ["soumDistrictId", "name", "aimagCity"])
    AC = W(a.out, "activities", ["recordId", "code", "name", "licenseOrg", "licenseNumber", "startDate", "endDate", "status"])
    R = W(a.out, "relationships", ["recordId", "statementId", "statementDate", "recordStatus", "subject", "interestedParty"])
    I = W(a.out, "interests", ["relationshipId", "type", "share", "startDate", "endDate", "directOrIndirect"])
    PR = W(a.out, "properties", ["propertyId", "ownerId", "propertyType", "placeId", "startDate", "endDate"])
    CL = W(a.out, "closures", ["recordId", "date", "reason"])
    DR = W(a.out, "deregistrations", ["recordId", "date", "reason"])
    RO = W(a.out, "reorganisations", ["recordId", "date", "type", "successorId"])
    BA = W(a.out, "bans", ["recordId", "startDate", "endDate", "reason"])

    for sid, name, aimag in SOUMS:
        SD.row(sid, name, aimag)
        for h in range(1, 31):
            AP.row(f"{sid}-{h:02d}", f"{h}-р хороо", sid)

    # ---- шигтгэсэн 6 хувилбар
    for p in raw["persons"]:
        bd = ""
        if p["identifierMasked"].endswith("1111"):
            bd = "1979-03-11"            # регистрийн 11 = төрсөн өдөр
        P.row(p["recordId"], "st-" + p["recordId"], p["statementDate"], "new", "MN", bd, p["identifierMasked"])
        full = f"{p['patronymicName']} {p['givenName']}"
        N.row(p["recordId"], "legal", "Cyrl", full, p["familyName"], p["givenName"], p["patronymicName"])
        N.row(p["recordId"], "transliteration", "Latn", lat(full), lat(p["familyName"]), lat(p["givenName"]), lat(p["patronymicName"]))
        N.row(p["recordId"], "alternative", "Mong", "ᠪᠠᠲᠤ ᠳᠣᠷᠵᠢ", "", "ᠳᠣᠷᠵᠢ", "ᠪᠠᠲᠤ")
    addr_place = {"SYN: Хан-Уул": "SD03-04", "SYN: Налайх": "SD06-01", "SYN: Сүхбаатар": "SD01-08",
                  "SYN: Баянзүрх": "SD04-11", "SYN: Чингэлтэй": "SD05-02", "SYN: Баянгол": "SD02-05",
                  "SYN: Багануур": "SD07-01"}
    for e in raw["entities"]:
        E.row(e["recordId"], "st-" + e["recordId"], e["statementDate"], "new", e["name"], e["entityTypeDetails"],
              e["registerNumber"], e["foundingDate"], "")
        place = addr_place.get(e["registeredAddress"], "SD01-01")
        street = "12-р байр" if "12-р байр" in e["registeredAddress"] else f"{rng.randint(1, 80)}-р байр"
        AD.row(e["recordId"], "registered", street, place)
    for x in raw["activities"]:
        AC.row(x["recordId"], x["code"], x["name"], x["licenseOrg"], x["licenseNumber"], x["startDate"], x["endDate"], "Идэвхтэй")
    first = {}
    for r in raw["relationships"]:
        first.setdefault(r["recordId"], r)
    for rid, r in first.items():
        R.row(rid, r["statementId"], r["statementDate"], "new", r["subject"], r["interestedParty"])
    for seg in build_intervals(raw["relationships"]):
        I.row(seg["rid"].split("~")[0], TYPE[seg["role"]], f"{seg['share']:g}" if seg["share"] is not None else "",
              seg["start"], seg["end"] or "", "direct")
    PR.row("prop-1", "mn-person-SYN0101", "Орон сууц", "SD03-04", "2019-05-01", "")
    PR.row("prop-2", "mn-person-SYN0101", "Газар", "SD06-01", "2025-11-20", "")
    PR.row("prop-3", "mn-person-SYN0501", "Орон сууц", "SD01-08", "2018-02-01", "")
    CL.row("mn-le-SYN3101", "2025-03-01", "Үйл ажиллагаа түр зогсоосон")
    RO.row("mn-le-SYN1103", "2026-07-15", "Нэгтгэх", "mn-le-SYN1101")
    BA.row("mn-person-SYN0105", "2024-01-10", "2027-01-10", "Гүйцэтгэх удирдлагад томилогдох эрх хязгаарлагдсан")

    # ---- шуугиан (noise)
    pids = []
    for i in range(a.persons):
        pid = f"mn-person-N{i:07d}"
        pids.append(pid)
        patr, given, clan = rng.choice(PATR), rng.choice(GIVEN), rng.choice(CLANS)
        if i % 500 == 0:
            patr, given = "Алтан", "Дорж"        # ижил нэртэй төөрөгдүүлэгч
        u = rng.random()
        yy, mm, dd = rng.randint(55, 99), rng.randint(1, 12), rng.randint(1, 28)
        reg = f"{rng.choice(LETTERS)}{yy:02d}{mm:02d}{dd:02d}{rng.randint(0, 99):02d}"
        ident = reg[:2] + "****" + reg[-4:] if u < .6 else reg[:2] + "******" if u < .85 else ""
        P.row(pid, "st-" + pid, "2026-01-01", "new", "MN", f"19{yy}-{mm:02d}-{dd:02d}" if rng.random() < .3 else "", ident)
        N.row(pid, "legal", "Cyrl", f"{patr} {given}", clan, given, patr)
        if rng.random() < .5:
            N.row(pid, "transliteration", "Latn", lat(f"{patr} {given}"), lat(clan), lat(given), lat(patr))
    eids = []
    for i in range(a.entities):
        eid = f"mn-le-N{i:07d}"
        eids.append(eid)
        y = rng.randint(2000, 2026)
        E.row(eid, "st-" + eid, f"{y}-01-01", "new", f"SYN Шуугиан {i} ХХК", "ХХК", f"8{i:07d}", f"{y}-{rng.randint(1, 12):02d}-01", "")
        AD.row(eid, "registered", f"{rng.randint(1, 80)}-р байр", f"{rng.choice(SOUMS)[0]}-{rng.randint(1, 30):02d}")
        c, n = rng.choice(CODES)
        AC.row(eid, c, n, "", "", f"{y}-02-01", "", "Идэвхтэй")
        if rng.random() < .02:
            CL.row(eid, f"{rng.randint(2015, 2026)}-06-01", "Татан буугдсан")
    for i in range(a.rels):
        rid = f"rel-N{i:08d}"
        sub = rng.choice(eids)
        party = rng.choice(pids) if rng.random() < .9 else rng.choice(eids)
        y = rng.randint(2005, 2026)
        start = f"{y}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
        R.row(rid, "st-" + rid, start, "new", sub, party)
        end = f"{min(2026, y + rng.randint(0, 6))}-{rng.randint(1, 12):02d}-15" if rng.random() < .3 else ""
        if end and end <= start:
            end = ""
        I.row(rid, rng.choice(["shareholding", "founder", "beneficialOwner", "director"]),
              str(rng.choice([10, 20, 25, 33, 40, 50, 51, 60, 100])), start, end, "direct")
    for i in range(a.persons // 3):
        PR.row(f"prop-N{i}", rng.choice(pids), rng.choice(["Орон сууц", "Газар", "Авто машин"]),
               f"{rng.choice(SOUMS)[0]}-{rng.randint(1, 30):02d}", f"{rng.randint(2000, 2026)}-03-01", "")
    for w in (P, N, E, AD, AP, SD, AC, R, I, PR, CL, DR, RO, BA):
        w.close()
    print(f"{a.out}: {a.persons + len(raw['persons'])} хүн, {a.entities + len(raw['entities'])} ААН, "
          f"{a.rels + len(first)} холбоо")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
