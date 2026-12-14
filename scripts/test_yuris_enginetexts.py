# -*- coding: utf-8 -*-
"""Tests of engines/yuris/tools/enginetexts.py (the engine's own Windows texts).

    python scripts/test_yuris_enginetexts.py

Uses the builders of test_yuris.py: a synthetic game whose ysbin.ypf holds scripts with the strings of the real ones.
"""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_yuris as T  # noqa: E402  (also puts engines/yuris/tools on sys.path)

import applysheet  # noqa: E402
import enginetexts  # noqa: E402
import ypf  # noqa: E402
import ystb  # noqa: E402
import ysheet  # noqa: E402


def engine_ybns():
    """The three scripts enginetexts looks at, each with its Japanese strings among other calls."""
    return {
        'ysbin\\yst00031.ybn': T.build_ybn([
            T.call('ES.CONFIG.SCREEN.INIT'),
            (62, [(0, 3, T.tok('MIN/')), (2, 1, b'B\x01\x00\n'), (0, 3, T.tok('終了'))]),
            (62, [(0, 3, T.tok('MIN/BACK')), (2, 1, b'B\x01\x00\n'), (6, 1, b'W\x02\x00\xe9\x03'), (0, 3, T.tok('元のサイズに戻す(&R)'))]),
            (62, [(0, 3, T.tok('MIN/QUIT')), (2, 1, b'B\x01\x00(' ), (6, 1, b'W\x02\x00\xeb\x03'), (0, 3, T.tok('閉じる(&C)'))])]),
        'ysbin\\yst00038.ybn': T.build_ybn([
            T.call('es.DIALOG.YESNO.SET', '元のサイズに戻しても宜しいですか？', 'Confirm'),
            (44, [(0, 0, None), (0, 0, None), (0, 0, None)]),
            T.call('es.DIALOG.SET', 'ERIS LIB', 'バージョン情報')]),
        'ysbin\\yst00037.ybn': T.build_ybn([
            T.call('es._mes', '', '動作には65536色以上表示可能な環境が必要です。'),
            T.call('es._mes', '', 'サウンド機能がないため起動できません。'),
            T.call('es._mes', '', '読み取り専用メディア、または書き込み権限のない環境からの起動です。'),
            T.call('es._mes', '', '[β版仕様] [es._sprintf2] 変数名は名前が長い順に記述してください.')]),
        'ysbin\\yst00099.ybn': T.build_ybn([T.call('es.MakeLog', '回想中なのでセーブしません。')]),
    }


def make_engine_game(root, ybns=None):
    T.make_game(root)
    ypf_path = os.path.join(root, T.DATA, 'pac', 'ysbin.ypf')
    T.build_ypf(ypf_path, list((ybns if ybns is not None else engine_ybns()).items()))
    return ypf_path


class EngineTextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, 'game')
        self.path = make_engine_game(self.root)

    def ybn(self, path=None):
        class G:
            def archive(self_, name):
                return ypf.Ypf(path or self.path)
        return applysheet.Ybn(G())

    def read(self, ybn_obj, name):
        return [s for _, s in ybn_obj.Y[name].strings()]

    def test_every_text_is_replaced_in_its_script(self):
        y = self.ybn()
        rep = applysheet.Report()
        self.assertEqual(enginetexts.apply(y, rep), len(enginetexts.ENGINE_TEXTS))
        self.assertEqual(rep.rows, [])
        new = y.changed()
        self.assertEqual(sorted(new), ['ysbin\\yst00031.ybn', 'ysbin\\yst00037.ybn', 'ysbin\\yst00038.ybn'])
        z = ystb.Ystb(new['ysbin\\yst00031.ybn'], y.key)
        got = [s for _, s in z.strings()]
        self.assertIn('Exit', got)
        self.assertIn('&Restore', got)
        self.assertIn('&Close', got)
        self.assertFalse(any(any('぀' <= c <= 'ヿ' or '一' <= c <= '鿿' for c in s) for _, s in z.strings()))

    def test_other_strings_and_structure_stay(self):
        y = self.ybn()
        enginetexts.apply(y, applysheet.Report())
        for name, data in y.changed().items():
            z, o = ystb.Ystb(data, y.key), y.Y[name]
            self.assertEqual(z.insts, o.insts)
            self.assertEqual(len(z.args), len(o.args))
            for (_, a), (_, b) in zip(o.strings(), z.strings()):
                if a not in {jp for s, jp, en in enginetexts.ENGINE_TEXTS}:
                    self.assertEqual(a, b)
            for u, w in zip(o.args, z.args):
                if (u[0], u[1]) == (0, 0):
                    self.assertEqual(u[2], w[2])          # a jump keeps its target
        z38 = ystb.Ystb(y.changed()['ysbin\\yst00038.ybn'], y.key)
        self.assertEqual([s for _, s in z38.strings()], [
            'es.DIALOG.YESNO.SET', 'Restore the window to its original size. Are you sure?', 'Confirm',
            'es.DIALOG.SET', 'ERIS LIB', 'Version information'])

    def test_developer_messages_are_left_alone(self):
        y = self.ybn()
        enginetexts.apply(y, applysheet.Report())
        self.assertNotIn('ysbin\\yst00099.ybn', y.changed())
        z = ystb.Ystb(y.changed()['ysbin\\yst00037.ybn'], y.key)
        self.assertIn('[β版仕様] [es._sprintf2] 変数名は名前が長い順に記述してください.', [s for _, s in z.strings()])

    def test_a_game_without_these_scripts_is_not_an_error(self):
        root = os.path.join(self.tmp, 'other')
        path = make_engine_game(root, {'ysbin\\yst00001.ybn': T.build_ybn([T.call('es.X', 'a')])})
        y = self.ybn(path)
        rep = applysheet.Report()
        self.assertEqual(enginetexts.apply(y, rep), 0)
        self.assertEqual(rep.rows, [])
        self.assertEqual(y.changed(), {})

    def test_a_missing_string_in_a_present_script_is_reported(self):
        y = self.ybn()
        rep = applysheet.Report()
        enginetexts.apply(y, rep)
        done = y.changed()
        # run again on the result: the Japanese is gone, so every text is 'stale'
        path = os.path.join(self.tmp, 'again.ypf')
        arc = ypf.Ypf(self.path)
        arc.write(path, done)
        y2 = self.ybn(path)
        rep2 = applysheet.Report()
        self.assertEqual(enginetexts.apply(y2, rep2), 0)
        self.assertEqual(rep2.count['stale'], len(enginetexts.ENGINE_TEXTS))

    def test_texts_are_plain_ascii_the_system_font_can_draw(self):
        for script, jp, en in enginetexts.ENGINE_TEXTS:
            self.assertTrue(en.isascii(), en)
            self.assertNotIn('"', en)
            self.assertEqual(jp.count('&'), en.count('&'), 'keep the menu mnemonic: ' + jp)

    def test_command_line_patches_a_ysbin_and_never_the_source(self):
        out = os.path.join(self.tmp, 'new.ypf')
        before = T.read_bytes(self.path)
        code, text = T.run(enginetexts.main, '--ysbin', self.path, '--out', out)
        self.assertEqual(code, 0, text)
        self.assertEqual(T.read_bytes(self.path), before)
        new = ypf.Ypf(out)
        names = {e.name: new.read(e) for e in new.entries}
        self.assertEqual(len(names), 4)
        key = ystb.find_key(names.values())
        self.assertIn('Exit', [s for _, s in ystb.Ystb(names['ysbin\\yst00031.ybn'], key).strings()])

    def test_command_line_refuses_to_overwrite_its_input(self):
        code, _ = T.run(enginetexts.main, '--ysbin', self.path, '--out', self.path)
        self.assertNotEqual(code, 0)

    def test_command_line_writes_nothing_when_a_text_is_missing(self):
        out = os.path.join(self.tmp, 'new.ypf')
        T.run(enginetexts.main, '--ysbin', self.path, '--out', out)
        out2 = os.path.join(self.tmp, 'second.ypf')
        code, _ = T.run(enginetexts.main, '--ysbin', out, '--out', out2)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(out2))

    def test_applysheet_applies_them_unless_told_not_to(self):
        root = os.path.join(self.tmp, 'g2')
        make_engine_game(root)
        sheet = os.path.join(self.tmp, 'sheet.xlsx')
        import extractsheet
        code, text = T.run(extractsheet.main, '--game', root, '--out', sheet)
        self.assertEqual(code, 0, text)
        for flag, expect_exit in (([], True), (['--no-engine-texts'], False)):
            out = os.path.join(self.tmp, 'patch' + ('_a' if expect_exit else '_b'))
            code, text = T.run(applysheet.main, '--sheet', sheet, '--game', root, '--out', out, '--apply', *flag)
            self.assertIn(code, (0, None), text)
            produced = os.path.exists(os.path.join(out, T.DATA, 'pac', 'ysbin.ypf'))
            self.assertEqual(produced, expect_exit, text)


if __name__ == '__main__':
    unittest.main()
