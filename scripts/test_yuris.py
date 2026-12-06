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
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'engines', 'yuris', 'tools'))

import applysheet  # noqa: E402
import buildfont  # noqa: E402
import extractsheet  # noqa: E402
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
        self.assertEqual(s[3], 'ウィリアム「Hello. \\rToday \\TXSG(101)」')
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
        self.assertEqual(sorted(m), sorted(set('ếệđẹ')))
        for v in m.values():
            b = v.encode('cp932')
            self.assertTrue(len(b) == 1 and 0xA1 <= b[0] <= 0xDF, v)   # half-width katakana: one byte, half a cell
            self.assertNotIn(v, ''.join(SCENARIO.values()))
        code, text, out = self.apply('--map', suggest)
        self.assertEqual(code, 0, text)
        arc = ypf.Ypf(os.path.join(out, DATA, 'pac', 'scenario.ypf'))
        line = arc.read(arc.by_name['scenario\\op1.txt']).decode('cp932').split('\r\n')[5]
        self.assertEqual(line, ''.join(m.get(c, c) for c in 'Tiếng Việt đẹp'))

    def test_suggest_map_can_use_kanji_only(self):
        fill(self.sheet, self.filled, {('op1', 'line_no', 6): {'vi_text': 'Tiếng Việt đẹp'}})
        suggest = os.path.join(self.tmp, 'map.json')
        code, text = run(applysheet.main, '--sheet', self.filled, '--game', self.game, '--suggest-map', suggest,
                         '--no-halfwidth')
        self.assertEqual(code, 0)
        import json
        for v in json.loads(read_text(suggest, 'utf-8')).values():
            self.assertEqual(len(v.encode('cp932')), 2, v)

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
                 out=os.path.join(tmp, 'out.ttf'))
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

    def test_build_font_refuses_a_stand_in_for_a_letter_the_latin_font_lacks(self):
        with tempfile.TemporaryDirectory() as tmp:
            latin, jp = os.path.join(tmp, 'latin.ttf'), os.path.join(tmp, 'jp.ttf')
            tiny_font(latin, 1000, {0x61: (500, (0, 0, 400, 400))})
            tiny_font(jp, 1000, {0x3042: (1000, (50, -100, 950, 850))})
            with self.assertRaises(SystemExit):
                buildfont.build(self.args(tmp, latin, jp, {'ế': 'ｱ'}))


if __name__ == '__main__':
    unittest.main()
