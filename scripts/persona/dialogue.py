#!/usr/bin/env python3
"""The story text of PersonA as a spreadsheet, and back into the scenario.

usage: dialogue.py <original game folder> <out.xlsx> [translated.xlsx]

One tab per route. Every shown line has its own row in reading order, with the
scene titles and choices between them. The ID is the function and the number of
the text call in it. With a third argument the translations of that sheet are
carried over into the new one.

The sheet has a column for each language (LANGUAGES); build.py takes one of them.
A line that some row before it already has, from the same speaker, may stay
empty: it takes the translation of that row (column "Giống dòng").
build.py calls read() and put().
"""
import json
import os
import re
import sys
from copy import copy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "..", "engines", "gsx", "tools")]
import gsx_db  # noqa: E402
import gsx_sce  # noqa: E402

ROUTES = {"kyo": "Chung", "eri": "Erik", "rau": "Raoul", "fil": "Philip", "ric": "Richard", "rem": "Remy",
          "rvf": "Raoul x Philip", "rvr": "Richard x Remy"}
# called function: (kind, string argument with the text, with the speaker, with the voice)
TEXT_CALLS = {"MSG": ("voice", 1, None, 0), "MSG_Alias": ("alias", 2, 0, 1), "MSGW": ("text", 0, None, None),
              "MSGM": ("thought", 0, None, None), "SetSceneName": ("scene", 0, None, None), "SL": ("choice", 0, None, None)}
KINDS = {"text": "Lời dẫn", "thought": "Độc thoại", "scene": "TÊN CẢNH", "choice": "LỰA CHỌN"}
VOICES = ["CHR", "ERI", "RAU", "FIL", "RIC", "REM", "DAR", "LUC", "MEG", "CAR", "CHA", "HEL"]     # rows 0.. of CharList
MORE_VOICES = {"VAL": 16, "ALT": 17, "BYU": 18}     # "$AA" is row 19, "$AB" row 20, ...
MARKS = {"{Christine}": "\x05\u8000\u8000\u8de7", "{Daaé}": "\x05\u8000\u8000\u8de6", "<br>": "\b"}
LANGUAGES = {"vi": "Tiếng Việt", "en": "Tiếng Anh"}       # titles of their columns
HEADER = ["ID", "Loại / Người nói", "Tiếng Nhật", LANGUAGES["vi"], "Ghi chú", "Giống dòng", "File giọng", LANGUAGES["en"]]
SPEAKERS = "Tên nhân vật"
LONGEST = {None: 150, "choice": 38, "scene": 24}     # characters that fit: three message lines, a choice, a save slot


def lines(sce, characters):
    """-> [(route, id, kind, speaker, text, voice, (function, place of the text, place of the speaker))]"""
    wanted = {sce.names.index(name): call for name, call in TEXT_CALLS.items()}
    out = []
    for f in sce.strings:
        match = re.match(r"s_([a-z]+)_\d+", sce.names[f])
        if not match or match[1] not in ROUTES:
            continue
        number = 0
        for called, arguments in sce.calls(f):
            if called not in wanted:
                continue
            number += 1
            kind, text, speaker, voice = wanted[called]
            given = [(place, sce.strings[f][value]) for place, type_, value in arguments if type_ == gsx_sce.STRING]
            file = given[voice][1] if voice is not None else ""
            who = given[speaker][1] if speaker is not None else characters[_row(file)] if kind == "voice" else ""
            out.append((match[1], "%s#%d" % (sce.names[f], number), kind, who, given[text][1], file,
                        (f, given[text][0], given[speaker][0] if speaker is not None else None)))
    return out


def _row(voice):
    code = voice.split("-")[0]
    if code[0] == "$":
        return 19 + 26 * (ord(code[1]) - 65) + ord(code[2]) - 65
    return VOICES.index(code) if code in VOICES else MORE_VOICES[code]


def show(text):
    for mark, code in MARKS.items():
        text = text.replace(code, mark)
    if re.search("[\x00-\x1f]", text):
        raise ValueError("unknown control code in %r" % text)
    return text


