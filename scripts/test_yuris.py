#!/usr/bin/env python3
"""Tests for engines/yuris/tools on a synthetic YU-RIS game - no game data needed.

Builds a tiny game (YPF archives holding story scripts, definition scripts and compiled
YSTB scripts, plus a bonus story and a readme), then runs extractsheet -> fill the sheet
-> applysheet and reads the patched files back."""
import contextlib
import io
import os
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'engines', 'yuris', 'tools'))

import applysheet  # noqa: E402
import buildfont  # noqa: E402
import exepatch  # noqa: E402
import extractsheet  # noqa: E402
import lexfix  # noqa: E402
import linewrap  # noqa: E402
import ypf  # noqa: E402
import ystb  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

KEY = 0x1bbc3bde
JUMP = 5          # the instruction number a built jump targets
DATA = 'ゲームデータ'


# ---------------------------------------------------------------- builders
def build_ypf(path, files):
    """files: [(name, bytes)] -> a version 500 YPF with zlib-compressed files."""
    key = 0xA5
    dsize = sum(5 + len(n.encode('cp932')) + 22 for n, _ in files)
    pos = 0x20 + dsize
    directory, data = b'', b''
    for name, raw in files:
        nb = bytes(b ^ key for b in name.encode('cp932'))
        stored = zlib.compress(raw, 9)
        directory += struct.pack('<IB', ypf.murmur2(nb), len(nb)) + nb
        directory += struct.pack('<BBIIQI', 0, 1, len(raw), len(stored), pos, ypf.murmur2(stored))
        data += stored + b'\0\0\0\0'
        pos += len(stored) + 4
    header = b'YPF\0' + struct.pack('<III', 500, len(files), 0x20 + dsize) + b'\0' * 16
    with open(path, 'wb') as f:
        f.write(header + directory + data)


def tok(s):
    b = s.encode('cp932')
    return b'M' + struct.pack('<H', len(b) + 2) + b'"' + b + b'"'


def build_ybn(insts):
    """insts: [(opcode, [(value, type, token bytes or None)])]. A None token is a jump:
    its size field is the target instruction number (JUMP), and it points at the data of the
    next instruction."""
    code, args, res = b'', b'', b''
    for op, alist in insts:
        code += struct.pack('<BBH', op, len(alist), 0)
        for v, t, b in alist:
            if b is None:
                args += struct.pack('<HHII', v, t, JUMP, len(res))
            else:
                args += struct.pack('<HHII', v, t, len(b), len(res))
                res += b
    offs = b''.join(struct.pack('<I', i) for i in range(len(insts)))
    h = [0x42545359, 0x22b, len(insts), len(code), len(args), len(res), len(offs), 0]
    buf = bytearray(struct.pack('<8I', *h) + code + args + res + offs)
    ystb._xor(buf, h, KEY)
    return bytes(buf)


def call(name, *params, first=33):
    """A command call: es.NAME then string parameters 33, 34 ..."""
    alist = [(0, 3, tok(name))]
    for i, p in enumerate(params):
        alist.append((first + i, 3, tok(p)))
    return (43, alist)


def strings(*texts):
    return [(53, [(0, 1, b'H\x03\x00$\xc0\x0c'), (0, 3, tok(t))]) for t in texts]


SCENARIO = {
    'scenario\\op1.txt': (
        '// comment\r\n#start\r\n\\VO("V001")\r\n'
        'ウィリアム「こんにちは。\\r今日は\\TXSG(101)さん」\r\n'
        'ウィリアム（心の声…）\r\n'
        '　地の文です。\r\n'
        '......\r\n'
        '\\SEL(「はい」, 「いいえ」)\r\n'
        '/* block\r\nここは無視 */\r\n'
        '\\TIPS.SET(第一魔術師団)\r\n'
        '\\GO.SG.IF(103, "==", カレン, op1_a)\r\n'),
    'scenario\\op_senntaku.txt': (
        '\\INPUT.G(103, "「名の読み方を入力してください」", "カレン", "名前入力")\r\n'
        '\\TIPS.SET("白炎")\r\n'
        '\\GO.SG.IF(103, "==", "", op_senntakuC)\r\n'
        'カレン「ただいま」\r\n'),
}
SCRIPT = {
    'userdefine\\キャラ名定義.txt': '\\CHAR.NAME("ウィリアム","ウィリアム","","")\r\n\\CHAR.NAME("カレン","","",103)\r\n',
    'userdefine\\用語解説リスト定義.txt': ('\\TIPS.TX.DEF("王国の説明。\\N二行目")\r\n\\TIPS.DEF("第一魔術師団")\r\n'
                                  '\\TIPS.TX.DEF("炎の説明")\r\n\\TIPS.DEF("白炎")\r\n'),
    'userdefine\\エンディングリスト鑑賞モードリスト定義.txt': '\\ENDMODE.LABEL("END_01")\r\n\\ENDMODE.NAME("『終わり』")\r\n',
    'userdefine\\シーン鑑賞モードリスト定義.txt': '\\RPMODE.LABEL("RP_a")\r\n\\RPMODE.NAME("『終わり』")\r\n',
    'puserdefine\\確認定義.txt': '$T(13,02) = "ゲームを終了します。よろしいですか？"\r\n$T(13,04) = "タイトルへ戻ります。"\r\n',
    'puserdefine\\セーブロード定義.txt': ''.join('$T(11,%d) = "%s"\r\n' % (45 + i, d) for i, d in enumerate('日月火水木金土')),
    'eris\\scene\\gamemain\\es_ショートカット処理.txt': 'DIALOG[STR="終了しますか？" CAPTION="終了確認"]\r\n',
}
YSBIN = {
    'ysbin\\yst00001.ybn': build_ybn([
        call('es.CHAR.NAME.MARK.SET', '「'),
        call('es.CHAR.NAME', 'ウィリアム', 'ウィリアム', ''),
        (44, [(0, 1, b'H\x03\x00@\x17\x0b'), (0, 0, None), (0, 0, None)]),
        call('es.CHAR.NAME', 'カレン', '', '')]),
    'ysbin\\yst00002.ybn': build_ybn([
        call('es.TIPS.TX.DEF.SET', '王国の説明。∝二行目'), call('es.TIPS.DEF.SET', '第一魔術師団'),
        call('es.TIPS.TX.DEF.SET', '炎の説明'), call('es.TIPS.DEF.SET', '白炎')]),
    'ysbin\\yst00003.ybn': build_ybn([
        call('es.ENDMODE.LABEL.SET', 'END_01'), call('es.ENDMODE.NAME.SET', '『終わり』'),
        call('es.RPMODE.LABEL.SET', 'RP_a'), call('es.RPMODE.NAME.SET', '『終わり』')]),
    'ysbin\\yst00004.ybn': build_ybn(
        strings('x', 'ゲームを終了します。よろしいですか？', 'y', 'タイトルへ戻ります。') +
        strings(*'日月火水木金土') + strings('終了しますか？', '終了確認')),
    'ysbin\\yst00005.ybn': build_ybn([call('es.TD.FONT.SET', 'ＭＳ 明朝'), call('es.TD.SIZE.SET', '26'),
                                     call('es.TD.FONT.SET', 'ＭＳ 明朝')]),
}


def make_game(root):
    pac = os.path.join(root, DATA, 'pac')
    os.makedirs(pac)
    build_ypf(os.path.join(pac, 'scenario.ypf'), [(n, t.encode('cp932')) for n, t in SCENARIO.items()])
    build_ypf(os.path.join(pac, 'script.ypf'), [(n, t.encode('cp932')) for n, t in SCRIPT.items()])
    build_ypf(os.path.join(pac, 'ysbin.ypf'), list(YSBIN.items()))
    bonus = os.path.join(root, '記念コンテンツ', '記念SS')
    os.makedirs(bonus)
    with open(os.path.join(bonus, '600DL記念SS.txt'), 'wb') as f:
        f.write(b'\xef\xbb\xbf' + '題名\r\n\r\n本文です。\r\n'.encode('utf-8'))
    with open(os.path.join(root, DATA, 'MonochromeWizard_説明書.txt'), 'wb') as f:
        f.write('説明書\r\n遊び方です。\r\n'.encode('cp932'))


def read_bytes(path):
    with open(path, 'rb') as f:
        return f.read()


def read_text(path, encoding):
    with open(path, encoding=encoding) as f:
        return f.read()


