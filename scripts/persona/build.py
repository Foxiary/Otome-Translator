#!/usr/bin/env python3
"""Build the files of PersonA (GSX, exe 1.01) in Vietnamese or English.

usage: build.py vi|en <original game folder> <output folder> <font folder> [dialogue.xlsx]

The game folder must hold the original files. Into the output folder go
  PersonA.exe     engine patches for Latin text (gsx_exe.py) and its messages
  PersonA_VI.ttc  the text faces (gsx_font.py); PersonA_EN.ttc in English
  PersonA.sce     system texts and the menu bar; with a dialogue sheet (dialogue.py) also the story,
                  with a second message box where a line needs one (pages.py)
  PersonA.gsdb    names of the speakers, the music and the endings; the scene titles of that sheet,
                  which the endings take their names from too
  PersonADF.K5    the pictures of the UI (ui_images.py) in the archive that is searched first
"""
import json
import os
import re
import struct
import sys
from concurrent.futures import ProcessPoolExecutor

from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "..", "engines", "gsx", "tools")]
import dialogue  # noqa: E402
import gsx_db  # noqa: E402
import gsx_exe  # noqa: E402
import gsx_font  # noqa: E402
import gsx_k5  # noqa: E402
import gsx_sce  # noqa: E402
import pages  # noqa: E402
import ui_images  # noqa: E402

SERIF, SANS = "PersonA Mincho", "PersonA Gothic"
FACES = {SERIF: ("Newsreader/static/Newsreader_14pt-Regular.ttf", 1.05), SANS: ("Open_Sans/OpenSans-Regular.ttf", 0.95)}
PICTURE_FONTS = "Source_Serif_4/static"
SAVE_TITLE = 40     # characters of a scene title that a save slot keeps ...
SAVE_WIDTH = 155    # ... and the pixels it has for them, in the sans face
SAVE_SIZE = 14.0    # height of that face's em


def load(language, name):
    with open(os.path.join(HERE, language, name), encoding="utf-8") as file:
        return json.load(file)


def shortener(fonts):
    """-> function that cuts a scene title at a word so that it fits in a save slot"""
    file, size = FACES[SANS]
    face = ImageFont.truetype(os.path.join(fonts, file), 1000)
    fits = lambda text: face.getlength(text) * size * SAVE_SIZE / 1000 <= SAVE_WIDTH and len(text) <= SAVE_TITLE

    def shorten(title):
        words, short = title.split(), title
        while not fits(short) and len(words) > 1:
            words.pop()
            short = " ".join(words).rstrip(".,!? ") + "..."
        return short
    return shorten


def is_scene(name):
    return re.match(r"s_[a-z]+_\d+", name) is not None


def longer_save_titles(sce):
    """A save slot keeps 10 characters of the scene title, which fits Japanese; Latin
    letters are narrower."""
    first, end = sce.code(sce.names.index("SaveData_SaveProc_Sub"))
    for words, at in (((0x60001, 0, 0x10001, 10, 0xD, 0), 3),       # if the title is longer than 10
                      ((0x70, 2, 0x45CE, 1, 0, 1, 10), 6)):         # take its first 10
        place = sce.body.find(struct.pack("<%dI" % len(words), *words), first, end)
        if place < 0:
            raise ValueError("the save function is not the one of 1.01")
        struct.pack_into("<I", sce.body, place + 4 * at, SAVE_TITLE)


def script(data, characters, done, names, texts, shorten, fit):
    """-> the new scenario, {Japanese scene title: title}"""
    sce = gsx_sce.SCE(data)
    titles, left = dialogue.put(sce, dialogue.lines(sce, characters), done, names["speakers"], shorten, fit.split,
                                fit.check_choice)
    if done:
        print("%d lines of the story are still Japanese" % left)
    unused = set(texts["script"])
    for f, strings in sce.strings.items():
        if is_scene(sce.names[f]):
            continue
        for i, text in enumerate(strings):
            if text in texts["script"]:
                strings[i] = texts["script"][text]
                unused.discard(text)
    if unused:
        raise ValueError("not in the script: %s" % sorted(unused))
    menu = sce.menu()
    for row, text in texts["menu"].items():
        menu[int(row)] = text
    sce.set_menu(menu)
    longer_save_titles(sce)
    pages.add_functions(sce, fit.faces[0])
    if fit.long_ending(titles.get(japanese, ending) for japanese, ending in names["endings"].items()):
        pages.smaller_endings(sce)
    return sce.build(), titles


