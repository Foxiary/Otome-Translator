# -*- coding: utf-8 -*-
"""build.py - make the whole English mod of Trouble Magia (01000BB01CB8A000, v0) with one command.

    python build.py --nsp <game.nsp> [--keys prod.keys] [--sheet <workbook.xlsx>] [--out mod]

Text comes from text/*.tsv: script.tsv (or the workbook, when there is one) and
the smaller tables, which win over it. The pictures are redrawn from the game's
own by art/; a ui_en/ or pics_en/ folder of finished pictures is used instead
when it is there. The game's files are taken out of the NSP into work/ the
first time. Every step checks its own result and stops the build on an error;
the game's files are never changed.
"""
import argparse
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from magia_text import HERE, LIB, TEXT

TID = '01000BB01CB8A000'
WORKBOOK = os.path.join(HERE, 'Translation_EN_v3.xlsx')
SCREENS = ['trm_' + s for s in (
    'adv_dialog adv_dic adv_flick adv_menu bak cg cg_view chap dic end losa mov mus nam opt opt_cv opt_sv pri '
    'pri_word spec sta ttl ttm').split()] + \
    ['trm_sttl_chr00_%02d' % n for n in range(7)] + \
    ['trm_sttl_chr%02d%s' % (n, m) for n in range(1, 6) for m in ('', '_merry')]
BUBBLES = ['pro' + n for n in '1 2 3 3b 4 4b 4c 5 6 7 8'.split()]
FACES = ['ALGER.TTF', 'timesbd.ttf', 'Candara.ttf', 'Candarab.ttf']


def run(what, *cmd):
    p = subprocess.run([sys.executable, '-X', 'utf8'] + [str(c) for c in cmd], cwd=HERE, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, encoding='utf-8', errors='replace')
    if p.returncode:
        raise RuntimeError('%s: LOI\n%s' % (what, p.stdout[-3000:]))
    print('   xong:', what, flush=True)
    return p.stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--nsp', help='the base game; not needed when work/jp is already there')
    ap.add_argument('--keys', help='prod.keys (default: ~/.switch/prod.keys)')
    ap.add_argument('--sheet', default=WORKBOOK if os.path.isfile(WORKBOOK) else os.path.join(TEXT, 'script.tsv'),
                    help='the script in English: the workbook (.xlsx) or a script.tsv')
    ap.add_argument('--out', default=os.path.join(HERE, 'mod'))
    a = ap.parse_args()
    work = os.path.join(HERE, 'work')
    jp, drawn = os.path.join(work, 'jp'), os.path.join(work, 'drawn')
    out = os.path.join(os.path.abspath(a.out), TID)
    romfs, exefs = os.path.join(out, 'romfs'), os.path.join(out, 'exefs')
    lib = lambda n: os.path.join(LIB, n)
    ss, image = os.path.join(jp, 'spec_win', 'ssdata'), os.path.join(jp, 'spec_win', 'image')
    ui, pics = os.path.join(HERE, 'ui_en'), os.path.join(HERE, 'pics_en')
    draw_ui, draw_pics = not os.path.isdir(ui), not os.path.isdir(pics)

    if not os.path.exists(a.sheet):
        raise SystemExit('khong thay ' + a.sheet)
    if draw_ui or draw_pics:
        fonts = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'Fonts')
        lack = [f for f in FACES if not os.path.isfile(os.path.join(fonts, f))]
        if lack:
            raise SystemExit('Ve lai hinh can cac font cua Windows / Office, con thieu: ' + ', '.join(lack))

    need = ['common/script.memfs', 'common/script.membody'] + \
           ['spec_win/font/%s.font.memfs' % f for f in ('standard', 'standard_outline')] + \
           ['spec_win/ssdata/%s.%s' % (s, e) for s in SCREENS for e in ('memfs', 'membody')]
    if draw_pics:
        need += ['spec_win/image/boot.memfs', 'spec_win/image/boot.membody'] + \
                ['spec_win/image/scenario/cut/%s.png' % n for n in BUBBLES]
    missing = [n for n in need if not os.path.exists(os.path.join(jp, n))]
    if missing or not os.path.exists(os.path.join(jp, 'exefs', 'main')):
        if not a.nsp:
            raise SystemExit('Lan dau chay can --nsp <file game .nsp> (va prod.keys)')
        print('1. Lay file goc tu NSP')
        keys = ['--keys', a.keys] if a.keys else []
        run('romfs', lib('nsp.py'), 'romfs', a.nsp, jp, *(need + keys))
        run('exefs', lib('nsp.py'), 'exefs', a.nsp, os.path.join(jp, 'exefs'), *keys)

    print('2. Font, hinh goc')
    font = os.path.join(romfs, 'spec_win', 'font')
    std = os.path.join(font, 'standard.font.memfs')
    cells = os.path.join(work, 'ui')

    def fonts():
        run('font', 'shrink_font.py', '--jp', os.path.join(jp, 'spec_win', 'font'), '--out', font, '--scale', 80)

    def export(s):
        w = os.path.join(cells, s)
        if os.path.isdir(w):
            shutil.rmtree(w)
        run(s + ' lay ra', lib('sprite.py'), 'export', os.path.join(ss, s + '.memfs'), w)

    def together(*jobs):
        with ThreadPoolExecutor(5) as ex:
            for j in [ex.submit(*x) for x in jobs]:
                j.result()

    together((fonts,), *[(export, s) for s in SCREENS])

    print('3. Thoai, chuong trinh, hinh')
    run('ten muc tu dien', 'mkterms.py', TEXT)

    def script():
        d = os.path.join(romfs, 'common')
        os.makedirs(d, exist_ok=True)
        print(run('thoai', 'build_script.py', '--jp', os.path.join(jp, 'common'), '--sheet', a.sheet, '--out', d,
                  '--font', std, '--text', TEXT, '--report', os.path.join(work, 'report.csv')).strip().split('\n')[0])

    def program():
        os.makedirs(exefs, exist_ok=True)
        run('chuong trinh', 'build_main.py', '--jp', os.path.join(jp, 'exefs', 'main'), '--out',
            os.path.join(exefs, 'main'), '--font', std, '--text', TEXT)

    def draw_screens():
        if os.path.isdir(drawn):
            shutil.rmtree(drawn)
        for n in ('draw_ui.py', 'draw_logo.py', 'draw_thumb.py'):       # the thumbnail holds the finished logo
            run(n, os.path.join('art', n), '--src', cells, '--out', drawn)

    def pictures():
        d = os.path.join(romfs, 'spec_win', 'image')
        if draw_pics:
            os.makedirs(d, exist_ok=True)
            run('trang dau, bong thoai', os.path.join('art', 'draw_pics.py'), '--jp', image, '--out', d)
        else:
            shutil.copytree(pics, d, dirs_exist_ok=True)

    together((script,), (program,), (pictures,), *([(draw_screens,)] if draw_ui else []))

    def screen(s):
        shutil.copytree(os.path.join(drawn if draw_ui else ui, s), os.path.join(cells, s), dirs_exist_ok=True)
        d = os.path.join(romfs, 'spec_win', 'ssdata')
        os.makedirs(d, exist_ok=True)
        run(s, lib('sprite.py'), 'import', os.path.join(ss, s + '.memfs'), os.path.join(cells, s), '--out', d, '--apply')

    together(*[(screen, s) for s in SCREENS])
    for d, _, fs in os.walk(out):                    # copies the steps keep of an earlier build
        for f in fs:
            if '.bak' in f:
                os.remove(os.path.join(d, f))
    print('XONG ->', out)


if __name__ == '__main__':
    main()
