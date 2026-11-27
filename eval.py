"""
Калибровк ба нарийвчлалын хэмжилт: буруу эерэг (FP) ба буруу сөрөг (FN).

  python eval.py            → out/eval.json (UI-ийн "Аюулгүй байдал" хэсэгт харагдана)

1. Тулгалт — 2000 хүнтэй ЗОХИОМОЛ популяц, 200 эерэг (популяцид байгаа) + 200 сөрөг (байхгүй ч ижил
   нэрийн сангаас нэр авсан "ижил төстэй") горилогч. OpenData-д регистрийн сүүлийн орон 60%,
   зөвхөн үсэг 25%, огт байхгүй 15% гэж загварчилсан. Босго бүрээр FP/FN гаргана (калибровк).
2. Дохио — data/labels.json-ийн хүний гараар тэмдэглэсэн үнэн хариутай харьцуулна.

АНХААР: Хоёулаа синтетик. Бодит калибровкийг ТАЗ/АТГ-ын шинжээчдийн гараар шалгасан бодит
жишээн дээр давтан хийх ёстой (docs/CALIBRATION.md).
"""
import copy
import json
import os
import sys
import random
from collections import defaultdict

from engine import run
from matching import load_config, resolve

HERE = os.path.dirname(os.path.abspath(__file__))

PATR = ["Батболд", "Ганбаатар", "Дорж", "Энхбаяр", "Мөнхбат", "Сүхбаатар", "Баатар", "Төмөр", "Очир", "Лхагва",
        "Цэрэн", "Нямдорж", "Ганзориг", "Батсүх", "Пүрэв", "Даваа", "Бямба", "Жаргал", "Алтан", "Болд",
        "Эрдэнэ", "Мягмар", "Наран", "Оюун", "Сайхан", "Тэмүүжин", "Хүрэл", "Чулуун", "Шинэ", "Энх"]
GIVEN = ["Анударь", "Болормаа", "Ганзул", "Дэлгэрмаа", "Номин", "Оюунчимэг", "Сарантуяа", "Түвшин", "Хулан", "Цэцэг",
         "Батбаяр", "Билгүүн", "Ганбат", "Мөнх-Эрдэнэ", "Тэмүүлэн", "Хонгор", "Энхтөр", "Эрдэм", "Бат", "Дорж",
         "Солонго", "Энхжаргал", "Нямсүрэн", "Баярсайхан", "Төгөлдөр", "Ганболд", "Уянга", "Мишээл", "Анхбаяр", "Золбоо"]
LETTERS = ["уб", "уа", "уд", "ук", "ус", "ун", "ея", "чб", "чд", "шз", "цв", "ух", "пэ", "жш", "кк", "мө", "нө", "дж"]


def mask(s):
    return s[:2] + "*" * (len(s) - 2)


def make_person(rng, i):
    yy, mm, dd = rng.randint(60, 99), rng.randint(1, 12), rng.randint(1, 28)
    reg = f"{rng.choice(LETTERS)}{yy:02d}{mm:02d}{dd:02d}{rng.randint(0, 99):02d}"
    return {"recordId": f"p{i}", "pseudonymId": f"PSN-{i}", "patronymicName": rng.choice(PATR),
            "givenName": rng.choice(GIVEN), "reg": reg}


def opendata_view(p, rng):
    u = rng.random()
    ident = p["reg"][:2] + "****" + p["reg"][-4:] if u < 0.60 else p["reg"][:2] + "******" if u < 0.85 else ""
    return {**{k: v for k, v in p.items() if k != "reg"}, "identifierMasked": ident}


def cand_row(p):
    return {"surname": mask(p["patronymicName"]).capitalize(), "name": mask(p["givenName"]).upper(),
            "register": p["reg"][:2] + "****" + p["reg"][-4:]}


def rates(tp, fp, fn, tn):
    return {"fpRate": fp / (fp + tn) if fp + tn else None, "fnRate": fn / (fn + tp) if fn + tp else None,
            "precision": tp / (tp + fp) if tp + fp else None, "recall": tp / (tp + fn) if tp + fn else None}


