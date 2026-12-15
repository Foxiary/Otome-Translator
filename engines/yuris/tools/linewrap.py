# -*- coding: utf-8 -*-
"""linewrap.py - break story lines between words, not in the middle of one.

The YU-RIS engine fills a text line character by character and starts the next line at the first
character that no longer fits, so with a Latin script a word is cut wherever the line happens to
end. applysheet.py (--wrap) uses this to put an in-game line break (\\r) before the space that
ends each line instead.

A line must satisfy two limits, both measured from where the text starts:

  grid   what the ENGINE counts: 11 px for a single-byte character, 23 for a double-byte one (at the
         game's 23 px text size). Past 781 px it wraps by itself, in the middle of a word.
  prop   what is DRAWN once exepatch.py spaces the letters by their real widths (widths.json from
         buildfont.py). Keeping it under 759 px keeps the text inside the window frame, where the
         original Japanese lines ended.

A break inside a name or any other code the game fills in (\\TXSG(...)) cannot be measured, so such a
code counts as a word of `unknown_px` pixels.

The game shows at most `max_lines` (3) rows of one text: the BackLog cuts a fourth row off. When the breaks
the translator typed leave more rows than that, they are dropped for that text (the words flow and a row ends
only where the frame is reached); if that makes fewer rows it is kept.

With `split` a text that still takes more rows than that is cut into several boxes instead (pages()): the script
gets one text line per box, each followed by a blank line (the engine waits for a click there), and the speaker is
named again at the start of every box. The cuts are put where a sentence ends (then at a pause, then at any space),
with as few boxes as possible, and the first box is filled as far as it goes, so the overflow moves on to the next.
"""
import json
import re

import ysheet

HARD_BREAK = re.compile(r'(\\[rRnN])(?![A-Za-z.])')   # a break the translator wrote
LETTER = re.compile(r'[A-Za-z.]')
FILLED_IN = ('TXSG', 'G', 'G.P')                          # codes that print a name or a number

# splitting a text into boxes (Wrapper.pages): what is cut where, and what each choice costs. A box is worth far more
# than any of the others, then comes where the cut falls (after a sentence, after a pause such as a comma or "...",
# or between any two words), then how lopsided the two sides are and how little is left for the last box.
BOX_COST = 100
CUT_COST = (0, 12, 25)
LOPSIDED = 8                                             # cost of a cut that leaves all of the text on one side
TAIL_COST = ((50, 5), (120, 1))                          # (px, cost): a box of less than that many px is a stray word
MAX_BOXES = 4
SENTENCE_END = '.?!…'
PAUSE = ',;:―'
CLOSER = '”’)»」』）'
PAIRS = (('“', '”'), ('‘', '’'), ('(', ')'), ('«', '»'))