def database(db, names, titles, plate):
    for table, texts in (("CharList", names["speakers"]), ("MusicList", names["music"]), ("EndingList", {**names["endings"], **titles})):
        left = [t for _, t in db.strings(table) if t not in texts and re.search("[\u3040-\u9fff]", t)]
        if left:
            raise ValueError("%s: no translation for %s" % (table, left))
        db.replace(table, {row: texts[text] for row, text in db.strings(table) if text in texts})
    if titles:
        db.replace("MemoirList", {row: plate(titles[text]) for row, text in db.strings("MemoirList") if text in titles})
    return db.build()


def _encode(job):
    name, picture, alpha = job
    return name, gsx_k5.encode(picture, alpha)


def pictures(game, fonts, texts):
    """-> [(entry row, data)] of the new PersonADF.K5"""
    first, main = (gsx_k5.K5(os.path.join(game, "PersonA%s.K5" % k)) for k in ("DF", "IF"))
    source = {e[1][:-3]: (k, e) for k in (main, first) for e in k.entries if e[1].startswith("IF_") and e[1].endswith(".k4")}
    data = {name: k.read(e) for name, (k, e) in source.items()}
    drawn = ui_images.draw({n: gsx_k5.decode(d) for n, d in data.items()}, os.path.join(fonts, PICTURE_FONTS), texts)
    with ProcessPoolExecutor(6) as pool:
        new = dict(pool.map(_encode, [(n, p, gsx_k5.info(data[n])["alpha"] != 0) for n, p in drawn.items()], chunksize=5))
    files = [(e[4], new.pop(e[1][:-3], None) or first.read(e)) for e in first.entries]
    return files + [(source[n][1][4], d) for n, d in new.items()]


def main(language, game, out, fonts, sheet=None):
    font = "PersonA_%s.ttc" % language.upper()
    read = lambda name: open(os.path.join(game, name), "rb").read()
    os.makedirs(out, exist_ok=True)
    if os.path.samefile(game, out):
        raise SystemExit("the output folder must not be the game folder")
    names, texts = load(language, "names.json"), load(language, "system_text.json")
    done, renamed = dialogue.read(sheet, language) if sheet else ({}, {})
    names["speakers"].update(renamed)
    db = gsx_db.GSDB(read("PersonA.gsdb"))
    fit = pages.Texts([gsx_font.widths(os.path.join(fonts, f), size) for f, size in FACES.values()])
    scenario, titles = script(read("PersonA.sce"), [t for _, t in db.strings("CharList")], done, names,
                              texts, shortener(fonts), fit)
    made = {
        "PersonA.sce": scenario,
        "PersonA.gsdb": database(db, names, titles, fit.title),
        "PersonA.exe": gsx_exe.patch(read("PersonA.exe"), font, SERIF, SANS, texts["exe"]),
    }
    for name, data in made.items():
        open(os.path.join(out, name), "wb").write(data)
    gsx_font.build(os.path.join(out, font), [(n, os.path.join(fonts, f), size) for n, (f, size) in FACES.items()])
    gsx_k5.write(os.path.join(out, "PersonADF.K5"), pictures(game, fonts, load(language, "ui_text.json")))
    for name in [*made, font, "PersonADF.K5"]:
        print("%-15s %d" % (name, os.path.getsize(os.path.join(out, name))))


if __name__ == "__main__":
    if not 5 <= len(sys.argv) <= 6 or sys.argv[1] not in dialogue.LANGUAGES:
        sys.exit(__doc__)
    main(*sys.argv[1:])
