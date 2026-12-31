"""Redraw every Japanese label of the UI screens in English.
python draw_ui.py --src <export folder> --out <work folder>   (one folder per screen)"""
import argparse, glob, os, re, shutil, sys
from multiprocessing import Pool
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drawlib as D

HERE = os.path.dirname(os.path.abspath(__file__))
TEXT = os.path.normpath(os.path.join(HERE, '..', 'text'))
WHITE = (255, 255, 255)
PURPLE = (88, 19, 181)


def names():
    out = {}
    for l in open(os.path.join(TEXT, 'names.tsv'), encoding='utf-8'):
        if '\t' in l and not l.startswith('# '):
            a, b = l.rstrip('\n').split('\t')[:2]
            out[a] = b
    return out


def titles():
    out = {}
    for l in open(os.path.join(TEXT, 'main.tsv'), encoding='utf-8'):
        if '\t' in l and not l.startswith('# '):
            a, b = l.rstrip('\n').split('\t')[:2]
            out[a] = b.strip()
    return out


# --- what is drawn where: (screen, cell or texture, kind, arguments) -----------
JOBS = []


def job(screen, cell, kind, *a, **k):
    JOBS.append((screen, cell, kind, a, k))


def hint(screen, cell, *parts):
    """Button hints: (x where the words start, room to the right end, words)."""
    job(screen, cell, 'hint', *parts)


OK, BACK, SEL, SW, RST = 'OK', 'Back', 'Select', 'Switch', 'Reset'
for s, c in [('trm_adv_menu', 'adv_menu_setu_btn_a'), ('trm_losa', 'losa_guide_a'), ('trm_nam', 'nam_guide_btn_a'),
             ('trm_opt', 'opt_guidebase_btn_a'), ('trm_chap', 'chap_guide_btn_a'), ('trm_mov', 'mov_guide_btn_a'),
             ('trm_pri', 'pri_cel_guide_btn_a'), ('trm_spec', 'spec_guide_btn_a'), ('trm_cg', 'trm_cg_guide_btn_a')]:
    hint(s, c, (36, None, OK))
for s, c in [('trm_adv_menu', 'adv_menu_setu_btn_b'), ('trm_bak', 'bak_guide_btn_b'), ('trm_losa', 'losa_guide_b'),
             ('trm_opt', 'opt_guidebase_btn_b_578_2818'), ('trm_opt_cv', 'opt_guidebase_voice_btn_b'),
             ('trm_opt_sv', 'opt_guidebase_voice_btn_b'), ('trm_chap', 'chap_guide_btn_b'), ('trm_dic', 'trm_dic_guide_btn_b'),
             ('trm_end', 'trm_end_guide_btn_b'), ('trm_mov', 'mov_guide_btn_b'), ('trm_pri', 'pri_cel_guide_btn_b'),
             ('trm_pri', 'pri_chrs_guide_btn_b'), ('trm_spec', 'spec_guide_btn_b'), ('trm_sta', 'sta_guide_btn_b'),
             ('trm_mus', 'mus_guide_text_btn_b'), ('trm_cg', 'trm_cg_guide_btn_b'), ('trm_cg_view', 'cg_view_guide_btn_b')]:
    hint(s, c, (37, None, BACK))
for s, c in [('trm_adv_menu', 'adv_menu_setu_btn_pls'), ('trm_losa', 'losa_guide_pls'), ('trm_nam', 'nam_guide_btn_pls'),
             ('trm_opt', 'opt_guidebase_btn_x_2256_2818'), ('trm_opt_cv', 'opt_guidebase_voice_txt_pls'),
             ('trm_opt_sv', 'opt_guidebase_voice_txt'), ('trm_chap', 'chap_guide_txt'), ('trm_chap', 'chap_comsel_guide_txt02'),
             ('trm_end', 'trm_end_guide_txt02'), ('trm_mov', 'mov_guide_btn_txt'), ('trm_pri', 'pri_cel_guide_btn_txt'),
             ('trm_spec', 'spec_guide_txt'), ('trm_sta', 'sta_guide_txt'), ('trm_mus', 'mus_guide_text'),
             ('trm_cg', 'trm_cg_guide_txt')]:
    hint(s, c, (38, None, SEL))