class Wrapper:
    def __init__(self, widths_path, space, grid_px=781, prop_px=759, unknown_px=88, max_lines=3, split=False,
                 sentence_end=SENTENCE_END, pause=PAUSE, closer=CLOSER, pairs=PAIRS):
        with open(widths_path, encoding='utf-8') as f:
            w = json.load(f)
        self.ref = w.get('ref', 23)
        self.px = {}
        for kind in ('single', 'double'):
            for k, v in w[kind].items():
                self.px[int(k)] = v / 16.0
        self.blank = set(w.get('blank', []))
        m = w.get('marker')               # the blank character that makes exepatch.py centre a choice (buildfont.py --choice-marker)
        self.marker = None if m is None else bytes([m >> 8, m & 0xFF]).decode('cp932')
        self.space = space                # the character the game stores a space as (a stand-in or ' ')
        self.grid_px, self.prop_px, self.unknown_px = grid_px, prop_px, unknown_px
        self.breaks = 0                   # breaks inserted so far
        self.block_breaks = 0             # breaks block() put into glossary descriptions
        self.marked = 0                   # choices started with the marker so far
        self.max_lines = max_lines        # rows the game shows of one text (0: no limit)
        self.flattened = 0                # texts whose typed breaks were dropped to get under max_lines
        self.overlong = 0                 # texts still longer than max_lines after that
        self.reflowed = 0                 # texts that lost a typed break which followed a stretch that already wrapped
        self.split = split                # cut a text that still takes more than max_lines rows into several boxes
        self.sentence_end, self.pause, self.closer, self.pairs = sentence_end, pause, closer, pairs   # as the game stores them
        self.paged = 0                    # texts cut into boxes
        self.boxes_added = 0              # boxes beyond the first, over all those texts

    def key(self, ch):
        raw = ch.encode('cp932')
        return raw[0] if len(raw) == 1 else raw[0] << 8 | raw[1]

    def char(self, ch):
        """(grid px, proportional px, is a space) of one stored character."""
        raw = ch.encode('cp932')
        grid = 11 if len(raw) == 1 else 23
        k = self.key(ch)
        return grid, self.px.get(k, float(grid)), k in self.blank

    def code(self, text):
        m = re.match(r'\\([A-Za-z.]+)', text)
        n = self.unknown_px if m and m.group(1) in FILLED_IN else 0
        return float(n), float(n)

    def items(self, s):
        """[(text, grid, prop, is_space)] for a stretch of stored text, inline codes included."""
        out, pos = [], 0
        for m in ysheet.CODE.finditer(s):
            for ch in s[pos:m.start()]:
                out.append((ch,) + self.char(ch))
            g, p = self.code(m.group())
            out.append((m.group(), g, p, False))
            pos = m.end()
        for ch in s[pos:]:
            out.append((ch,) + self.char(ch))
        return out

    def rows(self, text):
        """How many rows a wrapped text takes (every break, typed or inserted, starts a new one)."""
        return len(HARD_BREAK.findall(text)) + 1

    def unbreak(self, text):
        """text with each break the translator typed turned into one space (none at its very start or end);
        the spaces and the marker that follow a break go with it."""
        spc = re.escape(self.space)
        after = spc if not self.marker else '(?:%s|%s)' % (spc, re.escape(self.marker))
        pat = re.compile('(?:%s)*%s(?:%s)*' % (spc, HARD_BREAK.pattern, after))
        return pat.sub(lambda m: self.space if m.start() > 0 and m.end() < len(text) else '', text)

    def rows_of(self, seg, indent, wide, lead):
        """How many rows one stretch of text between typed breaks takes once it is wrapped (lead: it follows a typed
        break, so in a quoted text it starts with the marker)."""
        if wide and self.marker is not None and lead:
            seg = self.marker + seg.lstrip(self.space + self.marker)
        before = self.breaks
        n = self.rows(self.segment(seg, indent, 0, wide and self.marker is not None))
        self.breaks = before
        return n

    def flow(self, text, indent=0, wide=False):
        """text without the typed breaks that follow a stretch which already takes more than one row.
        The Japanese script ends its rows by hand at the frame (a word may even be cut: "敷い\\rて――") and the
        translation copies those breaks, but a Vietnamese stretch is longer, wraps by itself, and the typed break
        then leaves a short ragged row in the middle of the paragraph ("... Tôi sẽ trải / thứ gì đó / dưới sàn rồi").
        Such a break is replaced by a space, so the words flow on; a break after a stretch of one row stays, it is
        the translator's own row."""
        parts = HARD_BREAK.split(text)        # text, break, text, break ...
        if len(parts) < 3:
            return text
        strip = self.space + (self.marker or '')
        out = cur = parts[0]
        lead, dropped = False, False
        for j in range(1, len(parts), 2):
            brk, nxt = parts[j], parts[j + 1]
            rest = nxt.lstrip(strip)
            if rest and cur.strip(strip) and self.rows_of(cur, indent, wide, lead) > 1:
                out = out.rstrip(self.space) + self.space + rest
                cur = cur.rstrip(self.space) + self.space + rest
                dropped = True
            else:
                out += brk + nxt
                cur, lead = nxt, True
        if dropped:
            self.reflowed += 1
        return out

    def wrap(self, text, indent=0, tail=0, wide=False):
        """The text with the breaks put in (see _wrap), after flow() dropped the typed breaks that only copy a
        Japanese wrap. When that takes more rows than max_lines and the text still holds breaks the translator
        typed, they are dropped if that saves rows."""
        text = self.flow(text, indent, wide)
        before = self.breaks
        out = self._wrap(text, indent, tail, wide)
        if self.max_lines and self.rows(out) > self.max_lines and HARD_BREAK.search(text):
            kept, self.breaks = self.breaks, before
            alt = self._wrap(self.unbreak(text), indent, tail, wide)
            if self.rows(alt) < self.rows(out):
                self.flattened += 1
                out = alt
            else:
                self.breaks = kept
        if self.max_lines and self.rows(out) > self.max_lines:
            self.overlong += 1
        return out

    def pages(self, text, indent=0, tail=0, wide=False):
        """[the text of each box] with the breaks put in. One box, as wrap() gives it, unless `split` is on and the text
        still takes more than max_lines rows after wrap() has done what it can: then it is cut into as few boxes as
        possible (see the module doc), each wrapped on its own. The typed breaks of such a text are dropped first (the
        words flow). A text that cannot be cut so every box fits stays one box and is counted as overlong."""
        if not (self.split and self.max_lines):
            return [self.wrap(text, indent, tail, wide)]
        saved = (self.breaks, self.flattened, self.overlong, self.reflowed)
        out = self.wrap(text, indent, tail, wide)
        if self.rows(out) <= self.max_lines:
            return [out]
        self.breaks, self.flattened, self.overlong, self.reflowed = saved
        plan = self.plan(self.unbreak(text), indent, tail, wide, MAX_BOXES - 1)
        if plan is None:
            return [self.wrap(text, indent, tail, wide)]
        self.paged += 1
        self.boxes_added += len(plan[1]) - 1
        return [self._wrap(box, indent, tail, wide) for box in plan[1]]

    def fits(self, text, indent, tail, wide):
        before = self.breaks
        n = self.rows(self._wrap(text, indent, tail, wide))
        self.breaks = before
        return n <= self.max_lines

    def cut_points(self, text):
        """[(kind, index)] of the spaces a text may be cut at: 0 after the end of a sentence (. ? ! and what closes a quote
        after it), 1 after a pause (a comma, "...", a dash), 2 any other. Never at the very start or end."""
        out = []
        for i, ch in enumerate(text):
            if ch != self.space or i == 0 or i == len(text) - 1:
                continue
            j = i - 1
            while j >= 0 and text[j] in self.closer:
                j -= 1
            if j < 0 or text[j] == self.space:
                continue
            c = text[j]
            if c in self.sentence_end:
                dots = c == '…' or (c == '.' and j > 0 and text[j - 1] in '.…')       # an ellipsis is only a pause
                out.append((1 if dots else 0, i))
            else:
                out.append((1 if c in self.pause else 2, i))
        return out

    def cut(self, text, i):
        """(head, rest) of a text cut at the space i. A quote or bracket the head leaves open is closed at its end and
        opened again at the start of the rest, so each box holds its own."""
        head, rest = text[:i].rstrip(self.space), text[i:].lstrip(self.space)
        for op, cl in self.pairs:
            if head.count(op) > head.count(cl):
                head, rest = head + cl, op + rest
        return head, rest

    def plan(self, text, indent, tail, wide, depth):
        """(cost, [box texts]) for the cheapest way to show text in boxes that each fit max_lines rows, or None."""
        if self.fits(text, indent, tail, wide):
            return 0, [text]
        if depth == 0:
            return None
        best = None
        for kind, i in self.cut_points(text):
            head, rest = self.cut(text, i)
            if not self.fits(head, indent, tail, wide):
                break                                     # a longer head takes at least as many rows
            sub = self.plan(rest, indent, tail, wide, depth - 1)
            if sub is None:
                continue
            h, t = self.width(head, self.ref), self.width(rest, self.ref)
            stray = next((c for limit, c in TAIL_COST if len(sub[1]) == 1 and t < limit), 0)
            cost = BOX_COST + CUT_COST[kind] + round(LOPSIDED * abs(h - t) / (h + t)) + stray + sub[0]
            if best is None or cost <= best[0]:          # on a tie the later cut wins: the first box is the fuller
                best = (cost, [head] + sub[1])
        return best

    def _wrap(self, text, indent=0, tail=0, wide=False):
        """text with a \\r put before the space that ends each line. indent: px the engine leaves at the left
        of every line (a quoted line is indented under the opening bracket); tail: px of what is appended
        after the text (the closing bracket). wide: the text is quoted and the widths file names a blank (the
        marker): every line after the first then starts with that double-byte blank, because the engine indents a
        line by the width of the first character of the line before it (exepatch.py draws the blank with no width)."""
        wide = wide and self.marker is not None
        parts = HARD_BREAK.split(text)        # text, break, text, break ...
        out = []
        for i, part in enumerate(parts):
            if i % 2:
                out.append(part)
            else:
                if wide and i:                # after a break the translator typed
                    part = self.marker + part.lstrip(self.space + self.marker)
                out.append(self.segment(part, indent, tail if i == len(parts) - 1 else 0, wide))
        return ''.join(out)

    def width(self, text, size):
        """The width in px of a stretch of stored text drawn at font size `size` (inline codes count as their filled-in width)."""
        return sum(i[2] for i in self.items(text)) * size / float(self.ref)

    def block(self, text, size, max_px, max_chars):
        """A glossary description (stored text, `\\N` between its paragraphs) with a `\\N` put before the space that
        ends each row, so no word is cut. A row holds at most `max_px` pixels of drawn width at font size `size` (the
        widths file is measured at its own cell height) and at most `max_chars` characters: the glossary window counts
        a fixed step per character (see exepatch.py and apply_glossary_layout in applysheet.py), whatever the letter."""
        f = size / float(self.ref)
        parts = re.split(r'(\\[nN])', text)
        return ''.join(p if i % 2 else self.block_paragraph(p, f, max_px, max_chars) for i, p in enumerate(parts))

    def block_paragraph(self, text, f, max_px, max_chars):
        words, spaces, word = [], [], []         # [(spaces before, word items)]
        for it in self.items(text):
            if it[3]:
                if word:
                    words.append((spaces, word))
                    spaces, word = [], []
                spaces.append(it)
            else:
                word.append(it)
        if word or spaces:
            words.append((spaces, word))
        rows, cur, px, n = [], [], 0.0, 0
        for spaces, word in words:
            spx, wpx = sum(i[2] for i in spaces) * f, sum(i[2] for i in word) * f
            sn, wn = len(spaces), len(word)
            if not cur:                           # the first word of the paragraph keeps the spaces before it
                cur, px, n = [spaces, word], spx + wpx, sn + wn
            elif not word or (px + spx + wpx <= max_px and n + sn + wn <= max_chars):
                cur.extend([spaces, word])
                px, n = px + spx + wpx, n + sn + wn
            else:                                 # the spaces that ended the row are dropped: the row starts at the word
                rows.append(cur)
                cur, px, n = [[], word], wpx, wn
        if cur:
            rows.append(cur)
        self.block_breaks += len(rows) - 1
        return '\\N'.join(''.join(i[0] for part in row for i in part) for row in rows)

    def segment(self, text, indent, tail, wide=False):
        words, spaces, word = [], [], []         # [(spaces before, word items)]
        for it in self.items(text):
            if it[3]:
                if word:
                    words.append((spaces, word))
                    spaces, word = [], []
                spaces.append(it)
            else:
                word.append(it)
        if word or spaces:
            words.append((spaces, word))
        cap_g, cap_p = self.grid_px - indent, self.prop_px - indent
        out, g, p = [], 0.0, 0.0
        for n, (spaces, word) in enumerate(words):
            sg, sp = sum(i[1] for i in spaces), sum(i[2] for i in spaces)
            wg, wp = sum(i[1] for i in word), sum(i[2] for i in word)
            if n == len(words) - 1:
                wg, wp = wg + tail, wp + tail
            stext, wtext = ''.join(i[0] for i in spaces), ''.join(i[0] for i in word)
            if not out:                           # first word of the segment
                out.append(stext + wtext)
                g, p = sg + wg, sp + wp
            elif g + sg + wg <= cap_g and p + sp + wp <= cap_p or not word:
                out.append(stext + wtext)
                g, p = g + sg + wg, p + sp + wp
            elif wide:
                # a quoted line: the next line starts with the double-byte blank (23 grid px, no width drawn)
                out.append('\\r' + self.marker + wtext)
                self.breaks += 1
                g, p = 23 + wg, wp
            else:
                # the engine reads a macro name up to the first character that is not a letter or '.', so a
                # word that starts with a letter needs the space back after the break (it takes no room: exepatch.py)
                lead = self.space if wtext and LETTER.match(wtext[0]) else ''
                out.append('\\r' + lead + wtext)
                self.breaks += 1
                g, p = (11 if lead else 0) + wg, wp
        return ''.join(out)
