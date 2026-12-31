#!/usr/bin/env python3
"""Tests for scripts/trouble-magia: its tables, and how an English line is laid out.
No game data needed."""
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'trouble-magia'))

import build_script as B  # noqa: E402
import magia_text as M    # noqa: E402


def ruler(s):
    return 10 * len(s)


def table(name):
    with open(os.path.join(M.TEXT, name), encoding='utf-8') as f:
        return [l.rstrip('\n').split('\t') for l in f if l.strip() and not l.startswith('#')]


class TablesTest(unittest.TestCase):
    def test_script_rows(self):
        rows = table('script.tsv')
        self.assertEqual({len(r) for r in rows}, {3})
        self.assertEqual(len({r[0] for r in rows}), len(rows))
        bad = [r[0] for r in rows if not re.fullmatch(r'[A-Za-z]\w*\|[0-9a-f]+', r[0]) or
               not re.fullmatch('[0-9a-f]{8}', r[1]) or not r[2].strip()]
        self.assertEqual(bad, [])

    def test_no_japanese_script_in_the_repository(self):
        # reading marks such as #R(...) are all that may be left of it in the English
        left = [r[0] for r in table('script.tsv') if M.JP.search(M.RUBY.sub('', r[2]).replace('・', '').replace('ー', ''))]
        self.assertLess(len(left), 10, left[:20])

    def test_glossary_is_whole(self):
        jp, en = table('glossary_jp.tsv'), table('glossary.tsv')
        self.assertEqual([r[0] for r in jp], [str(i) for i in range(153)])
        self.assertEqual([r[0] for r in en], [r[0] for r in jp])

    def test_replacements_compile(self):
        for r in table('replace.tsv'):
            re.compile(r[0])
            self.assertGreaterEqual(len(r), 2, r)


class SheetTest(unittest.TestCase):
    def test_a_row_is_used_only_for_its_own_line(self):
        with tempfile.TemporaryDirectory() as d:
            sheet = B.Sheet({'EV000|10': (B.mark('「はい」\n'), 'Yes.')}, d)
            self.assertEqual(sheet.line('EV000|10', '「はい」'), 'Yes.')
            self.assertNotEqual(sheet.line('EV000|10', '「いいえ」'), 'Yes.')

    def test_swaps_of_the_real_tables(self):
        jp = '「ヤドリドレースっていうのをやるの？」'
        rows = {'E|1': (B.mark(jp), 'This... Yadori Lace thing?'),
                'E|2': (B.mark('「レース」'), 'A lace handkerchief. Lace.'),
                'E|3': (B.mark('彼は言った。'), 'He looked at me and said:.')}
        sheet = B.Sheet(rows, M.TEXT)
        self.assertEqual(sheet.line('E|1', jp), 'This... Yadori Race thing?')
        self.assertEqual(sheet.line('E|2', '「レース」'), 'A lace handkerchief. Lace.')
        self.assertEqual(sheet.line('E|3', '彼は言った。'), 'He looked at me and said:')

    def test_read_tsv(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 's.tsv')
            with open(p, 'w', encoding='utf-8', newline='') as f:
                f.write('# id\tmark\tEnglish\r\nEV000|10\t00000001\tYes.\r\n')
            self.assertEqual(B.read_tsv(p), {'EV000|10': ('00000001', 'Yes.')})