def run(fn, *argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            code = fn(list(argv))
        except SystemExit as ex:
            code = ex.code
    return code, out.getvalue()


def fill(src, dst, values):
    """values: {(tab, column of the row's key, key): {column: text}} - fills cells."""
    wb = load_workbook(src)
    for (tab, kcol, key), cols in values.items():
        ws = wb[tab]
        head = {c.value: i + 1 for i, c in enumerate(ws[1])}
        for r in range(2, ws.max_row + 1):
            if str(ws.cell(row=r, column=head[kcol]).value) == str(key):
                for col, text in cols.items():
                    ws.cell(row=r, column=head[col]).value = text
    wb.save(dst)


def lexer_ybn():
    """A script holding the three expressions of the game's scenario lexer that lexfix.py extends:
    the test for the first byte of a word, and twice the test for a byte inside a word."""
    inside = lexfix.word_char(lexfix.AC8, lexfix.AC9, lexfix.AC0, lexfix.AC1)
    return build_ybn([
        (44, [(0, 1, lexfix.word_start(lexfix.AC0)), (0, 0, None), (0, 0, None)]),
        (53, [(0, 1, lexfix.var(lexfix.AC1)), (0, 1, inside)]),
        (44, [(0, 1, inside), (0, 0, None), (0, 0, None)])])


def dialog_ybn():
    """A script that opens a message box: opcode 10, title = parameter 0, message = parameter 1; the title
    '確認' is also set by a plain assignment in front, the way the engine's confirmation scripts do it."""
    return build_ybn([
        (53, [(0, 3, tok('x')), (0, 3, tok('確認'))]),
        (10, [(1, 3, tok('メッセージ')), (0, 3, tok('確認')), (14, 1, b'B\x01\x00\x01')])])


LABEL_VAR = b'H\x03\x00$\xc0\x0c'       # a variable
PLUS = b'+\x00\x00'                      # the operator token


def backlog_ybn():
    """The way the engine builds the backlog line of a choice: an expression  '＜選択肢：' + variable + '＞'  (the two
    strings are tokens inside one argument, not arguments of their own), a plain string argument for the entry
    with nothing chosen, and a string and a jump after them that have to move with the edits."""
    label = tok('＜選択肢：') + LABEL_VAR + PLUS + tok('＞') + PLUS
    return build_ybn([
        (53, [(0, 1, LABEL_VAR), (0, 1, label)]),
        (53, [(0, 1, LABEL_VAR), (0, 3, tok('＜選択肢＞'))]),
        (53, [(0, 3, tok('x')), (0, 3, tok('後ろの文字列'))]),
        (44, [(0, 1, b'H\x03\x00@\x17\x0b'), (0, 0, None), (0, 0, None)])])


def rpn(token, env):
    """Evaluate an expression of a compiled script (see ystb.py): H variable, B / W number, V ... ) array
    element and the operators = Z(>=) S(<=) & | * +. env: {variable number: value or {index: value}}."""
    st, p = [], 0
    while p + 3 <= len(token):
        kind, n = token[p:p + 1], struct.unpack_from('<H', token, p + 1)[0]
        body = token[p + 3:p + 3 + n]
        p += 3 + n
        if kind == b'H':
            st.append(env[struct.unpack('<H', body[1:3])[0]])
        elif kind == b'B':
            st.append(struct.unpack('<b', body)[0])
        elif kind == b'W':
            st.append(struct.unpack('<h', body)[0])
        elif kind == b'V':
            st.append(('array', struct.unpack('<H', body[1:3])[0]))
        elif kind == b')':
            index, (_, vid) = st.pop(), st.pop()
            st.append(env[vid].get(index, 0))
        else:
            b, a = st.pop(), st.pop()
            st.append(int({b'=': a == b, b'Z': a >= b, b'S': a <= b, b'&': bool(a) and bool(b), b'|': bool(a) or bool(b),
                           b'*': a * b, b'+': a + b}[kind]))
    return st.pop()


def lexer_env(lead, low):
    """The lexer's variables for one character: lead byte, low byte, and its two lookup tables
    (lead bytes 0x81-0x9F 0xE0-0xFC count as word characters, and so do A-Z a-z 0-9 _ . /)."""
    leads = {b: 1 for b in list(range(0x81, 0xA0)) + list(range(0xE0, 0xFD))}
    ascii_word = {ord(c): 1 for c in 'ABCXYZabcxyz0189_./'}
    return {lexfix.AC0: lead, lexfix.AC1: low, lexfix.AC8: leads, lexfix.AC9: ascii_word}


# ---------------------------------------------------------------- tests
class FormatTests(unittest.TestCase):
    def test_ypf_unchanged_write_is_identical_and_replacement_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = os.path.join(tmp, 'a.ypf')
            build_ypf(a, [('x\\one.txt', b'one' * 50), ('x\\two.txt', b'two' * 50)])
            arc = ypf.Ypf(a)
            self.assertEqual([e.name for e in arc.entries], ['x\\one.txt', 'x\\two.txt'])
            b = os.path.join(tmp, 'b.ypf')
            arc.write(b, {})
            self.assertEqual(read_bytes(a), read_bytes(b))
            arc.write(b, {'x\\one.txt': b'changed'})
            new = ypf.Ypf(b)
            self.assertEqual(new.read(new.by_name['x\\one.txt']), b'changed')
            self.assertEqual(new.read(new.by_name['x\\two.txt']), b'two' * 50)

    def test_ystb_rewrite_and_string_edit(self):
        data = YSBIN['ysbin\\yst00001.ybn']
        y = ystb.Ystb(data, KEY)
        self.assertEqual(y.to_bytes(), data)
        self.assertEqual(ystb.find_key([data, YSBIN['ysbin\\yst00004.ybn']]), KEY)
        i = [i for i, s in y.strings() if s == 'ウィリアム'][1]
        ptr = [a for a in y.args if a[0] == 0 and a[1] == 0 and a[2] == JUMP]
        before = [a[3] for a in ptr]
        y.set_string(i, 'William Longer Name')
        z = ystb.Ystb(y.to_bytes(), KEY)
        self.assertEqual(z.string(i), 'William Longer Name')
        self.assertEqual([s for _, s in z.strings()][:3], ['es.CHAR.NAME.MARK.SET', '「', 'es.CHAR.NAME'])
        delta = len('William Longer Name') - len('ウィリアム'.encode('cp932'))
        after = [a[3] for a in z.args if a[0] == 0 and a[1] == 0 and a[2] == JUMP]
        self.assertEqual(after, [b + delta for b in before])   # pointers past the string moved with it
        self.assertEqual(len(after), len(before))              # and every jump still has its target

    def test_jump_targets_are_not_ranges(self):
        # A jump (value 0, type 0) keeps its target instruction number in the size field. Treating it as
        # a length changed it whenever that 'range' touched an edited string, and a patched game spun
        # forever in a loop whose jump had moved (yst00038.ybn of Monochrome Wizard).
        data = YSBIN['ysbin\yst00001.ybn']
        y = ystb.Ystb(data, KEY)
        i = [i for i, s in y.strings() if s == '「'][0]
        start, end = y.args[i][3], y.args[i][3] + y.args[i][2]
        jumps = [k for k, a in enumerate(y.args) if (a[0], a[1]) == (0, 0)]
        y.args[jumps[0]] = [0, 0, end - start + 1, start - 1]    # 'range' ends inside the string, near its end
        y.args[jumps[1]] = [0, 0, 3, end + 1]                    # points past the string
        y.set_string(i, 'ウィリアムウィリアムウィリアム')
        z = ystb.Ystb(y.to_bytes(), KEY)
        delta = len('ウィリアムウィリアムウィリアム'.encode('cp932')) - (end - start - 5)   # token = 'M' + u16 + 2 quotes + text
        self.assertEqual([z.args[k][2] for k in jumps[:2]], [end - start + 1, 3])    # targets untouched
        self.assertEqual(z.args[jumps[0]][3], start - 1)                                # before the string: stays
        self.assertEqual(z.args[jumps[1]][3], end + 1 + delta)                          # after it: moves with the data

    def test_strings_inside_an_expression_are_found_and_replaced(self):
        data = backlog_ybn()
        y = ystb.Ystb(data, KEY)
        lits = y.literals()
        self.assertEqual([t for _, t in lits], ['＜選択肢：', '＞', '＜選択肢＞', 'x', '後ろの文字列'])
        # strings() lists whole arguments only, so it never saw the two pieces of the expression
        self.assertEqual([s for _, s in y.strings()], ['＜選択肢＞', 'x', '後ろの文字列'])
        self.assertEqual(ystb.Ystb(data, KEY).to_bytes(), data)
        y.set_literal(lits[0][0], '<Lua chon: ')
        y.set_literal(lits[1][0], ' >')
        z = ystb.Ystb(y.to_bytes(), KEY)
        self.assertEqual([t for _, t in z.literals()], ['<Lua chon: ', ' >', '＜選択肢＞', 'x', '後ろの文字列'])
        # the expression is still one argument: new label, the variable, the operator, new mark, the operator
        self.assertEqual(z.token(1), tok('<Lua chon: ') + LABEL_VAR + PLUS + tok(' >') + PLUS)
        self.assertEqual([s for _, s in z.strings()], ['＜選択肢＞', 'x', '後ろの文字列'])   # the others moved with it
        jumps = [a for a in z.args if (a[0], a[1]) == (0, 0)]
        self.assertEqual([a[2] for a in jumps], [JUMP, JUMP])                                   # and the jumps kept their targets
        with self.assertRaises(ystb.YstbError):
            y.set_literal(lits[0][0] + 1, 'x')                 # not where a string starts
        with self.assertRaises(ystb.YstbError):
            y.set_literal(lits[0][0], 'a"b')                   # a compiled string cannot hold a double quote

    def test_two_texts_for_the_same_string_are_refused(self):
        y = ystb.Ystb(backlog_ybn(), KEY)
        off = y.literals()[2][0]                               # the whole-argument '＜選択肢＞'
        y.set_string(3, 'A')                                   # the same bytes, set as an argument
        y.set_literal(off, 'B')
        with self.assertRaises(ystb.YstbError):
            y.to_bytes()


class RoundTrip(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.game = os.path.join(self.tmp, 'game')
        make_game(self.game)
        self.sheet = os.path.join(self.tmp, 'sheet.xlsx')
        code, _ = run(extractsheet.main, '--game', self.game, '--out', self.sheet)
        self.assertEqual(code, 0)
        self.filled = os.path.join(self.tmp, 'filled.xlsx')

    def tearDown(self):
        self._tmp.cleanup()

    def rows(self, tab):
        wb = load_workbook(self.sheet, read_only=True)
        rows = list(wb[tab].iter_rows(values_only=True))
        wb.close()
        return rows

    def apply(self, *extra, filled=None, apply=True):
        out = os.path.join(self.tmp, 'patch')
        argv = ['--sheet', filled or self.filled, '--game', self.game, '--out', out] + list(extra)
        return run(applysheet.main, *(argv + (['--apply'] if apply else []))) + (out,)

    def test_extract_lists_the_expected_rows(self):
        wb = load_workbook(self.sheet, read_only=True)
        names, rows = wb.sheetnames, list(wb['op1'].iter_rows(values_only=True))
        wb.close()
        self.assertEqual(names, ['Index', 'Names', 'Glossary', 'System', 'op1', 'op_senntaku', 'bonus_600DL', 'manual'])
        cats = [r[1] for r in rows[1:]]
        self.assertEqual(cats, ['dialogue', 'thought', 'narration', 'choice', 'choice'])
        self.assertEqual(rows[1][8], 'こんにちは。\\r今日は\\TXSG(101)さん')   # brackets are in their own column
        self.assertEqual(rows[1][10], 'V001')

    def test_apply_writes_patched_story_names_and_system(self):
        fill(self.sheet, self.filled, {
            ('op1', 'line_no', 4): {'vi_text': 'Hello. \\rToday \\TXSG(101)'},
            ('op1', 'line_no', 5): {'vi_text': 'An inner voice'},
            ('op1', 'line_no', 6): {'vi_text': 'Narration here.'},
            ('op_senntaku', 'category', 'input_default'): {'vi_text': 'Karen'},
            ('Names', 'speaker_jp', 'ウィリアム'): {'name_vi': 'William'},
            ('Names', 'speaker_jp', 'カレン'): {'name_vi': 'ignored'},
            ('Glossary', 'entry', 1): {'title_vi': 'First Mage Order', 'text_vi': 'A kingdom.\\NSecond line'},
            ('System', 'key', 'END_01'): {'vi_text': 'The End'},
            ('System', 'key', 'T(13,02)'): {'vi_text': 'Quit the game?'},
            ('System', 'key', 'T(11,45)'): {'vi_text': 'Sun'}, ('System', 'key', 'T(11,46)'): {'vi_text': 'Mon'},
            ('System', 'key', 'STR'): {'vi_text': 'Quit now?'},
            ('bonus_600DL', 'line_no', 3): {'vi_text': 'Body text with Tiếng Việt.'},
            ('manual', 'line_no', 2): {'vi_text': 'How to play.'},
        })
        code, text, out = self.apply()
        self.assertEqual(code, 0, text)
        self.assertIn('verified', text)
        pac = os.path.join(out, DATA, 'pac')
        arc = ypf.Ypf(os.path.join(pac, 'scenario.ypf'))
        s = arc.read(arc.by_name['scenario\\op1.txt']).decode('cp932').split('\r\n')
        # a letter right after \r would be read as part of the macro name (\rToday), so a joiner goes between
        self.assertEqual(s[3], 'ウィリアム「Hello. \\r Today \\TXSG(101)」')
        self.assertIn('would cut such a line', text)    # no --map: the spaces would cut the lines in the game
        self.assertEqual(s[4], 'ウィリアム（An inner voice）')
        self.assertEqual(s[5], 'Narration here.')
        self.assertEqual(s[7], '\\SEL(「はい」, 「いいえ」)')             # untranslated: untouched
        self.assertEqual(s[10], '\\TIPS.SET(First Mage Order)')          # follows the glossary title
        self.assertEqual(s[11], '\\GO.SG.IF(103, "==", Karen, op1_a)')   # follows the input default
        t = arc.read(arc.by_name['scenario\\op_senntaku.txt']).decode('cp932').split('\r\n')
        self.assertIn('"Karen"', t[0])
        self.assertEqual(t[1], '\\TIPS.SET("白炎")')
        # compiled scripts
        ys = ypf.Ypf(os.path.join(pac, 'ysbin.ypf'))
        raw = {e.name: ys.read(e) for e in ys.entries}
        y1 = ystb.Ystb(raw['ysbin\\yst00001.ybn'], KEY)
        self.assertEqual([(y1.string(p[33]), y1.string(p[34])) for n, p in y1.calls() if n == 'es.CHAR.NAME'],
                         [('ウィリアム', 'William'), ('カレン', '')])
        y2 = ystb.Ystb(raw['ysbin\\yst00002.ybn'], KEY)
        self.assertEqual([s for _, s in y2.strings() if not s.startswith('es.')],
                         ['A kingdom.∝Second line', 'First Mage Order', '炎の説明', '白炎'])
        y3 = ystb.Ystb(raw['ysbin\\yst00003.ybn'], KEY)
        self.assertEqual([s for _, s in y3.strings() if s in ('The End', '『終わり』')], ['The End', '『終わり』'])
        y4 = [s for _, s in ystb.Ystb(raw['ysbin\\yst00004.ybn'], KEY).strings()]
        self.assertEqual(y4, ['x', 'Quit the game?', 'y', 'タイトルへ戻ります。', 'Sun', 'Mon', '火', '水', '木', '金', '土',
                              'Quit now?', '終了確認'])
        # bonus story (UTF-8, BOM kept) and readme
        bonus = read_bytes(os.path.join(out, '記念コンテンツ', '記念SS', '600DL記念SS.txt'))
        self.assertEqual(bonus, b'\xef\xbb\xbf' + '題名\r\n\r\nBody text with Tiếng Việt.\r\n'.encode('utf-8'))
        manual = read_bytes(os.path.join(out, DATA, 'MonochromeWizard_説明書.txt'))
        self.assertEqual(manual.decode('cp932'), '説明書\r\nHow to play.\r\n')
        # the game itself was never written
        orig = ypf.Ypf(os.path.join(self.game, DATA, 'pac', 'scenario.ypf'))
        self.assertEqual(orig.read(orig.by_name['scenario\\op1.txt']).decode('cp932'), SCENARIO['scenario\\op1.txt'])
        orig = ypf.Ypf(os.path.join(self.game, DATA, 'pac', 'ysbin.ypf'))
        self.assertEqual(orig.read(orig.by_name['ysbin\\yst00004.ybn']), YSBIN['ysbin\\yst00004.ybn'])

    def test_split_long_shows_a_text_that_takes_too_many_rows_in_two_boxes(self):
        widths = os.path.join(self.tmp, 'w.json')
        single = {c: 160 for c in list(range(0x41, 0x5B)) + list(range(0x61, 0x7B))}       # every letter 10 px, the space 5
        single[0x20] = 80
        widths_json(widths, single, {}, blank=[0x20])
        sentence = ' '.join(['abcde'] * 9 + ['abcde.'])                                   # about a row
        long = ' '.join([sentence] * 5)                                                   # about five rows: the game shows three
        fill(self.sheet, self.filled, {('op1', 'line_no', 4): {'vi_text': long},
                                       ('op1', 'line_no', 5): {'vi_text': 'An inner voice'},
                                       ('op1', 'line_no', 6): {'vi_text': 'Narration here.'}})
        report = os.path.join(self.tmp, 'report.csv')
        # without the option the text stays one line (and is reported as too long)
        code, text, out = self.apply('--wrap', widths, '--report', report)
        self.assertEqual(code, 0, text)
        self.assertNotIn('shown in more than one box', text)
        arc = ypf.Ypf(os.path.join(out, DATA, 'pac', 'scenario.ypf'))
        s = arc.read(arc.by_name['scenario\\op1.txt']).decode('cp932').split('\r\n')
        self.assertEqual(len(s), len(SCENARIO['scenario\\op1.txt'].split('\r\n')))
        self.assertIn('takes 5 rows', read_text(report, 'utf-8-sig'))
        shutil.rmtree(out)
        code, text, out = self.apply('--wrap', widths, '--split-long', '--report', report)
        self.assertEqual(code, 0, text)
        self.assertIn('texts shown in more than one box: 1 (1 boxes added', text)
        self.assertIn('verified', text)
        arc = ypf.Ypf(os.path.join(out, DATA, 'pac', 'scenario.ypf'))
        s = arc.read(arc.by_name['scenario\\op1.txt']).decode('cp932').split('\r\n')
        # one text line per box, a blank line after each, the speaker and the opening bracket written again
        self.assertTrue(s[3].startswith('ウィリアム「') and s[3].endswith('.」'), s[3])
        self.assertEqual(s[4], '')
        self.assertTrue(s[5].startswith('ウィリアム「') and s[5].endswith('.」'), s[5])
        for line in (s[3], s[5]):
            self.assertLessEqual(line.count('\\r') + 1, 3, line)
        self.assertEqual((s[3][6:-1] + ' ' + s[5][6:-1]).replace('\\r ', ' ').replace('\\r', ''), long)
        # everything below moved down by two lines and still reads back as the translation
        orig = SCENARIO['scenario\\op1.txt'].split('\r\n')
        self.assertEqual(s[6], 'ウィリアム（An inner voice）')
        self.assertEqual(s[7], 'Narration here.')
        self.assertEqual(s[8:], orig[6:])
        self.assertIn('split,op1,4,dialogue,too long for 3 rows: shown in 2 boxes', read_text(report, 'utf-8-sig'))

    def test_dry_run_writes_nothing(self):
        fill(self.sheet, self.filled, {('op1', 'line_no', 6): {'vi_text': 'Narration here.'}})
        code, text, out = self.apply(apply=False)
        self.assertEqual(code, 0)
        self.assertIn('dry run', text)
        self.assertFalse(os.path.exists(out))

    def test_problems_are_skipped_and_reported(self):
        fill(self.sheet, self.filled, {
            ('op1', 'line_no', 4): {'vi_text': 'Tiếng Việt'},                    # not Shift-JIS
            ('op1', 'line_no', 6): {'vi_text': '// looks like a comment'},
            ('op1', 'line_no', 5): {'vi_text': 'two\nlines'},
            ('Glossary', 'entry', 1): {'title_vi': 'a, b'},                       # comma in a key
            ('System', 'key', 'END_01'): {'vi_text': 'fine'},
        })
        wb = load_workbook(self.filled)
        ws = wb['op1']
        for r in range(2, ws.max_row + 1):
            if ws.cell(row=r, column=2).value == 'choice':
                ws.cell(row=r, column=10).value = 'say "hi"'
                break
        wb.save(self.filled)
        report = os.path.join(self.tmp, 'report.csv')
        code, text = run(applysheet.main, '--sheet', self.filled, '--game', self.game, '--report', report)
        self.assertEqual(code, 0)
        self.assertIn('problem 5', text)
        csv_text = read_text(report, 'utf-8-sig')
        for needle in ('Shift-JIS cannot hold', 'cannot start with', 'contains a line break', 'break the script line',
                       'quotes, commas or brackets'):
            self.assertIn(needle, csv_text)
        code, text, out = self.apply('--strict')
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(out))

    def test_stale_rows_are_skipped(self):
        fill(self.sheet, self.filled, {('op1', 'line_no', 6): {'vi_text': 'x', 'jp_text': '別の文章'},
                                       ('System', 'key', 'END_01'): {'vi_text': 'x', 'jp_text': '別'}})
        code, text, out = self.apply(apply=False)
        self.assertIn('stale 2', text)

    def test_map_lets_vietnamese_through_and_suggest_map_proposes_one(self):
        fill(self.sheet, self.filled, {('op1', 'line_no', 6): {'vi_text': 'Tiếng Việt đẹp'}})
        suggest = os.path.join(self.tmp, 'map.json')
        code, text = run(applysheet.main, '--sheet', self.filled, '--game', self.game, '--suggest-map', suggest)
        self.assertEqual(code, 0)
        import json
        m = json.loads(read_text(suggest, 'utf-8'))
        self.assertEqual(sorted(m), sorted(set('ếệđẹ ')))    # the space too: the game's lexer would cut the line at it
        for v in m.values():
            b = v.encode('cp932')
            self.assertTrue(len(b) == 1 and 0xA1 <= b[0] <= 0xDF, v)   # half-width katakana: one byte, half a cell
            self.assertNotIn(v, ''.join(SCENARIO.values()))
        code, text, out = self.apply('--map', suggest)
        self.assertEqual(code, 0, text)
        arc = ypf.Ypf(os.path.join(out, DATA, 'pac', 'scenario.ypf'))
        line = arc.read(arc.by_name['scenario\\op1.txt']).decode('cp932').split('\r\n')[5]
        self.assertEqual(line, ''.join(m.get(c, c) for c in 'Tiếng Việt đẹp'))

    def test_text_windows_draws_itself_gets_plain_letters(self):
        # name-entry windows and the quit dialog use the system font: a stand-in would show as katakana
        fill(self.sheet, self.filled, {
            ('op1', 'line_no', 6): {'vi_text': 'Tiếng Việt đẹp'},
            ('op_senntaku', 'category', 'input_prompt'): {'vi_text': 'Nhập tên của bạn'},
            ('op_senntaku', 'category', 'input_caption'): {'vi_text': 'Đặt tên'},
            ('System', 'key', 'STR'): {'vi_text': 'Thoát trò chơi?'},
            ('System', 'key', 'CAPTION'): {'vi_text': 'Xác nhận'},
        })
        suggest = os.path.join(self.tmp, 'map.json')
        code, text = run(applysheet.main, '--sheet', self.filled, '--game', self.game, '--suggest-map', suggest)
        self.assertEqual(code, 0)
        import json
        m = json.loads(read_text(suggest, 'utf-8'))
        self.assertEqual(sorted(m), sorted(set('ếệđẹ ')))        # only the story line needs stand-ins
        code, text, out = self.apply('--map', suggest)
        self.assertEqual(code, 0, text)
        arc = ypf.Ypf(os.path.join(out, DATA, 'pac', 'scenario.ypf'))
        first = arc.read(arc.by_name['scenario\\op_senntaku.txt']).decode('cp932').split('\r\n')[0]
        self.assertEqual(first, '\\INPUT.G(103, "Nhap ten cua ban", "カレン", "Dat ten")')
        ys = ypf.Ypf(os.path.join(out, DATA, 'pac', 'ysbin.ypf'))
        y4 = [s for _, s in ystb.Ystb(ys.read(ys.by_name['ysbin\\yst00004.ybn']), KEY).strings()]
        self.assertEqual(y4[-2:], ['Thoat tro choi?', 'Xac nhan'])
        self.assertIn('accents removed', read_text(os.path.join(out, 'applysheet_report.csv'), 'utf-8-sig'))

    def test_confirmation_dialogs_are_drawn_by_windows_and_take_plain_text(self):
        # the message of a confirmation dialog ($T(13,..)) and its title bar are drawn with the system font
        wb = load_workbook(self.sheet, read_only=True)
        rows = list(wb['System'].iter_rows(values_only=True))
        wb.close()
        self.assertNotIn('confirm_caption', [r[1] for r in rows[1:]])      # this game has no such dialog script
        build_ypf(os.path.join(self.game, DATA, 'pac', 'ysbin.ypf'), list(YSBIN.items()) + [('ysbin\\yst00007.ybn', dialog_ybn())])
        sheet = os.path.join(self.tmp, 'sheet_dialog.xlsx')
        code, _ = run(extractsheet.main, '--game', self.game, '--out', sheet)
        self.assertEqual(code, 0)
        wb = load_workbook(sheet, read_only=True)
        rows = list(wb['System'].iter_rows(values_only=True))
        wb.close()
        self.assertEqual([(r[4], r[5]) for r in rows[1:] if r[1] == 'confirm_caption'], [('CAPTION', '確認')])
        fill(sheet, self.filled, {('System', 'key', 'T(13,02)'): {'vi_text': 'Thoát trò chơi?'},
                                  ('System', 'category', 'confirm_caption'): {'vi_text': 'Xác nhận'}})
        code, text, out = self.apply()
        self.assertEqual(code, 0, text)
        ys = ypf.Ypf(os.path.join(out, DATA, 'pac', 'ysbin.ypf'))
        y4 = [s for _, s in ystb.Ystb(ys.read(ys.by_name['ysbin\\yst00004.ybn']), KEY).strings()]
        self.assertEqual(y4[1], 'Thoat tro choi?')
        y7 = [s for _, s in ystb.Ystb(ys.read(ys.by_name['ysbin\\yst00007.ybn']), KEY).strings()]
        self.assertEqual(y7, ['x', 'Xac nhan', 'メッセージ', 'Xac nhan'])       # every place that sets the title
        self.assertIn('accents removed', read_text(os.path.join(out, 'applysheet_report.csv'), 'utf-8-sig'))

    def test_backlog_label_of_a_choice_is_translated_inside_its_expression(self):
        self.assertNotIn('backlog_label', [r[1] for r in self.rows('System')])      # no such script in this game
        build_ypf(os.path.join(self.game, DATA, 'pac', 'ysbin.ypf'), list(YSBIN.items()) + [('ysbin\\yst00006.ybn', backlog_ybn())])
        sheet = os.path.join(self.tmp, 'sheet_backlog.xlsx')
        code, _ = run(extractsheet.main, '--game', self.game, '--out', sheet)
        self.assertEqual(code, 0)
        wb = load_workbook(sheet, read_only=True)
        rows = list(wb['System'].iter_rows(values_only=True))
        wb.close()
        # one row per text: the opening label, the closing mark, the label of "nothing chosen yet"
        self.assertEqual([(r[4], r[5]) for r in rows[1:] if r[1] == 'backlog_label'],
                         [('yst00006.ybn', '＜選択肢：'), ('yst00006.ybn', '＞'), ('yst00006.ybn', '＜選択肢＞')])
        fill(sheet, self.filled, {('System', 'jp_text', '＜選択肢：'): {'vi_text': '<Lua chon:'},
                                  ('System', 'jp_text', '＞'): {'vi_text': '>'},
                                  ('System', 'jp_text', '＜選択肢＞'): {'vi_text': '<Lua chon>'}})
        code, text, out = self.apply()
        self.assertEqual(code, 0, text)
        ys = ypf.Ypf(os.path.join(out, DATA, 'pac', 'ysbin.ypf'))
        z = ystb.Ystb(ys.read(ys.by_name['ysbin\\yst00006.ybn']), KEY)
        # a spreadsheet cell keeps no spaces at its ends, so the tool puts back the one between label, text and mark
        self.assertEqual([t for _, t in z.literals()], ['<Lua chon: ', ' >', '<Lua chon>', 'x', '後ろの文字列'])
        self.assertEqual(z.token(1), tok('<Lua chon: ') + LABEL_VAR + PLUS + tok(' >') + PLUS)
        self.assertNotIn('problem', read_text(os.path.join(out, 'applysheet_report.csv'), 'utf-8-sig'))
        # the other scripts are as they were
        self.assertEqual(ys.read(ys.by_name['ysbin\\yst00004.ybn']), YSBIN['ysbin\\yst00004.ybn'])

    def test_backlog_label_that_is_not_in_the_script_is_reported_as_stale(self):
        build_ypf(os.path.join(self.game, DATA, 'pac', 'ysbin.ypf'), list(YSBIN.items()) + [('ysbin\\yst00006.ybn', backlog_ybn())])
        sheet = os.path.join(self.tmp, 'sheet_backlog.xlsx')
        run(extractsheet.main, '--game', self.game, '--out', sheet)
        fill(sheet, self.filled, {('System', 'jp_text', '＜選択肢：'): {'vi_text': '<Lua chon:'}})
        wb = load_workbook(self.filled)
        ws = wb['System']
        head = {c.value: i + 1 for i, c in enumerate(ws[1])}
        for r in range(2, ws.max_row + 1):
            if ws.cell(row=r, column=head['jp_text']).value == '＜選択肢：':
                ws.cell(row=r, column=head['key']).value = 'yst00099.ybn'      # a script this game does not have
        wb.save(self.filled)
        code, text, out = self.apply()
        self.assertIn('stale 1', text)
        self.assertIn('no string "＜選択肢：" in yst00099.ybn', text)
        self.assertFalse(os.path.exists(out))                  # nothing usable, so no patch is written

    def test_suggest_map_can_use_kanji_only(self):
        fill(self.sheet, self.filled, {('op1', 'line_no', 6): {'vi_text': 'Tiếng Việt đẹp'}})
        suggest = os.path.join(self.tmp, 'map.json')
        code, text = run(applysheet.main, '--sheet', self.filled, '--game', self.game, '--suggest-map', suggest,
                         '--no-halfwidth')
        self.assertEqual(code, 0)
        import json
        for v in json.loads(read_text(suggest, 'utf-8')).values():
            self.assertEqual(len(v.encode('cp932')), 2, v)

    def test_spaces_and_punctuation_get_stand_ins_but_inline_codes_stay(self):
        # The game's lexer cuts a story line at a space, comma ..., and the player sees only the first word.
        # So the map covers those too - but never inside an inline code (\TXSG(101) must stay readable).
        import json
        line = 'Hello, world! \\rToday \\TXSG(101)'
        fill(self.sheet, self.filled, {('op1', 'line_no', 4): {'vi_text': line}, ('op1', 'line_no', 6): {'vi_text': 'Tiếng Việt'}})
        suggest = os.path.join(self.tmp, 'map.json')
        code, text = run(applysheet.main, '--sheet', self.filled, '--game', self.game, '--suggest-map', suggest)
        self.assertEqual(code, 0)
        m = json.loads(read_text(suggest, 'utf-8'))
        self.assertTrue({' ', ',', '!', 'ế', 'ệ'} <= set(m), sorted(m))
        self.assertNotIn('\\', m)
        self.assertIn('spaces and punctuation marks', text)
        code, text, out = self.apply('--map', suggest)
        self.assertEqual(code, 0, text)
        self.assertNotIn('would cut', text)
        arc = ypf.Ypf(os.path.join(out, DATA, 'pac', 'scenario.ypf'))
        s = arc.read(arc.by_name['scenario\\op1.txt']).decode('cp932').split('\r\n')
        sp = m[' ']
        expect = ''.join(m.get(c, c) for c in 'Hello, world! ') + '\\r' + sp + 'Today' + sp + '\\TXSG(101)'
        self.assertEqual(s[3], 'ウィリアム「' + expect + '」')
        self.assertEqual(s[5], ''.join(m.get(c, c) for c in 'Tiếng Việt'))
        for ln in (3, 5):
            body = applysheet.ysheet.CODE.sub('', s[ln])
            self.assertEqual([c for c in body if applysheet.separator(c)], [], s[ln])   # nothing the lexer would cut at

    def test_a_line_with_a_space_that_is_not_in_the_map_is_reported(self):
        import json
        fill(self.sheet, self.filled, {('op1', 'line_no', 6): {'vi_text': 'Tiếng Việt'}})
        suggest = os.path.join(self.tmp, 'map.json')
        run(applysheet.main, '--sheet', self.filled, '--game', self.game, '--suggest-map', suggest)
        m = json.loads(read_text(suggest, 'utf-8'))
        del m[' ']
        short = os.path.join(self.tmp, 'short.json')
        with open(short, 'w', encoding='utf-8') as f:
            json.dump(m, f, ensure_ascii=False)
        code, text, out = self.apply('--map', short)
        self.assertEqual(code, 0, text)
        self.assertIn('WARNING: 1 story line(s)', text)
        self.assertIn("would cut the line at ' '", read_text(os.path.join(out, 'applysheet_report.csv'), 'utf-8-sig'))

    def test_map_validation(self):
        import json
        for bad in ({'\\': 'ｱ'}, {'ế': ' '}, {'ế': ','}, {'ế': 'Ế'}, {'ế': 'ｱ', 'ệ': 'ｱ'}, {'ế': 'ab'}):
            path = os.path.join(self.tmp, 'bad.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(bad, f, ensure_ascii=False)
            with self.assertRaises(SystemExit, msg=str(bad)):
                applysheet.load_map(path)
        good = os.path.join(self.tmp, 'good.json')
        with open(good, 'w', encoding='utf-8') as f:
            json.dump({'ế': 'ｱ', ' ': 'ｲ', ',': '丱'}, f, ensure_ascii=False)
        self.assertEqual(applysheet.load_map(good), {'ế': 'ｱ', ' ': 'ｲ', ',': '丱'})

    def add_lexer(self):
        """Put a script with the scenario lexer's expressions into the scratch game's ysbin.ypf."""
        build_ypf(os.path.join(self.game, DATA, 'pac', 'ysbin.ypf'), list(YSBIN.items()) + [('ysbin\\yst00006.ybn', lexer_ybn())])

    def suggest_map(self, text='Tiếng Việt đẹp'):
        fill(self.sheet, self.filled, {('op1', 'line_no', 6): {'vi_text': text}})
        suggest = os.path.join(self.tmp, 'map.json')
        code, _ = run(applysheet.main, '--sheet', self.filled, '--game', self.game, '--suggest-map', suggest)
        self.assertEqual(code, 0)
        return suggest

    def test_lexer_is_extended_when_the_map_has_half_width_stand_ins(self):
        self.add_lexer()
        code, text, out = self.apply('--map', self.suggest_map())
        self.assertEqual(code, 0, text)
        self.assertIn('lexer: 3 expression(s) extended', text)
        ys = ypf.Ypf(os.path.join(out, DATA, 'pac', 'ysbin.ypf'))
        z = ystb.Ystb(ys.read(ys.by_name['ysbin\\yst00006.ybn']), KEY)
        self.assertTrue(lexfix.is_patched(z))
        # the patched expressions accept half-width katakana, and still decide everything else as before
        start, inside = z.token(0), z.token(4)
        self.assertEqual(z.token(5), inside)
        for lead, low, is_start, is_inside in ((0x82, 0xA0, 1, 1), (0, 0xB1, 1, 1), (0, 0xA1, 1, 1), (0, 0xDF, 1, 1),
                                               (0, 0x61, 0, 1), (0, 0x20, 0, 0), (0, 0x2C, 0, 0), (0, 0xA0, 0, 0), (0, 0xE0, 0, 0)):
            env = lexer_env(lead, low)
            self.assertEqual(bool(rpn(start, env)), bool(is_start), (hex(lead), hex(low)))
            self.assertEqual(bool(rpn(inside, env)), bool(is_inside), (hex(lead), hex(low)))
        # jumps keep their target instruction and still point at the data that follows them
        self.assertEqual([z.args[k][2] for k in (1, 2, 6, 7)], [JUMP] * 4)
        self.assertEqual([z.args[k][3] for k in (1, 2)], [z.args[3][3]] * 2)
        self.assertEqual([z.args[k][3] for k in (6, 7)], [z.args[5][3] + z.args[5][2]] * 2)
        # the original game keeps the original expressions
        orig = ystb.Ystb(ypf.Ypf(os.path.join(self.game, DATA, 'pac', 'ysbin.ypf')).read(
            ypf.Ypf(os.path.join(self.game, DATA, 'pac', 'ysbin.ypf')).by_name['ysbin\\yst00006.ybn']), KEY)
        self.assertFalse(lexfix.is_patched(orig))
        self.assertEqual(rpn(orig.token(0), lexer_env(0, 0xB1)), 0)

    def test_no_lexfix_leaves_the_lexer_alone(self):
        self.add_lexer()
        code, text, out = self.apply('--map', self.suggest_map(), '--no-lexfix')
        self.assertEqual(code, 0, text)
        self.assertNotIn('lexer:', text)
        self.assertFalse(os.path.exists(os.path.join(out, DATA, 'pac', 'ysbin.ypf')))     # nothing else changed it
        self.assertIn('--no-lexfix', read_text(os.path.join(out, 'applysheet_report.csv'), 'utf-8-sig'))

    def test_a_missing_lexer_is_reported_and_a_map_without_half_width_needs_none(self):
        suggest = self.suggest_map()
        code, text, out = self.apply('--map', suggest)       # half-width stand-ins, no lexer script in this game
        self.assertEqual(code, 0, text)
        self.assertIn('scenario lexer was not found', read_text(os.path.join(out, 'applysheet_report.csv'), 'utf-8-sig'))
        shutil.rmtree(out)
        self.add_lexer()
        code, text = run(applysheet.main, '--sheet', self.filled, '--game', self.game, '--suggest-map',
                         os.path.join(self.tmp, 'kanji.json'), '--no-halfwidth')
        code, text, out = self.apply('--map', os.path.join(self.tmp, 'kanji.json'))   # kanji only: the lexer is fine as it is
        self.assertEqual(code, 0, text)
        self.assertNotIn('lexer', text)
        self.assertFalse(os.path.exists(os.path.join(out, DATA, 'pac', 'ysbin.ypf')))

    def test_font_option_renames_the_default_face_everywhere(self):
        fill(self.sheet, self.filled, {('op1', 'line_no', 6): {'vi_text': 'x'}})
        code, text, out = self.apply('--font', 'VN Mincho')
        self.assertEqual(code, 0, text)
        self.assertIn('font: 2 place(s)', text)
        ys = ypf.Ypf(os.path.join(out, DATA, 'pac', 'ysbin.ypf'))
        z = ystb.Ystb(ys.read(ys.by_name['ysbin\\yst00005.ybn']), KEY)
        self.assertEqual([s for _, s in z.strings() if not s.startswith('es.')], ['VN Mincho', '26', 'VN Mincho'])
        # run again into the same folder without --font: ysbin.ypf is not rewritten, and the run says it is left over
        code, text, out = self.apply()
        self.assertIn('already held file(s)', text)
        self.assertIn('ysbin.ypf', text)
        shutil.rmtree(out)
        # a clean run without --font leaves that script alone (ysbin.ypf may not be written at all)
        code, text, out = self.apply()
        self.assertNotIn('already held', text)
        self.assertFalse(os.path.exists(os.path.join(out, DATA, 'pac', 'ysbin.ypf')))
        code, text, out = self.apply('--font', 'Ünicode')     # a name Shift-JIS cannot hold
        self.assertIn('Shift-JIS', str(code))

    def test_out_may_not_be_the_game_folder(self):
        fill(self.sheet, self.filled, {('op1', 'line_no', 6): {'vi_text': 'x'}})
        code, text = run(applysheet.main, '--sheet', self.filled, '--game', self.game, '--out', self.game, '--apply')
        self.assertNotEqual(code, 0)


class LexFixTests(unittest.TestCase):
    def test_find_and_patch_the_three_expressions(self):
        y = ystb.Ystb(lexer_ybn(), KEY)
        self.assertEqual(lexfix.find(y), ([0], [4, 5]))
        self.assertFalse(lexfix.is_patched(y))
        self.assertEqual(lexfix.patch({'yst00006': y}), 3)
        z = ystb.Ystb(y.to_bytes(), KEY)
        self.assertTrue(lexfix.is_patched(z))
        self.assertEqual(len(z.insts), len(y.insts))
        self.assertEqual(len(z.args), len(y.args))

    def test_nothing_is_changed_unless_both_kinds_are_found(self):
        only_start = ystb.Ystb(build_ybn([(44, [(0, 1, lexfix.word_start(lexfix.AC0)), (0, 0, None), (0, 0, None)])]), KEY)
        self.assertEqual(lexfix.patch({'a': only_start}), 0)
        self.assertEqual(only_start.new, {})
        other = ystb.Ystb(YSBIN['ysbin\\yst00001.ybn'], KEY)       # a script without the lexer's expressions
        self.assertEqual(lexfix.find(other), ([], []))
        self.assertEqual(lexfix.patch({'a': other}), 0)
        # the same expressions with other variable numbers are another lexer: not touched
        odd = lexfix.word_start(lexfix.AC0 + 1)
        self.assertEqual(lexfix.find(ystb.Ystb(build_ybn([(44, [(0, 1, odd), (0, 0, None), (0, 0, None)])]), KEY)), ([], []))


def tiny_font(path, upm, glyphs):
    """A TrueType font of boxes: glyphs = {code point: (advance, (x0, y0, x1, y1))}."""
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    def box(b):
        pen = TTGlyphPen(None)
        x0, y0, x1, y1 = b
        pen.moveTo((x0, y0))
        pen.lineTo((x0, y1))
        pen.lineTo((x1, y1))
        pen.lineTo((x1, y0))
        pen.closePath()
        return pen.glyph()

    names = {cp: 'u%04X' % cp for cp in glyphs}
    fb = FontBuilder(upm, isTTF=True)
    fb.setupGlyphOrder(['.notdef'] + list(names.values()))
    fb.setupCharacterMap(names)
    fb.setupGlyf(dict([('.notdef', box((0, 0, upm // 2, upm // 2)))] + [(names[cp], box(b)) for cp, (_, b) in glyphs.items()]))
    fb.setupHorizontalMetrics(dict([('.notdef', (upm // 2, 0))] + [(names[cp], (a, b[0])) for cp, (a, b) in glyphs.items()]))
    fb.setupHorizontalHeader(ascent=int(upm * .9), descent=-int(upm * .1))
    fb.setupNameTable({'familyName': 'Tiny', 'styleName': 'Regular'})
    fb.setupOS2(sxHeight=upm // 2, sCapHeight=int(upm * .7))
    fb.setupPost()
    fb.save(path)


class FontTests(unittest.TestCase):
    def args(self, tmp, latin, jp, mapping, **kw):
        import argparse
        import json
        mp = os.path.join(tmp, 'map.json')
        with open(mp, 'w', encoding='utf-8') as f:
            json.dump(mapping, f, ensure_ascii=False)
        d = dict(map=mp, latin=latin, japanese=jp, japanese_index=0, game=None, name='Test Face', scale=0.94, ascent=750,
                 proportional=False, tracking=0, min_gap=0.0, bracket_quotes=False, hide_brackets=False, latin_ellipsis=False, latin_quotes=False, latin_marks=False, latin_symbols=False, choice_marker=None,
                 widths=os.path.join(tmp, 'out.widths.json'), out=os.path.join(tmp, 'out.ttf'))
        d.update(kw)
        return argparse.Namespace(**d)

    def test_build_font_gives_stand_ins_the_letters_in_the_right_cells(self):
        from fontTools.ttLib import TTFont
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            # Latin font: 2048 units, proportional; Japanese font: 1000 units, full-width
            tiny_font(latin, 2048, {0x20: (500, (0, 0, 1, 1)), 0x61: (900, (100, 0, 800, 900)),
                                    0x6D: (1800, (100, 0, 1700, 900)), 0x1EBF: (900, (100, 0, 800, 1500)),
                                    0x110: (1400, (100, 0, 1300, 1400))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850)), 0x300C: (1000, (500, 300, 900, 850))})
            a = self.args(tmp, latin, jp, {'ế': 'ｱ', 'Đ': '丱'})    # one half-width, one full-width stand-in
            font, stand, notes, missing = buildfont.build(a)
            f = TTFont(a.out)
            cm, hm, o = f.getBestCmap(), f['hmtx'], f['OS/2']
            self.assertEqual(f['name'].getDebugName(1), 'Test Face')
            self.assertEqual(f['head'].unitsPerEm, 1000)
            self.assertEqual((f['hhea'].ascent, f['hhea'].descent, o.usWinAscent, o.usWinDescent), (750, -250, 750, 250))
            self.assertEqual(o.xAvgCharWidth, 500)
            self.assertTrue(o.ulCodePageRange1 & (1 << 17) and o.ulCodePageRange1 & (1 << 8))   # Japanese + Vietnamese
            self.assertEqual(hm[cm[0xFF71]][0], 500)       # half-width stand-in: half a cell
            self.assertEqual(hm[cm[0x4E31]][0], 1000)      # kanji stand-in: a whole cell
            self.assertEqual(hm[cm[0x61]][0], 500)         # ASCII: half a cell
            self.assertEqual(hm[cm[0x3042]][0], 1000)      # kana from the Japanese font
            for cp in (0xFF71, 0x4E31, 0x61, 0x6D, 0x3042, 0x300C):
                self.assertGreater(f['glyf'][cm[cp]].numberOfContours, 0)
            # the wide 'm' was narrowed into its half cell, and nothing sticks out of its cell
            for cp, cell in ((0x6D, 500), (0xFF71, 500), (0x4E31, 1000), (0x61, 500)):
                g = f['glyf'][cm[cp]]
                self.assertGreaterEqual(g.xMin, 0, hex(cp))
                self.assertLessEqual(g.xMax, cell, hex(cp))
            self.assertLessEqual(f['glyf'][cm[0xFF71]].yMax, 750)     # the tall 'ế' was shrunk to fit above the baseline
            self.assertEqual(missing, [])
            # a Japanese glyph moves down so its em box (-120..880) fits the cell (-250..750)
            self.assertEqual(f['glyf'][cm[0x3042]].yMin, -100 - 130)

    def test_min_gap_widens_the_letters_whose_ink_would_touch_the_next_one(self):
        import json
        from fontTools.ttLib import TTFont
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            # l: advance 300, ink 20..280 (right bearing 20); m: 800, ink 50..750 (bearing 50); '.': not a letter;
            # ế (stand-in ｱ): 500, ink 30..480 (bearing 20)
            tiny_font(latin, 1000, {0x20: (250, (0, 0, 1, 1)), 0x6C: (300, (20, 0, 280, 700)), 0x6D: (800, (50, 0, 750, 500)),
                                    0x2E: (250, (80, 0, 170, 90)), 0x1EBF: (500, (30, 0, 480, 600))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850))})

            def build(**kw):
                a = self.args(tmp, latin, jp, {'ế': 'ｱ'}, scale=1.0, proportional=True, **kw)
                buildfont.build(a)
                with open(a.widths, encoding='utf-8') as fh:
                    return json.load(fh)['single'], TTFont(a.out)
            plain, f0 = build()
            wide, f1 = build(min_gap=2.0)
            px = lambda units: int(round(units * 23 * 16 / 1000))                    # widths.json: 1/16 px at 23 px
            key = lambda cp: str(cp if cp < 0x80 else 0xB1)                    # widths.json is keyed by Shift-JIS code: ｱ = 0xB1
            for cp, units in ((0x6C, 300), (0x6D, 800), (0x2E, 250), (0xFF71, 500)):
                self.assertEqual(plain[key(cp)], px(units), hex(cp))
                self.assertEqual(f0['hmtx'][f0.getBestCmap()[cp]][0], units)
            # 2 px apart = 1 px of right bearing + pad + the 1 px a typical next letter has: pad = 1000/23 - bearing
            pad = 1000 / 23
            for cp, units in ((0x6C, 300 + int(round(pad - 20))), (0xFF71, 500 + int(round(pad - 20)))):
                self.assertEqual(wide[key(cp)], px(units), hex(cp))
                self.assertEqual(f1['hmtx'][f1.getBestCmap()[cp]][0], units)
            self.assertEqual(wide[str(0x6D)], plain[str(0x6D)])        # a letter with room enough is left alone
            self.assertEqual(wide[str(0x2E)], plain[str(0x2E)])        # and so is a mark that is not a letter
            self.assertEqual(wide[str(0x20)], plain[str(0x20)])
            # only the advance grows: the drawing stays where it was
            g0, g1 = f0['glyf'][f0.getBestCmap()[0x6C]], f1['glyf'][f1.getBestCmap()[0x6C]]
            self.assertEqual((g0.xMin, g0.xMax), (g1.xMin, g1.xMax))
            with self.assertRaises(SystemExit):                        # it widens an advance, so it needs --proportional
                buildfont.build(self.args(tmp, latin, jp, {}, min_gap=2.0))

    def test_hide_brackets_draw_the_corner_brackets_as_blank_full_cells(self):
        import json
        from fontTools.ttLib import TTFont
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            tiny_font(latin, 1000, {0x20: (250, (0, 0, 1, 1)), 0x22: (700, (50, 500, 450, 700)), 0x61: (500, (50, 0, 450, 400))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850)), 0x300C: (1000, (500, 300, 900, 850)),
                                 0x300D: (1000, (100, 300, 500, 850)), 0xFF08: (1000, (500, 300, 900, 850))})
            a = self.args(tmp, latin, jp, {}, hide_brackets=True, proportional=True,
                          widths=os.path.join(tmp, 'h.widths.json'), out=os.path.join(tmp, 'h.ttf'))
            buildfont.build(a)
            f = TTFont(a.out)
            cm, hm, gl = f.getBestCmap(), f['hmtx'], f['glyf']
            for cp in (0x300C, 0x300D):
                self.assertEqual(hm[cm[cp]][0], 1000)                        # the engine's full cell is kept
                self.assertEqual(gl[cm[cp]].numberOfContours, 0)             # and nothing is drawn in it
            with open(a.widths, encoding='utf-8') as fh:
                w = json.load(fh)
            self.assertNotIn(str(0x8175), w['double'])                       # no width: the engine's own step stays
            self.assertNotIn(str(0x8176), w['double'])
            self.assertGreater(gl[cm[0xFF08]].numberOfContours, 0)           # the thought brackets are still drawn
            with self.assertRaises(SystemExit):                              # two ways to draw the same character
                buildfont.main(['--map', a.map, '--latin', latin, '--japanese', jp, '--out', os.path.join(tmp, 'x.ttf'),
                                '--bracket-quotes', '--hide-brackets'])

    def test_bracket_quotes_draw_the_corner_brackets_as_hanging_double_quotes(self):
        import json
        from fontTools.ttLib import TTFont
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            # the quote: advance 700, ink 50..450 (side bearings 50 and 250), at 0.94 -> bearing 47
            tiny_font(latin, 1000, {0x20: (250, (0, 0, 1, 1)), 0x22: (700, (50, 500, 450, 700)), 0x61: (500, (50, 0, 450, 400))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850)), 0x300C: (1000, (500, 300, 900, 850)),
                                 0x300D: (1000, (100, 300, 500, 850))})
            a0 = self.args(tmp, latin, jp, {})
            buildfont.build(a0)
            with TTFont(a0.out) as plain:
                self.assertEqual(plain['glyf']['uni300C'].xMax, 900)         # without the option: the Japanese glyph
            a = self.args(tmp, latin, jp, {}, bracket_quotes=True, proportional=True,
                          widths=os.path.join(tmp, 'q.widths.json'), out=os.path.join(tmp, 'q.ttf'))
            buildfont.build(a)
            f = TTFont(a.out)
            cm, hm, gl = f.getBestCmap(), f['hmtx'], f['glyf']
            o, c = gl[cm[0x300C]], gl[cm[0x300D]]
            self.assertEqual((hm[cm[0x300C]][0], hm[cm[0x300D]][0]), (1000, 1000))     # the engine's full cell is kept
            self.assertGreater(o.numberOfContours, 0)
            self.assertGreater(c.numberOfContours, 0)
            self.assertEqual(o.xMax, 1000 - 47)                              # opening quote flush right
            self.assertEqual(c.xMin, 47)                                     # closing quote flush left
            self.assertEqual(o.xMax - o.xMin, c.xMax - c.xMin)               # the same quote
            self.assertLessEqual(o.xMax - o.xMin, 400)                       # not the wide Japanese bracket
            with open(a.widths, encoding='utf-8') as fh:
                w = json.load(fh)
            self.assertNotIn(str(0x8175), w['double'])                     # no width: the exe patch leaves 「 」 alone
            self.assertNotIn(str(0x8176), w['double'])

    def test_latin_ellipsis_sits_on_the_baseline_and_gets_its_own_width(self):
        import json
        from fontTools.ttLib import TTFont
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            # Latin ellipsis: advance 600, three dots 50..550 on the baseline; Japanese one: mid-height, full cell
            tiny_font(latin, 1000, {0x20: (250, (0, 0, 1, 1)), 0x2026: (600, (50, 0, 550, 100))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850)), 0x2026: (1000, (100, 300, 900, 450))})
            # without the option nothing asks for U+2026 here, so the font does not carry it
            a0 = self.args(tmp, latin, jp, {})
            buildfont.build(a0)
            with TTFont(a0.out) as plain:
                self.assertNotIn(0x2026, plain.getBestCmap())
            # proportional: its own shape and advance (0.94 * 600 = 564), and the width the exe patch needs
            a = self.args(tmp, latin, jp, {}, latin_ellipsis=True, proportional=True,
                          widths=os.path.join(tmp, 'p.widths.json'), out=os.path.join(tmp, 'p.ttf'))
            buildfont.build(a)
            with TTFont(a.out) as f:
                cm, g = f.getBestCmap(), f['glyf']
                gl = g[cm[0x2026]]
                self.assertEqual(f['hmtx'][cm[0x2026]][0], 564)
                self.assertEqual((gl.yMin, gl.xMin, gl.xMax), (0, 47, 517))     # on the baseline, not mid-height
            with open(a.widths, encoding='utf-8') as fh:
                w = json.load(fh)
            self.assertEqual(w['double'][str(0x8163)], 208)                  # round(564 * 23 * 16 / 1000)
            # fixed cell: a full cell, dots flush left with their own bearing
            b = self.args(tmp, latin, jp, {}, latin_ellipsis=True, out=os.path.join(tmp, 'f.ttf'))
            buildfont.build(b)
            with TTFont(b.out) as f:
                cm = f.getBestCmap()
                self.assertEqual(f['hmtx'][cm[0x2026]][0], 1000)
                self.assertEqual((f['glyf'][cm[0x2026]].xMin, f['glyf'][cm[0x2026]].yMin), (47, 0))

    def test_latin_ellipsis_needs_an_ellipsis_in_the_latin_font(self):
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            tiny_font(latin, 1000, {0x61: (500, (50, 0, 450, 400))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850))})
            with self.assertRaises(SystemExit):
                buildfont.build(self.args(tmp, latin, jp, {}, latin_ellipsis=True))

    def test_latin_quotes_take_the_latin_shapes_and_their_own_widths(self):
        import json
        from fontTools.ttLib import TTFont
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            # Latin curly quotes: narrow, advance 350 (single) and 450 (double); the Japanese ones fill most of a cell
            tiny_font(latin, 1000, {0x20: (250, (0, 0, 1, 1)),
                                    0x2018: (350, (50, 500, 300, 700)), 0x2019: (350, (50, 500, 300, 700)),
                                    0x201C: (450, (50, 500, 400, 700)), 0x201D: (450, (50, 500, 400, 700))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850)), 0x201C: (1000, (100, 300, 900, 850)),
                                 0x201D: (1000, (100, 300, 900, 850)), 0x2018: (1000, (100, 300, 900, 850)),
                                 0x2019: (1000, (100, 300, 900, 850))})
            # without the option nothing asks for them here, so the font does not carry them
            a0 = self.args(tmp, latin, jp, {})
            buildfont.build(a0)
            with TTFont(a0.out) as plain:
                self.assertNotIn(0x201C, plain.getBestCmap())
            a = self.args(tmp, latin, jp, {}, latin_quotes=True, proportional=True,
                          widths=os.path.join(tmp, 'q.widths.json'), out=os.path.join(tmp, 'q.ttf'))
            buildfont.build(a)
            with TTFont(a.out) as f:
                cm, hm, gl = f.getBestCmap(), f['hmtx'], f['glyf']
                self.assertEqual((hm[cm[0x201C]][0], hm[cm[0x2018]][0]), (423, 329))     # 0.94 * the Latin advance
                self.assertEqual((gl[cm[0x201C]].xMin, gl[cm[0x201C]].xMax), (47, 376))  # the Latin quote, not the wide one
            with open(a.widths, encoding='utf-8') as fh:
                w = json.load(fh)
            for cp, width in ((0x8165, 121), (0x8166, 121), (0x8167, 156), (0x8168, 156)):    # px/16 at the 23 px cell
                self.assertEqual(w['double'][str(cp)], width, hex(cp))
            # fixed cell: a full cell, an opening quote flush right and a closing one flush left, with their own bearing
            b = self.args(tmp, latin, jp, {}, latin_quotes=True, out=os.path.join(tmp, 'f.ttf'))
            buildfont.build(b)
            with TTFont(b.out) as f:
                cm, hm, gl = f.getBestCmap(), f['hmtx'], f['glyf']
                self.assertEqual([hm[cm[c]][0] for c in (0x2018, 0x2019, 0x201C, 0x201D)], [1000] * 4)
                self.assertEqual(gl[cm[0x201C]].xMax, 1000 - 47)
                self.assertEqual(gl[cm[0x201D]].xMin, 47)

    def test_latin_quotes_need_the_quotes_in_the_latin_font(self):
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            tiny_font(latin, 1000, {0x61: (500, (50, 0, 450, 400))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850))})
            with self.assertRaises(SystemExit):
                buildfont.build(self.args(tmp, latin, jp, {}, latin_quotes=True))

    def test_latin_marks_draw_the_full_width_exclamation_and_question_mark_like_the_latin_ones(self):
        import json
        from fontTools.ttLib import TTFont
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            # Latin ! and ?: narrow, advance 300 and 450; the Japanese ones fill a whole cell
            tiny_font(latin, 1000, {0x20: (250, (0, 0, 1, 1)), 0x21: (300, (80, 0, 220, 700)),
                                    0x3F: (450, (50, 0, 400, 700))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850)), 0xFF01: (1000, (400, 0, 600, 800)),
                                 0xFF1F: (1000, (200, 0, 800, 800))})
            a = self.args(tmp, latin, jp, {}, latin_marks=True, proportional=True,
                          widths=os.path.join(tmp, 'm.widths.json'), out=os.path.join(tmp, 'm.ttf'))
            buildfont.build(a)
            with TTFont(a.out) as f:
                cm, hm, gl = f.getBestCmap(), f['hmtx'], f['glyf']
                self.assertEqual((hm[cm[0xFF01]][0], hm[cm[0xFF1F]][0]), (282, 423))      # 0.94 * the Latin advance
                self.assertEqual((gl[cm[0xFF01]].xMin, gl[cm[0xFF01]].xMax), (75, 207))   # the Latin !, not the wide one
            with open(a.widths, encoding='utf-8') as fh:
                w = json.load(fh)
            self.assertEqual((w['double'][str(0x8149)], w['double'][str(0x8148)]), (104, 156))   # px/16 at the 23 px cell
            # without the option the Japanese glyph stays (and no width is listed)
            b = self.args(tmp, latin, jp, {}, proportional=True, widths=os.path.join(tmp, 'n.widths.json'),
                          out=os.path.join(tmp, 'n.ttf'))
            buildfont.build(b)
            with open(b.widths, encoding='utf-8') as fh:
                self.assertNotIn(str(0x8149), json.load(fh)['double'])
            # fixed cell: a full cell with the mark in the middle
            c = self.args(tmp, latin, jp, {}, latin_marks=True, out=os.path.join(tmp, 'f.ttf'))
            buildfont.build(c)
            with TTFont(c.out) as f:
                cm, hm, gl = f.getBestCmap(), f['hmtx'], f['glyf']
                self.assertEqual(hm[cm[0xFF01]][0], 1000)
                self.assertLessEqual(abs((gl[cm[0xFF01]].xMin + gl[cm[0xFF01]].xMax) / 2 - 500), 1)

    def test_latin_marks_need_the_marks_in_the_latin_font(self):
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            tiny_font(latin, 1000, {0x61: (500, (50, 0, 450, 400))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850))})
            with self.assertRaises(SystemExit):
                buildfont.build(self.args(tmp, latin, jp, {}, latin_marks=True))

    def latin_symbols_fonts(self, tmp):
        latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
        lat = {0x20: (250, (0, 0, 1, 1)), 0x28: (300, (80, -150, 230, 700)), 0x29: (300, (70, -150, 220, 700)),
               0x2014: (600, (30, 250, 570, 290)), 0xB7: (250, (80, 250, 170, 340)), 0xAB: (500, (40, 100, 460, 500)),
               0xBB: (500, (40, 100, 460, 500)), 0x26: (700, (40, 0, 660, 700))}
        lat.update({0x30 + i: (500, (40, 0, 460, 700)) for i in range(10)})
        full = (50, -100, 950, 850)
        jps = {0x3042: (1000, full), 0xFF08: (1000, (600, -100, 900, 850)), 0xFF09: (1000, (100, -100, 400, 850)),
               0x2015: (1000, (0, 300, 1000, 340)), 0x30FB: (1000, (450, 300, 550, 400)), 0x226A: (1000, full),
               0x226B: (1000, full), 0xFF06: (1000, full)}
        jps.update({0xFF10 + i: (1000, full) for i in range(10)})
        tiny_font(latin, 1000, lat)
        tiny_font(jp, 1000, jps)
        return latin, jp

    def test_latin_symbols_draw_the_thought_brackets_in_their_full_cells_and_the_rest_with_their_own_widths(self):
        import json
        from fontTools.ttLib import TTFont
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = self.latin_symbols_fonts(tmp)
            a = self.args(tmp, latin, jp, {}, latin_symbols=True, proportional=True,
                          widths=os.path.join(tmp, 's.widths.json'), out=os.path.join(tmp, 's.ttf'))
            buildfont.build(a)
            with TTFont(a.out) as f:
                cm, hm, gl = f.getBestCmap(), f['hmtx'], f['glyf']
                # （ ）: a full cell like 「 」, the opening one flush right and the closing one flush left, with the
                # Latin shapes (0.94 * 80 .. 230 is 75 .. 216; the side bearing it keeps is 66)
                self.assertEqual((hm[cm[0xFF08]][0], hm[cm[0xFF09]][0]), (1000, 1000))
                self.assertAlmostEqual(gl[cm[0xFF08]].xMax, 934, delta=1)
                self.assertAlmostEqual(gl[cm[0xFF09]].xMin, 66, delta=1)
                self.assertEqual(gl[cm[0xFF08]].yMin, round(-150 * 0.94))        # the Latin bracket, not the Japanese one
                # the dash, the digits ... : the Latin advance times 0.94
                self.assertEqual((hm[cm[0x2015]][0], hm[cm[0xFF11]][0], hm[cm[0x30FB]][0]), (564, 470, 235))
                # the dash runs edge to edge of its advance, so two of them (――) meet; the other glyphs keep their bearings
                self.assertEqual((gl[cm[0x2015]].xMin, gl[cm[0x2015]].xMax), (0, 564))
                self.assertGreater(gl[cm[0xFF11]].xMin, 0)
            with open(a.widths, encoding='utf-8') as fh:
                w = json.load(fh)['double']
            self.assertEqual(w[str(0x815C)], 208)                      # ― : 564 / 1000 of the 23 px cell, in 1/16 px
            self.assertEqual(w[str(0x8250)], 173)                      # １
            for cp in (0x30FB, 0x226A, 0x226B, 0xFF06, 0xFF10):        # ・ ≪ ≫ ＆ ０
                self.assertIn(str(int.from_bytes(chr(cp).encode('cp932'), 'big')), w)
            # the brackets keep the engine's own full-cell step, so they have no width
            self.assertNotIn(str(0x8169), w)
            self.assertNotIn(str(0x816A), w)
            # without the option the Japanese glyphs stay and no width is listed
            b = self.args(tmp, latin, jp, {}, proportional=True, widths=os.path.join(tmp, 'n.widths.json'),
                          out=os.path.join(tmp, 'n.ttf'))
            buildfont.build(b)
            with open(b.widths, encoding='utf-8') as fh:
                w = json.load(fh)['double']
            self.assertFalse({str(0x815C), str(0x8250), str(0x8145)} & set(w))
            with TTFont(b.out) as f:
                self.assertEqual(f['hmtx'][f.getBestCmap()[0x30FB]][0], 1000)
            # fixed cell: everything is a full cell
            c = self.args(tmp, latin, jp, {}, latin_symbols=True, out=os.path.join(tmp, 'f.ttf'))
            buildfont.build(c)
            with TTFont(c.out) as f:
                cm, hm = f.getBestCmap(), f['hmtx']
                self.assertEqual({hm[cm[cp]][0] for cp in (0xFF08, 0xFF09, 0x2015, 0xFF11)}, {1000})

    def test_latin_symbols_need_their_glyphs_in_the_latin_font(self):
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            tiny_font(latin, 1000, {0x61: (500, (50, 0, 450, 400)), 0x28: (300, (80, -150, 230, 700)),
                                    0x29: (300, (70, -150, 220, 700))})           # no dash, digits ...
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850))})
            with self.assertRaises(SystemExit):
                buildfont.build(self.args(tmp, latin, jp, {}, latin_symbols=True))

    def test_choice_marker_is_a_blank_glyph_with_a_tiny_width_named_in_the_widths_file(self):
        import json
        from fontTools.ttLib import TTFont
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            tiny_font(latin, 1000, {0x20: (250, (0, 0, 1, 1)), 0x61: (500, (50, 0, 450, 400))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850))})
            a = self.args(tmp, latin, jp, {}, proportional=True, choice_marker='侶')
            buildfont.build(a)
            with TTFont(a.out) as f:
                self.assertEqual(f['glyf'][f.getBestCmap()[0x4FB6]].numberOfContours, 0)       # no ink
            with open(a.widths, encoding='utf-8') as fh:
                w = json.load(fh)
            code = '侶'.encode('cp932')
            code = code[0] << 8 | code[1]
            self.assertEqual(w['marker'], code)
            self.assertEqual(w['double'][str(code)], 1)                                         # a sixteenth of a pixel
            self.assertIn(code, w['blank'])

    def test_choice_marker_must_be_an_unused_kanji_and_needs_proportional_widths(self):
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            tiny_font(latin, 1000, {0x20: (250, (0, 0, 1, 1)), 0x61: (500, (50, 0, 450, 400)), 0x1EBF: (500, (50, 0, 450, 400))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850))})
            with self.assertRaises(SystemExit):                    # no widths file without --proportional
                buildfont.build(self.args(tmp, latin, jp, {}, choice_marker='侶'))
            for bad in ('a', 'あ', 'ab'):                      # a letter, a kana, two characters
                with self.assertRaises(SystemExit):
                    buildfont.build(self.args(tmp, latin, jp, {}, proportional=True, choice_marker=bad))
            with self.assertRaises(SystemExit):                    # already a stand-in
                buildfont.build(self.args(tmp, latin, jp, {'ế': '侶'}, proportional=True, choice_marker='侶'))

    def test_bracket_quotes_needs_a_quote_in_the_latin_font(self):
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            tiny_font(latin, 1000, {0x61: (500, (50, 0, 450, 400))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850))})
            with self.assertRaises(SystemExit):
                buildfont.build(self.args(tmp, latin, jp, {}, bracket_quotes=True))

    def test_build_font_refuses_a_stand_in_for_a_letter_the_latin_font_lacks(self):
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            tiny_font(latin, 1000, {0x61: (500, (0, 0, 400, 400))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850))})
            with self.assertRaises(SystemExit):
                buildfont.build(self.args(tmp, latin, jp, {'ế': 'ｱ'}))

    def test_proportional_font_keeps_natural_widths_and_writes_them_for_the_exe_patch(self):
        import json
        from fontTools.ttLib import TTFont
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            tiny_font(latin, 1000, {0x20: (250, (0, 0, 1, 1)), 0x61: (500, (50, 0, 450, 400)),
                                    0x6D: (800, (50, 0, 750, 400)), 0x1EBF: (500, (50, 0, 450, 600))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850))})
            a = self.args(tmp, latin, jp, {'ế': 'ｱ', ' ': 'ｲ'}, proportional=True, scale=1.0)
            font, stand, notes, missing = buildfont.build(a)
            f = TTFont(a.out)
            cm, hm = f.getBestCmap(), f['hmtx']
            # no cell: every Latin letter keeps its own advance, the stand-ins take the advance of the letter they stand for
            self.assertEqual([hm[cm[c]][0] for c in (0x20, 0x61, 0x6D, 0xFF71, 0xFF72)], [250, 500, 800, 500, 250])
            self.assertEqual(hm[cm[0x3042]][0], 1000)                  # kana stay a whole cell
            with open(a.widths, encoding='utf-8') as fh:
                w = json.load(fh)
            # pixels/16 at the 23 px reference size, keyed by the Shift-JIS code the game stores
            self.assertEqual((w['ref'], w['unit']), (23, 16))
            self.assertEqual(w['single'], {'32': 92, '97': 184, '109': 294, '177': 184, '178': 92})
            self.assertEqual(sorted(w['blank']), [32, 178])             # the space and its stand-in have no ink

    def test_the_fixed_cell_build_writes_no_widths(self):
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            tiny_font(latin, 1000, {0x61: (500, (50, 0, 450, 400))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850))})
            a = self.args(tmp, latin, jp, {})
            buildfont.build(a)
            self.assertFalse(os.path.exists(a.widths))


