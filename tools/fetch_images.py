"""Скачивает свободные фото для карточек и записывает автора и лицензию.

Запускается на GitHub (см. .github/workflows/site.yml), можно и локально:
    python tools/fetch_images.py

Для каждой карточки из data/m*.json:
  * если указан "file" — берёт этот файл с Wikimedia Commons;
  * иначе ищет главную свободную картинку статьи "wiki" в английской Википедии
    (только свободные лицензии — pilicense=free);
  * проверяет лицензию (общественное достояние, CC0, CC BY, CC BY-SA),
    сохраняет уменьшенную копию в img/<модуль>/<ключ>.jpg и пишет в карточку
    "img" и "credit" (автор, лицензия, ссылка на страницу файла).
Карточки с "noimg": true пропускаются (работы под авторским правом).
Итог — в data/images-report.md.
"""
import glob
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "art-cards/1.0 (educational flashcards; https://github.com)"
API_EN = "https://en.wikipedia.org/w/api.php"
API_COMMONS = "https://commons.wikimedia.org/w/api.php"
WIDTH = 800
ALLOWED = re.compile(r"^(public domain|pd\b|pd-|cc0|cc[ -]?by(-sa)?\b|fal\b|free art|attribution\b|no restrictions|copyrighted free use)", re.I)
FORCE = "--force" in sys.argv
# в поиске пропускаем явно не те файлы: могилы, двери, звонницы, копии и детали
BAD = re.compile(r"grave|могил|door|двер|звонниц|belfry|detail|деталь|fragment|фрагмент|copy|копия|stud(y|ies)|этюд|эскиз|sketch", re.I)


def get(url, params):
    params = dict(params, format="json", formatversion=2)
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # сетевые сбои — повторить
            if attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))


def download(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            return
        except Exception:
            if attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))


