#!/usr/bin/env python3
"""Build the font a Vietnamese-patched YU-RIS game needs.

The game stores text as Shift-JIS, which has no Vietnamese letters, so applysheet.py writes a
stand-in character for each letter (see its --map). This builds a TrueType font in which

  * every stand-in code point draws the Vietnamese letter it stands for,
  * ASCII is drawn with a Latin font you choose,
  * the Japanese characters the patched game still shows (kana, punctuation, kanji) come from a
    second font, so nothing turns into an empty box.

The engine lays text out on a fixed grid (\TD.SIZE gives a width and a height; a single-byte
character takes half the width, a double-byte one the whole width) and ignores the font's own
advance widths, so by default the font is built like MS Mincho / MS Gothic: 1000 units to the em,
single-byte glyphs 500 wide, the rest 1000 wide, ascent + descent = 1000, average character width
500, wide Latin letters (m, w, M ...) narrowed to fit their half cell. That spaces letters evenly
but not well ("l i u"). With --proportional the Latin letters keep their natural shape and width and
widths.json lists the width of each one; exepatch.py then makes the game space the text with them.

    python buildfont.py --map char_map.json --game patch_folder --name "VN Mincho" \\
        --latin Newsreader_24pt-Regular.ttf --japanese SourceHanSerifCN-Regular.otf --out VNMincho.ttf
        [--proportional]    also writes VNMincho.widths.json for exepatch.py
        [--bracket-quotes]  draw the dialogue brackets 「 」 as the double quote "
        [--hide-brackets]   draw them as nothing instead (a spoken line shows no quote marks at all)
        [--latin-ellipsis]  draw the ellipsis … like the Latin font (with --proportional it gets a width
                            in widths.json, so apply again with --wrap and build exepatch.py with it)
        [--latin-quotes]    the same for the curly quotes ‘ ’ “ ” (they are full-width characters in Shift-JIS)
        [--latin-marks]     the same for the full-width ！ ？ (lines the sheet leaves in Japanese, e.g. 「！？」, and
                            the speaker ？？？) : they are drawn as the Latin ! ?
        [--latin-symbols]   the thought brackets （ ） are drawn as ( ) in the full cell the engine counts (like 「 」); the
                            dash ―, ・, ≪ ≫, ＆ and the full-width digits as the Latin — · « » & 0-9

Both source fonts must allow modification (SIL OFL, Apache ...). Their copyright and license
notices are copied into the new font; keep the license files next to it if you share it.
"""
import argparse
import json
import os
import sys

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable

UPM = 1000
REF = 23                            # widths.json is measured at this cell height (exepatch.py)
HALF, FULL = 500, 1000
ASCENT, DESCENT = 750, 250          # ascent + descent == UPM, like the MS fonts (cell height == em); see --ascent
CJK_TOP = 880                       # a Source Han / Noto glyph box runs from -120 to 880 around its baseline
HALF_INK = 470                      # widest ink in a half-width cell
LSB_REF = 1.0                       # px: the left bearing of a typical next letter at REF px (see --min-gap)
FULL_INK = 960
# small punctuation sits close to the letter before it instead of floating mid-cell
LEFT_BIAS = {c: 0.25 for c in ".,:;!'’)]}"}
RIGHT_BIAS = {c: 0.75 for c in "([{"}
QUOTE_BRACKETS = {0x300C: True, 0x300D: False}      # 「 draws an opening quote, 」 a closing one (--bracket-quotes)
ELLIPSIS = 0x2026                                   # … (Shift-JIS 0x8163): --latin-ellipsis draws it like the Latin font does
LATIN_QUOTES = (0x2018, 0x2019, 0x201C, 0x201D)     # ‘ ’ “ ” (Shift-JIS 0x8165-0x8168): --latin-quotes draws them like the Latin font
OPENING_QUOTES = (0x2018, 0x201C)
LATIN_MARKS = {0xFF01: 0x21, 0xFF1F: 0x3F}          # ！ ？ (Shift-JIS 0x8149, 0x8148) -> the Latin ! ? (--latin-marks)
# ― ・ ≪ ≫ ＆ ０-９ -> the Latin em dash, middle dot, « », &, 0-9 (--latin-symbols); each takes its own width
LATIN_SYMBOLS = {0x2015: 0x2014, 0x30FB: 0xB7, 0x226A: 0xAB, 0x226B: 0xBB, 0xFF06: 0x26,
                 **{0xFF10 + i: 0x30 + i for i in range(10)}}
