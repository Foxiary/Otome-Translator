#!/usr/bin/env python3
"""Make the font file gsx_exe.py loads: Latin and Vietnamese glyphs only.

The em of these faces gets the height of the game's character cell (the exe patch
sees to it), times `size`. Windows cuts a glyph off at usWinAscent and
usWinDescent, so these must hold the tallest letters, such as "Ẫ".

Usage: gsx_font.py <out.ttc> <family>=<font.ttf>[@size] ...
"""
import sys

from fontTools import subset
from fontTools.ttLib import TTCollection, TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph

CHARACTERS = [*range(0x20, 0x7F), *range(0xA0, 0x180), 0x1A0, 0x1A1, 0x1AF, 0x1B0,
              *range(0x300, 0x370), *range(0x1E00, 0x1F00), 0x2013, 0x2014]
BLANKS = range(0x250, 0x270)        # empty glyphs of 0, 1, 2 ... pixels where the letters have BLANK_SIZE pixels
BLANK_SIZE = 14
VIETNAMESE = "ăâđêôơưĂÂĐÊÔƠƯ" + "".join(map(chr, range(0x1EA0, 0x1EFA)))


def face(path, family, size=1.0):
    font = TTFont(path)
    options = subset.Options(layout_features=[], hinting=False, notdef_outline=True,
                             name_IDs=[0, 7, 8, 9, 10, 11, 13, 14], drop_tables=["DSIG", "STAT", "GPOS", "GSUB", "GDEF"])
    cut = subset.Subsetter(options)
    cut.populate(unicodes=CHARACTERS)
    cut.subset(font)
    missing = [c for c in VIETNAMESE if ord(c) not in font.getBestCmap()]
    if missing:
        raise ValueError("%s lacks %s" % (path, "".join(missing)))
    head, os2, hhea = font["head"], font["OS/2"], font["hhea"]
    head.unitsPerEm = round(head.unitsPerEm / size)
    glyphs = [g for g in map(font["glyf"].__getitem__, font.getGlyphOrder()) if g.numberOfContours]
    os2.usWinAscent = os2.sTypoAscender = hhea.ascent = max(g.yMax for g in glyphs)
    os2.usWinDescent = -min(g.yMin for g in glyphs)
    os2.sTypoDescender = hhea.descent = -os2.usWinDescent
    os2.sTypoLineGap = hhea.lineGap = 0
    order = font.getGlyphOrder()
    for pixels, character in enumerate(BLANKS):
        name = "blank%d" % pixels
        order.append(name)
        font["glyf"][name], font["hmtx"][name] = Glyph(), (round(head.unitsPerEm * pixels / BLANK_SIZE), 0)
        for table in font["cmap"].tables:
            table.cmap[character] = name
    font.setGlyphOrder(order)
    os2.usWeightClass, os2.fsSelection = 400, 0x40
    head.macStyle = 0
    for number, text in ((1, family), (2, "Regular"), (3, family + " Regular"), (4, family), (6, family.replace(" ", ""))):
        font["name"].setName(text, number, 3, 1, 0x409)
    return font


def widths(path, size=1.0):
    """-> {character: width in em of the face that face() makes}"""
    font = TTFont(path)
    em = round(font["head"].unitsPerEm / size)
    return {chr(c): font["hmtx"][name][0] / em for c, name in font.getBestCmap().items() if c in CHARACTERS}


def build(out, faces):
    """faces: [(family, font file, size)]"""
    ttc = TTCollection()
    ttc.fonts = [face(path, family, size) for family, path, size in faces]
    ttc.save(out)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__.split("Usage: ")[1].strip())
    wanted = []
    for spec in sys.argv[2:]:
        name, _, source = spec.partition("=")
        source, _, scale = source.partition("@")
        wanted.append((name, source, float(scale or 1)))
    build(sys.argv[1], wanted)