for s, c in [('trm_opt', 'opt_guidebase_btn_b_3458_2792'), ('trm_opt', 'opt_guidebase_txt_lr'),
             ('trm_chap', 'chap_comsel_guide_txt01'), ('trm_end', 'trm_end_guide_txt'), ('trm_mus', 'mus_guide_text_lr'),
             ('trm_cg', 'lrbtn_upd_guidebasetxt_lr'), ('trm_cg_view', 'cg_view_guide_txt')]:
    hint(s, c, (85, None, SW))
for s, c in [('trm_nam', 'nam_guide_btn_x'), ('trm_opt', 'opt_guidebase_btn_x_2838_2796'),
             ('trm_opt_cv', 'opt_guidebase_voice_btn_x'), ('trm_opt_sv', 'opt_guidebase_voice_btn_x')]:
    hint(s, c, (36, None, RST))
hint('trm_losa', 'losa_guide_lr_txt', (0, None, SW))
hint('trm_bak', 'bak_guide_btn_a', (36, None, 'Play Voice'))
hint('trm_bak', 'bak_guide_btn_y', (36, None, 'Jump to Scene'))
hint('trm_bak', 'bak_guide_txt', (42, 257, 'Oldest Entry'), (302, 513, 'Latest Entry'), (550, None, SEL))
hint('trm_opt_cv', 'opt_guidebase_voice_btn_a', (36, None, 'Test Voice'))
hint('trm_opt_sv', 'opt_guidebase_voice_btn_a', (36, None, 'Turn ON/OFF'))
hint('trm_dic', 'pri_dic_guide_btn_rs', (46, None, 'Scroll'))
hint('trm_dic', 'trm_dic_guide_txt', (86, 201, 'Section'), (239, None, 'Select Term'))
hint('trm_end', 'trm_end_guide_btn_a', (36, None, 'Replay Scene'))
hint('trm_pri', 'pri_chrs_guide_btn_a', (36, None, 'Play Voice'))
hint('trm_pri', 'pri_chrs_guide_btn_x', (36, None, 'Stop Voice'))
hint('trm_pri', 'pri_chrs_guide_btn_txt', (85, 372, 'Switch Character'), (410, None, SEL))
hint('trm_pri_word', 'pri_word_guide_btn_a', (36, None, 'Play Voice'))
hint('trm_pri_word', 'pri_word_guide_btn_b', (36, None, 'Close'))
hint('trm_pri_word', 'pri_word_guide_btn_l', (41, None, 'Oldest Entry'))
hint('trm_pri_word', 'pri_word_guide_btn_r', (42, None, 'Latest Entry'))
hint('trm_pri_word', 'pri_word_guide_btn_ls', (80, None, 'Turn Page'))
hint('trm_pri_word', 'pri_word_guide_btn_pls', (37, None, 'Hide Guide'))
hint('trm_pri_word', 'pri_word_guide_btn_rs', (46, None, 'Pick Voice'))
hint('trm_mus', 'mus_guide_text_btn_a', (36, None, 'Play'))
hint('trm_mus', 'mus_guide_text_btn_x', (36, None, 'Loop'))
hint('trm_mus', 'mus_guide_text_btn_y', (36, None, 'Stop'))
hint('trm_mus', 'mus_guide_text_btn_zr', (37, None, 'Shuffle'))
hint('trm_cg', 'trm_cg_guide_btn_x', (36, None, 'Replay Scene'))
hint('trm_cg_view', 'cg_view_guide_btn_a', (36, None, 'Variations'))
hint('trm_cg_view', 'cg_view_guide_btn_x', (36, None, 'Replay Scene'))
hint('trm_cg_view', 'cg_view_guide_btn_y', (36, None, 'Hide Guide'))
hint('trm_cg_view', 'cg_view_guide_stk_l', (36, None, 'Move Image'))
hint('trm_cg_view', 'cg_view_guide_stk_r', (36, None, 'Zoom In/Out'))

