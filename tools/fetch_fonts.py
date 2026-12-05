"""Скачивает шрифты (Manrope, Bad Script) в папку fonts/, чтобы сайт не обращался к Google Fonts.

Запускается на GitHub (см. .github/workflows/site.yml). Если fonts/fonts.css уже есть — ничего не делает.
При любой ошибке пишет предупреждение и не ломает сборку: сайт тогда покажет системный шрифт.
"""
import hashlib
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "fonts")
CSS_URL = "https://fonts.googleapis.com/css2?family=Manrope:wght@500;600;700;800&family=Bad+Script&display=swap"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def main():
    if os.path.exists(os.path.join(OUT, "fonts.css")):
        print("Шрифты уже скачаны")
        return
    css = fetch(CSS_URL).decode("utf-8")
    # оставляем только кириллицу и латиницу
    blocks = re.findall(r"/\* ([\w-]+) \*/\s*(@font-face\s*{[^}]*})", css)
    keep = [b for name, b in blocks if name in ("cyrillic", "cyrillic-ext", "latin", "latin-ext")] or re.findall(r"@font-face\s*{[^}]*}", css)
    os.makedirs(OUT, exist_ok=True)
    out = []
    for b in keep:
        url = re.search(r"url\((https://[^)]+)\)", b).group(1)
        name = hashlib.sha1(url.encode()).hexdigest()[:12] + ".woff2"
        path = os.path.join(OUT, name)
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(fetch(url))
        out.append(b.replace(url, name))
    with open(os.path.join(OUT, "fonts.css"), "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print("Шрифтов скачано:", len(out))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # сайт работает и без своих шрифтов
        print("Предупреждение: шрифты не скачались:", e, file=sys.stderr)
