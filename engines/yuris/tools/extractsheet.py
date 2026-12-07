# -*- coding: utf-8 -*-
"""extractsheet.py - extract the translatable text of a YU-RIS game into an .xlsx sheet.

    python extractsheet.py --game "D:/Apps/monochrome wizard" --out sheet.xlsx

Read-only: nothing in the game folder is changed. Fill the yellow vi_text columns, then
turn the sheet back into game files with applysheet.py.

Tabs: Index, Names, Glossary, System, one tab per story script, one per bonus story and
the readme. Story tabs have one row per line of text:
    record_id, category, script, line_no, label, speaker_jp, speaker_vi, bracket,
    jp_text, vi_text, voice, note
"""
import argparse
import collections
import os
import re
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import ystb
import ysheet
from ysheet import BACKLOG_CLOSE, BACKLOG_LABELS, STORY_COLS, clean

CONFIRM_CAPTION = '確認'   # the title bar the engine's confirmation dialogs share (compiled scripts only)

HEAD_FILL = PatternFill('solid', fgColor='DDE6F0')
VI_FILL = PatternFill('solid', fgColor='FFF9E5')
HEAD_FONT = Font(bold=True)
WRAP = Alignment(wrap_text=True, vertical='top')
TOP = Alignment(vertical='top')


class Counter:
    n = 0

    @classmethod
    def next(cls):
        cls.n += 1
        return cls.n


