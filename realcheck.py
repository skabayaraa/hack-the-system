"""
Бодит OpenData дээрх НЭГТГЭСЭН шалгалт — хувь хүний ID, нэр, компанийн нэр гаргахгүй, зөвхөн тоо.

  python realcheck.py <opendata_хавтас> --db <ilt_index.sqlite>   → out/real_check.json

Хариулах асуулт:
  1. Файлуудыг бүрэн уншиж чадаж байна уу (мөрийн тоо, хугацаа)?
  2. Далдалсан нэрээр (овог 2 үсэг+урт, нэр 2 үсэг) хүнийг ялгах боломжтой юу? — блокийн хэмжээ
  3. Эзэмшил "шилжүүлээд буцааж авах", "богино хугацаанд дамжуулах" хэв маяг бодит өгөгдөлд хэр түгээмэл вэ?
"""
import argparse
import csv
import json
import os
import sqlite3
import statistics
import sys
import time
from collections import Counter

from translit import variant

HERE = os.path.dirname(os.path.abspath(__file__))
csv.field_size_limit(2 ** 31 - 1)
OWNER = "('shareholderOrMember','founder','beneficialOwner')"


def count_rows(path):
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        return sum(1 for _ in csv.reader(f)) - 1


def name_blocks(path):
    """Нэр дэвшигчийн маскаас мэдэгдэх хэсгээр (овог: 2 үсэг+урт, нэр: 2 үсэг) хүмүүсийг бүлэглэнэ."""
    keys = Counter()
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        r = csv.DictReader(f)
        for row in r:
            p, g = variant(row.get("patronymicName", "")), variant(row.get("givenName", ""))
            if p["exact"] and g["exact"]:
                keys[(p["exact"][:2], p["length"], g["exact"][:2], g["length"])] += 1
    sizes = sorted(keys.values())
    persons = sum(sizes)
    pct = lambda q: sizes[min(len(sizes) - 1, int(q * len(sizes)))]
    in_unique = sum(1 for s in sizes if s == 1)
    # хүн бүрийн өнцгөөс: өөртэй нь ижил маскаар хэдэн хүн байгаа вэ
    weighted = sorted(s for s in sizes for _ in range(s)) if persons < 3_000_000 else sizes
    wq = lambda q: weighted[min(len(weighted) - 1, int(q * len(weighted)))]
    return {"persons": persons, "distinctMasks": len(keys), "uniqueByMask": in_unique,
            "uniqueShare": round(in_unique / persons, 4) if persons else 0,
            "sameMaskMedianForAPerson": wq(0.5), "sameMaskP90ForAPerson": wq(0.9),
            "blockMedian": statistics.median(sizes) if sizes else 0, "blockP90": pct(0.9)}


def patterns(db):
    c = sqlite3.connect(db)
    c.executescript("CREATE INDEX IF NOT EXISTS i_id ON rel(id); CREATE INDEX IF NOT EXISTS i_sp ON rel(subject, party);")
    q = lambda sql: c.execute(sql).fetchone()[0]
    owner_records = q(f"SELECT count(DISTINCT id) FROM rel WHERE role IN {OWNER}")
    closed = q(f"SELECT count(DISTINCT id) FROM rel WHERE role IN {OWNER} AND recordStatus='closed'")
    round_trip = q(f"""
        SELECT count(DISTINCT a.subject) FROM rel a JOIN rel b ON a.subject=b.subject AND a.party=b.party
        WHERE a.role IN {OWNER} AND b.role IN {OWNER} AND a.recordStatus='closed' AND b.recordStatus='new'
          AND b.statementDate > a.statementDate AND julianday(b.statementDate)-julianday(a.statementDate) <= 730""")
    pass_through = q(f"""
        SELECT count(*) FROM rel a JOIN rel b ON a.id=b.id
        WHERE a.role IN {OWNER} AND a.recordStatus='new' AND b.recordStatus='closed'
          AND julianday(b.statementDate)-julianday(a.statementDate) BETWEEN 0 AND 180""")
    by_year = c.execute(f"""
        SELECT substr(statementDate,1,4) y, count(*) FROM rel WHERE role IN {OWNER} AND recordStatus='closed'
        GROUP BY y HAVING y >= '2015' ORDER BY y""").fetchall()
    has_int = c.execute("SELECT count(*) FROM sqlite_master WHERE name='interests'").fetchone()[0]
    with_dates = q("SELECT count(DISTINCT relId) FROM interests WHERE startDate<>''") if has_int else 0
    return {"ownerRelationships": owner_records, "ownerClosed": closed,
            "entitiesWithRoundTripWithin2y": round_trip, "ownerRecordsHeldUnder180d": pass_through,
            "ownerExitsByYear": dict(by_year), "relationshipsWithInterestDates": with_dates}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--db", required=True)
    a = ap.parse_args()
    t0 = time.time()
    out = {"files": {}, "timing": {}}
    for f in ("persons.csv", "entities.csv", "activities.csv", "addresses.csv"):
        t = time.time()
        out["files"][f] = {"rows": count_rows(os.path.join(a.src, f)),
                           "MB": round(os.path.getsize(os.path.join(a.src, f)) / 1e6, 1)}
        out["timing"][f] = round(time.time() - t, 1)
    t = time.time()
    out["nameMasks"] = name_blocks(os.path.join(a.src, "persons.csv"))
    out["timing"]["nameMasks"] = round(time.time() - t, 1)
    t = time.time()
    out["patterns"] = patterns(a.db)
    out["timing"]["patterns"] = round(time.time() - t, 1)
    out["timing"]["total"] = round(time.time() - t0, 1)
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    with open(os.path.join(HERE, "out", "real_check.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