# help lines at the bottom of a screen: one line, flush left
LINES = {
    'trm_opt': {'opt_setu_sou01': 'Set the BGM volume', 'opt_setu_sou02': 'Set the movie volume',
                'opt_setu_sou03': 'Set the sound effect volume', 'opt_setu_sou04': 'Set the character voice volume',
                'opt_setu_sou05': 'Set up the system voice', 'opt_setu_sys01': 'Set how fast the text appears',
                'opt_setu_sys02': 'Set the skip mode', 'opt_setu_sys03': 'Set the skip speed',
                'opt_setu_sys04': 'Set whether skipping stops when a choice appears',
                'opt_setu_sys05': 'Set how fast the text advances in auto mode',
                'opt_setu_sys06': 'Set whether auto mode stops when a choice appears',
                'opt_setu_sys07': 'Set the opacity of the text window',
                'opt_setu_sys08': 'Turn the Love Catch display on or off',
                'opt_setu_sys09': "Turn the heroine's face graphic on or off",
                'opt_setu_sys10': 'Turn the touch effect on or off',
                'opt_setu_sys11': 'Turn the chapter title animation on or off'},
    'trm_opt_cv': {'opt_voice_setu': 'Set the character voice volume'},
    'trm_opt_sv': {'opt_sv_setu': 'Set up the system voice'},
    'trm_losa': {'losa_setu_txt_load': 'Choose a slot to load', 'losa_setu_txt_save': 'Choose a slot to save'},
    'trm_dic': {'trm_dic_setu': 'Look up what a term means'},
    'trm_spec': {'spec_setu_dic_txt': 'Look up terms', 'spec_setu_end_txt': 'See the list of endings',
                 'spec_setu_gal_txt': 'View the event CGs', 'spec_setu_mov_txt': 'Watch the movies',
                 'spec_setu_mus_txt': 'Listen to the BGM', 'spec_setu_pri_txt': 'Get to know the characters'},
}
for i, b in enumerate(['ZL button', 'L button', '\u2212 button', 'left stick', 'ZR button', 'R button', '+ button',
                       'X button', 'Y button', 'right stick'], 1):
    LINES['trm_opt']['opt_setu_btncus%02d' % i] = 'Set what the %s does during dialogue' % b
for i, b in enumerate(['up', 'down', 'left', 'right'], 1):
    LINES['trm_opt']['opt_setu_flickcus%02d' % i] = 'Set what flicking %s does during dialogue' % b
for s, d in LINES.items():
    for c, t in d.items():
        job(s, c, 'line', t, 'serif', 31)

# option names, in the lettering of the game's own BGM / SYSTEM VOICE
for i, t in enumerate(['TEXT SPEED', 'SKIP MODE', 'SKIP SPEED', 'STOP SKIP AT CHOICES', 'AUTO SPEED',
                       'STOP AUTO AT CHOICES', 'TEXT WINDOW OPACITY', 'LOVE CATCH', 'HEROINE FACE', 'TOUCH EFFECT',
                       'CHAPTER ANIMATION'], 1):
    job('trm_opt', 'opt_sys_com_%02d_off' % i, 'line', t, 'alg', 41, like='opt_sou_com_04_off', shadow=True)
    job('trm_opt', 'opt_sys_com_%02d_on' % i, 'halo', t, 'alg', 41, like='opt_sou_com_04_on', align='l', x=7)
for c, t in [('01', 'SKIP MODE'), ('03', 'PAUSE MOVIE'), ('05', 'AUTO'), ('07', 'SKIP MOVIE'), ('09', 'SKIP TEXT'),
             ('10', 'JUMP TO CHOICE')]:
    job('trm_opt', 'opt_btncus' + ('_' + c if c else '') + '!', 'line', t, 'alg', 47, align='c')
for p in ('trm_opt_flickcus', 'trm_opt_flickcus_ls'):
    for c, t in [('_00', 'NONE'), ('_04', 'HIDE WINDOW'), ('_12', 'JUMP TO CHOICE')]:
        job('trm_opt', p + c + '!', 'line', t, 'alg', 37, align='c')
for c, t in [('00', 'NONE'), ('01', 'MENU'), ('04', 'HIDE WINDOW'), ('12', 'JUMP TO CHOICE')]:
    for l in ('', 'l'):
        job('trm_adv_flick', 'trm_adv_flick_com' + c + l + '!', 'halo', t, 'alg', 42, like='trm_adv_flick_com05%s!' % l)