def widths_json(path, single, double=None, blank=(), ref=23, marker=None):
    import json
    data = {'ref': ref, 'unit': 16, 'font': 'T', 'single': {str(k): v for k, v in single.items()},
            'double': {str(k): v for k, v in (double or {}).items()}, 'blank': list(blank)}
    if marker is not None:
        data['marker'] = marker
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f)


class NameGlueTests(unittest.TestCase):
    def glue(self, text):
        return applysheet.GLUED_NAMES.sub(lambda m: m.group(1) + '~', text)

    def test_two_names_the_game_fills_in_get_a_space_between_them(self):
        # Japanese writes family name + given name together (\\TXSG(101)\\TXSG(102)); Latin script needs a space
        self.assertEqual(self.glue('Tôi tên là \\TXSG(101)\\TXSG(102). Cảm ơn'), 'Tôi tên là \\TXSG(101)~\\TXSG(102). Cảm ơn')
        self.assertEqual(self.glue('\\TXSG(101)\\TXSG(102)\\TXSG(103)'), '\\TXSG(101)~\\TXSG(102)~\\TXSG(103)')

    def test_a_name_next_to_anything_else_is_left_alone(self):
        for s in ('\\TXSG(101)', '\\TXSG(101) \\TXSG(102)', '\\TXSG(101)-san', '\\TXSG(101).', 'a\\TXSG(101)b', '\\r\\TXSG(101)'):
            self.assertEqual(self.glue(s), s)