def code(text, where):
    text = text.strip().replace("\r", "").replace("\n", "<br>")
    for mark, value in MARKS.items():
        text = text.replace(mark, value)
    if re.search(r"[{}<>]", text):
        raise ValueError("%s: unknown mark in %r (allowed: %s)" % (where, text, " ".join(MARKS)))
    return text


def write(path, rows, speakers, old=None):
    """old: {language: {id: translation}}"""
    from openpyxl import Workbook
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Font, PatternFill
    old = old or {}
    book = Workbook()
    guide = book.active
    guide.title = "Hướng dẫn"
    bold, top = Font(bold=True), Alignment(wrap_text=True, vertical="top")
    fills = {"scene": PatternFill("solid", fgColor="D9D2E9"), "choice": PatternFill("solid", fgColor="FCE5CD")}
    grey, head = Font(color="999999"), PatternFill("solid", fgColor="CFE2F3")
    sample = book.create_sheet()
    looks = {}      # styles are made once: setting them on every cell takes a minute
    for i, (fill, plain) in enumerate((f, p) for f in (None, *fills.values()) for p in (True, False)):
        cell = sample.cell(1, 1 + i)
        cell.alignment = top
        if fill:
            cell.fill = fill
        if not plain:
            cell.font = grey
        looks[fill, plain] = cell._style
    book.remove(sample)
    first, count = {}, {}
    sheets = {r: book.create_sheet(name) for r, name in ROUTES.items()}
    names = book.create_sheet(SPEAKERS)
    for route, id_, kind, who, text, voice, _ in rows:
        sheet = sheets[route]
        if route not in count:
            _heading(sheet, HEADER, (16, 24, 60, 60, 30, 16, 22, 60), bold, head)
        key = kind, who, text
        same = first.setdefault(key, id_)
        n = count.setdefault(route, [0, 0])
        n[0] += 1
        n[1] += same == id_
        label = KINDS.get(kind) or show(speakers.get(who, who))
        repeated = same != id_
        sheet.append([id_, label, show(text), old.get("vi", {}).get(id_), None, same if repeated else None, voice or None,
                      old.get("en", {}).get(id_)])
        for cell, plain in zip(sheet[n[0] + 1], (False, True, not repeated, True, True, not repeated, False, True)):
            cell._style = copy(looks[fills.get(kind), plain])
    limit = PatternFill("solid", bgColor="F4CCCC")
    too_long = "LEN($D2)>IF($B2=\"%s\",%d,IF($B2=\"%s\",%d,%d))" % (
        KINDS["choice"], LONGEST["choice"], KINDS["scene"], LONGEST["scene"], LONGEST[None])
    for sheet in sheets.values():
        sheet.auto_filter.ref = "A1:H%d" % sheet.max_row
        sheet.conditional_formatting.add("D2:D%d" % sheet.max_row, FormulaRule(formula=[too_long], fill=limit))
    _heading(names, ["Tiếng Nhật", "Tiếng Việt", "Ghi chú"], (30, 30, 40), bold, head)
    for jp, vi in speakers.items():
        names.append([jp, vi])
    guide.column_dimensions["A"].width, guide.column_dimensions["B"].width = 26, 100
    total = [sum(c[i] for c in count.values()) for i in (0, 1)]
    for line in [
        ("PersonA - lời thoại", None),
        ("Cách dịch", "Điền bản dịch vào cột D (Tiếng Việt). Không sửa cột A (ID) và cột C (Tiếng Nhật), không đổi tên tab."),
        ("{Christine} {Daaé}", "Tên và họ của nữ chính do người chơi đặt. Giữ nguyên cả ngoặc nhọn, đặt vào đúng chỗ trong câu."),
        ("<br>", "Xuống dòng. Game tự ngắt dòng ở khoảng trắng nên hầu như không cần dùng."),
        ("Dòng chữ xám", "Câu này, cùng người nói, đã có ở dòng ghi trong cột F. Để trống thì game lấy bản dịch của dòng đó; điền vào nếu muốn dịch khác."),
        ("Ô đỏ", "Bản dịch quá dài: lời thoại trên %d ký tự (ba dòng), lựa chọn trên %d, tên cảnh trên %d (màn hình Lưu sẽ cắt bớt)."
         % (LONGEST[None], LONGEST["choice"], LONGEST["scene"])),
        ("Ô tím, ô cam", "Tím là tên cảnh (hiện ở màn hình Lưu, Tải, Hồi tưởng). Cam là lựa chọn của người chơi."),
        (SPEAKERS, "Tên hiện trên khung thoại. Đã dịch sẵn, sửa ở tab đó nếu muốn đổi."),
        ("Dấu câu", "Dùng ... thay cho …… và ――, không dùng dấu 。; tên trong ngoặc dùng []."),
        (None, None),
        ("Tab", "Số dòng / số dòng cần dịch (đã trừ dòng lặp)"),
        *((ROUTES[r], "%d / %d" % tuple(c)) for r, c in count.items()),
        ("Tổng", "%d / %d" % tuple(total)),
    ]:
        guide.append(line)
        guide.cell(guide.max_row, 1).font = bold
        guide.cell(guide.max_row, 2).alignment = top
    book.save(path)
    return total


