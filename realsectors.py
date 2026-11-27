"""
Бодит OpenData дээр салбар (ISIC секц) тус бүрийн эзэмшлийн хэв маягийн НЭГТГЭСЭН шинжилгээ.
Компани, хүний нэр, ID гаргахгүй — зөвхөн тоо. 3-аас цөөн тоог нууцална.

  python realsectors.py <opendata_хавтас> --db <ilt_index.sqlite>   → out/sector_insights.json

Шаардлага: эхлээд `python biglink.py index <хавтас> --db <индекс>` ажиллуулсан байх.
"""
import argparse
import csv
import json
import os
import sqlite3
import sys
import time

from loader import norm_isic

HERE = os.path.dirname(os.path.abspath(__file__))
csv.field_size_limit(2 ** 31 - 1)
SECTION_MN = {
    "A": "Хөдөө аж ахуй", "B": "Уул уурхай, олборлолт", "C": "Боловсруулах үйлдвэрлэл", "D": "Эрчим хүч",
    "E": "Ус хангамж, хог хаягдал", "F": "Барилга", "G": "Худалдаа", "H": "Тээвэр, агуулах",
    "I": "Зочид буудал, нийтийн хоол", "J": "Мэдээлэл, харилцаа холбоо", "K": "Санхүү, даатгал",
    "L": "Үл хөдлөх хөрөнгө", "M": "Мэргэжлийн, шинжлэх ухаан, техникийн үйлчилгээ",
    "N": "Удирдлага, дэмжлэг үзүүлэх үйлчилгээ", "O": "Төрийн удирдлага", "P": "Боловсрол",
    "Q": "Эрүүл мэнд, нийгмийн халамж", "R": "Урлаг, соёл, спорт", "S": "Бусад үйлчилгээ",
}
MIN_CELL = 3


def load_sections(c, activities_csv):
    c.executescript("DROP TABLE IF EXISTS act; CREATE TABLE act(entity TEXT, section TEXT);")
    buf = []
    with open(activities_csv, encoding="utf-8-sig", errors="replace", newline="") as f:
        r = csv.DictReader(f)
        for row in r:
            sec = norm_isic(row.get("code", ""))[:1]
            if sec in SECTION_MN:
                buf.append((row["recordId"], sec))
            if len(buf) >= 100_000:
                c.executemany("INSERT INTO act VALUES (?,?)", buf); buf.clear()
    if buf:
        c.executemany("INSERT INTO act VALUES (?,?)", buf)
    c.executescript("CREATE TABLE act2 AS SELECT DISTINCT entity, section FROM act; DROP TABLE act; "
                    "ALTER TABLE act2 RENAME TO act; CREATE INDEX act_e ON act(entity);")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--db", required=True)
    ap.add_argument("--since", default="2024-11-28", help="«сүүлийн 2 жил»-ийн эхлэл")
    a = ap.parse_args()
    t0 = time.time()
    c = sqlite3.connect(a.db)
    if not c.execute("SELECT count(*) FROM sqlite_master WHERE name='oi'").fetchone()[0]:
        c.executescript("""CREATE TABLE oi AS SELECT DISTINCT r.subject AS subject, r.party AS party, i.startDate AS s,
                           i.endDate AS e FROM interests i JOIN rel r ON r.id = i.relId WHERE i.role = 'shareholding';
                           CREATE INDEX oi_sp ON oi(subject, party);""")
    load_sections(c, os.path.join(a.src, "activities.csv"))
    q = lambda sql, *p: dict(c.execute(sql, p).fetchall())
    total = q("SELECT section, count(DISTINCT entity) FROM act GROUP BY section")
    changed = q("""SELECT a.section, count(DISTINCT o.subject) FROM oi o JOIN act a ON a.entity = o.subject
                   WHERE o.e >= ? GROUP BY a.section""", a.since)
    roundtrip = q("""SELECT a.section, count(DISTINCT x.subject) FROM oi x JOIN oi y
                     ON x.subject = y.subject AND x.party = y.party JOIN act a ON a.entity = x.subject
                     WHERE x.e <> '' AND y.s > x.e AND julianday(y.s) - julianday(x.e) BETWEEN 2 AND 730
                     GROUP BY a.section""")
    short = q("""SELECT a.section, count(DISTINCT o.subject) FROM oi o JOIN act a ON a.entity = o.subject
                 WHERE o.e <> '' AND o.s <> '' AND julianday(o.e) - julianday(o.s) BETWEEN 1 AND 180
                 GROUP BY a.section""")
    hide = lambda v: v if v == 0 or v >= MIN_CELL else None
    rows = []
    for sec, name in SECTION_MN.items():
        n = total.get(sec, 0)
        if n < 50:
            continue
        rt, ch, sh = roundtrip.get(sec, 0), changed.get(sec, 0), short.get(sec, 0)
        rows.append({"section": sec, "name": name, "companies": n,
                     "changedLast2y": hide(ch), "roundTrip": hide(rt), "shortHolding": hide(sh),
                     "roundTripPer1000": round(1000 * rt / n, 1) if rt >= MIN_CELL else None,
                     "changedPer1000": round(1000 * ch / n, 1) if ch >= MIN_CELL else None})
    rows.sort(key=lambda r: -(r["roundTripPer1000"] or 0))
    out = {"asOf": "2026-11-27", "since": a.since,
           "source": "Улсын бүртгэлийн нээлттэй өгөгдөл: activities, relationships, interests",
           "method": "Компанийг үйл ажиллагааны ISIC секцээр бүлэглэв (олон салбартай компани салбар бүрт тоологдоно). "
                     "Эргүүлэн авалт: ижил эзэмшигч эзэмшлээсээ гараад 2–730 хоногийн дотор эргэж орсон. "
                     "Түр эзэмшил: 1–180 хоног үргэлжилсэн. 0 хоногийн бүртгэлийн давхардлыг хассан.",
           "note": "Нэгтгэсэн тоо. Компани, хүний нэр гаргаагүй. Эдгээр хэв маяг өөрөө зөрчил биш.",
           "rows": rows, "seconds": round(time.time() - t0, 1)}
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    with open(os.path.join(HERE, "out", "sector_insights.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    for r in rows:
        print(f"{r['section']} {r['name'][:28]:28} компани {r['companies']:>7,}  эргүүлэн авсан {r['roundTrip'] or 0:>5}  "
              f"‰ {r['roundTripPer1000'] or 0:>5}  2 жилд өөрчлөгдсөн {r['changedLast2y'] or 0:>6}")
    print(f"{out['seconds']} сек")


if __name__ == "__main__":
    main()