class RubyTests(unittest.TestCase):
    """The engine reads ≪base／reading≫ as furigana and stops with a ruby error when the ／ is missing - which is what
    a translator's ASCII / turns into (it gets a stand-in letter), so the markup must not reach the script."""

    def test_the_reading_is_dropped_and_the_base_text_stays(self):
        self.assertEqual(applysheet.flatten_ruby('Đó là ≪lý do/lý do≫ người ta bảo'), ('Đó là lý do người ta bảo', 1))
        self.assertEqual(applysheet.flatten_ruby('これが≪所以／ゆえん≫だな'), ('これが所以だな', 1))
        self.assertEqual(applysheet.flatten_ruby('≪a/b≫ và ≪c／d≫'), ('a và c', 2))

    def test_a_pair_without_a_separator_loses_only_its_brackets(self):
        self.assertEqual(applysheet.flatten_ruby('một ≪lý do≫ nào đó'), ('một lý do nào đó', 1))

    def test_text_without_ruby_is_left_alone(self):
        for s in ('Xin chào', '«Pháp sư»', 'a / b', ''):
            self.assertEqual(applysheet.flatten_ruby(s), (s, 0))

    def test_a_bracket_without_its_partner_is_still_found_afterwards(self):
        text, n = applysheet.flatten_ruby('một ≪lý do nào đó')
        self.assertEqual(n, 0)
        self.assertTrue(applysheet.RUBY_BRACKET.search(text))
        self.assertFalse(applysheet.RUBY_BRACKET.search(applysheet.flatten_ruby('≪a/b≫')[0]))