def matching_eval(cfg, seed=7, n_pop=2000, n_pos=200, n_neg=200):
    rng = random.Random(seed)
    pop = [make_person(rng, i) for i in range(n_pop)]
    od = [opendata_view(p, rng) for p in pop]
    index = defaultdict(list)                      # хурдлуулах: овгийн 2 үсгээр
    for p in od:
        index[p["patronymicName"][:2].lower()].append(p)
    cases = [(cand_row(p), p["recordId"]) for p in rng.sample(pop, n_pos)]
    cases += [(cand_row(make_person(rng, 10_000 + i)), None) for i in range(n_neg)]
    out = []
    for row, truth in cases:
        res = resolve(row, index[row["surname"][:2].lower()], cfg)
        out.append((res, truth))
    return out


def score_matching(results, accept):
    tp = fp = fn = tn = 0
    for res, truth in results:
        pred = res["best"]["personRecordId"] if res["status"] in accept and res["best"] else None
        if truth is None:
            fp += pred is not None
            tn += pred is None
        else:
            tp += pred == truth
            fn += pred != truth
            fp += pred is not None and pred != truth
    return tp, fp, fn, tn


def signal_eval(cfg):
    lbl = json.load(open(os.path.join(HERE, "data", "labels.json"), encoding="utf-8"))
    payload = run(os.path.join(HERE, "data", "normalized"), os.path.join(HERE, "data", "candidates.csv"), cfg)
    tp = fp = fn = tn = 0
    per = defaultdict(lambda: [0, 0, 0, 0])
    keys = ["sector_overlap", "pre_nomination_transfer", "role_overlap", "round_trip", "declaration_gap", "new_entity", "opendata_hint"]
    errors = []
    for c in payload["candidates"]:
        got = {s["key"] for s in c["signals"]}
        want = set(lbl["signals"].get(c["id"], []))
        for k in keys:
            t = (k in got, k in want)
            i = {(True, True): 0, (True, False): 1, (False, True): 2, (False, False): 3}[t]
            per[k][i] += 1
            if t in ((True, False), (False, True)):
                errors.append(f"{c['id']}: {k} {'илүү гарсан (FP)' if t[0] else 'алдсан (FN)'}")
        m_truth = lbl["match"].get(c["id"])
        m_ok = c["match"]["status"] in ("linked", "review")
        if not m_ok and m_truth:
            errors.append(f"{c['id']}: тулгалт алдсан (FN)")
    for v in per.values():
        tp, fp, fn, tn = tp + v[0], fp + v[1], fn + v[2], tn + v[3]
    return (tp, fp, fn, tn), per, errors


def background_rate(cfg, n=300, seed=5):
    """Хэв маяг суулгаагүй санамсаргүй хүмүүсийг (data/big_small-ийн шуугиан) уул уурхайн албан тушаалд нэр дэвшсэн
    гэж үзээд үнэлнэ. Тэдний хэд нь «Өндөр» гарч байгаа нь буруу анхааруулгын ойролцоо түвшин."""
    import csv as _csv, tempfile
    import biglink, loader, engine
    src = os.path.join(HERE, "data", "big_small")
    if not os.path.exists(src):
        import make_bigdata
        make_bigdata.main(["--out", src])
    srcs = biglink.open_sources(src)
    rows = lambda name, cols: list(srcs[name].rows(cols))
    names = {r[0]: r for r in rows("person_names", ["id", "nameType", "script", "givenName", "patronymicName", "familyName"])
             if r[2] == "Cyrl"}
    pkey = b"bg"
    T = {k: [] for k in loader.SCHEMA}
    for r in rows("persons", ["id", "statementDate", "identifier"]):
        nm = names.get(r[0], ("", "", "", "", "", ""))
        T["persons"].append({"recordId": r[0], "statementId": "", "statementDate": r[1], "recordStatus": "new",
                             "pseudonymId": loader.pseudonym(r[0], pkey), "givenName": nm[3], "patronymicName": nm[4],
                             "familyName": nm[5], "nationality": "MN", "identifierMasked": r[2]})
    for r in rows("entities", biglink.FILES["entities"]):
        T["entities"].append({"recordId": r[0], "statementId": "", "statementDate": r[1], "recordStatus": "new", "name": r[2],
                              "entityTypeDetails": r[3], "registerNumber": r[4], "foundingDate": r[5],
                              "dissolutionDate": r[6], "registeredAddress": r[7], "status": ""})
    for r in rows("activities", biglink.FILES["activities"]):
        T["activities"].append({"recordId": r[0], "code": loader.norm_isic(r[1]), "name": r[2], "licenseOrg": r[3],
                                "licenseNumber": r[4], "startDate": r[5], "endDate": r[6], "status": r[7]})
    T["relationships"] = biglink.relationships_rows(rows("relationships", biglink.REL_COLS), rows("interests", biglink.INT_COLS))
    raw, _ = loader.load_raw(os.path.join(HERE, "data", "raw"))
    T["positions"] = raw["positions"]
    d = tempfile.mkdtemp()
    loader.write_normalized(T, {"counts": {}, "warnings": [], "errors": []}, d)
    D = engine.Data(d, cfg)
    pos = T["positions"][0]
    pool = sorted(p for p in D.persons if p.startswith("mn-person-N"))
    sample = random.Random(seed).sample(pool, min(n, len(pool)))
    idx = [engine.assess(pid, pos, D, cfg)["riskIndex"] for pid in sample]
    urgent = sum(1 for x in idx if x >= 55)
    return {"n": len(idx), "urgentShare": urgent / len(idx), "mediumShare": sum(1 for x in idx if 25 <= x < 55) / len(idx),
            "meanIndex": round(sum(idx) / len(idx), 1), "maxIndex": max(idx)}