for a, t in [('kidoku', 'READ'), ('kyousei', 'ALL')]:
    b = 'opt_sys_btn_%s_' % a
    job('trm_opt', b + 'off_1', 'halo', t, 'alg', 36, like='opt_sys_btn_off_off_10', trim=2)
    job('trm_opt', b + 'onc_off_1', 'line', t, 'alg', 36, align='c')
    job('trm_opt', b + 'on_1', 'plate', t, 'alg', 36, (22, 8, 116, 52))
    job('trm_opt', b + 'onc_on_1', 'plate', t, 'alg', 36, (22, 8, 116, 52))
for s, c, t in [('trm_opt', 'opt_gage_btn_dark_6', 'Dark'), ('trm_opt', 'opt_gage_btn_light_6', 'Light'),
                ('trm_opt', 'opt_gage_btn_fast', 'Fast'), ('trm_opt', 'opt_gage_btn_slow', 'Slow'),
                ('trm_opt', 'opt_gage_btn_max', 'Max'), ('trm_opt', 'opt_gage_btn_min', 'Min'),
                ('trm_opt_cv', 'opt_gage_btn_max', 'Max'), ('trm_opt_cv', 'opt_gage_btn_min', 'Min')]:
    job(s, c, 'line', t, 'serif', 25, align='c', width=54)
for c, t in [('btn01', 'Arrows'), ('btn02', 'A Button'), ('btn03', 'B Button'), ('txt01', 'Move'),
             ('txt02', 'OK / Next Text'), ('txt03', 'Back / Hide Window')]:
    job('trm_opt', 'opt_btncus_subbase_' + c, 'line', t, 'serif', 25)
job('trm_opt', 'opt_btncus_pic', 'pic')
job('trm_opt', 'opt_manu_setutxt', 'halo', 'For other special controls, see the guide on each screen.', 'serif', 30)
job('trm_opt', 'opt_manu_txtbox01_body', 'body', [
    ('Lets you freely assign the buttons used on the dialogue screen.', 33),
    ('Change them under [BUTTON CUSTOM] in the OPTION menu.', 33),
    ('* The current button layout is shown on that same screen.', 27)])
job('trm_opt', 'opt_manu_txtbox02_body', 'body', [
    ('Lets you freely assign the flicks used on the dialogue screen.', 33),
    ('Change them under [FLICK CUSTOM] in the OPTION menu.', 33),
    ('* The current flicks are shown on that same screen, or when you touch and hold the dialogue screen.', 27)])
job('trm_opt', 'opt_dekimasen', 'halo', '* Some features are not available in the trial version', 'serif', 29, core=(255, 0, 0), tol=60)
job('trm_ttm', 'ttm_taiken_setu', 'halo', 'This is a trial version. Play data cannot be carried over to the full game.', 'serif', 29)
job('trm_ttl', 'trm_tk_mark', 'plate', 'TRIAL VERSION', 'alg', 50, (48, 12, 352, 68))

for i, t in enumerate(['A-B', 'C-D', 'E-F', 'G-J', 'K-L', 'M', 'N-Q', 'R', 'S', 'T-Z'], 1):      # as build_main.TABS
    for o in ('', '_on_2' if i == 6 else '_on'):
        job('trm_dic', 'trm_dic_tub_%02d%s' % (i, o), 'line', t, 'serif', 33 if len(t) == 1 else 29, align='c', width=54)

# names
JP = names()
JP['その他'], JP['全体音声'] = 'Others', 'All Voices'
CV = ['全体音声', 'イザヤ・クライン', 'ラルス・クロッツ', 'リカルド・サンテ', 'アレクセイ・エルディール', 'シオン・カルド',
      'グレース・カルド', 'アニス・ロシェット', 'メアリーゼ・ジルナドーレ', 'ランベルト・ガルディ', 'ヴェイン・ブルローク',
      'コルトン・ネイディス', 'エルギラ・ファルコニア', 'アシュリー・ルクレル', 'イリーナ・クライン', 'リンフォード・サンテ',
      'ケイリー・ブライアス', 'ジェラルド・エルディール', 'オリヴァー・ハミルトン', 'エア']
