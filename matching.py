"""
Далдалсан (`*`) нэр дэвшигчийн мөрийг OpenData-гийн хүний бүртгэлтэй магадлалтайгаар холбох.

Мэдэгдэж буй зүйл: Овог/Нэрийн эхний 2 үсэг + урт, регистрийн 2 үсэг + сүүлийн 4 орон.
Зарчим:
  1. Мэдэгдэж буй тэмдэгт зөрвөл тэр хүн биш (хатуу шүүлт).
  2. Naive-Bayes likelihood ratio × prior → posterior (жин, босго config.json-д, үндэслэлтэй нь).
  3. Регистрийн нотолгоогүй (зөвхөн нэрээр) бол автоматаар ХОЛБОХГҮЙ.
  4. Автоматаар "linked" болсон ч эцсийн холболтыг эрх бүхий ахлах шинжээч баталгаажуулна.
  5. Гаралтад зөвхөн pseudonymId + итгэл + шалгуур. Бүтэн нэр/регистр сэргээхгүй.
"""
import json
import os
from dataclasses import dataclass

HERE = os.path.dirname(os.path.abspath(__file__))


def load_config(path=None):
    with open(path or os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        return json.load(f)


@dataclass
class Mask:
    prefix: str
    length: int

    @classmethod
    def parse(cls, s):
        s = (s or "").strip()
        i = s.find("*")
        return cls(prefix=(s if i < 0 else s[:i]).lower(), length=len(s))


@dataclass
class RegMask:
    letters: str
    tail: str

    @classmethod
    def parse(cls, s):
        s = (s or "").strip().lower()
        if not s:
            return None
        letters = "".join(ch for ch in s[:2] if ch.isalpha())
        tail = s[s.rfind("*") + 1:] if "*" in s else s[2:]
        return cls(letters=letters, tail=tail)

    def compare(self, other):
        lt = bool(self.letters and other.letters and self.letters == other.letters)
        tl = bool(self.tail and other.tail and (other.tail.endswith(self.tail) or self.tail.endswith(other.tail)))
        conflict = bool((self.letters and other.letters and self.letters != other.letters) or
                        (self.tail and other.tail and not tl))
        return lt, tl, conflict


def _name_lr(mask, value, label, why, lr):
    if not value:
        return 1.0, False
    v = value.strip().lower()
    if not v.startswith(mask.prefix):
        return 0.0, True
    if len(v) == mask.length:
        why.append(f"{label} эхний хоёр үсэг («{mask.prefix}») ба үсгийн тоо ({mask.length}) тохирсон")
        return lr["name_prefix_len"], False
    why.append(f"{label} эхний үсэг тохирсон, үсгийн тоо зөрсөн ({len(v)} ≠ {mask.length})")
    return lr["name_prefix_len"] * lr["name_len_mismatch"], False


def score_person(row, person, cfg):
    """row: {'surname','name','register'} далдалсан; person: хэвшүүлсэн persons мөр.
    Буцаах: (posterior, шалгуурууд, регистрийн нотолгоо байгаа эсэх)"""
    lr_cfg = cfg["matching"]["lr"]
    why, lr = [], 1.0
    for col, field, label in (("surname", "patronymicName", "Овгийн"), ("name", "givenName", "Нэрийн")):
        x, excluded = _name_lr(Mask.parse(row[col]), person.get(field, ""), label, why, lr_cfg)
        if excluded:
            return 0.0, [f"{label} эхний үсэг зөрсөн тул хасав"], False
        lr *= x
    reg_evidence = False
    rq, rp = RegMask.parse(row.get("register", "")), RegMask.parse(person.get("identifierMasked", ""))
    if rq and rp:
        lt, tl, conflict = rq.compare(rp)
        if conflict:
            return 0.0, ["Регистрийн дугаарын мэдэгдэж буй хэсэг зөрсөн тул хасав"], False
        if lt:
            lr *= lr_cfg["reg_letters"]; why.append("Регистрийн дугаарын үсэг тохирсон"); reg_evidence = True
        if tl:
            lr *= lr_cfg["reg_tail4"]; why.append(f"Регистрийн дугаарын сүүлийн {len(rq.tail)} орон тохирсон")
        elif rq.tail and not rp.tail:
            why.append("Регистрийн дугаарын сүүлийн орон улсын бүртгэлд байхгүй")
    else:
        why.append("Регистрийн дугаар улсын бүртгэлд байхгүй тул зөвхөн нэрээр харьцуулав")
    prior = cfg["matching"]["prior"]
    return lr * prior / (lr * prior + 1), why, reg_evidence


def resolve(row, persons, cfg):
    m = cfg["matching"]
    scored = []
    for p in persons:
        post, why, reg = score_person(row, p, cfg)
        if post > 0:
            scored.append({"personRecordId": p["recordId"], "pseudonymId": p["pseudonymId"],
                           "confidence": round(post, 6), "criteria": why, "registerEvidence": reg})
    scored.sort(key=lambda s: -s["confidence"])
    strong = [s for s in scored if s["confidence"] >= m["review"]]
    if m.get("require_register_evidence"):
        strong = [s for s in strong if s["registerEvidence"]]
    if not strong:
        status = "unresolved"
    elif len(strong) > 1:
        status = "ambiguous"
    elif strong[0]["confidence"] >= m["auto_link"]:
        status = "linked"
    else:
        status = "review"
    return {"status": status, "best": strong[0] if len(strong) == 1 else None, "candidates": scored[:5]}


STATUS_MN = {
    "linked": "Мэдээллийн тохирол өндөр — ахлах шинжээч батална",
    "review": "Мэдээллийн тохирол дунд — шинжээч хянана",
    "ambiguous": "Олон хүнтэй тохирч байна — үнэлгээ хийхгүй",
    "unresolved": "Улсын бүртгэлээс тохирох хүн олдсонгүй",
}