class LineWrapTests(unittest.TestCase):
    SPACE ='ｱ'                                  # the stand-in the game stores a space as (cp932 0xB1)

    MARK = bytes([0x98, 0xD2]).decode('cp932')    # the blank double-byte marker (cp932 0x98D2)

    def wrapper(self, marker=False, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, 'w.json')
            # every letter 10 px wide, the space 5 px; a full-width character is 23 px on the grid and 20 px drawn
            single = {c: 160 for c in list(range(0x41, 0x5B)) + list(range(0x61, 0x7B))}
            single[0xB1] = 80
            if marker:
                widths_json(p, single, {0x82A0: 320, 0x98D2: 1}, blank=[0xB1, 0x98D2], marker=0x98D2)
            else:
                widths_json(p, single, {0x82A0: 320}, blank=[0xB1])
            return linewrap.Wrapper(p, self.SPACE, **kw)

    def lines(self, text):
        return text.split('\\r')

    def test_a_short_line_is_left_alone(self):
        w = self.wrapper()
        s = 'Hello' + self.SPACE + 'world'
        self.assertEqual(w.wrap(s), s)
        self.assertEqual(w.breaks, 0)

    def test_the_break_goes_before_the_space_that_ends_a_line_and_the_next_word_keeps_a_joiner(self):
        w = self.wrapper(grid_px=120, prop_px=100)
        text = self.SPACE.join(['abcd'] * 5)          # each word 40 px drawn (44 on the grid), a space 5 px (11 on the grid)
        out = w.wrap(text)
        self.assertEqual(out, 'abcd' + self.SPACE + 'abcd' + '\\r' + self.SPACE + 'abcd' + self.SPACE + 'abcd' + '\\r' + self.SPACE + 'abcd')
        self.assertEqual(w.breaks, 2)
        # every line fits the limit it was cut for (the joiner after \r takes no room: exepatch.py)
        for line in self.lines(out):
            self.assertLessEqual(sum(w.char(c)[1] for c in line), 100, line)

    def test_the_grid_limit_counts_eleven_pixels_for_a_space_even_when_it_is_drawn_narrower(self):
        w = self.wrapper(grid_px=100, prop_px=1000)
        # 4 + 4 letters + a space is 44 + 11 + 44 = 99 on the grid: fits; one more letter does not
        self.assertEqual(w.wrap('abcd' + self.SPACE + 'abcd'), 'abcd' + self.SPACE + 'abcd')
        self.assertIn('\\r', w.wrap('abcd' + self.SPACE + 'abcde'))

    def test_indent_a_hard_break_and_a_filled_in_name(self):
        w = self.wrapper(grid_px=100, prop_px=100)
        s = 'abcd' + self.SPACE + 'abcd'
        self.assertIn('\\r', w.wrap(s, indent=30))                # 85 px of text no longer fits in 70
        hard = 'abcd\\r' + self.SPACE + 'abcd'
        self.assertEqual(w.wrap(hard), hard)                      # a break the translator wrote stays; both halves fit
        w = self.wrapper(grid_px=100, prop_px=100, unknown_px=88)
        out = w.wrap('ab' + self.SPACE + '\\TXSG(101)' + self.SPACE + 'ab')
        self.assertIn('\\r', out)                                 # a name is counted as 88 px
        self.assertIn('\\TXSG(101)', out)

    def test_a_word_that_does_not_start_with_a_letter_needs_no_joiner(self):
        w = self.wrapper(grid_px=60, prop_px=60)
        # the engine reads a macro name up to the first character that is not a letter or '.': '(' ends it by itself
        self.assertEqual(w.wrap('abcd' + self.SPACE + '(abc)'), 'abcd\\r(abc)')
        self.assertEqual(w.wrap('abcd' + self.SPACE + 'abc.'), 'abcd\\r' + self.SPACE + 'abc.')

    def test_a_quoted_line_continues_with_the_double_byte_blank_so_every_line_is_indented_the_same(self):
        # the engine indents a line by the width of the first character of the line before it: after a break
        # a quoted line starts with the full-width blank, whether or not the word starts with a letter
        w = self.wrapper(marker=True, grid_px=130, prop_px=100)
        mk = self.MARK
        out = w.wrap(self.SPACE.join(['abcd'] * 5), 0, 0, True)
        lines = self.lines(out)
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0], 'abcd' + self.SPACE + 'abcd')
        for line in lines[1:]:
            self.assertTrue(line.startswith(mk), line)
            self.assertFalse(line.startswith(mk + self.SPACE), line)
        w = self.wrapper(marker=True, grid_px=60, prop_px=60)
        out = w.wrap('abcd' + self.SPACE + '(abc)', 0, 0, True)           # a word that needs no joiner gets it too
        self.assertEqual(out, 'abcd' + '\\r' + mk + '(abc)')

    def test_the_blank_at_the_start_of_a_line_takes_23_grid_px(self):
        w = self.wrapper(marker=True, grid_px=100, prop_px=1000)
        # line 2 = the blank (23 on the grid) + abcd (44) = 67; adding ' abcd' (11 + 44) would make 122 > 100
        out = w.wrap(self.SPACE.join(['abcdefgh', 'abcd', 'abcd']), 0, 0, True)
        lines = self.lines(out)
        self.assertEqual(lines[1], self.MARK + 'abcd')
        self.assertEqual(lines[2], self.MARK + 'abcd')
        for line in lines[1:]:
            self.assertLessEqual(sum(w.char(c)[0] for c in line), 100, line)

    def test_a_break_the_translator_typed_in_a_quoted_line_gets_the_blank_in_place_of_spaces(self):
        w = self.wrapper(marker=True, grid_px=1000, prop_px=1000)
        mk = self.MARK
        out = w.wrap('abcd' + '\\r' + self.SPACE + self.SPACE + 'efgh', 0, 0, True)
        self.assertEqual(out, 'abcd' + '\\r' + mk + 'efgh')
        out = w.wrap('abcd' + '\\r' + mk + 'efgh', 0, 0, True)                  # already there: not doubled
        self.assertEqual(out, 'abcd' + '\\r' + mk + 'efgh')
        # without the flag (narration), or without a marker in the widths file, the old behaviour
        self.assertEqual(w.wrap('abcd' + self.SPACE + 'abcd'), 'abcd' + self.SPACE + 'abcd')
        w2 = self.wrapper(grid_px=60, prop_px=60)
        self.assertEqual(w2.wrap('abcd' + self.SPACE + 'abcd', 0, 0, True), 'abcd\\r' + self.SPACE + 'abcd')

    def test_typed_breaks_are_dropped_when_the_text_would_take_more_rows_than_the_game_shows(self):
        w = self.wrapper(grid_px=120, prop_px=100)                # two 4-letter words fit on a row
        sp = self.SPACE
        br = '\\r' + sp
        # four rows typed: the BackLog would cut the fourth off, so the words flow and a row ends at the frame
        out = w.wrap(br.join(['abcd'] * 4))
        self.assertEqual(out, 'abcd' + sp + 'abcd' + '\\r' + sp + 'abcd' + sp + 'abcd')
        self.assertEqual((w.flattened, w.overlong, w.breaks), (1, 0, 1))
        # three rows typed: that is what the game shows, so the translator's breaks stay
        three = br.join(['abcd'] * 3)
        self.assertEqual(w.wrap(three), three)
        self.assertEqual((w.flattened, w.overlong), (1, 0))
        # four full rows: flowing them would still take four, so the typed breaks are kept and the text is reported
        full = br.join(['abcd' + sp + 'abcd'] * 4)
        self.assertEqual(w.wrap(full), full)
        self.assertEqual((w.flattened, w.overlong), (1, 1))
        # no limit: nothing is dropped
        w0 = self.wrapper(grid_px=120, prop_px=100, max_lines=0)
        self.assertEqual(w0.wrap(br.join(['abcd'] * 4)), br.join(['abcd'] * 4))

    def test_dropping_typed_breaks_in_a_quoted_text_goes_on_with_the_blank_marker(self):
        w = self.wrapper(marker=True, grid_px=130, prop_px=100)
        mk, sp = self.MARK, self.SPACE
        typed = ('\\r' + mk).join(['abcd'] * 4)                    # what applysheet.py hands over for a quoted text
        out = w.wrap(typed, 0, 0, True)
        self.assertEqual(out, 'abcd' + sp + 'abcd' + '\\r' + mk + 'abcd' + sp + 'abcd')
        self.assertEqual(w.flattened, 1)
        # a break at the very start or end of a text is dropped without leaving a space
        self.assertEqual(w.unbreak('\\r' + mk + 'abcd' + '\\r' + mk + 'abcd' + '\\r'), 'abcd' + sp + 'abcd')

    def test_a_typed_break_after_a_stretch_that_already_wraps_is_dropped_so_no_short_row_is_left(self):
        w = self.wrapper(grid_px=120, prop_px=100, max_lines=0)       # two 4-letter words fit on a row
        sp = self.SPACE
        br = '\\r' + sp
        three = sp.join(['abcd'] * 3)                                   # takes two rows by itself
        # the typed break comes after a stretch of two rows: without flow() it would leave "abcd" alone on a row
        out = w.wrap(three + br + 'abcd')
        self.assertEqual(out, 'abcd' + sp + 'abcd' + '\\r' + sp + 'abcd' + sp + 'abcd')
        self.assertEqual((w.reflowed, w.breaks), (1, 1))
        # after a stretch of one row the break is the translator's own row and stays
        kept = sp.join(['abcd'] * 2) + br + 'abcd'
        self.assertEqual(w.wrap(kept), kept)
        self.assertEqual(w.reflowed, 1)
        # a chain: the merged stretch still takes two rows, so the next typed break goes too
        out = w.wrap(three + br + 'abcd' + br + 'abcd')
        self.assertEqual(out, 'abcd' + sp + 'abcd' + '\\r' + sp + 'abcd' + sp + 'abcd' + '\\r' + sp + 'abcd')
        self.assertEqual(w.reflowed, 2)                                 # texts, not breaks
        # a break at the very start of a text has nothing before it: it stays
        self.assertEqual(w.wrap(br + 'abcd'), br + 'abcd')

    def test_a_typed_break_in_a_quoted_text_is_dropped_the_same_way_and_the_blank_marker_goes_with_it(self):
        w = self.wrapper(marker=True, grid_px=130, prop_px=100, max_lines=0)
        mk, sp = self.MARK, self.SPACE
        typed = sp.join(['abcd'] * 3) + '\\r' + mk + 'abcd'
        out = w.wrap(typed, 0, 0, True)
        self.assertEqual(out, 'abcd' + sp + 'abcd' + '\\r' + mk + 'abcd' + sp + 'abcd')
        self.assertEqual(w.reflowed, 1)
        # a one-row stretch before the break keeps it, with the marker that starts the next row
        kept = 'abcd' + '\\r' + mk + 'abcd'
        self.assertEqual(w.wrap(kept, 0, 0, True), kept)
        self.assertEqual(w.reflowed, 1)

    # ---- a text that takes more rows than the game shows is cut into boxes (pages)
    def split_wrapper(self, **kw):
        kw.setdefault('grid_px', 140)                 # (a row that follows a break starts with a joiner, 11 px on the grid)
        kw.setdefault('prop_px', 100)                 # two 4-letter words fit on a row; a box holds three rows
        return self.wrapper(split=True, **kw)

    def sentence(self, n, end='.'):
        return self.SPACE.join(['abcd'] * n) + end        # n words, the last carrying the full stop

    def rows_of(self, w, box):
        return w.rows(box)

    def test_a_text_that_fits_stays_one_box_and_without_the_option_nothing_is_cut(self):
        w = self.split_wrapper()
        text = self.SPACE.join(['abcd'] * 6)                              # three rows: the most the game shows
        self.assertEqual(w.pages(text), [w.wrap(text)])
        self.assertEqual((w.paged, w.boxes_added), (0, 0))
        long = self.SPACE.join(['abcd'] * 8)                              # four rows
        off = self.wrapper(grid_px=120, prop_px=100)
        self.assertEqual(len(off.pages(long)), 1)                         # as before: one box, reported as overlong
        self.assertEqual(off.overlong, 1)

    def test_a_long_text_is_cut_where_a_sentence_ends_and_the_overflow_moves_on_to_the_next_box(self):
        w = self.split_wrapper()
        text = self.sentence(4) + self.SPACE + self.sentence(4)           # two rows + two rows
        boxes = w.pages(text)
        self.assertEqual(len(boxes), 2)
        self.assertTrue(all(w.rows(b) <= 3 for b in boxes), boxes)
        self.assertEqual([b.replace('\\r', '').replace(self.SPACE, '') for b in boxes], ['abcd' * 3 + 'abcd.'] * 2)
        self.assertEqual((w.paged, w.boxes_added, w.overlong), (1, 1, 0))
        # no space is left at the cut: the next box starts with its first word
        self.assertTrue(boxes[1].startswith('abcd'))

    def test_the_first_box_is_filled_as_far_as_it_goes_when_two_cuts_cost_the_same(self):
        w = self.split_wrapper()
        # sentences of 4, 2 and 4 words: 2 + 1 + 2 rows. Cut after the first: 2 | 3 rows, after the second: 3 | 2 rows
        text = self.SPACE.join([self.sentence(4), self.sentence(2), self.sentence(4)])
        boxes = w.pages(text)
        self.assertEqual([w.rows(b) for b in boxes], [3, 2])

    def test_a_sentence_end_wins_over_a_comma_and_a_comma_over_any_other_space(self):
        w = self.split_wrapper()
        comma = ','
        # one 8-word sentence with a comma after its 4th word: cut there
        text = self.SPACE.join(['abcd'] * 3) + self.SPACE + 'abcd' + comma + self.SPACE + self.SPACE.join(['abcd'] * 4)
        boxes = w.pages(text)
        self.assertEqual(len(boxes), 2)
        self.assertTrue(boxes[0].endswith('abcd' + comma), boxes)
        # no comma either: cut in the middle, not after one stray word
        plain = w.pages(self.SPACE.join(['abcd'] * 8))
        self.assertEqual([w.rows(b) for b in plain], [2, 2])

    def test_the_text_a_quote_leaves_open_is_closed_and_opened_again_in_the_next_box(self):
        w = self.split_wrapper()
        q = '\u201c' + self.SPACE.join(['abcd'] * 3) + '.' + self.SPACE + self.SPACE.join(['abcd'] * 4) + '.\u201d'
        a, b = w.pages(q.replace('\u201c', '\u201c', 1).replace('.\u201d', '.\u201d'))
        self.assertTrue(a.startswith('\u201c') and a.endswith('\u201d'), a)
        self.assertTrue(b.startswith('\u201c') and b.endswith('\u201d'), b)
        self.assertEqual(sum(x.count('\u201c') for x in (a, b)), sum(x.count('\u201d') for x in (a, b)))

    def test_typed_breaks_are_dropped_in_a_text_that_is_cut_and_a_quoted_text_goes_on_with_the_blank_marker(self):
        w = self.split_wrapper(marker=True, grid_px=130)
        mk, sp = self.MARK, self.SPACE
        typed = ('\\r' + mk).join([self.sentence(2)] * 4)                 # four typed rows
        boxes = w.pages(typed, 0, 0, True)
        self.assertEqual(len(boxes), 2)
        self.assertTrue(all(w.rows(b) <= 3 for b in boxes), boxes)
        for b in boxes:
            self.assertFalse(b.startswith(mk) or b.startswith(sp), b)         # a box starts with a word

    def test_a_very_long_text_takes_as_many_boxes_as_it_needs_up_to_four(self):
        w = self.split_wrapper()
        boxes = w.pages(self.SPACE.join([self.sentence(4)] * 5))          # ten rows
        self.assertEqual(len(boxes), 4)
        self.assertTrue(all(w.rows(b) <= 3 for b in boxes), boxes)
        self.assertEqual(w.boxes_added, 3)
        # sixteen rows: more than four boxes could hold, so it stays one box and is reported as overlong
        boxes = w.pages(self.SPACE.join([self.sentence(4)] * 8))
        self.assertEqual((len(boxes), w.overlong, w.paged), (1, 1, 1))