def collect(game):
    """Everything that goes into the sheet, as plain lists."""
    names = ysheet.load_names(game)
    names_sorted = sorted(names, key=len, reverse=True)
    Counter.n = 0

    # ---- story scripts
    story_tabs, speaker_count, tips_refs, stats = [], collections.Counter(), collections.defaultdict(list), {}
    for scr, path, text in game.story_scripts():
        units, info = ysheet.parse_story(text, names_sorted)
        stats[scr] = info
        rows = []
        for u in units:
            if u.speaker:
                speaker_count[u.speaker] += 1
            rows.append([Counter.next(), u.category, scr, u.line_no, u.label, u.speaker, '', u.bracket, u.jp, '', u.voice, u.note])
        story_tabs.append((scr, rows))
        for ln, raw in enumerate(text.split('\n'), 1):
            s = raw.rstrip('\r')
            cmd, spans = ysheet.split_call(s)
            if cmd == 'TIPS.SET' and spans:
                a, b, _ = ysheet.inner(s, spans[0])
                tips_refs[s[a:b]].append('%s:%d' % (scr, ln))

    # ---- bonus stories and the readme
    bonus_tabs = []
    for tab, p in game.bonus:
        lines, _, _ = ysheet.read_text_file(p, 'utf-8-sig')
        rows = []
        for ln, raw in enumerate(lines, 1):
            s = ysheet.bonus_line(raw)
            if s is not None:
                rows.append([Counter.next(), 'text', tab, ln, '', '', '', '', s, '', '', 'file: ' + os.path.basename(p)])
        bonus_tabs.append((tab, rows))
    for p in game.manual:
        lines, _, _ = ysheet.read_text_file(p, 'cp932')
        rows = []
        for ln, raw in enumerate(lines, 1):
            s = ysheet.manual_line(raw)
            if s is not None:
                rows.append([Counter.next(), 'text', ysheet.MANUAL_TAB, ln, '', '', '', '', s, '', '', 'file: readme next to the exe'])
        bonus_tabs.append((ysheet.MANUAL_TAB, rows))

    # ---- glossary (TIPS)
    gloss, pending = [], None
    for ln, l in enumerate(game.script_file('userdefine/用語解説リスト定義.txt').split('\n'), 1):
        t = l.strip(' \t\u3000\r')
        if t.startswith('//'):
            continue
        m = re.match(r'\\TIPS\.TX\.DEF\("(.*)"\)$', t)
        if m:
            pending = (ln, m.group(1))
            continue
        m = re.match(r'\\TIPS\.DEF\("(.*)"\)$', t)
        if m and pending:
            gloss.append((len(gloss) + 1, pending[0], m.group(1), pending[1]))
            pending = None

    # ---- system strings
    system = []

    def sysrow(cat, src, ln, key, jp, note=''):
        system.append([len(system) + 1, cat, src, ln, key, jp, '', note])

    def labelled(fname, lab_cmd, name_cmd, cat, src):
        lab = ''
        for ln, l in enumerate(game.script_file(fname).split('\n'), 1):
            t = l.strip(' \t\u3000\r')
            if t.startswith('//'):
                continue
            m = re.match(r'\\%s\("(.*)"\)' % lab_cmd, t)
            if m:
                lab = m.group(1)
                continue
            m = re.match(r'\\%s\("(.*)"\)' % name_cmd, t)
            if m:
                sysrow(cat, src, ln, lab, m.group(1))

    labelled('userdefine/エンディングリスト鑑賞モードリスト定義.txt', 'ENDMODE.LABEL', 'ENDMODE.NAME',
             'ending_title', 'ending list (extra mode)')
    labelled('userdefine/シーン鑑賞モードリスト定義.txt', 'RPMODE.LABEL', 'RPMODE.NAME',
             'scene_title', 'scene recall list (extra mode)')
    # scene-recall rows that reuse an ending title: ask for the identical translation
    ending = {r[5]: r[4] for r in system if r[1] == 'ending_title'}
    for r in system:
        if r[1] == 'scene_title' and r[5].strip() in {k.strip() for k in ending}:
            key = next(v for k, v in ending.items() if k.strip() == r[5].strip())
            r[7] = 'same title as ending %s - translate it identically' % key
    for ln, l in enumerate(game.script_file('puserdefine/確認定義.txt').split('\n'), 1):
        t = l.strip(' \t\u3000\r')
        m = re.match(r'\$T\((13,\d+)\)\s*=\s*"([^"]*)"', t)
        if m and ysheet.JP.search(m.group(2)):
            sysrow('confirm_message', 'confirmation dialogs', ln, 'T(%s)' % m.group(1), m.group(2))
    day = {'45': 'Sun', '46': 'Mon', '47': 'Tue', '48': 'Wed', '49': 'Thu', '50': 'Fri', '51': 'Sat'}
    for ln, l in enumerate(game.script_file('puserdefine/セーブロード定義.txt').split('\n'), 1):
        t = l.strip(' \t\u3000\r')
        m = re.match(r'\$T\(11,(4[5-9]|5[01])\)\s*=\s*"([^"]*)"', t)
        if m:
            sysrow('weekday', 'save/load screen', ln, 'T(11,%s)' % m.group(1), m.group(2), 'shown in save slots (%s)' % day[m.group(1)])
    for ln, l in enumerate(game.script_file('eris/scene/gamemain/es_ショートカット処理.txt').split('\n'), 1):
        m = re.search(r'DIALOG\[STR="([^"]*)"\s+CAPTION="([^"]*)"', l)
        if m:
            sysrow('exit_dialog', 'quit dialog (engine)', ln, 'STR', m.group(1))
            sysrow('exit_dialog', 'quit dialog (engine)', ln, 'CAPTION', m.group(2), 'title bar of the quit dialog')
    # the title bar of the confirmation dialogs lives only in the compiled scripts
    arc = game.archive('ysbin')
    raw = {e.name: arc.read(e) for e in arc.entries}
    key = ystb.find_key(raw.values())
    scripts = {n: ystb.Ystb(d, key) for n, d in sorted(raw.items()) if d[:4] == b'YSTB'}
    if any(y.dialog_strings(CONFIRM_CAPTION) for y in scripts.values()):
        sysrow('confirm_caption', 'confirmation dialogs', '', 'CAPTION', CONFIRM_CAPTION,
               'title bar of every confirmation dialog (drawn by Windows: write it in English)')
    # the label the backlog puts round a choice: `＜選択肢：` + the chosen text + `＞`. It is built in a compiled
    # script by an expression, so it is no argument of its own; the closing mark is the literal right after the label
    seen = set()
    for n, y in scripts.items():
        lits = y.literals()
        for i, (_, t) in enumerate(lits):
            for jp in ([t] if t in BACKLOG_LABELS else []) + ([lits[i + 1][1]] if t == BACKLOG_LABELS[0] and i + 1 < len(lits)
                                                              and lits[i + 1][1].strip() == BACKLOG_CLOSE else []):
                short = n.replace('\\', '/').split('/')[-1]
                if (short, jp.strip()) not in seen:
                    seen.add((short, jp.strip()))
                    sysrow('backlog_label', 'backlog entry of a choice', '', short, jp.strip(),
                           'drawn by the game font; the backlog shows opening label + the chosen text + closing mark. '
                           'Every copy of this text in the script is replaced')

    return {'names': names, 'speaker_count': speaker_count, 'story': story_tabs, 'bonus': bonus_tabs,
            'gloss': gloss, 'tips_refs': tips_refs, 'system': system, 'stats': stats}