for i, n in enumerate(CV):
    job('trm_opt_cv', 'opt_sound_chricon_%02d_txt_off' % i, 'line', JP[n], 'sansb', 27, align='c')
    job('trm_opt_cv', 'opt_sound_chricon_%02d_txt_on' % i, 'halo', JP[n], 'sansb', 27, core=(220, 61, 214), tol=50)
for c, n in [('off_1926_866', 'オスタラ'), ('off_216_1188', 'その他')]:
    job('trm_opt_cv', 'opt_sound_chricon_20_txt_' + c, 'line', JP[n], 'sansb', 27, align='c')
for c, n in [('on_1916_1250', 'オスタラ'), ('on_1926_824', 'その他')]:
    job('trm_opt_cv', 'opt_sound_chricon_20_txt_' + c, 'halo', JP[n], 'sansb', 27, core=(220, 61, 214), tol=50)
for i in range(1, 6):
    job('trm_sta', 'sta_name_txt_chr%02d' % i, 'hint', (46, None, JP[CV[i]]), face='sansb', size=40, color=None, gap=6)
    job('trm_pri', 'pri_chrs_name_chr%02d' % i, 'line', JP[CV[i]], 'sansb', 36, align='c', turn=1.1)
    job('trm_adv_dialog', 'adv_dialog_txt_chr%02d' % i, 'line', JP[CV[i]].split()[0].upper(), 'alg', 38, align='c')
for i in range(1, 6):                               # the gallery's tabs, as its own OTHERS
    for o, k in (('off', 'line'), ('on', 'halo')):
        job('trm_cg', 'trm_cg_chrsel_name_chr%02d_%s' % (i, o), k, JP[CV[i]].split()[0].upper(), 'alg', 34, align='c')
for i, t in enumerate(['COMMON'] + [JP[CV[i]].split()[0].upper() for i in range(1, 6)]):
    job('trm_losa', 'losa_plate_chr%02d!' % i, 'plate', t + ' ROUTE', 'alg', 33, (356, 15, 640, 48), align='l', x=365,
        color=PURPLE)
for i, t in enumerate(['Name', 'Birthday', 'Favorite Food', 'Dislikes', 'Favorite Place', 'Days Off', 'The School',
                       'Magic', 'Student Council'], 1):
    for o in ('off', 'on'):
        job('trm_pri', 'pri_chrs_com%02d_txt_%s' % (i, o), 'line', t, 'serif', 30, align='c')
job('trm_adv_dic', 'adv_dic_stk_guide', 'halo', 'Scroll', 'serif', 36, box=(60, 0, 236, 58), align='l', x=69, core=PURPLE)
job('trm_ttl', 'trm_ttl_btn_txt', 'halo', 'Press to Start', 'serif', 37, box=(50, 0, 432, 52), align='l', x=60)
for c, t in [('n01', 'Enter your last name'), ('n02', 'Enter your first name'), ('ok', 'Use this name'),
             ('reset', 'Return to the default name')]:
    job('trm_nam', 'nam_setu_' + c, 'halo', t, 'serif', 32)

# titles
T = titles()
CH = {'00_00': '春、リーヴェル魔法学校へ', '00_01': 'ロゲイニングでハプニング', '00_02': '大荒れの魔法歌劇',
      '00_03': 'ドキドキの中間試験', '00_04': '雨の日と魔法研鑽会', '00_05': '建国祭のパーティー', '00_06': '夏休みの別荘',
      '01_08': '過保護なポエマー', '01_09': 'イザヤの秘密', '01_10': '告白', '01_11': '解放のカティルナ',
      '01_12': '雪の上の足跡', '01_happy': '血と泥とあたたかい手', '01_merry': 'これはこれでワンダフル',
      '02_08': '共鳴', '02_09': '期待するのは嫌なんだ', '02_10': '夢の破壊', '02_11': 'サナギの冬', '02_12': '貝継ぎの音色',
      '02_happy': '羽化と解けない魔法', '02_merry': '殻の中の幸せ', '03_08': '強さの証明', '03_09': '呪いを斬る剣',
      '03_10': '蒼い心たちの揺らぎ', '03_11': '魔法剣技大会', '03_12': 'あたたかな雫', '03_happy': '比翼の剣',
      '03_merry': '剣の中の世界', '04_08': 'メアリーゼとの勝負', '04_09': '光の舞踏会', '04_10': '襲撃',
      '04_11': '星降る夜の秘密', '04_12': '精霊の祝福', '04_happy': '手の中のきらめき', '04_merry': '届かないもの',
      '05_08': '死に向かう魔法使い', '05_09': '夕映えの追憶', '05_10': '今ここにいる理由', '05_11': '本当の気持ち',
      '05_12': 'やっぱり、君は', '05_happy': '奇跡を起こす魔法', '05_merry': 'おとぎ話のおわり'}