def main():
    cfg = load_config()
    res = matching_eval(cfg)
    rows = []
    for name, accept in (("Мэдээллийн тохирол — автомат (≥ 0.95)", ("linked",)),
                         ("Мэдээллийн тохирол — шинжээчийн хяналтад (≥ 0.50)", ("linked", "review"))):
        tp, fp, fn, tn = score_matching(res, accept)
        rows.append({"name": name, **rates(tp, fp, fn, tn), "n": len(res)})
    sweep = []
    for thr in (0.5, 0.8, 0.9, 0.95, 0.99):
        c2 = copy.deepcopy(cfg)
        c2["matching"]["auto_link"] = thr
        tp, fp, fn, tn = score_matching(matching_eval(c2), ("linked",))
        sweep.append({"autoLink": thr, **rates(tp, fp, fn, tn)})
    (tp, fp, fn, tn), per, errors = signal_eval(cfg)
    rows.append({"name": "Анхаарах тэмдэг — бүх төрөл (6 туршилтын горилогч)", **rates(tp, fp, fn, tn), "n": tp + fp + fn + tn})
    names = {"sector_overlap": "салбартай давхцал", "pre_nomination_transfer": "эзэмшлийн шилжүүлэг", "round_trip": "эргүүлэн авалт", "role_overlap": "давхардсан хугацаа",
             "declaration_gap": "мэдүүлгийн зөрүү", "new_entity": "шинэ компани", "opendata_hint": "дам холбоо"}
    for k, v in per.items():
        rows.append({"name": f"  · {names[k]}", **rates(*v), "n": sum(v)})
    bg = background_rate(cfg)
    rows.append({"name": f"Энгийн хүнд «Өндөр» гэж буруу гарсан ({bg['n']} хүн)", "fpRate": bg["urgentShare"],
                 "fnRate": None, "precision": None, "recall": None, "n": bg["n"]})
    out = {"note": "Синтетик туршилт. Тохирол: 2000 хүнтэй популяц, 200 эерэг + 200 ижил төстэй сөрөг. Анхаарах тэмдэг: "
                   "6 тэмдэглэсэн горилогч. Буруу анхааруулга: хэв маяг суулгаагүй энгийн хүмүүс. Бодит калибровкийг "
                   "шинжээчийн тэмдэглэсэн бодит хэргээр давтана.",
           "rows": rows, "autoLinkSweep": sweep, "signalErrors": errors, "background": bg}
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    with open(os.path.join(HERE, "out", "eval.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    pct = lambda x: "—" if x is None else f"{100 * x:5.1f}%"
    print(f"{'Хэмжүүр':48} {'FP':>7} {'FN':>7} {'Precision':>10} {'Recall':>8}")
    for r in rows:
        print(f"{r['name']:48} {pct(r['fpRate']):>7} {pct(r['fnRate']):>7} {pct(r['precision']):>10} {pct(r['recall']):>8}")
    print("\nАвтомат тохирлын босгын калибровк:")
    for s in sweep:
        print(f"  ≥{s['autoLink']:.2f}: FP {pct(s['fpRate'])}  FN {pct(s['fnRate'])}")
    for e in errors:
        print("  ✖", e)
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows консол
    main()