def fake_exe(enum_calls=2, overlay=b'', imports=('LoadLibraryA', 'GetProcAddress', 'EnumFontFamiliesExA'), hooks=True):
    """A 32-bit PE with the two hook sites at the addresses exepatch.py looks for, an import table, and
    `enum_calls` calls to EnumFontFamiliesExA. Returns (bytes, import slot addresses by name, call sites)."""
    base, text_va, text_size, idata_va = 0x400000, 0x1000, 0x30000, 0x31000
    raw_text, raw_idata = 0x400, 0x400 + text_size
    img = bytearray(raw_idata + 0x1000)
    img[:2] = b'MZ'
    struct.pack_into('<I', img, 0x3C, 0x80)
    pe = 0x80
    img[pe:pe + 4] = b'PE\0\0'
    struct.pack_into('<HHIIIHH', img, pe + 4, 0x14C, 2, 0, 0, 0, 0xE0, 0x102)
    opt = pe + 24
    struct.pack_into('<H', img, opt, 0x10B)
    struct.pack_into('<I', img, opt + 28, base)
    struct.pack_into('<II', img, opt + 32, 0x1000, 0x200)
    struct.pack_into('<I', img, opt + 56, idata_va + 0x1000)      # SizeOfImage
    struct.pack_into('<I', img, opt + 60, 0x400)                  # SizeOfHeaders
    struct.pack_into('<II', img, opt + 96 + 8, idata_va, 0x100)   # import directory
    sec = opt + 0xE0
    img[sec:sec + 8] = b'.text'.ljust(8, b'\0')
    struct.pack_into('<IIII', img, sec + 8, text_size, text_va, text_size, raw_text)
    sec += 40
    img[sec:sec + 8] = b'.idata'.ljust(8, b'\0')
    struct.pack_into('<IIII', img, sec + 8, 0x1000, idata_va, 0x1000, raw_idata)
    # import table: one DLL; hint/name entries at +0x340
    d = raw_idata
    struct.pack_into('<IIIII', img, d, idata_va + 0x100, 0, 0, idata_va + 0x300, idata_va + 0x200)
    img[d + 0x300:d + 0x300 + 13] = b'KERNEL32.dll\0'
    slots, name_off = {}, 0x340
    for i, name in enumerate(imports):
        struct.pack_into('<I', img, d + 0x100 + 4 * i, idata_va + name_off)
        struct.pack_into('<I', img, d + 0x200 + 4 * i, idata_va + name_off)
        img[d + name_off + 2:d + name_off + 2 + len(name) + 1] = name.encode() + b'\0'
        slots[name] = base + idata_va + 0x200 + 4 * i
        name_off += 2 + len(name) + 1 + 1
    if hooks:
        for va, b in ((exepatch.HOOK1, exepatch.HOOK1_BYTES), (exepatch.HOOK2, exepatch.HOOK2_BYTES),
                      (exepatch.HOOK4, exepatch.HOOK4_BYTES)):
            o = raw_text + va - base - text_va
            img[o:o + len(b)] = b
    sites = []
    if 'EnumFontFamiliesExA' in slots:
        for i in range(enum_calls):
            va = base + text_va + 0x4000 + 0x1000 * i
            o = raw_text + va - base - text_va
            img[o:o + 6] = b'\xff\x15' + struct.pack('<I', slots['EnumFontFamiliesExA'])
            sites.append(va)
    return bytes(img) + overlay, slots, sites


class ExePatchTests(unittest.TestCase):
    def setUp(self):
        self.single = {0x61: 184, 0x6D: 294, 0xB1: 92 | 0x8000}
        self.double = {0x82A0: 368}

    def rel(self, data, site, kind):
        """The 32-bit target of the jump/call at `site` (kind: opcode byte), as a virtual address."""
        pe = exepatch.Pe(data)
        o = pe.off(site)
        self.assertEqual(data[o], kind, hex(site))
        return site + 5 + struct.unpack_from('<i', data, o + 1)[0]

    def test_the_assembler_encodes_the_instructions_the_hooks_replace(self):
        a = exepatch.Asm(0x1000)
        a.mov(exepatch.M(exepatch.ESP, disp=0x58), exepatch.EAX)
        a.mov(exepatch.EDX, exepatch.M(exepatch.ESP, disp=0x5C))
        self.assertEqual(bytes(a.b), exepatch.HOOK1_BYTES)
        a = exepatch.Asm(0x1000)
        a.add(exepatch.M(exepatch.ESP, disp=0x58), exepatch.EAX)
        a.movzx_b(exepatch.ESI, exepatch.M(exepatch.EBP, exepatch.EDI, 1))
        self.assertEqual(bytes(a.b), exepatch.HOOK2_BYTES)
        a = exepatch.Asm(0x1000)
        a.mov(exepatch.ECX, exepatch.at(0x5B8624))
        a.mov(exepatch.EAX, exepatch.M(index=exepatch.ECX, scale=4, disp=0x5B8604))
        a.xor(exepatch.EAX, exepatch.EAX)
        a.ret()
        self.assertEqual(bytes(a.b), bytes.fromhex('8b0d24865b00 8b048d04865b00 31c0 c3'))

    def test_labels_are_resolved_forwards_and_backwards(self):
        a = exepatch.Asm(0x1000)
        a.label('top')
        a.jmp('end')
        a.nop()
        a.label('end')
        a.jcc(exepatch.JE, 'top')
        a.ret()
        code = a.finish()
        self.assertEqual(code[:6], bytes.fromhex('e901000000 90'))                      # jmp +1 over the nop
        self.assertEqual(code[6:8], b'\x0f\x84')
        self.assertEqual(struct.unpack_from('<i', code, 8)[0], 0x1000 - (0x1000 + 12))   # je back to 'top'

    def test_widths_are_read_with_the_blank_flag_and_checked(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, 'w.json')
            widths_json(p, {97: 184, 177: 92}, {33440: 368}, blank=[177])
            single, double = exepatch.load_widths(p)
            self.assertEqual(single, {97: 184, 177: 92 | 0x8000})
            self.assertEqual(double, {33440: 368})
            widths_json(p, {97: 184}, ref=24)
            with self.assertRaises(exepatch.PatchError):
                exepatch.load_widths(p)
            widths_json(p, {97: 0x8000})
            with self.assertRaises(exepatch.PatchError):
                exepatch.load_widths(p)
            widths_json(p, {97: 184}, {0x1234: 200})
            with self.assertRaises(exepatch.PatchError):
                exepatch.load_widths(p)
            widths_json(p, {97: 184}, {0x8140 + i: 200 for i in range(exepatch.KTAB_MAX + 1)})
            with self.assertRaises(exepatch.PatchError):
                exepatch.load_widths(p)

    def test_patch_adds_a_section_and_hooks_the_two_sites(self):
        data, slots, sites = fake_exe()
        new, code, labels = exepatch.patch(data, self.single, self.double)
        pe = exepatch.Pe(new)
        self.assertEqual([s[0] for s in pe.secs], [b'.text', b'.idata', b'.vnfix'])
        name, va, vs, rp, rs = pe.secs[2]
        self.assertEqual(va, 0x32000)                                   # right after the last section
        self.assertEqual(pe.image_size, 0x33000)
        self.assertEqual(len(new), rp + rs)
        self.assertEqual(rs % 0x200, 0)
        self.assertEqual(struct.unpack_from('<I', new, pe.opt + 32 + 0)[0], 0x1000)
        base = pe.base
        self.assertEqual(self.rel(new, exepatch.HOOK1, 0xE9), labels['hook1'])
        self.assertEqual(self.rel(new, exepatch.HOOK2, 0xE9), labels['hook2'])
        self.assertGreaterEqual(labels['hook1'], base + va)
        self.assertLess(labels['hook2'], base + va + exepatch.CODE_SIZE)
        # the bytes the jump does not need are nops, so the next instruction starts where it did
        self.assertEqual(new[pe.off(exepatch.HOOK1) + 5:pe.off(exepatch.HOOK1) + 8], b'\x90' * 3)
        self.assertEqual(new[pe.off(exepatch.HOOK2) + 5:pe.off(exepatch.HOOK2) + 9], b'\x90' * 4)
        # no font file: the font listing is not touched
        for s in sites:
            self.assertEqual(new[pe.off(s):pe.off(s) + 2], b'\xff\x15')
        sec = new[rp:rp + rs]
        self.assertEqual(struct.unpack_from('<H', sec, exepatch.TAB1 + 2 * 0x61)[0], 184)
        self.assertEqual(struct.unpack_from('<H', sec, exepatch.TAB1 + 2 * 0xB1)[0], 92 | 0x8000)
        self.assertEqual(struct.unpack_from('<I', sec, exepatch.KTAB)[0], 1)
        self.assertEqual(struct.unpack_from('<I', sec, exepatch.KTAB + 4)[0], 0x82A0 | 368 << 16)
        # every line slot starts out unused
        self.assertEqual(struct.unpack_from('<I', sec, exepatch.STATE + 24 * 5)[0], 0x80000000)
        # the original file is not changed
        self.assertEqual(exepatch.Pe(data).image_size, 0x32000)

    def test_a_private_font_hooks_every_font_listing_call(self):
        data, slots, sites = fake_exe(enum_calls=2)
        new, code, labels = exepatch.patch(data, self.single, self.double, font_file='VNMinchoP.ttf')
        pe = exepatch.Pe(new)
        for s in sites:
            self.assertEqual(self.rel(new, s, 0xE8), labels['hook3'])
            self.assertEqual(new[pe.off(s) + 5], 0x90)                  # the 6-byte call became call + nop
        name, va, vs, rp, rs = pe.secs[2]
        sec = new[rp:rp + rs]
        self.assertEqual(sec[exepatch.STRS:exepatch.STRS + 10], b'gdi32.dll\0')
        self.assertEqual(sec[exepatch.STRS + 16:exepatch.STRS + 35], b'AddFontResourceExA\0')
        self.assertEqual(sec[exepatch.STRS + 48:exepatch.STRS + 48 + 14], b'VNMinchoP.ttf\0')
        # the code that was added is bigger with the font loader but still fits its part of the section
        plain = exepatch.patch(data, self.single, self.double)[1]
        self.assertGreater(len(code), len(plain))
        self.assertLessEqual(len(code), exepatch.CODE_SIZE)

    def test_an_exe_that_is_not_the_expected_build_is_refused(self):
        data, slots, sites = fake_exe()
        new = exepatch.patch(data, self.single, self.double)[0]
        for bad, what in ((new, 'already patched'), (fake_exe(hooks=False)[0], 'other build'),
                          (fake_exe(overlay=b'SIGN')[0], 'a signature after the last section'),
                          (b'MZ' + bytes(100), 'not a PE')):
            with self.assertRaises(exepatch.PatchError, msg=what):
                exepatch.patch(bad, self.single, self.double)
        with self.assertRaises(exepatch.PatchError):                    # a font file needs the imports it loads with
            exepatch.patch(fake_exe(imports=('LoadLibraryA',))[0], self.single, self.double, font_file='F.ttf')
        with self.assertRaises(exepatch.PatchError):                    # and a call to patch
            exepatch.patch(fake_exe(enum_calls=0)[0], self.single, self.double, font_file='F.ttf')

    def test_main_never_overwrites_the_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe, w, out = (os.path.join(tmp, n) for n in ('game.exe', 'w.json', 'out', ))
            with open(exe, 'wb') as f:
                f.write(fake_exe()[0])
            widths_json(w, {97: 184}, {33440: 368})
            with self.assertRaises(SystemExit):
                exepatch.main(['--exe', exe, '--widths', w, '--out', exe])
            code, text = run(exepatch.main, '--exe', exe, '--widths', w, '--out', os.path.join(out, 'game.exe'),
                             '--font-file', 'VNMinchoP.ttf')
            self.assertEqual(code, 0)
            self.assertIn('private font VNMinchoP.ttf', text)
            with open(os.path.join(out, 'game.exe'), 'rb') as f:
                self.assertEqual(len(exepatch.Pe(f.read()).secs), 3)

    def test_the_added_code_decodes_completely(self):
        try:
            import capstone
        except ImportError:
            self.skipTest('capstone is not installed')
        data, slots, sites = fake_exe()
        for font in (None, 'VNMinchoP.ttf'):
            new, code, labels = exepatch.patch(data, self.single, self.double, font)
            md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
            n = sum(i.size for i in md.disasm(code, min(labels.values())))
            self.assertEqual(n, len(code), font)            # no byte of the code is left over or misread


