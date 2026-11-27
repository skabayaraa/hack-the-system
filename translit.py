"""
Нэрийн хэвшүүлэлт ба blocking түлхүүр.

  · Кирилл  — жижиг үсэг, зай арилгана; зураасыг уртад тооцно (ТАЗ-ийн маск ч тооцдог).
  · Латин   — MNS 5217 галигийг кирилл рүү буцаана. Ө/О, Ү/У, Э/Е, И/Й ялгагдахгүй тул эхний 2 үсгийн
              БОЛОМЖИТ бүх хувилбарыг гаргана (kh→х, ts→ц, ch→ч, sh→ш, zh/j→ж, ya→я, yo→ё, yu→ю, ye→е).
  · Монгол бичиг (U+1800–U+18AF) — кирилл рүү найдвартай хөрвүүлэх боломжгүй. Хадгална, гэхдээ
              оноонд ТООЦОХГҮЙ ("харьцуулаагүй" гэж тэмдэглэнэ).
"""
import itertools
import re

LATIN_TOKENS = [
    ("kh", ["х"]), ("ts", ["ц"]), ("ch", ["ч"]), ("sh", ["ш"]), ("zh", ["ж"]),
    ("ya", ["я"]), ("yo", ["ё"]), ("yu", ["ю"]), ("ye", ["е"]),
    ("a", ["а"]), ("b", ["б"]), ("v", ["в"]), ("w", ["в"]), ("g", ["г"]), ("d", ["д"]), ("e", ["э", "е"]),
    ("j", ["ж"]), ("z", ["з"]), ("i", ["и", "й"]), ("k", ["к"]), ("q", ["к"]), ("l", ["л"]), ("m", ["м"]),
    ("n", ["н"]), ("o", ["о", "ө"]), ("ö", ["ө"]), ("p", ["п"]), ("r", ["р"]), ("s", ["с"]), ("t", ["т"]),
    ("u", ["у", "ү"]), ("ü", ["ү"]), ("f", ["ф"]), ("h", ["х"]), ("x", ["х"]), ("c", ["ц"]),
    ("y", ["ы", "й", "ү"]), ("-", ["-"]),
]
_TOK = sorted(LATIN_TOKENS, key=lambda t: -len(t[0]))
CYR = re.compile(r"[а-яөүё]", re.I)
MONG = re.compile(r"[᠀-᢯]")


def script_of(s):
    s = s or ""
    if MONG.search(s):
        return "mong"
    if CYR.search(s):
        return "cyrl"
    if re.search(r"[a-zA-Zöü]", s):
        return "latn"
    return "none"


def norm_cyr(s):
    return re.sub(r"[\s\.]+", "", (s or "").strip().lower())


def latin_tokens(s):
    s = re.sub(r"[\s\.']+", "", (s or "").strip().lower())
    out, i = [], 0
    while i < len(s):
        for lat, cyr in _TOK:
            if s.startswith(lat, i):
                out.append(cyr)
                i += len(lat)
                break
        else:
            i += 1          # танихгүй тэмдэгт — алгасна
    return out


def variant(name):
    """Нэг нэрийн хувилбарыг blocking/оноонд бэлдэнэ.
    Буцаах: {"script", "prefixes": {2 үсгийн угтвар}, "length": int|None, "exact": кирилл бол бүтэн}"""
    sc = script_of(name)
    if sc == "cyrl":
        n = norm_cyr(name)
        return {"script": sc, "prefixes": {n[:2]}, "length": len(n), "exact": n}
    if sc == "latn":
        toks = latin_tokens(name)
        if len(toks) < 2:
            return {"script": sc, "prefixes": set(), "length": None, "exact": None}
        pref = {a + b for a, b in itertools.product(toks[0], toks[1])}
        return {"script": sc, "prefixes": pref, "length": len(toks), "exact": None}
    return {"script": sc, "prefixes": set(), "length": None, "exact": None}


def mask_key(mask):
    """ТАЗ-ийн маск: 'Ба**' → ('ба', 4)"""
    m = (mask or "").strip()
    i = m.find("*")
    pre = (m if i < 0 else m[:i]).lower()
    return pre[:2], len(m)


def reg_key(s):
    """'цв****0502' → ('цв', '0502'); бүтэн регистр → мөн адил; хэш/танигдахгүй → None"""
    s = (s or "").strip().lower()
    if not re.fullmatch(r"[а-яөүё]{2}[\d*]{0,8}", s):
        return None
    tail = s[s.rfind("*") + 1:] if "*" in s else s[2:]
    return s[:2], tail[-4:]
