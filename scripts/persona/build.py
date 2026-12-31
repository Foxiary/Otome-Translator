#!/usr/bin/env python3
"""Build the Vietnamese files of PersonA (GSX, exe 1.01).

usage: build.py <original game folder> <output folder> <font folder> [dialogue.xlsx]

The game folder must hold the original files. Into the output folder go
  PersonA.exe     engine patches for Vietnamese (gsx_exe.py) and its messages
  PersonA_VI.ttc  the text faces (gsx_font.py)
  PersonA.sce     system texts and the menu bar; with a dialogue sheet (dialogue.py) also the story
  PersonA.gsdb    names of the speakers, the music and the endings; the scene titles of that sheet
  PersonADF.K5    the pictures of the UI (ui_images.py) in the archive that is searched first
"""
import json
import os
import re
import struct
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "..", "engines", "gsx", "tools")]
import dialogue  # noqa: E402
import gsx_db  # noqa: E402
import gsx_exe  # noqa: E402
import gsx_font  # noqa: E402
import gsx_k5  # noqa: E402
import gsx_sce  # noqa: E402
import ui_images  # noqa: E402

SERIF, SANS, FONT = "PersonA Mincho", "PersonA Gothic", "PersonA_VI.ttc"
FACES = {SERIF: ("Newsreader/static/Newsreader_14pt-Regular.ttf", 1.05), SANS: ("Open_Sans/OpenSans-Regular.ttf", 0.95)}
PICTURE_FONTS = "Source_Serif_4/static"
SAVE_TITLE = 24     # characters of a scene title that fit in a save slot


def load(name):
    return json.load(open(os.path.join(HERE, name), encoding="utf-8"))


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


def script(data, characters, done, speakers):
    """-> the new scenario, {Japanese scene title: title}"""
    texts = load("system_text.json")
    sce = gsx_sce.SCE(data)
    titles, left = dialogue.put(sce, dialogue.lines(sce, characters), done, speakers)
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
    return sce.build(), titles


def database(db, names, titles):
    for table, texts in (("CharList", names["speakers"]), ("MusicList", names["music"]), ("EndingList", names["endings"])):
        left = [t for _, t in db.strings(table) if t not in texts and re.search("[\u3040-\u9fff]", t)]
        if left:
            raise ValueError("%s: no translation for %s" % (table, left))
        db.replace(table, {row: texts[text] for row, text in db.strings(table) if text in texts})
    if titles:
        db.replace("MemoirList", {row: titles[text] for row, text in db.strings("MemoirList") if text in titles})
    return db.build()


def _encode(job):
    name, picture, alpha = job
    return name, gsx_k5.encode(picture, alpha)


def pictures(game, fonts):
    """-> [(entry row, data)] of the new PersonADF.K5"""
    first, main = (gsx_k5.K5(os.path.join(game, "PersonA%s.K5" % k)) for k in ("DF", "IF"))
    source = {e[1][:-3]: (k, e) for k in (main, first) for e in k.entries if e[1].startswith("IF_") and e[1].endswith(".k4")}
    data = {name: k.read(e) for name, (k, e) in source.items()}
    drawn = ui_images.draw({n: gsx_k5.decode(d) for n, d in data.items()}, os.path.join(fonts, PICTURE_FONTS))
    with ProcessPoolExecutor(6) as pool:
        new = dict(pool.map(_encode, [(n, p, gsx_k5.info(data[n])["alpha"] != 0) for n, p in drawn.items()], chunksize=5))
    files = [(e[4], new.pop(e[1][:-3], None) or first.read(e)) for e in first.entries]
    return files + [(source[n][1][4], d) for n, d in new.items()]


def main(game, out, fonts, sheet=None):
    read = lambda name: open(os.path.join(game, name), "rb").read()
    os.makedirs(out, exist_ok=True)
    if os.path.samefile(game, out):
        raise SystemExit("the output folder must not be the game folder")
    names = load("names.json")
    done, renamed = dialogue.read(sheet) if sheet else ({}, {})
    names["speakers"].update(renamed)
    db = gsx_db.GSDB(read("PersonA.gsdb"))
    scenario, titles = script(read("PersonA.sce"), [t for _, t in db.strings("CharList")], done, names["speakers"])
    made = {
        "PersonA.sce": scenario,
        "PersonA.gsdb": database(db, names, titles),
        "PersonA.exe": gsx_exe.patch(read("PersonA.exe"), FONT, SERIF, SANS, load("system_text.json")["exe"]),
    }
    for name, data in made.items():
        open(os.path.join(out, name), "wb").write(data)
    gsx_font.build(os.path.join(out, FONT), [(n, os.path.join(fonts, f), size) for n, (f, size) in FACES.items()])
    gsx_k5.write(os.path.join(out, "PersonADF.K5"), pictures(game, fonts))
    for name in [*made, FONT, "PersonADF.K5"]:
        print("%-15s %d" % (name, os.path.getsize(os.path.join(out, name))))


if __name__ == "__main__":
    main(*sys.argv[1:])