class Cpu86:
    """Just enough of an x86 to run the code exepatch.py adds (decoded with capstone), so its hooks can be
    tested on the x positions the engine would hand them."""
    REGS = ['eax', 'ecx', 'edx', 'ebx', 'esp', 'ebp', 'esi', 'edi']

    def __init__(self):
        import capstone
        self.cs = capstone
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        self.md.detail = True
        self.mem = {}
        self.r = dict.fromkeys(self.REGS, 0)
        self.zf = self.sf = self.cf = self.of = 0

    def load(self, va, data):
        for i, b in enumerate(data):
            self.mem[va + i] = b

    def rd(self, a, n=4):
        return int.from_bytes(bytes(self.mem.get(a + i, 0) for i in range(n)), 'little')

    def wr(self, a, v, n=4):
        for i, b in enumerate((v & ((1 << 8 * n) - 1)).to_bytes(n, 'little')):
            self.mem[a + i] = b

    def reg(self, name):
        if name in self.r:
            return self.r[name]
        if len(name) == 2 and name[1] == 'x' or name in ('si', 'di', 'bp', 'sp'):
            return self.r['e' + name] & 0xFFFF
        if name[1] == 'l':
            return self.r['e' + name[0] + 'x'] & 0xFF
        raise NotImplementedError(name)

    def setreg(self, name, v):
        if name in self.r:
            self.r[name] = v & 0xFFFFFFFF
        elif name in ('ax', 'cx', 'dx', 'bx'):
            full = 'e' + name
            self.r[full] = self.r[full] & 0xFFFF0000 | v & 0xFFFF
        else:
            raise NotImplementedError(name)

    def addr(self, ins, op):
        m = op.mem
        a = m.disp
        if m.base:
            a += self.reg(ins.reg_name(m.base))
        if m.index:
            a += self.reg(ins.reg_name(m.index)) * m.scale
        return a & 0xFFFFFFFF

    def get(self, ins, op, size):
        if op.type == self.cs.CS_OP_REG:
            return self.reg(ins.reg_name(op.reg))
        if op.type == self.cs.CS_OP_IMM:
            return op.imm & ((1 << 8 * size) - 1)
        return self.rd(self.addr(ins, op), op.size)

    def put(self, ins, op, v):
        if op.type == self.cs.CS_OP_REG:
            self.setreg(ins.reg_name(op.reg), v)
        else:
            self.wr(self.addr(ins, op), v, op.size)

    def flags(self, r, size, cf=None, of=None):
        m, s = (1 << 8 * size) - 1, 1 << (8 * size - 1)
        r &= m
        self.zf, self.sf = int(r == 0), int(bool(r & s))
        if cf is not None:
            self.cf = int(cf)
        if of is not None:
            self.of = int(of)
        return r

    def push(self, v):
        self.r['esp'] = (self.r['esp'] - 4) & 0xFFFFFFFF
        self.wr(self.r['esp'], v)

    def pop(self):
        v = self.rd(self.r['esp'])
        self.r['esp'] = (self.r['esp'] + 4) & 0xFFFFFFFF
        return v

    def cond(self, m):
        return {'je': self.zf, 'jne': not self.zf, 'jb': self.cf, 'jae': not self.cf, 'jbe': self.cf or self.zf,
                'ja': not (self.cf or self.zf), 'jl': self.sf != self.of, 'jge': self.sf == self.of,
                'jle': self.zf or self.sf != self.of, 'jg': not self.zf and self.sf == self.of}[m]

    def run(self, eip, stop, limit=20000):
        for _ in range(limit):
            if eip in stop:
                return eip
            ins = next(self.md.disasm(bytes(self.mem.get(eip + i, 0) for i in range(15)), eip, 1))
            nxt, mn, ops = eip + ins.size, ins.mnemonic, ins.operands
            size = ops[0].size if ops else 4
            m = (1 << 8 * size) - 1
            if mn == 'mov':
                self.put(ins, ops[0], self.get(ins, ops[1], size))
            elif mn == 'movzx':
                self.put(ins, ops[0], self.get(ins, ops[1], ops[1].size))
            elif mn == 'lea':
                self.put(ins, ops[0], self.addr(ins, ops[1]))
            elif mn in ('add', 'sub', 'cmp', 'and', 'or', 'xor', 'test'):
                a, b = self.get(ins, ops[0], size), self.get(ins, ops[1], size)
                s = 1 << (8 * size - 1)
                if mn == 'add':
                    r = self.flags(a + b, size, a + b > m, ~(a ^ b) & (a ^ (a + b)) & s)
                elif mn in ('sub', 'cmp'):
                    r = self.flags(a - b, size, a < b, (a ^ b) & (a ^ (a - b)) & s)
                else:
                    r = self.flags({'and': a & b, 'or': a | b, 'xor': a ^ b, 'test': a & b}[mn], size, 0, 0)
                if mn not in ('cmp', 'test'):
                    self.put(ins, ops[0], r)
            elif mn in ('inc', 'dec'):
                a = self.get(ins, ops[0], size)
                self.put(ins, ops[0], self.flags(a + (1 if mn == 'inc' else -1), size))
            elif mn in ('shl', 'shr', 'sar'):
                a, n = self.get(ins, ops[0], size), ops[1].imm
                if mn == 'sar' and a & (1 << (8 * size - 1)):
                    a -= 1 << 8 * size
                self.put(ins, ops[0], self.flags({'shl': a << n, 'shr': a >> n, 'sar': a >> n}[mn], size))
            elif mn == 'imul':
                a = self.get(ins, ops[-2], size) if len(ops) == 3 else self.get(ins, ops[0], size)
                b = ops[-1].imm if len(ops) == 3 else self.get(ins, ops[1], size)
                self.put(ins, ops[0], (a * (b - (1 << 32) if b >> 31 else b)) & m)
            elif mn == 'div':
                n = self.r['edx'] << 32 | self.r['eax']
                d = self.get(ins, ops[0], 4)
                self.r['eax'], self.r['edx'] = n // d & 0xFFFFFFFF, n % d
            elif mn == 'push':
                self.push(self.get(ins, ops[0], 4))
            elif mn == 'pop':
                self.put(ins, ops[0], self.pop())
            elif mn == 'pushal':
                esp = self.r['esp']
                for n in self.REGS:
                    self.push(esp if n == 'esp' else self.r[n])
            elif mn == 'popal':
                for n in reversed(self.REGS):
                    v = self.pop()
                    if n != 'esp':
                        self.r[n] = v
            elif mn == 'pushfd':
                self.push(self.cf | self.zf << 6 | self.sf << 7 | self.of << 11)
            elif mn == 'popfd':
                f = self.pop()
                self.cf, self.zf, self.sf, self.of = f & 1, f >> 6 & 1, f >> 7 & 1, f >> 11 & 1
            elif mn == 'call':
                self.push(nxt)
                nxt = ops[0].imm
            elif mn == 'ret':
                nxt = self.pop()
            elif mn == 'jmp':
                nxt = ops[0].imm
            elif mn.startswith('j'):
                if self.cond(mn):
                    nxt = ops[0].imm
            else:
                raise NotImplementedError('%s %s' % (mn, ins.op_str))
            eip = nxt
        raise RuntimeError('the emulated code did not finish')


class HookEmulationTests(unittest.TestCase):
    """exepatch's first hook, run on the x values the engine hands a character (one call per pass: first the
    exact x, then the outline passes one pixel either side, last the character itself)."""
    PASSES = [(0, 1), (1, 1), (1, 1), (1, 1), (-1, 1), (-1, 1), (-1, 1), (0, 0)]       # (x offset, flag)
    DY = [0, 1, 0, -1, 1, 0, -1, 0]                                                   # and the y offset of each
    STACK, STR = 0x200000, 0x300000
    MARKER = None

    def setUp(self):
        try:
            import capstone  # noqa: F401
        except ImportError:
            self.skipTest('capstone is not installed')
        self.single = {0x61: 184, 0x6D: 294, 0x69: 80, 0xB1: 92 | 0x8000}      # a 11.5 px, m 18.4, i 5, the blank 5.75
        self.double = {0x82A0: 368}
        if self.MARKER:
            self.double[self.MARKER] = 1 | 0x8000                                 # the blank marker, a sixteenth of a pixel
        new, self.code, self.labels = exepatch.patch(fake_exe()[0], self.single, self.double, marker=self.MARKER)
        pe = exepatch.Pe(new)
        name, va, vs, rp, rs = pe.secs[2]
        self.cpu = Cpu86()
        self.cpu.load(pe.base + va, new[rp:rp + rs])
        # the game's own memory the code reads: the font slot, its name and cell, the lead-byte table
        c = self.cpu
        c.wr(exepatch.SLOT, 0)
        c.wr(exepatch.FONT_INDEX, 0)
        c.wr(exepatch.FONT_NAMES, 0x310000)
        c.wr(0x310000, 0x310010)
        c.load(0x310010, b'VN Mincho P\0')
        c.wr(exepatch.CELL_X, 23)
        c.wr(exepatch.CELL_Y, 23)
        for b in list(range(0x81, 0xA0)) + list(range(0xE0, 0xFD)):
            c.mem[exepatch.LEAD + b] = 1

    def draw(self, ch, x, y, flag, font=None):
        c = self.cpu
        if font:
            c.load(0x310010, font + b'\0')
        c.load(self.STR, ch + b'\0')
        c.r['esp'] = self.STACK
        c.wr(self.STACK + 0x50, flag)
        c.wr(self.STACK + 0x54, y)
        c.wr(self.STACK + 0x5C, self.STR)
        c.r['eax'] = x
        c.wr(self.STACK, 0xDEAD)                                   # where `ret` would come back to: never reached
        c.run(self.labels['hook1'], {exepatch.HOOK1_BACK})
        return c.rd(self.STACK + 0x58)

    def line(self, text, x0, y, step, **kw):
        """Draw text (a list of (bytes, grid step)) the way the engine does; -> [x drawn for each centre pass]."""
        out, x = [], x0
        for ch, st in text:
            drawn = [self.draw(ch, x + dx, y + dy, flag, **kw) for (dx, flag), dy in zip(self.PASSES, self.DY)]
            for (dx, flag), d in zip(self.PASSES, drawn):
                self.assertEqual(d - drawn[0], dx, 'the outline keeps its offset around the character')
            out.append(drawn[-1])
            x += st
        return out

    def check_spacing(self, step):
        text = [(c, step) for c in (b'm', b'a', b'i', b'm', b'i', b'a', b'a', b'm', b'i')]
        xs = self.line(text, 3, 36, step)
        for n in range(len(text) - 1):
            real = self.single[text[n][0][0]] / 16.0
            self.assertLessEqual(abs((xs[n + 1] - xs[n]) - real), 1, (n, xs))
        self.assertEqual(xs[0], 3)

    def test_letters_are_spaced_by_their_real_width_in_the_story_window(self):
        self.check_spacing(11)                        # half a cell of 23

    def test_and_in_the_backlog_where_the_engine_steps_less_than_the_cell(self):
        self.check_spacing(10)                        # the backlog lays out 13% tighter, with the same font cell

    def test_a_new_line_starts_without_drift(self):
        self.line([(b'm', 11), (b'm', 11), (b'm', 11)], 3, 36, 11)
        xs = self.line([(b'a', 11), (b'a', 11)], 3, 36, 11)          # same y, back at the left edge
        self.assertEqual(xs[0], 3)
        self.assertLessEqual(abs(xs[1] - xs[0] - 184 / 16.0), 1)
        xs = self.line([(b'a', 11)], 3, 70, 11)                      # another line (y)
        self.assertEqual(xs, [3])

    def test_a_blank_at_the_start_of_a_line_takes_no_room(self):
        xs = self.line([(b'\xb1', 11), (b'a', 11)], 29, 50, 11)
        self.assertEqual(xs[1], xs[0])                               # the letter is drawn where the blank was
        xs = self.line([(b'a', 11), (b'\xb1', 11), (b'a', 11)], 29, 90, 11)
        self.assertGreater(xs[2] - xs[1], 4)                         # a blank inside a line keeps its width

    def test_a_character_without_a_width_keeps_the_engines_step(self):
        xs = self.line([(b'a', 11), (b'\x88\x9f', 23), (b'a', 11)], 3, 36, 11)
        self.assertEqual(xs[2] - xs[1], 23)                          # the unknown kanji's own step, unchanged
        self.assertEqual(xs[1] - xs[0], round(184 / 16.0))

    def test_other_fonts_and_whole_strings_are_left_alone(self):
        self.assertEqual(self.draw(b'm', 40, 36, 0, font=b'MS Mincho'), 40)
        self.assertEqual(self.draw(b'm', 41, 36, 0, font=b'VN Mincho P'), 41)         # the first draw of a line: no drift yet
        self.assertEqual(self.draw(b'mama', 100, 80, 0), 100)                          # several characters: hook 2's business


class CenterHookTests(HookEmulationTests):
    """The same hook with a marker compiled in: everything above must still hold, and a string of several
    characters that starts with the marker is drawn centred on x = 512, whatever x the engine asked for."""
    MARKER = 0x98D2
    MK = bytes([0x98, 0xD2])

    def drawn(self, text, x=0):
        return self.draw(self.MK + text, x, 80, 0)

    def centred(self, real, center=512):
        return (center * 32 + 16 - real) >> 5     # real: the string's width in 1/16 px; the same arithmetic as the hook

    def test_a_marked_string_is_centred_on_the_middle_of_the_screen_by_its_real_width(self):
        # the marker is a sixteenth of a pixel; mmaa is 294 + 294 + 184 + 184 sixteenths
        real = 1 + 294 + 294 + 184 + 184
        self.assertEqual(self.drawn(b'mmaa'), self.centred(real))
        self.assertEqual(self.drawn(b'mmaa'), 482)                # 59.8 px wide: starts 29.9 px left of the middle
        self.assertEqual(self.drawn(b'iiii'), self.centred(1 + 4 * 80))

    def test_the_x_the_engine_asks_for_does_not_matter(self):
        # a choice is drawn from x = 0: the script's own centring comes out negative and is clamped
        self.assertEqual(self.drawn(b'mmaa', 0), self.drawn(b'mmaa', 300))

    def test_a_string_wider_than_half_the_screen_still_starts_left_of_the_middle(self):
        self.assertLess(self.drawn(b'mmmm'), 512)
        self.assertEqual(self.drawn(b'mmmm'), self.centred(1 + 4 * 294))

    def test_a_character_without_a_width_counts_as_its_grid_step(self):
        self.assertEqual(self.drawn(b'zz'), self.centred(1 + 2 * 11 * 16))                  # z has no width here: half a cell, 11 px
        self.assertEqual(self.drawn(bytes([0x88, 0x9F])), self.centred(1 + 23 * 16))       # an unknown kanji too

    def test_the_marker_at_the_start_of_a_line_takes_no_room(self):
        # a continuation line of quoted text starts with the marker, one character a call: the letter after it
        # is drawn where the marker was (the same collapse as the single-byte blank above)
        xs = self.line([(self.MK, 23), (b'a', 11)], 29, 50, 11)
        self.assertEqual(xs[1], xs[0])
        xs = self.line([(b'a', 11), (self.MK, 23), (b'a', 11)], 29, 90, 11)      # inside a line it keeps its (tiny) width
        self.assertLessEqual(abs(xs[2] - xs[1]), 12)

    def test_the_middle_of_the_screen_can_be_changed(self):
        import struct
        _, other, _ = exepatch.patch(fake_exe()[0], self.single, self.double, marker=self.MARKER, center=300)
        self.assertIn(struct.pack('<I', 512 * 32 + 16), bytes(self.code))
        self.assertIn(struct.pack('<I', 300 * 32 + 16), bytes(other))
        self.assertNotIn(struct.pack('<I', 512 * 32 + 16), bytes(other))

    def test_the_marker_alone_and_strings_without_it_are_left_alone(self):
        self.assertEqual(self.draw(self.MK, 100, 80, 0), 100)         # one character a call, as the story window draws a continuation line
        self.assertEqual(self.draw(b'mmaa', 100, 80, 0), 100)         # no marker
        self.assertEqual(self.draw(b'a' + self.MK + b'mm', 100, 80, 0), 100)   # the marker is not first
        self.assertEqual(self.draw(self.MK + b'mmaa', 100, 80, 0, font=b'MS Mincho'), 100)   # another font

    def test_the_marker_needs_a_width(self):
        with self.assertRaises(exepatch.PatchError):
            exepatch.patch(fake_exe()[0], self.single, {0x82A0: 368}, marker=self.MARKER)