# （ ） -> ( ) (--latin-symbols): like 「 」 they keep the full cell the engine counts, the opening one flush right and the
# closing one flush left, so a thought line keeps its place and its continuation lines hang under the first letter
PAREN_BRACKETS = {0xFF08: (0x28, True), 0xFF09: (0x29, False)}
JOINED = (0x2015,)       # the dash is stretched edge to edge of its advance, so the usual pair ―― is one unbroken line
KANA_ETC = (list(range(0x3000, 0x3040)) + list(range(0x3041, 0x3100)) + list(range(0xFF01, 0xFF5F)) +
            [0xFFE0, 0xFFE1, 0xFFE5])


def one_byte(ch):
    try:
        return len(ch.encode('cp932')) == 1
    except UnicodeEncodeError:
        return False


class Source:
    """A font to take outlines from, scaled to UPM."""

    def __init__(self, path, index=0):
        self.font = TTFont(path, fontNumber=index)
        self.cmap = self.font.getBestCmap()
        self.gs = self.font.getGlyphSet()
        self.k = UPM / self.font['head'].unitsPerEm
        self.cff = self.font.sfntVersion == 'OTTO'
        self.hmtx = self.font['hmtx']

    def has(self, cp):
        return cp in self.cmap

    def advance(self, cp):
        return self.hmtx[self.cmap[cp]][0] * self.k

    def outline(self, cp):
        rec = DecomposingRecordingPen(self.gs)       # components (accents) become plain contours
        self.gs[self.cmap[cp]].draw(rec)
        return rec

    def bounds(self, cp):
        pen = BoundsPen(self.gs)
        self.outline(cp).replay(pen)
        if pen.bounds is None:
            return None
        return tuple(v * self.k for v in pen.bounds)

    def draw(self, cp, sx, sy, dx, dy=0.0):
        """The glyph of code point cp, scaled by (sx, sy) in font units -> UPM, moved right by dx, up by dy."""
        pen = TTGlyphPen(None)
        out = Cu2QuPen(pen, max_err=1.0, reverse_direction=self.cff)
        self.outline(cp).replay(TransformPen(out, (sx * self.k, 0, 0, sy * self.k, dx, dy)))
        return pen.glyph()


def gap_pad(adv, x1, min_gap):
    """Units to add after a letter of advance `adv` whose ink ends at `x1`, so that its right bearing, the pad and a
    typical left bearing of the next letter (LSB_REF px) make `min_gap` px at the REF px text size. The engine draws every
    character with a one pixel outline, one character after the other, so the next letter's outline eats the edge of
    the last one when the ink of two letters is closer than that ("ll" melted into a bar)."""
    if not min_gap:
        return 0.0
    return max(0.0, (min_gap - LSB_REF) * UPM / REF - (adv - x1))