def plain(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def lead_images(titles, lic="free"):
    """{название статьи: имя файла главной картинки}; лицензию потом проверяет file_info"""
    out = {}
    for i in range(0, len(titles), 40):
        chunk = titles[i:i + 40]
        d = get(API_EN, {"action": "query", "prop": "pageimages", "piprop": "name", "pilimit": 50,
                         "pilicense": lic, "redirects": 1, "titles": "|".join(chunk)})
        q = d.get("query", {})
        alias = {t: t for t in chunk}
        for n in q.get("normalized", []):
            for k, v in alias.items():
                if v == n["from"]:
                    alias[k] = n["to"]
        for r in q.get("redirects", []):
            for k, v in alias.items():
                if v == r["from"]:
                    alias[k] = r["to"]
        found = {p["title"]: p.get("pageimage") for p in q.get("pages", []) if not p.get("missing")}
        for k, v in alias.items():
            if found.get(v):
                out[k] = found[v]
        time.sleep(0.5)
    return out


def commons_search(query):
    """Имена файлов с Commons по поисковому запросу (первые результаты)."""
    d = get(API_COMMONS, {"action": "query", "list": "search", "srnamespace": 6, "srlimit": 20,
                          "srsearch": query})
    names = []
    for r in d.get("query", {}).get("search", []):
        t = r["title"].split(":", 1)[1]
        if re.search(r"\.(jpe?g|png|tiff?)$", t, re.I):
            names.append(t)
    time.sleep(0.5)
    return names


def ok_license(lic):
    return bool(ALLOWED.match(lic or "")) and not re.search(r"\b(nc|nd)\b", lic or "", re.I)


def file_info(files):
    """{имя файла: сведения о файле с Commons}"""
    out = {}
    names = sorted(set(files))
    for api in (API_COMMONS, API_EN):
        todo = [f for f in names if f not in out]
        for i in range(0, len(todo), 40):
            chunk = todo[i:i + 40]
            d = get(api, {"action": "query", "prop": "imageinfo", "iiprop": "url|extmetadata|mime",
                          "iiurlwidth": WIDTH, "titles": "|".join("File:" + f for f in chunk)})
            q = d.get("query", {})
            back = {("File:" + f).replace("_", " "): f for f in chunk}
            for n in q.get("normalized", []):
                if n["from"].replace("_", " ") in back:
                    back[n["to"]] = back[n["from"].replace("_", " ")]
            for p in q.get("pages", []):
                ii = (p.get("imageinfo") or [None])[0]
                name = back.get(p["title"])
                if not ii or not name:
                    continue
                meta = ii.get("extmetadata", {})
                val = lambda k: plain(meta.get(k, {}).get("value", ""))
                out[name] = {
                    "thumb": ii.get("thumburl") or ii.get("url"),
                    "page": ii.get("descriptionurl"),
                    "mime": ii.get("mime", ""),
                    "license": val("LicenseShortName"),
                    "author": val("Artist") or val("Credit"),
                }
            time.sleep(0.5)
    return out


def main():
    paths = sorted(glob.glob(os.path.join(ROOT, "data", "m[0-9][0-9].json")))
    mods = {p: json.load(open(p, encoding="utf-8")) for p in paths}
    need = []
    for cards in mods.values():
        for c in cards:
            if c.get("noimg") or c["k"].startswith("t-"):
                continue
            if c.get("img") and c.get("credit") and not FORCE:
                continue
            need.append(c)
    print("Нужно фото:", len(need))
    if not need:
        return
    titles = []
    for c in need:
        if not c.get("file"):
            w = c.get("wiki")
            titles += w if isinstance(w, list) else ([w] if w else [])
    leads = lead_images(sorted(set(titles))) if titles else {}
    for c in need:
        if not c.get("file"):
            w = c.get("wiki")
            for t in (w if isinstance(w, list) else [w]):
                if t and leads.get(t):
                    c["_file"] = leads[t]
                    break
    # 2) если свободной главной картинки нет — берём любую главную, лицензию проверим ниже
    rest = [c for c in need if not c.get("file") and not c.get("_file")]
    t2 = sorted({t for c in rest for t in (c["wiki"] if isinstance(c.get("wiki"), list) else [c.get("wiki")]) if t})
    leads2 = lead_images(t2, "any") if t2 else {}
    for c in rest:
        w = c.get("wiki")
        for t in (w if isinstance(w, list) else [w]):
            if t and leads2.get(t):
                c["_file"] = leads2[t]
                break
    info = file_info([c.get("file") or c.get("_file") for c in need if c.get("file") or c.get("_file")])
    # 3) поиск по Commons для тех, у кого так и нет подходящего файла
    for c in need:
        f = c.get("file") or c.get("_file")
        if f and f in info and ok_license(info[f]["license"]):
            continue
        w = c.get("wiki")
        w = (w[0] if isinstance(w, list) else w) or ""
        q = c.get("imgq") or re.sub(r"\s*\([^)]*\)", "", w).strip()
        if not q:
            continue
        must = [x.lower() for x in c.get("imgmust", [])]
        found = [n for n in commons_search(q)
                 if all(any(v in n.lower() for v in x.split("|")) for x in must) and not BAD.search(n)]
        if not found:
            continue
        extra = file_info(found)
        for name in found:
            m = extra.get(name)
            if m and ok_license(m["license"]) and m["mime"] in ("image/jpeg", "image/png", "image/tiff"):
                info[name] = m
                c.pop("file", None)
                c["_file"] = name
                c["_search"] = True
                break

    report = {"ok": [], "search": [], "nofile": [], "license": [], "error": []}
    for c in need:
        f = c.pop("_file", None) or c.get("file")
        searched = c.pop("_search", False)
        if not f or f not in info:
            report["nofile"].append(f"{c['m']} {c['k']} — {c['t']} (wiki: {c.get('wiki')})")
            continue
        meta = info[f]
        lic = meta["license"] or ""
        if not ok_license(lic):
            report["license"].append(f"{c['m']} {c['k']} — {c['t']}: {f} ({meta['license'] or 'лицензия не указана'})")
            continue
        ext = ".png" if "png" in meta["mime"] else ".jpg"
        rel = f"img/{c['m']}/{c['k']}{ext}"
        try:
            download(meta["thumb"], os.path.join(ROOT, rel))
        except Exception as e:
            report["error"].append(f"{c['m']} {c['k']}: {e}")
            continue
        c["img"] = rel
        c["file"] = f
        c["credit"] = {"author": meta["author"][:160], "license": meta["license"], "url": meta["page"]}
        report["search" if searched else "ok"].append(f"{c['m']} {c['k']} — {c['t']}: {f} — {meta['license']}")
        time.sleep(0.3)

    for p, cards in mods.items():
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(cards, fh, ensure_ascii=False, separators=(",", ":"))

    lines = ["# Фото для карточек", ""]
    names = {"ok": "Загружено", "search": "Найдено поиском по Викискладу — проверь, та ли это работа",
             "nofile": "Не нашлось свободной картинки — выбрать вручную (поле file)",
             "license": "Лицензия не подошла", "error": "Ошибка загрузки"}
    for k, title in names.items():
        lines += [f"## {title}: {len(report[k])}", ""] + [f"- {x}" for x in report[k]] + [""]
    with open(os.path.join(ROOT, "data", "images-report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print({k: len(v) for k, v in report.items()})


if __name__ == "__main__":
    main()