class NameFixTests(HookEmulationTests):
    """The speaker-name box. The engine draws a name in a cell 23 wide and 24 high; from 9 bytes on it squeezes the
    cell to 184 / bytes wide (not under 16) and starts the name 6 * (22 - cell) pixels further right. exepatch puts
    the name back at the start (x - 6 * (22 - cell)) and draws it in the full cell, narrowed only when its real
    width passes the limit (exepatch.NAME_WIDTH, 208 px). Everything of HookEmulationTests must still hold with this compiled in."""
    ENGINE = {9: (20, 14), 10: (18, 26), 11: (16, 38), 12: (16, 38), 16: (16, 38)}     # bytes -> (cell, x the engine asks for)

    def setUp(self):
        super().setUp()
        self.base = min(self.labels.values())                                          # the section starts with the first routine
        self.namecx = self.base + exepatch.SCR + 36

    def name(self, text, cx, x, cy=24, font=None, flag=0, y=12):
        self.cpu.wr(exepatch.CELL_X, cx)
        self.cpu.wr(exepatch.CELL_Y, cy)
        return self.draw(text, x, y, flag, font=font)

    def test_a_squeezed_name_starts_where_a_short_one_does(self):
        for n, (cx, x) in self.ENGINE.items():
            self.assertEqual(self.name(b'a' * n, cx, x), 2, n)
            self.assertEqual(self.cpu.rd(self.namecx), 23, n)                   # it fits: drawn in the full cell

    def test_every_pass_of_the_name_is_moved_alike(self):
        for (dx, flag), dy in zip(self.PASSES, self.DY):
            self.assertEqual(self.name(b'a' * 12, 16, 38 + dx, flag=flag, y=12 + dy), 2 + dx)

    def test_a_name_that_the_engine_left_alone_is_not_touched(self):
        self.assertEqual(self.name(b'a' * 8, 23, 2), 2)
        self.assertEqual(self.cpu.rd(self.namecx), 0)

    def test_a_name_wider_than_the_limit_gets_a_narrower_cell(self):
        # a is 184 sixteenths at cell 23, 192 in the name's 24 high cell: 25 of them are 300 px
        self.assertEqual(self.name(b'a' * 25, 16, 38), 2)
        self.assertEqual(self.cpu.rd(self.namecx), 23 * exepatch.NAME_WIDTH * 16 // (25 * 192))
        self.name(b'a' * 60, 16, 38)
        self.assertEqual(self.cpu.rd(self.namecx), exepatch.NAME_MIN_CX)            # but never thinner than that

    def test_only_the_name_cell_and_the_vn_font_are_touched(self):
        self.assertEqual(self.name(b'a' * 12, 16, 38, cy=23), 38)                   # another style
        self.assertEqual(self.cpu.rd(self.namecx), 0)
        self.assertEqual(self.name(b'a' * 12, 16, 38, font=b'MS Mincho'), 38)       # another font
        self.assertEqual(self.cpu.rd(self.namecx), 0)

    def test_the_override_ends_with_the_string(self):
        self.name(b'a' * 12, 16, 38)
        self.assertEqual(self.cpu.rd(self.namecx), 23)
        self.cpu.wr(exepatch.CELL_Y, 23)
        self.draw(b'mama', 100, 80, 0)                                              # the next string
        self.assertEqual(self.cpu.rd(self.namecx), 0)

    def cell(self, namecx):
        c = self.cpu
        c.wr(exepatch.CELL_X, 16)
        c.wr(self.namecx, namecx)
        c.r['esi'] = 0                                                              # the font slot
        c.run(self.labels['hook4'], {exepatch.HOOK4_BACK})
        return c.r['edx']

    def test_hook_4_hands_the_engine_the_name_cell(self):
        self.assertEqual(self.cell(0), 16)                                          # no override: the table's cell
        self.assertEqual(self.cell(17), 17)

    def advance(self, namecx):
        c = self.cpu
        c.load(self.STR, b'a\0')
        c.wr(self.namecx, namecx)
        c.wr(exepatch.CELL_Y, 24)
        c.r.update(esp=self.STACK, edi=0, ebp=self.STR, eax=11)                     # the engine's own step for the letter
        c.wr(self.STACK + 0x58, 100)
        c.run(self.labels['hook2'], {exepatch.HOOK2_BACK})
        return c.rd(self.STACK + 0x58) - 100

    def test_the_letters_of_a_squeezed_name_are_spaced_by_the_squeezed_cell(self):
        self.assertEqual(self.advance(0), 12)                                       # 192 sixteenths
        self.assertEqual(self.advance(23), 12)
        self.assertEqual(self.advance(17), 9)                                       # 142 sixteenths

    def test_without_a_name_width_the_names_are_left_to_the_engine(self):
        new, code, labels = exepatch.patch(fake_exe()[0], self.single, self.double, marker=self.MARKER, name_width=0)
        self.assertNotIn('hook4', labels)
        self.assertNotIn('namefix', labels)
        self.assertEqual(exepatch.Pe(new).read(exepatch.HOOK4, 7), exepatch.HOOK4_BYTES)


def tips_layout_ybn(values):
    """The glossary window's definition script as the game compiles it: one assignment `@T(91, n) = value` per
    instruction (opcode 0x35, a variable with two indexes and an integer literal). values: [(n, value)]."""
    def var(n):
        return b'V\x03\x00@\x8f\x04B\x01\x00[,\x00\x00B\x01\x00' + bytes([n]) + b')\x01\x00\x00'

    def lit(v):
        return b'B\x01\x00' + bytes([v]) if v < 128 else b'W\x02\x00' + struct.pack('<H', v)
    return build_ybn([(0x35, [(0, 1, var(n)), (0, 1, lit(v))]) for n, v in values])


TIPS_VALUES = [(31, 552), (32, 124), (71, 20), (72, 20), (35, 600), (43, 400), (44, 64), (61, 18), (62, 18), (63, 18),
               (64, 30), (21, 9), (33, 300)]


def tips_screen_ybn(columns=33, between=2, extra=()):
    """The start of the glossary screen script: its locals are read from @T(91, n) and `@columns = 33`, the characters
    a row of a description holds, is typed in (the engine wraps by that count, not by @T(91,35))."""
    def local(n):
        return b'H\x03\x00@' + struct.pack('<H', n)

    def tips(n):
        return b'V\x03\x00@\x8f\x04B\x01\x00[,\x00\x00B\x01\x00' + bytes([n]) + b')\x01\x00\x00'

    def lit(v):
        return b'B\x01\x00' + bytes([v])
    rows = [(0x35, [(0, 1, local(0xFD6)), (0, 1, tips(21))]),
            (0x35, [(0, 1, local(0xFD9)), (0, 1, tips(63))]),
            (0x35, [(0, 1, local(0xFDA)), (0, 1, tips(64))])]
    rows += [(0x35, [(0, 1, local(0xFE1 + i)), (0, 1, lit(1 + i))]) for i in range(between)]
    rows.append((0x35, [(0, 1, local(0xFDC)), (0, 1, lit(columns))]))
    rows += list(extra)
    rows.append(call('ES.TIPS.INITREF', 'x'))
    return build_ybn(rows)


class GlossaryLayoutTests(unittest.TestCase):
    """The glossary window draws a description one character a call, every character a fixed 18 px (文字間隔) further.
    apply_glossary_layout() changes that step and the widths in the compiled definitions; Wrapper.block() breaks the
    rows between words."""
    SPACE = 'ｱ'

    def ybn(self, *screens):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        make_game(tmp)
        extra = [('ysbin\\yst00099.ybn', tips_layout_ybn(TIPS_VALUES))]
        extra += [('ysbin\\yst%05d.ybn' % (98 - i), data) for i, data in enumerate(screens)]
        build_ypf(os.path.join(tmp, DATA, 'pac', 'ysbin.ypf'), list(YSBIN.items()) + extra)
        return applysheet.Ybn(applysheet.ysheet.Game(tmp))

    def values(self, ybn):
        script, args = applysheet.tips_layout_args(ybn)
        return {n: ybn.Y[script].integer(ai) for n, ai in args.items()}

    def test_the_window_values_are_found_by_their_numbers(self):
        ybn = self.ybn()
        script, args = applysheet.tips_layout_args(ybn)
        self.assertEqual(script, 'ysbin\\yst00099.ybn')
        self.assertEqual(self.values(ybn), dict(TIPS_VALUES))

    def test_a_game_without_the_window_is_reported_and_left_alone(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        make_game(tmp)
        ybn = applysheet.Ybn(applysheet.ysheet.Game(tmp))
        rep = applysheet.Report()
        self.assertIsNone(applysheet.tips_layout_args(ybn))
        self.assertEqual(applysheet.apply_glossary_layout(ybn, rep, {63: 10}), {})
        self.assertEqual(rep.count['warning'], 1)
        self.assertEqual(ybn.changed(), {})

    def test_new_values_are_written_and_read_back_with_the_other_arguments_in_place(self):
        ybn = self.ybn()
        rep = applysheet.Report()
        done = applysheet.apply_glossary_layout(ybn, rep, {63: 10, 35: 680, 43: 560})
        self.assertEqual(done, {63: (18, 10), 35: (600, 680), 43: (400, 560)})
        data = ybn.changed()
        self.assertEqual(list(data), ['ysbin\\yst00099.ybn'])
        z = ystb.Ystb(data['ysbin\\yst00099.ybn'], KEY)
        script, args = applysheet.tips_layout_args(ybn)
        got = {n: z.integer(ai) for n, ai in args.items()}
        self.assertEqual(got, {**dict(TIPS_VALUES), 63: 10, 35: 680, 43: 560})
        self.assertEqual(len(z.args), len(ybn.Y[script].args))
        self.assertEqual(z.insts, ybn.Y[script].insts)

    def test_a_value_that_does_not_change_is_not_written(self):
        ybn = self.ybn()
        self.assertEqual(applysheet.apply_glossary_layout(ybn, applysheet.Report(), {63: 18}), {})
        self.assertEqual(ybn.changed(), {})

    def test_the_characters_per_row_typed_into_the_screen_script_are_found_and_raised(self):
        ybn = self.ybn(tips_screen_ybn())
        script, ai = applysheet.tips_columns_arg(ybn)
        self.assertEqual(script, 'ysbin\\yst00098.ybn')
        self.assertEqual(ybn.Y[script].integer(ai), 33)
        rep = applysheet.Report()
        self.assertEqual(applysheet.apply_glossary_columns(ybn, rep, 68), (33, 68))
        z = ystb.Ystb(ybn.changed()[script], KEY)
        self.assertEqual(z.integer(ai), 68)
        self.assertEqual(z.insts, ybn.Y[script].insts)
        self.assertEqual(rep.count['problem'], 0)

    def test_a_33_that_is_not_the_columns_is_left_alone(self):
        ybn = self.ybn(tips_screen_ybn(columns=34))                 # no 33 at all
        far = self.ybn(tips_screen_ybn())
        with mock.patch.object(applysheet, 'GLOSS_COLUMNS_REACH', 2):    # a 33 beyond the reach of the pitch assignment
            for y in (ybn, far):
                rep = applysheet.Report()
                self.assertIsNone(applysheet.tips_columns_arg(y))
                self.assertIsNone(applysheet.apply_glossary_columns(y, rep, 68))
                self.assertEqual(rep.count['warning'], 1)
                self.assertEqual(y.changed(), {})

    def test_two_candidates_are_not_guessed_between(self):
        ybn = self.ybn(tips_screen_ybn(), tips_screen_ybn())
        self.assertIsNone(applysheet.tips_columns_arg(ybn))

    def test_integers_are_one_byte_up_to_127_and_two_above(self):
        y = ystb.Ystb(tips_layout_ybn([(63, 18), (35, 600)]), KEY)
        y.set_integer(1, 127)
        self.assertEqual(y.new[1], b'B\x01\x00\x7f')
        y.set_integer(1, 128)
        self.assertEqual(y.new[1], b'W\x02\x00\x80\x00')
        z = ystb.Ystb(y.to_bytes(), KEY)
        self.assertEqual((z.integer(1), z.integer(3)), (128, 600))
        with self.assertRaises(ystb.YstbError):
            y.set_integer(1, 70000)
        with self.assertRaises(ystb.YstbError):
            y.set_integer(0, 5)                           # the variable, not an integer

    def wrapper(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, 'w.json')
            single = {c: 160 for c in list(range(0x41, 0x5B)) + list(range(0x61, 0x7B))}     # every letter 10 px at 23
            single[0xB1] = 80                                                                  # the space 5 px
            widths_json(p, single, {0x82A0: 320}, blank=[0xB1])
            return linewrap.Wrapper(p, self.SPACE, **kw)

    def test_rows_end_between_words_when_the_next_word_does_not_fit(self):
        w = self.wrapper()
        text = self.SPACE.join(['abcd'] * 5)                  # 40 px a word, 5 px a space
        out = w.block(text, 23, 100, 99)                      # 85 px for two words, 130 for three
        self.assertEqual(out, self.SPACE.join(['abcd'] * 2) + '\\N' + self.SPACE.join(['abcd'] * 2) + '\\N' + 'abcd')
        self.assertEqual(w.block_breaks, 2)

    def test_the_font_size_scales_the_width(self):
        w = self.wrapper()
        text = self.SPACE.join(['abcd'] * 5)
        self.assertEqual(w.block(text, 23, 120, 99).count('\\N'), 2)       # 220 px in all, 130 for three words
        self.assertEqual(w.block(text, 11.5, 120, 99).count('\\N'), 0)     # half the size: 110 px

    def test_a_row_also_holds_at_most_the_characters_the_engine_wraps_at(self):
        w = self.wrapper()
        text = self.SPACE.join(['abcd'] * 3)                  # 14 characters, 95 px
        self.assertEqual(w.block(text, 23, 600, 14), text)
        self.assertEqual(w.block(text, 23, 600, 13), self.SPACE.join(['abcd'] * 2) + '\\Nabcd')

    def test_paragraphs_and_blank_lines_stay_and_the_spaces_that_end_a_row_go(self):
        w = self.wrapper()
        sp = self.SPACE
        text = 'abcd' + sp + 'abcd' + sp + 'abcd' + '\\N\\N' + sp + 'ab' + sp + 'cd'
        out = w.block(text, 23, 90, 99)
        self.assertEqual(out, 'abcd' + sp + 'abcd' + '\\N' + 'abcd' + '\\N\\N' + sp + 'ab' + sp + 'cd')

    def test_a_word_wider_than_a_row_stands_alone(self):
        w = self.wrapper()
        out = w.block('abcd' + self.SPACE + 'abcdefghijklmnop' + self.SPACE + 'ab', 23, 100, 99)
        self.assertEqual(out, 'abcd\\Nabcdefghijklmnop\\Nab')


class GlossaryStepTests(unittest.TestCase):
    """exepatch's hook 1 on the glossary description: font size 18 (cell 18), every character called with the engine's
    fixed step (文字間隔). The game's step of 18 is twice the 9 px of a half-width letter: the hook takes it for a gap
    and starts a new line at every letter (no spacing at all); a step of 10 is followed."""
    LETTERS = [b'm', b'a', b'i', b'm', b'\x82\xa0', b'i', b'a', b'm']

    def setUp(self):
        self.h = HookEmulationTests('test_letters_are_spaced_by_their_real_width_in_the_story_window')
        self.h.setUp()
        self.h.cpu.wr(exepatch.CELL_X, 18)
        self.h.cpu.wr(exepatch.CELL_Y, 18)

    def real(self, ch):
        w = self.h.single.get(ch[0]) if len(ch) == 1 else self.h.double[ch[0] << 8 | ch[1]]
        return w / 16.0 * 18 / 23

    def test_the_games_step_of_18_is_taken_for_a_gap_so_the_letters_stay_18_px_apart(self):
        xs = self.h.line([(c, 18) for c in self.LETTERS], 3, 40, 18)
        self.assertEqual([b - a for a, b in zip(xs, xs[1:])], [18] * (len(xs) - 1))

    def test_a_step_of_10_is_followed_and_every_letter_gets_its_own_width(self):
        xs = self.h.line([(c, 10) for c in self.LETTERS], 3, 40, 10)
        self.assertEqual(xs[0], 3)
        for n in range(len(xs) - 1):
            self.assertLessEqual(abs((xs[n + 1] - xs[n]) - self.real(self.LETTERS[n])), 1.01, (n, xs))
        self.assertLess(xs[-1] - xs[0], 7 * 18)               # the row is much shorter than with 18 px a letter

    def test_the_whole_range_of_steps_the_option_allows_is_followed(self):
        for step in range(9, 15):
            xs = self.h.line([(c, step) for c in self.LETTERS], 3, 40, step)
            for n in range(len(xs) - 1):
                self.assertLessEqual(abs((xs[n + 1] - xs[n]) - self.real(self.LETTERS[n])), 1.01, (step, n, xs))


if __name__ == '__main__':
    unittest.main()