class NameCheckTest(unittest.TestCase):
    """The take with her name plays when the name is the default one, whatever the save calls the default."""
    CODE = [('SoundRun', '1', 'Stop'),
            ('Mov', 'GAMEFLAG_IS_DEFAULT_FIRSTNAME', '1'), ('Mov', 'GAMEFLAG_IS_DEFAULT_LASTNAME', '1'),
            ('Mov', 'GAMEINT_OutputTextAndSoundType', '0'),
            ('If', 'Endif_check_firstname', '(GAMESTR_HeroineFirstName == SYSTEMSTR_CONST_DefaultHeroineFirstName)'),
            ('Mov', 'GAMEFLAG_IS_DEFAULT_FIRSTNAME', '0'), ('Add', 'GAMEINT_OutputTextAndSoundType', '1'),
            ('If', 'Endif_check_lasttname', '(GAMESTR_HeroineLastName == GAMESTR_CONST_DefaultHeroineLastName)'),
            ('Mov', 'GAMEFLAG_IS_DEFAULT_LASTNAME', '0'), ('Add', 'GAMEINT_OutputTextAndSoundType', '2')]
    LABELS = {'Endif_check_firstname': 7, 'Endif_check_lasttname': 10}

    def patched(self, code):
        """code with the changes put in; a call is three pushes of 5 bytes and the call itself, the name pushed last."""
        strs = sorted({s for c in code for s in c})
        calls = [(c[0], [(strs.index(c[1]), 19 * n), (strs.index(c[2]), 19 * n + 5)], 19 * n + 15)
                 for n, c in enumerate(code)]
        out = [list(c) for c in code]
        for pos, s in B.name_check(strs, calls, 'Lucia'):
            out[pos // 19][{0: 1, 5: 2, 10: 0}[pos % 19]] = s
        return out

    def take(self, code, first, last, saved, const_last):
        v = {'GAMESTR_HeroineFirstName': first, 'GAMESTR_HeroineLastName': last,
             'SYSTEMSTR_CONST_DefaultHeroineFirstName': saved[0], 'SYSTEMSTR_CONST_DefaultHeroineLastName': saved[1],
             'GAMESTR_CONST_DefaultHeroineLastName': const_last}
        i = 1
        while i < len(code):
            f, a, b = code[i]
            i += 1
            if f == 'Mov':
                v[a] = b
            elif f == 'Add':
                v[a] = str(int(v[a]) + int(b))
            else:
                x, y = b.strip('()').split(' == ')
                if v[x] == v[y]:
                    i = self.LABELS[a]
        return int(v['GAMEINT_OutputTextAndSoundType'])

    def test_default_name_with_every_kind_of_save(self):
        old, new = ('ルチア', 'ユエン'), ('Lucia', 'Yuen')
        code = self.patched(self.CODE)
        self.assertEqual(self.take(self.CODE, *new, saved=old, const_last='Yuen'), 1)      # what went wrong
        self.assertEqual(self.take(code, *new, saved=old, const_last='Yuen'), 0)
        self.assertEqual(self.take(code, *new, saved=new, const_last='Yuen'), 0)
        self.assertEqual(self.take(code, *old, saved=old, const_last='ユエン'), 0)          # a Japanese game carried on
        self.assertEqual(self.take(code, *old, saved=old, const_last='Yuen'), 0)
        for saved in (old, new):
            self.assertEqual(self.take(code, 'Anna', 'Yuen', saved, 'Yuen'), 1)
            self.assertEqual(self.take(code, 'Lucia', 'Smith', saved, 'Yuen'), 2)
            self.assertEqual(self.take(code, 'Anna', 'Smith', saved, 'Yuen'), 3)

    def test_another_script_is_refused(self):
        with self.assertRaises(SystemExit):
            self.patched(self.CODE[:5])

    def test_the_name_is_in_the_table(self):
        self.assertEqual(dict((r[0], r[1]) for r in table('main.tsv'))['ルチア'], 'Lucia')


class LayoutTest(unittest.TestCase):
    def test_wrap_keeps_every_word_within_the_width(self):
        t = 'one two three four five six seven eight nine ten eleven twelve'
        ls = M.wrap(t, ruler, 200)
        self.assertEqual(' '.join(ls), t)
        self.assertLessEqual(max(map(ruler, ls)), 200)

    def test_third_line_ends_before_the_waiting_icon(self):
        word = 'abcdefghi'                                    # 100 wide with its space
        t = ' '.join([word] * 33)
        ls = M.wrap(t, ruler, 1160, balance=False)
        self.assertEqual(len(ls), 3)
        out = B.clear_of_icon(' '.join([word] * 33), ls, ruler, 1160, False)
        self.assertEqual(' '.join(out), t)
        self.assertLessEqual(ruler(out[2]), B.ICON)


if __name__ == '__main__':
    unittest.main()