for k, jp in CH.items():
    r, n = k.split('_')
    job('trm_sttl_chr' + (k if r == '00' else r + ('_merry' if n == 'merry' else '')), 'sttl_chap_tit_chr' + k + '!',
        'halo', T[jp], 'sans', 66, track=.02, y=86)
for i, jp in enumerate(['酔いが醒めたら', '君がくれたもの', '王都騎士団への入団', '星に願いを', '医者の不養生'], 1):
    job('trm_pri_word', 'trm_pri_word_sttl_chr%02d!' % i, 'line', T[jp], 'sansb', 50, align='c')


# --- drawing -------------------------------------------------------------------
def find(root, screen, cell):
    if cell.endswith('!'):                          # a whole texture
        return os.path.join(root, screen, cell[:-1] + '.png')
    hits = glob.glob(os.path.join(root, screen, '*', cell + '.png'))
    if len(hits) != 1:
        raise LookupError("%s/%s: %d files" % (screen, cell, len(hits)))
    return hits[0]


def middle(im, core, tol=60):
    """Middle row of the letters of an original cell."""
    a = np.asarray(im).astype(int)
    on = (np.abs(a[:, :, :3] - np.array(core)).max(2) <= tol) & (a[:, :, 3] > 150)
    ys = np.nonzero(on.any(1))[0]
    return (ys[0] + ys[-1] + 1) / 2 if len(ys) else im.height / 2


def base_for(face, size, cy):
    return cy + D.cap(face) * size / 2


def put(shape, t, face, size, x, cy, align, maxw, squeeze=.8, track=0.0):
    m, b, s = D.fit(t, face, size, maxw, squeeze, track)
    return D.place(shape, [(m, b, x, base_for(face, s, cy), align)]), s


