"""Сборка карточек из компактных описаний.

Ключевые слова для проверки ответов (kw) по времени, месту и автору
выводятся из текста автоматически; ключевые слова названия пишутся вручную.
"""
import re

ROMAN = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
         (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
RVAL = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


def roman(n):
    out = ""
    for v, s in ROMAN:
        while n >= v:
            out += s
            n -= v
    return out


def from_roman(s):
    s = s.lower()
    total = 0
    for i, ch in enumerate(s):
        v = RVAL[ch]
        if i + 1 < len(s) and RVAL[s[i + 1]] > v:
            total -= v
        else:
            total += v
    return total


REGION_KW = {
    "eg": ["египет", "егип"], "mes": ["месопотам", "двуреч"],
    "gr": ["греци", "эллад"], "it": ["итали"], "rome": ["рим", "итали"],
    "fr": ["франц"], "nl": ["нидерлан", "голланд"], "fl": ["фландр", "фламанд", "нидерлан", "бельги"],
    "de": ["германи", "немец"], "en": ["англи", "британ"], "es": ["испани"],
    "rus": ["рус", "росси"], "ru": ["росси", "ссср"], "byz": ["визант", "константинопол"],
    "ie": ["ирланди", "британ"], "at": ["австри"], "be": ["бельги"], "no": ["норвеги"],
    "pf": ["таити", "полинез", "океани"], "ir": ["иран", "перси"], "cz": ["чехи", "праг"], "pl": ["польш"], "us": ["сша", "америк"], "ch": ["швейцари"],
}

STOP = {"около", "начало", "начала", "конец", "конца", "середина", "середины", "годы",
        "годов", "династия", "династии", "копия", "копии", "римская", "римские", "оригинал",
        "оригинала", "предположительно", "примерно", "датировка", "спорна", "серия", "версии",
        "закончен", "завершён", "завершена", "освящён", "освящена", "построен", "построена",
        "работы", "основные", "росписи", "мозаики", "реконструкция", "проект"}


def stem(w):
    w = w.lower().replace("ё", "е")
    n = len(w)
    if n <= 4:
        return w
    if n <= 6:
        return w[:-1]
    return w[:-2]


def cap_words(s):
    return [x for x in re.findall(r"[A-Za-zА-Яа-яЁё]+", s) if x[0].isupper() and len(x) >= 3]


def time_kw(s):
    kw = set()
    bc = "до н. э" in s or "до н.э" in s
    ad = "н. э" in s and not bc
    for n in re.findall(r"\d{2,4}", s):
        v = int(n)
        kw.add(n)
        if v >= 1000:
            kw.add(n[:3])
        if bc or ad or v >= 100:
            c = (v - 1) // 100 + 1
            kw.add(str(c))
            kw.add(roman(c))
    for r in re.findall(r"(?<![A-Za-zА-Яа-я])([IVXLC]{1,6})(?![A-Za-zА-Яа-я])", s):
        try:
            v = from_roman(r)
        except KeyError:
            continue
        kw.add(r.lower())
        kw.add(str(v))
    for w in re.findall(r"[А-Яа-яЁё]{6,}", s):
        if w.lower() not in STOP:
            kw.add(stem(w))
    return sorted(kw)


def place_kw(s, r):
    kw = {stem(w) for w in cap_words(s)}
    kw.update(REGION_KW.get(r, []))
    return sorted(kw)


def author_kw(s, extra=()):
    skip = {"Старший", "Младший", "Мастер"}
    kw = {stem(w) for w in cap_words(s) if w not in skip}
    kw.update(extra)
    return sorted(kw)


def work(m, k, t, kw, time, y, place, r, how, why, author=None, akw=(), museum=None,
         mat=None, wiki=None, file=None, name=None, noimg=False, q=None):
    assert len(how) == 3, k
    f = []
    if not noimg:
        f.append({"l": "Название", "a": name or t, "kw": kw, "ask": True})
    f.append({"l": "Время", "a": time, "kw": time_kw(time), "ask": True})
    f.append({"l": "Место", "a": place, "kw": place_kw(place, r), "ask": True})
    if author:
        f.append({"l": "Автор", "a": author, "kw": author_kw(author, akw), "ask": True})
    if museum:
        f.append({"l": "Хранится", "a": museum})
    if mat:
        f.append({"l": "Материал", "a": mat})
    c = {"k": k, "t": t, "f": f, "how": how, "why": why, "m": m, "y": y, "r": r}
    if noimg:
        c["noimg"] = True
        c["q"] = q or t
    if wiki:
        c["wiki"] = wiki
    if file:
        c["file"] = file
    return c


def term(m, k, t, d, dkw, ex, exkw, how, why):
    assert len(how) == 3, k
    d = d[0].upper() + d[1:]
    return {"k": "t-" + k, "q": t, "t": t, "d": d,
            "f": [{"l": "Что это", "a": d, "kw": dkw, "ask": True},
                  {"l": "Пример", "a": ex, "kw": exkw, "ask": True}],
            "how": how, "why": why, "m": m}