# ---------------------------------------------------------------- workbook
def put(ws, r, c, v):
    cell = ws.cell(row=r, column=c)
    if isinstance(v, str):
        v = clean(v)
        cell.value = v
        if v.startswith(('=', '+', '-', '@')):
            cell.data_type = 's'
    else:
        cell.value = v
    return cell


def write_table(ws, headers, rows, widths, wrap_cols, vi_cols):
    for c, h in enumerate(headers, 1):
        cell = put(ws, 1, c, h)
        cell.font = HEAD_FONT
        cell.fill = HEAD_FILL
    for r, row in enumerate(rows, 2):
        for c, v in enumerate(row, 1):
            cell = put(ws, r, c, v)
            cell.alignment = WRAP if headers[c - 1] in wrap_cols else TOP
            if headers[c - 1] in vi_cols:
                cell.fill = VI_FILL
    for c, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(c)].width = w
    ws.freeze_panes = 'A2'
    if rows:
        ws.auto_filter.ref = 'A1:%s%d' % (get_column_letter(len(headers)), len(rows) + 1)


def build(game, out):
    d = collect(game)
    wb = Workbook()
    ws_index = wb.active
    ws_index.title = 'Index'

    ws = wb.create_sheet('Names')
    name_rows = []
    for nm, (disp, var) in d['names'].items():
        note = ''
        if var:
            note = 'replaced in game by the name the player types (variable G(%s)); the sheet cell is for your own glossary' % var
        name_rows.append([nm, disp or '', d['speaker_count'].get(nm, 0), '', note])
    name_rows.sort(key=lambda r: -r[2])
    write_table(ws, ['speaker_jp', 'name_window_jp', 'dialogue_lines', 'name_vi', 'note'], name_rows,
                [18, 18, 14, 22, 70], ['note'], ['name_vi'])

    ws = wb.create_sheet('Glossary')
    g_rows = []
    for no, ln, title, textjp in d['gloss']:
        refs = d['tips_refs'].get(title, [])
        g_rows.append([no, title, '', textjp, '', len(refs), ', '.join(refs[:6]) + (' ...' if len(refs) > 6 else ''),
                       'title is the key used by \\TIPS.SET("%s") in the scripts; \\N = line break, keep it' % title])
    write_table(ws, ['entry', 'title_jp', 'title_vi', 'text_jp', 'text_vi', 'tips_set_refs', 'tips_set_at', 'note'], g_rows,
                [7, 22, 22, 70, 70, 10, 30, 50], ['title_jp', 'title_vi', 'text_jp', 'text_vi', 'note'], ['title_vi', 'text_vi'])

    ws = wb.create_sheet('System')
    write_table(ws, ['id', 'category', 'source', 'line_no', 'key', 'jp_text', 'vi_text', 'note'], d['system'],
                [6, 16, 28, 8, 24, 55, 55, 40], ['jp_text', 'vi_text', 'note'], ['vi_text'])

    index_rows = []
    for tab, rows in d['story'] + d['bonus']:
        if not rows:
            continue
        ws = wb.create_sheet(tab)
        write_table(ws, STORY_COLS, rows, [9, 12, 12, 8, 20, 14, 14, 8, 62, 62, 22, 30], ['jp_text', 'vi_text', 'note'],
                    ['vi_text', 'speaker_vi'])
        kinds = collections.Counter(r[1] for r in rows)
        index_rows.append((tab, len(rows), sum(len(r[8]) for r in rows), kinds))

    ws = ws_index
    put(ws, 1, 1, '%s - translation sheet' % os.path.basename(game.root).title()).font = Font(bold=True, size=14)
    lines = [
        'Source: %s (YU-RIS engine, YPF v500). Extracted read-only; no game file was changed.' % game.root.replace('\\', '/'),
        'Fill the yellow vi_text / speaker_vi / title_vi / text_vi / name_vi columns. Leave jp_text, line_no and key columns untouched: they are how a translation is mapped back.',
        'dialogue rows: the speaker is its own column and the outer brackets (see bracket) are NOT in jp_text; translate the words only. Brackets are put back when the sheet is applied.',
        'Keep inline codes exactly as written: \\r and \\R (line break), \\N (line break in glossary), \\TXSG(101) / \\TXSG(102) (the player\'s typed surname / given name).',
        'choice rows are the buttons of one \\SEL(...) line (note says "choice 1 of 2"). Their brackets belong to the text and stay in jp_text.',
        'Lines that hold no letter/kana/kanji (e.g. "......" or a lone "?") are left out; they need no translation and stay as they are in the game.',
        'Not in this sheet: menu/button/title-screen art, CG captions and the staff list are images (cgsys*.ypf); voice and music are audio.',
    ]
    for i, l in enumerate(lines, 3):
        put(ws, i, 1, l)
    r0 = 3 + len(lines) + 1
    for c, h in enumerate(['tab', 'rows', 'chars', 'dialogue', 'thought', 'narration', 'choice', 'input', 'text'], 1):
        cell = put(ws, r0, c, h)
        cell.font = HEAD_FONT
        cell.fill = HEAD_FILL
    extra = [('Names', len(name_rows), 0, collections.Counter()), ('Glossary', len(g_rows), 0, collections.Counter()),
             ('System', len(d['system']), 0, collections.Counter())]
    rr = r0 + 1
    for tab, n, chars, kinds in extra + index_rows:
        vals = [tab, n, chars or '', kinds.get('dialogue', ''), kinds.get('thought', ''), kinds.get('narration', ''),
                kinds.get('choice', ''), sum(v for k, v in kinds.items() if k.startswith('input')) or '', kinds.get('text', '')]
        for c, v in enumerate(vals, 1):
            put(ws, rr, c, v)
        rr += 1
    put(ws, rr, 1, 'TOTAL story + bonus rows').font = HEAD_FONT
    put(ws, rr, 2, sum(x[1] for x in index_rows)).font = HEAD_FONT
    put(ws, rr, 3, sum(x[2] for x in index_rows)).font = HEAD_FONT
    ws.column_dimensions['A'].width = 26
    for c in range(2, 10):
        ws.column_dimensions[get_column_letter(c)].width = 11

    wb.save(out)
    return d, index_rows


def main(argv=None):
    ap = argparse.ArgumentParser(description='Extract the text of a YU-RIS game into a translation sheet (read-only).')
    ap.add_argument('--game', required=True, help='game folder (the one holding the .exe and the data folder)')
    ap.add_argument('--out', help='sheet to write (default: <game folder name>_translation_sheet.xlsx here)')
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    game = ysheet.Game(a.game)
    out = a.out or '%s_translation_sheet.xlsx' % os.path.basename(game.root).replace(' ', '')
    d, index_rows = build(game, out)
    tot = collections.Counter()
    for tab, n, chars, kinds in index_rows:
        tot.update(kinds)
    print('saved', out)
    print('names', len(d['names']), 'glossary', len(d['gloss']), 'system', len(d['system']))
    print('rows', sum(x[1] for x in index_rows), dict(tot))
    print('skipped no-text lines', sum(s['notext'] for s in d['stats'].values()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