def _heading(sheet, titles, widths, bold, fill):
    for i, (title, width) in enumerate(zip(titles, widths), 1):
        cell = sheet.cell(1, i, title)
        cell.font, cell.fill = bold, fill
        sheet.column_dimensions[cell.column_letter].width = width
    sheet.freeze_panes = "A2"


def read(path, language="vi"):
    """-> {id: translation}, {Japanese name: name}"""
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=True)
    done, names = {}, {}
    for sheet in book:
        if sheet.title != SPEAKERS and sheet.title not in ROUTES.values():
            continue
        rows = sheet.iter_rows(values_only=True)
        titles = next(rows)
        if LANGUAGES[language] not in titles:
            if sheet.title == SPEAKERS:     # names.json has them
                continue
            raise ValueError("%s: no column %s" % (sheet.title, LANGUAGES[language]))
        column = titles.index(LANGUAGES[language])
        found = {r[0]: str(r[column]) for r in rows if r[0] and r[column] is not None and str(r[column]).strip()}
        (names if sheet.title == SPEAKERS else done).update(found)
    return done, names


def put(sce, rows, done, speakers, shorten=str, split=str, check_choice=str):
    """Set the translations into the scenario; shorten(title) is what the save slots will show and
    split(text) a line with its page breaks (pages.py), check_choice(text) a choice.
    -> ({Japanese scene title: whole title}, lines left)"""
    first, titles, left = {}, {}, 0
    for _, id_, kind, who, text, _, (f, place, speaker_place) in rows:
        key = kind, who, text
        if id_ in done:
            first.setdefault(key, done[id_])
        new = done.get(id_) or first.get(key)
        if new:
            new = code(new, id_)
            sce.set_argument(f, place, {"scene": shorten, "choice": check_choice}.get(kind, split)(new))
            if kind == "scene":
                titles.setdefault(text, new)
        else:
            left += 1
        if speaker_place and who in speakers:
            sce.set_argument(f, speaker_place, speakers[who])
    return titles, left


def main(game, out, translated=None):
    load = lambda name: open(os.path.join(game, name), "rb").read()
    speakers = json.load(open(os.path.join(HERE, "vi", "names.json"), encoding="utf-8"))["speakers"]
    characters = [t for _, t in gsx_db.GSDB(load("PersonA.gsdb")).strings("CharList")]
    rows = lines(gsx_sce.SCE(load("PersonA.sce")), characters)
    done, names = {}, {}
    for language in LANGUAGES if translated else ():
        done[language], more = read(translated, language)
        names = names or more
    used = {who for _, _, _, who, *_ in rows if who and "\x05" not in who}
    missing = used - set(speakers)
    if missing:
        raise ValueError("names.json lacks %s" % sorted(missing))
    print("%d lines, %d to translate" % tuple(write(out, rows, {**{k: v for k, v in speakers.items() if k in used}, **names}, done)))


if __name__ == "__main__":
    if not 3 <= len(sys.argv) <= 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
