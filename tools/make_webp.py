"""Делает лёгкие копии фото для сайта: img/<модуль>/w/<ключ>.webp (полный размер для карточки)
и img/<модуль>/t/<ключ>.webp (миниатюры для каталога, лент и превью).

Оригиналы .jpg остаются: сайт берёт их, только если .webp нет.
Запуск: python tools/make_webp.py   (нужен Pillow)
"""
import glob
import os
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL, THUMB = 1100, 420  # длинная сторона полной копии; короткая сторона миниатюры


def fresh(src, dst):
    return os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src)


def save(im, dst, q):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    im.save(dst, "WEBP", quality=q, method=6)


n = 0
for src in sorted(glob.glob(os.path.join(ROOT, "img", "m*", "*.*"))):
    if not src.lower().endswith((".jpg", ".jpeg", ".png")):
        continue
    folder, name = os.path.split(src)
    key = os.path.splitext(name)[0]
    w, t = os.path.join(folder, "w", key + ".webp"), os.path.join(folder, "t", key + ".webp")
    if fresh(src, w) and fresh(src, t):
        continue
    im = Image.open(src).convert("RGB")
    a = im.copy()
    a.thumbnail((FULL, FULL), Image.LANCZOS)
    save(a, w, 74)
    b = im.copy()
    k = THUMB / min(b.size)
    if k < 1:
        b = b.resize((max(1, round(b.width * k)), max(1, round(b.height * k))), Image.LANCZOS)
    b.thumbnail((THUMB * 2, THUMB * 2), Image.LANCZOS)
    save(b, t, 66)
    n += 1
print("webp:", n)
