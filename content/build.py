"""Собирает data/mXX.json и data/modules.json из описаний модулей."""
import importlib, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)

M01_FILES = {
 "narmer": "Narmer_Palette.jpg", "djoser": "Sakkara_01.jpg", "sphinx": "Sphinx_with_the_third_pyramid.jpg",
 "khufu": "Great_Pyramid_of_Giza_-_Pyramid_of_Khufu.jpg",
 "scribe": "Le_Scribe_accroupi_-_Musée_du_Louvre_Antiquités_égyptiennes_E_3023.jpg",
 "hatshepsut": "Templo_funerario_de_Hatshepsut,_Luxor,_Egipto,_2022-04-03,_DD_13.jpg",
 "nefertiti": "Nofretete_Neues_Museum.jpg", "tut": "CairoEgMuseumTaaMaskMostlyPhotographed.jpg",
 "abusimbel": "Ramsis,_Aswan_Governorate,_Egypt_-_panoramio.jpg",
 "ur-standard": "Denis_Bourez_-_British_Museum,_London_(8747049029)_(2).jpg",
 "ziggurat": "Ziggarat_of_Ur_001.jpg", "hammurabi": "P1050763_Louvre_code_Hammurabi_face_rwk.JPG",
 "lamassu": "Iraqi_Museum.jpg", "ishtar": "Berlín,_Museo_de_Pérgamo_05.jpg",
 "lionhunt": "Exhibition_I_am_Ashurbanipal_king_of_the_world,_king_of_Assyria,_British_Museum_(45972455081).jpg",
 "naramsin": "Stèle_de_Naram-Sin_-_Musée_du_Louvre_Antiquités_orientales_SB_4_;_AS_6065.jpg"}
M01_DEF = {
 "t-canon": "Свод правил изображения человека, который почти не менялся около 3000 лет",
 "t-amarna": "Искусство времени Эхнатона: удлинённые мягкие формы, семейные сцены царской четы, культ солнечного диска",
 "t-hypostyle": "Зал, перекрытие которого держит множество колонн",
 "t-pylon": "Монументальный вход в храм: две трапециевидные башни с проходом между ними",
 "t-mastaba": "Гробница знати: низкое прямоугольное здание со скошенными стенами",
 "t-ziggurat-vs-pyramid": "Ступенчатая башня из сырцового кирпича — основание для храма бога наверху"}
M01_TERM_NAME = {"t-ziggurat-vs-pyramid": "Зиккурат"}

KEEP = ("img", "file", "credit")
try:
    from images import IMG
except ModuleNotFoundError:
    IMG = {}


def finish(mid, cards):
    """Переносит уже скачанные фото из прежней сборки и добавляет запросы для поиска фото."""
    old = {}
    path = os.path.join(OUT, f"{mid}.json")
    if os.path.exists(path):
        old = {c["k"]: c for c in json.load(open(path, encoding="utf-8"))}
    for c in cards:
        o = old.get(c["k"], {})
        if not c.get("noimg") and o.get("img") and o.get("credit"):
            for k in KEEP:
                if k in o:
                    c[k] = o[k]
        if c["k"] in IMG:
            c["imgq"] = IMG[c["k"]]["q"]
            c["imgmust"] = IMG[c["k"]].get("must", [])
    return cards


mods = [{"id": "m01", "name": "Древний Восток", "file": "data/m01.json"}]
src = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "m01_base.json"), encoding="utf-8"))
for c in src:
    if c["k"] in M01_FILES:
        c["file"] = M01_FILES[c["k"]]
    if c["k"] in M01_DEF:
        c["d"] = M01_DEF[c["k"]]
        if c["k"] in M01_TERM_NAME:
            c["dn"] = M01_TERM_NAME[c["k"]]
EXTRA = {}
for name in ("extra_a", "extra_b", "extra_c"):
    try:
        EXTRA.update(importlib.import_module(name).EXTRA)
    except ModuleNotFoundError:
        pass
src += EXTRA.get("m01", [])
src = finish("m01", src)
json.dump(src, open(os.path.join(OUT, "m01.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
mods[0]["count"] = len(src)

seen = {c["k"] for c in src}
total = len(src)
for i in range(2, 14):
    mid = f"m{i:02d}"
    mod = importlib.import_module(mid)
    cards = mod.CARDS + EXTRA.get(mid, [])
    terms = [c for c in cards if c["k"].startswith("t-")]
    cards = [c for c in cards if not c["k"].startswith("t-")] + terms
    for c in cards:
        assert c["k"] not in seen, ("duplicate key", c["k"])
        seen.add(c["k"])
        if c["k"].startswith("t-"):
            assert c.get("d")
        else:
            assert isinstance(c["y"], int) and c["r"]
            for f in c["f"]:
                if f.get("ask"):
                    assert f["kw"], (c["k"], f["l"])
    cards = finish(mid, cards)
    json.dump(cards, open(os.path.join(OUT, f"{mid}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    works = [c for c in cards if not c["k"].startswith("t-")]
    mods.append({"id": mid, "name": mod.NAME, "file": f"data/{mid}.json", "count": len(cards)})
    total += len(cards)
    print(f"{mid} {mod.NAME}: {len(works)} произведений ({sum(1 for c in works if c.get('noimg'))} без фото), {len(cards)-len(works)} терминов")
json.dump(mods, open(os.path.join(OUT, "modules.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("всего карточек:", total)