def draw(j, src):
    screen, cell, kind, a, k = j
    p = find(src, screen, cell)
    im = Image.open(p).convert('RGBA')
    W, H = im.size
    note = ''
    if kind == 'hint':
        face, size, gap = k.get('face', 'serif'), k.get('size', 30), k.get('gap', 5)
        out = np.asarray(im).copy()
        for x0, x1, t in a:
            box = (x0, 0, x1 or W, H)
            col = D.main_color(im, box)
            cy = middle(im.crop(box), col)
            out[:, x0:x1 or W] = 0
            room = (x1 or W) - x0 - gap - 1
            m, s = put((H, W), t, face, size, x0 + gap, cy, 'l', room, .74)
            f = np.asarray(D.flat(m, col))
            out = np.where(f[:, :, 3:] > 0, f, out)
            note += ' %s=%.0f' % (t, s)
        out = Image.fromarray(out, 'RGBA')
    elif kind == 'line':
        t, face, size = a
        like = Image.open(find(src, screen, k['like'])).convert('RGBA') if 'like' in k else im
        col = D.main_color(like)
        amax = int(np.asarray(im)[:, :, 3].max())
        al = k.get('align', 'l')
        W2 = k.get('width', W)
        shape = (H, W2)
        x = {'l': 0, 'c': W2 / 2, 'r': W2}[al]
        m, s = put(shape, t, face, size, x, middle(im, D.main_color(im)), al, W2 - 1, .76, k.get('track', 0))
        if k.get('turn'):
            m = m.rotate(k['turn'], Image.BICUBIC)
        out = D.flat(m, col, amax)
        note = ' %.0f' % s
    elif kind == 'halo':
        t, face, size = a
        like = Image.open(find(src, screen, k['like'])).convert('RGBA') if 'like' in k else im
        box = k.get('box', (0, 0, W, H))
        lk = like if 'like' in k else im.crop(box)
        core = k.get('core') or D.main_color(lk)
        tab = D.profile(lk, core, k.get('tol', 40))
        cy = k.get('y', middle(im.crop(box), k.get('core') or D.main_color(im.crop(box))))
        al = k.get('align', 'c')
        edge = sum(1 for v in tab[:, 3] if v > 60) + 1
        x = k.get('x', (box[0] + box[2]) / 2)
        room = box[2] - x - edge if al == 'l' else box[2] - box[0] - 2 * edge
        m, s = put((H, W), t, face, size, x, cy, al, room, .76, k.get('track', 0))
        g = np.asarray(D.glow(m, core, tab))
        out = np.asarray(im).copy()
        out[box[1]:box[3], box[0]:box[2]] = g[box[1]:box[3], box[0]:box[2]]
        out = Image.fromarray(out, 'RGBA')
        note = ' %.0f' % s
    elif kind == 'plate':
        t, face, size, box = a
        x0, y0, x1, y1 = box
        o = np.asarray(im).copy()
        sub = o[y0:y1, x0:x1]
        v, n = np.unique(sub.reshape(-1, 4), axis=0, return_counts=True)
        order = n.argsort()[::-1]
        white = k.get('color') is None
        bg = next(v[i] for i in order if white is False or v[i][:3].min() < 235)
        o[y0:y1, x0:x1] = bg
        al = k.get('align', 'c')
        m, s = put((H, W), t, face, size, k.get('x', (x0 + x1) / 2), (y0 + y1) / 2, al, x1 - k.get('x', x0) - 2, .8)
        f = D.down(m)[:, :, None]
        col = np.array(k.get('color') or WHITE)
        o[:, :, :3] = np.clip(o[:, :, :3] * (1 - f) + col * f + .5, 0, 255)
        out = Image.fromarray(o, 'RGBA')
        note = ' %.0f' % s
    elif kind == 'body':
        lines = a[0]
        col = D.main_color(im)
        ar = np.asarray(im)[:, :, 3].max(1) > 100
        rows, start = [], None
        for y, v in enumerate(list(ar) + [False]):
            if v and start is None:
                start = y
            elif not v and start is not None:
                if y - start > 12:
                    rows.append((start, y))
                start = None
        assert len(rows) == len(lines), rows
        items = []
        for (t, size), (y0, y1) in zip(lines, rows):
            m, b, s = D.fit(t, 'serif', size, W - 2, .82)
            items.append((m, b, 0, base_for('serif', s, (y0 + y1) / 2), 'l'))
            note += ' %.0f' % s
        out = D.flat(D.place((H, W), items), col)
    elif kind == 'pic':
        o = np.asarray(im).copy()
        col = PURPLE
        items = []
        L = [('ZL Button', 0), ('L Button', 80), ('\u2212 Button', 200), ('L Stick Up', 280)]
        R = [('ZR Button', 0), ('R Button', 80), ('+ Button', 200), ('X Button', 280), ('Y Button', 360), ('R Stick Up', 440)]
        for side, rows in (('r', L), ('l', R)):
            for t, y in rows:
                x0, x1 = (0, 206) if side == 'r' else (636, W)
                o[y + 12:y + 48, x0:x1] = 0
                m, b, s = D.fit(t, 'serif', 29, 128 if 'Stick' not in t else 200, .8)
                items.append((m, b, 203 if side == 'r' else 640, base_for('serif', s, y + 32), side))
        f = np.asarray(D.flat(D.place((H, W), items), col))
        out = Image.fromarray(np.where(f[:, :, 3:] > 0, f, o), 'RGBA')
    else:
        raise ValueError(kind)
    return screen, cell, os.path.relpath(p, src), out, note


def run(x):
    try:
        screen, cell, rel, out, note = draw(x[0], x[1])
    except Exception as e:
        return 'LOI %s/%s: %r' % (x[0][0], x[0][1], e)
    dst = os.path.join(x[2], rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    out.save(dst)
    return '%s/%s%s' % (screen, cell, note)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--only', default='')
    z = ap.parse_args()
    todo = [j for j in JOBS if re.search(z.only, j[0] + '/' + j[1])]
    with Pool(8) as p:
        for l in p.imap(run, [(j, z.src, z.out) for j in todo], chunksize=4):
            print(l, flush=True)