def fit(src, cp, cell, max_ink, scale, bias=0.5, keep_design=False, clamp=True, dy=0.0, natural=False, tracking=0, min_gap=0):
    """-> (glyph, advance, note): the glyph of cp inside a cell of width `cell`.
    Ink wider than max_ink is narrowed; ink taller than the cell is shrunk (clamp);
    keep_design leaves a glyph already designed for this cell width where it is; dy moves it up.
    natural: keep the glyph's own shape, side bearings and advance (plus tracking, plus what min_gap asks), whatever the cell."""
    b = src.bounds(cp)
    if b is None:
        return TTGlyphPen(None).glyph(), (max(1, int(round(src.advance(cp) * scale + tracking))) if natural else cell), ''
    x0, y0, x1, y1 = (v * scale for v in b)
    sx = sy = scale
    note = ''
    if clamp and (y1 > ASCENT or y0 < -DESCENT):
        f = min(ASCENT / y1 if y1 > ASCENT else 1.0, DESCENT / -y0 if y0 < -DESCENT else 1.0)
        sy *= f
        note = 'height x%.2f' % f
    ink = x1 - x0
    if natural:
        adv = src.advance(cp) * scale
        return src.draw(cp, sx, sy, 0.0, dy), max(1, int(round(adv + tracking + gap_pad(adv, x1, min_gap)))), note
    if ink > max_ink:
        sx *= max_ink / ink
        note = (note + ' ' if note else '') + 'width x%.2f' % (max_ink / ink)
        ink = max_ink
    if keep_design and abs(src.advance(cp) - cell) < 1 and not note:
        dx = 0.0
    else:
        dx = (cell - ink) * bias - x0 * (sx / scale)
    return src.draw(cp, sx, sy, dx, dy), cell, note


def flush_in_cell(latin, cp, scale, right, why):
    """-> (glyph, advance, note): the Latin font's glyph of cp in a full-width cell, flush to the right
    or the left edge with its own side bearing (`why` names the option that needs it, for the error)."""
    b = latin.bounds(cp) if latin.has(cp) else None
    if b is None:
        raise SystemExit('the Latin font has no glyph for %s (needed by %s)' % (chr(cp), why))
    x0, x1 = b[0] * scale, b[2] * scale
    side = max(0.0, min(x0, latin.advance(cp) * scale - x1))
    free = FULL - (x1 - x0)                  # room in the cell around the ink
    bias = (free - side) / free if right else side / free
    g, _, note = fit(latin, cp, FULL, FULL_INK, scale, max(0.0, min(1.0, bias)))
    return g, FULL, note


def joined(src, cp, scale, tracking=0):
    """-> (glyph, advance): the glyph of cp with its natural advance, stretched so that its ink runs from one edge
    of the advance to the other (a dash then meets the next one without a gap)."""
    b = src.bounds(cp)
    adv = max(1, int(round(src.advance(cp) * scale + tracking)))
    if b is None or b[2] <= b[0]:
        return TTGlyphPen(None).glyph(), adv
    sx = adv / (b[2] - b[0])
    return src.draw(cp, sx, scale, -b[0] * sx), adv


def quote_bracket(latin, scale, opening):
    """The straight double quote in a full-width cell, for the corner brackets 「 」 of a dialogue line.
    The engine needs 「 in the script (it is how it finds the speaker's name and where the line starts),
    so the character stays and only its drawing changes. The opening quote sits flush right in its cell
    and the closing one flush left, so the text keeps its place and the continuation lines (the engine
    indents them by one cell) hang under the first letter."""
    return flush_in_cell(latin, 0x22, scale, opening, '--bracket-quotes')


def notdef():
    pen = TTGlyphPen(None)
    x0, x1, y0, y1, w = 60, HALF - 60, 0, 700, 50
    pen.moveTo((x0, y0)); pen.lineTo((x0, y1)); pen.lineTo((x1, y1)); pen.lineTo((x1, y0)); pen.closePath()
    pen.moveTo((x0 + w, y0 + w)); pen.lineTo((x1 - w, y0 + w)); pen.lineTo((x1 - w, y1 - w)); pen.lineTo((x0 + w, y1 - w)); pen.closePath()
    return pen.glyph()


def text_of_game(folder):
    """Every character the patched game's scripts can show (so the font can cover them)."""
    import applysheet
    import ysheet
    game = ysheet.Game(folder)
    return applysheet.game_chars(game, applysheet.Ybn(game))


def notices(*fonts):
    names = []
    for f in fonts:
        for i in (0, 13, 14):
            n = f['name'].getDebugName(i)
            if n and n not in names:
                names.append(n)
    return ' | '.join(names)


def build(a):
    global ASCENT, DESCENT
    ASCENT, DESCENT = a.ascent, UPM - a.ascent
    with open(a.map, encoding='utf-8-sig') as f:
        stand = json.load(f)                       # letter -> stand-in
    latin = Source(a.latin)
    jp = Source(a.japanese, a.japanese_index)
    lack = [c for c in stand if not latin.has(ord(c))]
    if lack:
        raise SystemExit('the Latin font has no glyph for: ' + ''.join(lack))

    glyphs, metrics, cmap, notes = {'.notdef': notdef()}, {'.notdef': (HALF, 60)}, {}, {}
    prop = a.proportional
    min_gap = getattr(a, 'min_gap', 0) or 0
    if min_gap and not prop:
        raise SystemExit('--min-gap needs --proportional (it widens the advance of a letter)')
    widths = {'ref': REF, 'unit': 16, 'font': a.name, 'single': {}, 'double': {}, 'blank': []}   # px/16 at cell REF, by Shift-JIS code

    def width_of(code_chars, adv, blank=False):
        """Remember the real width of the character the game stores as code_chars (its Shift-JIS bytes).
        blank: a space, which has no ink (the game collapses one at the start of a line)."""
        raw = code_chars.encode('cp932')
        key = str(raw[0] if len(raw) == 1 else raw[0] << 8 | raw[1])
        widths['single' if len(raw) == 1 else 'double'][key] = max(1, int(round(adv * REF * 16 / UPM)))
        if blank:
            widths['blank'].append(int(key))

    def put(cp, glyph, adv, note=''):
        name = 'uni%04X' % cp
        glyphs[name] = glyph
        metrics[name] = (int(round(adv)), 0)
        cmap[cp] = name
        if note:
            notes[chr(cp)] = note

    # ASCII
    for cp in range(0x20, 0x7F):
        if not latin.has(cp):
            continue
        ch = chr(cp)
        if cp == 0x20:
            adv = max(1, int(round(latin.advance(cp) * a.scale + a.tracking))) if prop else HALF
            put(cp, TTGlyphPen(None).glyph(), adv)
            if prop:
                width_of(ch, adv, blank=True)
            continue
        g, adv, note = fit(latin, cp, HALF, HALF_INK, a.scale, LEFT_BIAS.get(ch, RIGHT_BIAS.get(ch, 0.5)),
                           natural=prop, tracking=a.tracking, min_gap=min_gap if ch.isalpha() else 0)
        put(cp, g, adv, note)
        if prop:
            width_of(ch, adv)
    # stand-ins
    for letter, sub in stand.items():
        cell, ink = (HALF, HALF_INK) if one_byte(sub) else (FULL, FULL_INK)
        # a space or a punctuation mark in the map (the game's lexer cuts a line at those, see
        # applysheet.py) keeps the placement it has in the ASCII range
        bias = LEFT_BIAS.get(letter, RIGHT_BIAS.get(letter, 0.5)) if cell == HALF else 0.5
        g, adv, note = fit(latin, ord(letter), cell, ink, a.scale, bias, natural=prop, tracking=a.tracking,
                           min_gap=min_gap if letter.isalpha() else 0)
        put(ord(sub), g, adv, note)
        if prop:
            width_of(sub, adv, blank=letter == ' ')
    in_game = {ord(c) for c in text_of_game(a.game)} if a.game else set()
    if a.choice_marker:
        # a blank character about a sixteenth of a pixel wide that applysheet.py puts first in every choice; exepatch.py
        # centres a string that starts with it (see there). Named in the widths file.
        mk = a.choice_marker
        if not prop:
            raise SystemExit('--choice-marker needs --proportional (it is a width entry)')
        if len(mk) != 1 or not '一' <= mk <= '鿿':
            raise SystemExit('--choice-marker must be one kanji')
        try:
            raw = mk.encode('cp932')
        except UnicodeEncodeError:
            raise SystemExit('--choice-marker %s is not a Shift-JIS character' % mk)
        if len(raw) != 2 or ord(mk) in cmap or mk in stand or mk in stand.values() or ord(mk) in in_game:
            raise SystemExit('--choice-marker %s is a stand-in, a letter of the map or a character the game shows: '
                             'pick an unused kanji' % mk)
        put(ord(mk), TTGlyphPen(None).glyph(), 1)
        width_of(mk, 0, blank=True)
        widths['marker'] = raw[0] << 8 | raw[1]
    # everything else the game shows comes from the Japanese font
    stand_cps = {ord(s) for s in stand.values()}
    missing = []
    natural = {}                                   # code point -> (Latin code point it is drawn as, the option that asks)
    for on, table, opt in ((a.latin_marks, LATIN_MARKS, '--latin-marks'), (a.latin_symbols, LATIN_SYMBOLS, '--latin-symbols')):
        if on:
            natural.update({cp: (src, opt) for cp, src in table.items()})
    parens = PAREN_BRACKETS if a.latin_symbols else {}
    for cp in sorted(set(KANA_ETC) | in_game | ({ELLIPSIS} if a.latin_ellipsis else set()) |
                     (set(LATIN_QUOTES) if a.latin_quotes else set()) | set(natural) | set(parens)):
        if cp in cmap or cp in stand_cps or cp < 0x80 or 0xFF61 <= cp <= 0xFF9F:
            continue                               # ASCII is done; half-width katakana are the stand-ins
        if a.hide_brackets and cp in QUOTE_BRACKETS:
            put(cp, TTGlyphPen(None).glyph(), FULL, 'blank')      # nothing drawn, but the full cell the engine counts
            continue
        if a.bracket_quotes and cp in QUOTE_BRACKETS:
            g, adv, note = quote_bracket(latin, a.scale, QUOTE_BRACKETS[cp])
            put(cp, g, FULL, note)        # no width_of: the engine keeps its own full-cell step for 「 」
            continue
        if a.latin_ellipsis and cp == ELLIPSIS:
            if not latin.has(cp):
                raise SystemExit('the Latin font has no glyph for the ellipsis (needed by --latin-ellipsis)')
            if prop:                      # its own shape and width, on the baseline, like a letter
                g, adv, note = fit(latin, cp, FULL, FULL_INK, a.scale, natural=True, tracking=a.tracking)
                put(cp, g, adv, note)
                width_of(chr(cp), adv)
            else:                         # a full cell, the dots flush left so they follow the word
                g, adv, note = flush_in_cell(latin, cp, a.scale, False, '--latin-ellipsis')
                put(cp, g, FULL, note)
            continue
        if a.latin_quotes and cp in LATIN_QUOTES:
            if not latin.has(cp):
                raise SystemExit('the Latin font has no glyph for %s (needed by --latin-quotes)' % chr(cp))
            if prop:                      # the Latin quote's own shape and width, so the text closes up around it
                g, adv, note = fit(latin, cp, FULL, FULL_INK, a.scale, natural=True, tracking=a.tracking)
                put(cp, g, adv, note)
                width_of(chr(cp), adv)
            else:                         # a full cell: an opening quote flush right, a closing one flush left
                g, adv, note = flush_in_cell(latin, cp, a.scale, cp in OPENING_QUOTES, '--latin-quotes')
                put(cp, g, FULL, note)
            continue
        if cp in parens:
            src, opening = parens[cp]
            g, adv, note = flush_in_cell(latin, src, a.scale, opening, '--latin-symbols')
            put(cp, g, FULL, note)            # no width_of, like 「 」: the engine keeps its own full-cell step
            continue
        if cp in natural:
            src, opt = natural[cp]
            if not latin.has(src):
                raise SystemExit('the Latin font has no glyph for %s (needed by %s)' % (chr(src), opt))
            if prop:                      # the Latin glyph: its own shape and width, whatever cell the engine counts
                if cp in JOINED:
                    (g, adv), note = joined(latin, src, a.scale, a.tracking), ''
                else:
                    g, adv, note = fit(latin, src, FULL, FULL_INK, a.scale, natural=True, tracking=a.tracking)
                put(cp, g, adv, note)
                width_of(chr(cp), adv)
            else:                         # a full cell, the mark in its middle like a full-width one
                g, adv, note = fit(latin, src, FULL, FULL_INK, a.scale)
                put(cp, g, FULL, note)
            continue
        if not jp.has(cp):
            if cp in in_game:
                missing.append(chr(cp))
            continue
        # a glyph designed for a full-width cell stays as designed; a proportional one is centred
        g, adv, note = fit(jp, cp, FULL, FULL_INK, 1.0, keep_design=True, clamp=False, dy=ASCENT - CJK_TOP)
        put(cp, g, FULL, note)
    # ideographic space has no ink but must be a full cell
    if 0x3000 not in cmap:
        put(0x3000, TTGlyphPen(None).glyph(), FULL)

    order = ['.notdef'] + sorted(g for g in glyphs if g != '.notdef')
    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf({n: glyphs[n] for n in order})
    # lsb comes from the glyph's own xMin
    fb.setupHorizontalMetrics({n: (metrics[n][0], getattr(glyphs[n], 'xMin', 0) if glyphs[n].numberOfContours else 0) for n in order})
    fb.setupHorizontalHeader(ascent=ASCENT, descent=-DESCENT, lineGap=0)
    fb.setupNameTable({})
    fb.setupOS2(version=4, xAvgCharWidth=(int(sum(m[0] for n, m in metrics.items() if n.startswith('uni00')) / max(1, sum(1 for n in metrics if n.startswith('uni00')))) if prop else HALF), usWeightClass=400, usWidthClass=5, fsType=0,
                sTypoAscender=ASCENT, sTypoDescender=-DESCENT, sTypoLineGap=0,
                usWinAscent=ASCENT, usWinDescent=DESCENT,
                sxHeight=int(latin.font['OS/2'].sxHeight * latin.k * a.scale),
                sCapHeight=int(latin.font['OS/2'].sCapHeight * latin.k * a.scale),
                fsSelection=0x40 | 0x80, usFirstCharIndex=0x20, usLastCharIndex=0xFFE5,
                ulCodePageRange1=0x1 | 0x100 | 0x20000, ulCodePageRange2=0)   # Latin 1, Vietnamese, Japanese
    fb.setupPost(keepGlyphNames=False, isFixedPitch=1)
    font = fb.font
    font['OS/2'].recalcUnicodeRanges(font)
    gasp = newTable('gasp')
    gasp.version, gasp.gaspRange = 1, {0xFFFF: 0x000A}
    font['gasp'] = gasp
    ps = a.name.replace(' ', '') + '-Regular'
    nm = font['name']
    for i, v in ((0, notices(latin.font, jp.font)), (1, a.name), (2, 'Regular'), (3, ps + ';1.000'), (4, a.name),
                 (5, 'Version 1.000'), (6, ps), (13, 'SIL Open Font License 1.1 (source fonts: see the copyright notice).'),
                 (14, 'https://openfontlicense.org')):
        nm.setName(v, i, 3, 1, 0x409)
    font['head'].fontRevision = 1.0
    font.save(a.out)
    if prop:
        with open(a.widths, 'w', encoding='utf-8') as f:
            json.dump(widths, f, indent=0)
    return font, stand, notes, missing


def main(argv=None):
    ap = argparse.ArgumentParser(description='Build the Vietnamese font for a patched YU-RIS game.')
    ap.add_argument('--map', required=True, help='the character map given to applysheet.py (letter -> stand-in)')
    ap.add_argument('--latin', required=True, help='font for ASCII and the Vietnamese letters')
    ap.add_argument('--japanese', required=True, help='font for kana, punctuation and kanji')
    ap.add_argument('--japanese-index', type=int, default=0, help='face number when --japanese is a .ttc')
    ap.add_argument('--game', help='the patched game folder: also cover every character its scripts can show')
    ap.add_argument('--name', default='VN Mincho', help='family name (plain ASCII); give it to applysheet.py --font')
    ap.add_argument('--scale', type=float, default=0.94, help='scale the Latin letters (default 0.94)')
    ap.add_argument('--ascent', type=int, default=750, help='units above the baseline in the 1000-unit cell; the rest is descent (default 750: room for descenders)')
    ap.add_argument('--proportional', action='store_true',
                    help='keep each Latin letter at its natural width and write <out>.widths.json for exepatch.py')
    ap.add_argument('--tracking', type=int, default=0, help='with --proportional: units (of 1000 per em) added after every letter')
    ap.add_argument('--min-gap', type=float, default=0.0, metavar='PX',
                    help='with --proportional: give every letter enough advance that the ink of two neighbouring letters is at '
                         'least about PX px apart (at the 23 px text size; 2.0 separates "ll", 0 = off, the letters keep their '
                         'own advance). The engine outlines every character by one pixel, so closer letters merge')
    ap.add_argument('--widths', help='with --proportional: where to write the widths (default: <out without .ttf>.widths.json)')
    ap.add_argument('--bracket-quotes', action='store_true',
                    help='draw the dialogue brackets 「 」 as the double quote " (the script keeps its brackets)')
    ap.add_argument('--hide-brackets', action='store_true',
                    help='draw the dialogue brackets 「 」 as nothing (instead of --bracket-quotes): a spoken line shows no quote '
                         'marks. The script keeps its brackets and the engine its full cell for each, so the first line of a '
                         'dialogue starts one cell in, exactly where its continuation lines do')
    ap.add_argument('--latin-quotes', action='store_true',
                    help='draw the curly quotes ‘ ’ “ ” from the Latin font instead of the Japanese font (a Latin shape; with '
                         '--proportional also its own width, so the text closes up around them)')
    ap.add_argument('--latin-marks', action='store_true',
                    help='draw the full-width ！ ？ from the Latin font (as a Latin ! ?; with --proportional also its own width) '
                         'instead of the Japanese font')
    ap.add_argument('--latin-symbols', action='store_true',
                    help='draw the thought brackets （ ） as ( ) (full cell, like 「 」), and ― ・ ≪ ≫ ＆ and the full-width digits '
                         'from the Latin font (their own shape; with --proportional also their own width)')
    ap.add_argument('--latin-ellipsis', action='store_true',
                    help='draw the ellipsis … from the Latin font (dots on the baseline) instead of the Japanese font (dots mid-height)')
    ap.add_argument('--choice-marker', metavar='KANJI',
                    help='with --proportional: a kanji the game never shows, made a blank glyph and named in the widths file; '
                         'applysheet.py --wrap puts it first in every choice and exepatch.py centres such a string by its real width')
    ap.add_argument('--out', required=True, help='the .ttf to write')
    a = ap.parse_args(argv)
    if a.bracket_quotes and a.hide_brackets:
        ap.error('--bracket-quotes and --hide-brackets draw 「 」 in two ways: give one of them')
    if a.proportional and not a.widths:
        a.widths = os.path.splitext(a.out)[0] + '.widths.json'
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    try:
        a.name.encode('ascii')
    except UnicodeEncodeError:
        raise SystemExit('--name must be plain ASCII (the game stores it as Shift-JIS)')
    font, stand, notes, missing = build(a)
    cm = font.getBestCmap()
    print('wrote %s: %d glyphs, %.0f KB' % (a.out, len(font.getGlyphOrder()), os.path.getsize(a.out) / 1024.0))
    print('stand-ins: %d (%d half-width cells, %d full-width cells)' % (
        len(stand), sum(1 for s in stand.values() if one_byte(s)), sum(1 for s in stand.values() if not one_byte(s))))
    if a.proportional:
        print('widths for exepatch.py: %s' % a.widths)
    if notes:
        print('adjusted to fit: ' + ', '.join('%s (%s)' % kv for kv in sorted(notes.items())[:60]))
    if missing:
        print('NOT COVERED (no glyph in the Japanese font): ' + ''.join(missing))
    return 0


if __name__ == '__main__':
    sys.exit(main())
