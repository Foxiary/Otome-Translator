#!/usr/bin/env python3
"""
chapter_cards.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
redraw the Japanese chapter-title cards ("第１部　ギスラン－Ⅰ" / "東の騎士と、揺るぎない誇り") in Vietnamese.

    python chapter_cards.py <GAME.cpk> --check [--png DIR] [--only PREFIX]
    python chapter_cards.py <GAME.cpk> --in-place [--backup-dir DIR] [--only PREFIX]
    python chapter_cards.py <GAME.cpk> --restore <backup .json>
    python chapter_cards.py <GAME.cpk> --measure           # maintenance: rebuild jp_rows.json

WHERE THE CARD'S TEXT LIVES
    Not in any script, database or the exe: it is painted into textures. Every chapter card is an effect
    ADV/EFFECT/<n>.CL3 holding a curtain (大幕), a crest (家紋), a dark band (帯) and two lines of text that
    are rows of DXT5 atlases embedded in the CL3 as TID textures, stored uncompressed in GAME.cpk:

        23.CL3  parts 1 and 2 and the interlude
                章タイトル＿共通部分見出し01_2   heading atlas   20 rows in the left half, 5 in the right
                章タイトル_共通部分タイトル01_3  subtitle atlas  16 rows
                章タイトル_共通部分タイトル02_3  subtitle atlas  10 rows
        26 27 28 29 33.CL3   part 3 of Leon / Louis / Ghislain / Orpheus / Hubert
                …個別見出し  heading atlas (6 or 7 rows)    …個別タイトル  subtitle atlas (6 or 7 rows)

    The CWD animation data inside each CL3 says which row is which chapter (object 27 =
    見出し_第１部ギスラン_1回目 uses heading sprite 4, …); the rows are in chapter order in every atlas.
    A subtitle row is a quad of 560x60 CWD units (1 unit = 2 px, so 1122x120 texture px, u 0.002..0.988).
    Heading quads could not be found in the CWD data, so a heading keeps inside the ink of the Japanese row.
    The Japanese text is centred on the screen: an object's first key (CW_KEY type 0, words 7 and 8 =
    x and y in CWD units, 2 px each) puts the quad so that the centre of the Japanese ink lands there.
    jp_rows.json holds that ink box for every row, measured on the original art.
      heading   the Vietnamese line is centred on the Japanese ink centre and stays inside the Japanese
                ink box (the heading quads could not be found in the CWD data, so nothing else is known)
      subtitle  the line is centred in the row (x 562) and may use all of it (1118 px, the JP lines are
                left-aligned and short ones leave little room), and the object's key x is moved by
                (ink centre - 562) / 2 units, so the text appears exactly where the Japanese did.
                The original x of every object is kept in jp_rows.json, so re-running never drifts.
    Everything else in the CL3 (tables, meshes, other objects) is untouched.

STYLE (measured on the Japanese art)
    subtitle: white glyph, dark (50,28,38) outline about 8 px + 4 px fade; heading: near-black glyph
    (16,2,8), white outline about 8 px + 4 px fade. Font: Tinos (the Times-like face the mod uses elsewhere);
    only Regular exists, so --embolden adds a 1 px stroke around each glyph.

Only the blocks of each row's rectangle are re-encoded (Pillow >= 11.2 writes DXT5); the CPK entry keeps
its size and offset, so the file is patched in place (also while Ryujinx holds it open; a card is loaded
when a chapter starts). Re-running rebuilds the rectangle from scratch, so it changes nothing. The original
bytes of every block that is rewritten go to --backup-dir as JSON (--restore puts them back).
"""
import argparse
import base64
import functools
import hashlib
import io
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'engines', 'otomate', 'tools'))

DATA = os.path.join(HERE, 'jp_rows.json')
FONT_PATH = 'D:/VE/Font/Tinos/Tinos-Regular.ttf'     # only a Regular exists; EMBOLDEN thickens it
EMBOLDEN = 1.0                            # extra stroke around each glyph, in texture px (0 = as designed)
SS = 4                                    # supersampling of the glyph mask
GAP_EM = 0.55                             # gap between the two halves of a heading ("Phần 1|Ghislain – I")
PAD = 6                                   # the Vietnamese ink may reach this far above/below the Japanese ink
DEFAULT_BACKUP = 'C:/Otome/reine-vn-font/backup'
BACKUP_NAME = 'GAME.before-chapter-cards.json'

# atlas id -> (CL3 number, text inside the embedded TID's name, x range of the atlas the rows live in)
ATLASES = {
    '23.head.L': (23, '共通部分見出し', (0, 1024)),
    '23.head.R': (23, '共通部分見出し', (1024, 2048)),
    '23.t01': (23, '共通部分タイトル01', (0, 1124)),
    '23.t02': (23, '共通部分タイトル02', (0, 1124)),
    '26.head': (26, '個別見出し', (0, 1024)), '26.title': (26, '個別タイトル', (0, 1124)),
    '27.head': (27, '個別見出し', (0, 1024)), '27.title': (27, '個別タイトル', (0, 1124)),
    '28.head': (28, '個別見出し', (0, 1024)), '28.title': (28, '個別タイトル', (0, 1124)),
    '29.head': (29, '個別見出し', (0, 1024)), '29.title': (29, '個別タイトル', (0, 1124)),
    '33.head': (33, '個別見出し', (0, 1024)), '33.title': (33, '個別タイトル', (0, 1124)),
}
EXPECT_ROWS = {'23.head.L': 20, '23.head.R': 5, '23.t01': 16, '23.t02': 10,
               '26.head': 7, '26.title': 7, '27.head': 7, '27.title': 7, '28.head': 6, '28.title': 6,
               '29.head': 6, '29.title': 6, '33.head': 7, '33.title': 7}
SUB_X = (3, 1121)                         # u 0.002 .. 0.988 of 1136, or .. 0.548 of 2048: what a subtitle row shows
SUB_C = (SUB_X[0] + SUB_X[1]) / 2.0       # where a subtitle line is centred
SUB_OBJ = {'23.t01': (0, 16), '23.t02': (16, 26)}      # which of the 'タイトル名_*' objects belong to the atlas

STYLE = {                                 # glyph colour, outline colour, outline px + fade px, biggest size
    'sub': dict(fill=(255, 255, 255), halo=(50, 28, 38), r1=5, fade=4, max_px=50.0),
    'head': dict(fill=(16, 2, 8), halo=(255, 255, 255), r1=5, fade=4, max_px=72.0),
}

# --------------------------------------------------------------------------------------------- the texts
# card key = '<atlas id>#<row>' -> (Japanese, Vietnamese). '|' splits a heading into its two halves.
TEXTS = {}


def _add(atlas, rows):
    for i, (jp, vi) in enumerate(rows):
        TEXTS['%s#%d' % (atlas, i)] = (jp, vi)


# 23.CL3 headings, in atlas order: left half top to bottom, then right half (sprites 0..23, 25).
_add('23.head.L', [
    ('プロローグ－Ⅰ', 'Mở đầu – I'),
    ('プロローグ－Ⅱ', 'Mở đầu – II'),
    ('第１部　レオン－Ⅰ', 'Phần 1|Leon – I'),
    ('第１部　ルイ－Ⅰ', 'Phần 1|Louis – I'),
    ('第１部　ギスラン－Ⅰ', 'Phần 1|Ghislain – I'),
    ('第１部　オルフェ－Ⅰ', 'Phần 1|Orpheus – I'),
    ('第１部　レオン－Ⅱ', 'Phần 1|Leon – II'),
    ('第１部　ルイ－Ⅱ', 'Phần 1|Louis – II'),
    ('第１部　ギスラン－Ⅱ', 'Phần 1|Ghislain – II'),
    ('第１部　オルフェ－Ⅱ', 'Phần 1|Orpheus – II'),
    ('第１部　エピローグ', 'Phần 1|Hồi kết'),
    ('第２部　プロローグ', 'Phần 2|Mở đầu'),
    ('第２部', 'Phần 2'),
    ('第２部　レオン－Ⅰ', 'Phần 2|Leon – I'),
    ('第２部　ルイ－Ⅰ', 'Phần 2|Louis – I'),
    ('第２部　ギスラン－Ⅰ', 'Phần 2|Ghislain – I'),
    ('第２部　オルフェ－Ⅰ', 'Phần 2|Orpheus – I'),
    ('第２部　ユベール－Ⅰ', 'Phần 2|Hubert – I'),
    ('第２部　レオン－Ⅱ', 'Phần 2|Leon – II'),
    ('第２部　ルイ－Ⅱ', 'Phần 2|Louis – II'),
])
_add('23.head.R', [
    ('第２部　ギスラン－Ⅱ', 'Phần 2|Ghislain – II'),
    ('第２部　オルフェ－Ⅱ', 'Phần 2|Orpheus – II'),
    ('第２部　ユベール－Ⅱ', 'Phần 2|Hubert – II'),
    ('第２部　エピローグ', 'Phần 2|Hồi kết'),
    ('幕間', 'Giữa màn'),
])
# 23.CL3 subtitles. Part 1 "common" chapters have no heading art (their heading sprite 24 is blank).
_add('23.t01', [
    ('天上の姫と、地上の騎士', 'Công chúa thiên giới, Kỵ sĩ hạ giới'),
    ('騎士対面式', 'Lễ diện kiến các Kỵ sĩ'),
    ('北の騎士と、情熱の行方', 'Kỵ sĩ phương Bắc và hướng đi của đam mê'),
    ('南の騎士の、真実と嘘', 'Sự thật và lời dối trá của Kỵ sĩ phương Nam'),
    ('東の騎士と、揺るぎない誇り', 'Kỵ sĩ phương Đông và niềm kiêu hãnh không lay chuyển'),
    ('西の騎士の、迷いと葛藤', 'Sự phân vân và giằng xé của Kỵ sĩ phương Tây'),
    ('北の地に残した友へ', 'Gửi người bạn ở lại phương Bắc'),
    ('南の地に抱くは虚無の心', 'Trái tim hư vô nơi đất phương Nam'),
    ('東の地に宿る鋼の精神', 'Ý chí thép nơi đất phương Đông'),
    ('西の地に馳せる想い', 'Nỗi niềm hướng về đất phương Tây'),
    ('レーヌ主催の茶会にて', 'Tại buổi tiệc trà do Reine tổ chức'),
    ('騎士叙任式', 'Lễ phong Kỵ sĩ'),
    ('レーヌと騎士の真の使命', 'Sứ mệnh thật sự của Reine và các Kỵ sĩ'),
    ('最初の儀式', 'Nghi lễ đầu tiên'),
    ('太陽のような強さ', 'Sức mạnh như mặt trời'),
    ('優しい棘', 'Chiếc gai dịu dàng'),
])
_add('23.t02', [
    ('不器用な励まし', 'Lời động viên vụng về'),
    ('ありのままに、正直に', 'Cứ là chính mình, cứ thật lòng'),
    ('見守られているということ', 'Được ai đó dõi theo'),
    ('不思議な偶然', 'Sự tình cờ kỳ lạ'),
    ('目覚めの兆し', 'Dấu hiệu thức tỉnh'),
    ('鎧の奥の真心', 'Chân tình sau lớp giáp'),
    ('芽生え始めた感情', 'Cảm xúc bắt đầu nảy mầm'),
    ('外れた歯車', 'Bánh răng lệch khớp'),
    ('終わりのはじまり', 'Khởi đầu của sự kết thúc'),
    ('女神とレーヌ', 'Nữ thần và Reine'),
])
# part 3, one pair of atlases per character, rows in chapter order
_add('26.head', [('第３部　レオン－' + j, 'Phần 3|Leon – ' + v) for j, v in (
    ('Ⅰ', 'I'), ('Ⅱ', 'II'), ('Ⅲ', 'III'), ('忠誠', 'Trung thành'),
    ('愛情Ⅰ', 'Tình yêu I'), ('愛情Ⅱ', 'Tình yêu II'), ('エピローグ', 'Hồi kết'))])
_add('26.title', [
    ('運命の恋', 'Mối tình định mệnh'), ('向き合う心', 'Những trái tim đối diện nhau'),
    ('選択の刻', 'Giờ khắc lựa chọn'), ('捧げるは残酷な慈悲', 'Dâng hiến lòng từ bi tàn nhẫn'),
    ('何を、賭けられるか', 'Có thể đặt cược điều gì?'), ('選び取った未来', 'Tương lai đã chọn'),
    ('愛の楽園', 'Thiên đường của tình yêu')])
_add('27.head', [('第３部　ルイ－' + j, 'Phần 3|Louis – ' + v) for j, v in (
    ('Ⅰ', 'I'), ('Ⅱ', 'II'), ('Ⅲ', 'III'), ('忠誠', 'Trung thành'),
    ('愛情Ⅰ', 'Tình yêu I'), ('愛情Ⅱ', 'Tình yêu II'), ('エピローグ', 'Hồi kết'))])
_add('27.title', [
    ('希求の果て', 'Nơi tận cùng của khát vọng'), ('明かされた真実', 'Sự thật được phơi bày'),
    ('神の冠', 'Vương miện của thần'), ('神たる覚悟', 'Quyết tâm làm một vị thần'),
    ('届かない熱', 'Hơi nóng không chạm tới'), ('恋', 'Yêu'),
    ('言葉にならない想い', 'Nỗi niềm không thể thành lời')])
_add('28.head', [('第３部　ギスラン－' + j, 'Phần 3|Ghislain – ' + v) for j, v in (
    ('Ⅰ', 'I'), ('Ⅱ', 'II'), ('Ⅲ', 'III'), ('忠誠', 'Trung thành'),
    ('愛情', 'Tình yêu'), ('エピローグ', 'Hồi kết'))])
_add('28.title', [
    ('荒れ狂う花嵐', 'Bão hoa cuồng nộ'), ('束の間の逢瀬', 'Cuộc hẹn hò ngắn ngủi'),
    ('悲劇の再来', 'Bi kịch trở lại'), ('託された願いの果てに', 'Cuối con đường của điều ước được trao'),
    ('罪の名は恋', 'Tội lỗi mang tên tình yêu'), ('満ちた心に添う', 'Kề bên trái tim đong đầy')])
_add('29.head', [('第３部　オルフェ－' + j, 'Phần 3|Orpheus – ' + v) for j, v in (
    ('Ⅰ', 'I'), ('Ⅱ', 'II'), ('Ⅲ', 'III'), ('忠誠', 'Trung thành'),
    ('愛情', 'Tình yêu'), ('エピローグ', 'Hồi kết'))])
_add('29.title', [
    ('弱さをさらけ出せるのは', 'Người ta dám phơi bày yếu đuối'), ('可能性を、その手に', 'Nắm khả năng trong tay'),
    ('守るための決断', 'Quyết định để bảo vệ'), ('献身と、誓いの果てに', 'Sau tận hiến và lời thề'),
    ('未来へ続く歌', 'Khúc ca nối tới tương lai'), ('空の下、広い世界へ', 'Dưới bầu trời, ra thế giới rộng lớn')])
_add('33.head', [('第３部　ユベール－' + j, 'Phần 3|Hubert – ' + v) for j, v in (
    ('Ⅰ', 'I'), ('Ⅱ', 'II'), ('服従Ⅰ', 'Phục tùng I'), ('服従Ⅱ', 'Phục tùng II'),
    ('愛情Ⅰ', 'Tình yêu I'), ('愛情Ⅱ', 'Tình yêu II'), ('エピローグ', 'Hồi kết'))])
_add('33.title', [
    ('裏切りに溢れる涙', 'Nước mắt tràn vì phản bội'), ('献身の果てに見た心', 'Trái tim thấy được sau tận hiến'),
    ('憎しみを牙として', 'Lấy hận thù làm nanh vuốt'), ('誓え。愛を、服従を――', 'Hãy thề. Yêu thương, phục tùng...'),
    ('欠けた月が満ちるには', 'Để vầng trăng khuyết tròn đầy'), ('掴みとった未来', 'Tương lai đã nắm lấy'),
    ('永遠の誓いを', 'Lời thề vĩnh cửu')])
_count = {}
for _k in TEXTS:
    _count[_k.split('#')[0]] = _count.get(_k.split('#')[0], 0) + 1
assert _count == EXPECT_ROWS, _count


def kind_of(atlas):
    return 'head' if '.head' in atlas else 'sub'


def cl3_path(atlas):
    return 'ADV/EFFECT/%d.CL3' % ATLASES[atlas][0]


# ---------------------------------------------------------------- the CL3 / TID plumbing
def find_tids(d):
    """[(offset in the CL3, name, width, height, payload offset, payload size)] of the embedded TIDs."""
    out = []
    for m in re.finditer(rb'TID', d):
        i = m.start()
        try:
            total = struct.unpack_from('<I', d, i + 4)[0]
            w, h = struct.unpack_from('<2I', d, i + 0x44)
            psz = struct.unpack_from('<I', d, i + 0x58)[0]
            doff = struct.unpack_from('<I', d, i + 0x5C)[0]
            fcc = d[i + 0x64:i + 0x68]
        except struct.error:
            continue
        if fcc != b'DXT5' or not (4 <= w <= 8192 and 4 <= h <= 8192) or i + total > len(d):
            continue
        name = d[i + 0x20:i + 0x40].split(b'\x00')[0].decode('cp932', 'replace')
        out.append((i, name, w, h, i + doff, psz))
    return out


def atlas_info(d, atlas):
    num, key, _cols = ATLASES[atlas]
    hits = [t for t in find_tids(d) if key in t[1]]
    if len(hits) != 1:
        raise SystemExit('%d.CL3: expected one TID with %r, found %d' % (num, key, len(hits)))
    i, name, w, h, pay, psz = hits[0]
    h4 = (h + 3) // 4 * 4
    if psz != w * h4:
        raise SystemExit('%s is %dx%d, payload %d: not an atlas this tool knows' % (name, w, h, psz))
    return dict(name=name, pay=pay, psz=psz, w=w, h=h, h4=h4)


def decode_atlas(d, info):
    from PIL import Image
    body = d[info['pay']:info['pay'] + info['psz']]
    img = Image.frombytes('RGBA', (info['w'], info['h4']), body, 'bcn', (3,))
    return img.crop((0, 0, info['w'], info['h']))


def title_objects(d):
    """[(object index, name, offset in the CL3 of its key x, x)] of the subtitle objects, in chapter order."""
    base = d.find(b'CWDL003')
    sec = d.find(b'CW_OBJECT\x00')
    if base < 0 or sec < 0:
        raise SystemExit('no CWD in this CL3')
    tab = {}
    for k in range(4):
        off = sec + 44 * k
        tab[d[off:off + 32].split(b'\x00')[0].decode()] = struct.unpack_from('<3I', d, off + 32)
    cnt, sz, o = tab['CW_OBJECT']
    _kcnt, ksz, ko = tab['CW_KEY']
    out = []
    for i in range(cnt):
        rec = d[base + o + i * sz:base + o + (i + 1) * sz]
        name = rec[8:72].split(b'\x00')[0].decode('cp932', 'replace')
        k0 = struct.unpack_from('<I', rec, 28 * 4)[0]
        if k0 == 0xffffffff or not name.startswith('タイトル名_') or 'まとめ' in name:
            continue
        key = base + ko + k0 * ksz
        if struct.unpack_from('<I', d, key)[0] != 0:
            raise SystemExit('object %s: first key is not a position' % name)
        out.append((i, name, key + 7 * 4, struct.unpack_from('<f', d, key + 7 * 4)[0]))
    return out


def atlas_objects(d, atlas):
    objs = title_objects(d)
    lo, hi = SUB_OBJ.get(atlas, (0, len(objs)))
    return objs[lo:hi]


# ---------------------------------------------------------------- geometry
def bounds(rows, h4):
    """Block-aligned y boundaries b[0..n] so that row k owns [b[k], b[k+1]): disjoint, and each holds its ink."""
    n = len(rows)
    b = [0] * (n + 1)
    b[0] = max(0, (rows[0][2] - PAD) // 4 * 4)
    b[n] = min(h4, -(-(rows[-1][3] + PAD) // 4) * 4)
    for k in range(1, n):
        lo, hi = rows[k - 1][3], rows[k][2]
        cands = list(range(-(-lo // 4) * 4, hi + 1, 4))
        if not cands:
            raise SystemExit('rows %d and %d are too close to give each its own blocks' % (k - 1, k))
        mid = (lo + hi) / 2.0
        b[k] = min(cands, key=lambda v: abs(v - mid))
    return b


def geometry(atlas, rows, row, h4):
    """-> (rect x0, y0, x1, y1 in whole 4x4 blocks, ink box, centre x) for one row."""
    cx0, cx1 = ATLASES[atlas][2]
    b = bounds(rows, h4)
    x0j, x1j, y0j, y1j = rows[row]
    rect = (cx0, b[row], cx1, b[row + 1])
    iy0, iy1 = max(y0j - PAD, rect[1] + 2), min(y1j + PAD, rect[3] - 2)
    if kind_of(atlas) == 'head':
        ink = (x0j, iy0, x1j, iy1)                         # what the Japanese row shows: nothing beyond it
    else:
        ink = (SUB_X[0], iy0, SUB_X[1], iy1)
    return rect, ink, ((x0j + x1j) / 2.0 if kind_of(atlas) == 'head' else SUB_C)


# ---------------------------------------------------------------- drawing
@functools.lru_cache(maxsize=None)
def font_at(px):
    from PIL import ImageFont
    return ImageFont.truetype(FONT_PATH, px * SS)


def stroke_w():
    return int(round(EMBOLDEN * SS))


def cap_height(px):
    l, t, r, b = font_at(px).getbbox('H', anchor='ls')       # no stroke: the cap height of the design
    return -t / SS


def layout(text, px):
    """Parts of `text` placed on one baseline. Returns ([(part, x origin at SS)], ink box at 1x relative to
    the baseline origin: (left, top, right, bottom) with top < 0 above the baseline)."""
    f = font_at(px)
    x = 0.0
    placed = []
    left = top = right = bottom = None
    for n, p in enumerate(text.split('|')):
        if n:
            x += GAP_EM * px * SS
        l, t, r, b = f.getbbox(p, anchor='ls', stroke_width=stroke_w())
        placed.append((p, x))
        L, T, R, B = x + l, t, x + r, b
        left = L if left is None else min(left, L)
        right = R if right is None else max(right, R)
        top = T if top is None else min(top, T)
        bottom = B if bottom is None else max(bottom, B)
        x += f.getlength(p)
    return placed, (left / SS, top / SS, right / SS, bottom / SS)


def disc_max(a, r):
    """Greyscale dilation of the float array `a` by a disc of radius r (integer)."""
    import numpy as np
    h, w = a.shape
    out = np.zeros_like(a)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r + 0.5:
                ys = slice(max(0, dy), h + min(0, dy))
                yd = slice(max(0, -dy), h + min(0, -dy))
                xs = slice(max(0, dx), w + min(0, dx))
                xd = slice(max(0, -dx), w + min(0, -dx))
                np.maximum(out[ys, xs], a[yd, xd], out=out[ys, xs])
    return out


def draw_row(kind, text, rect, xc, ink_box):
    """RGBA uint8 array of `rect` (x0, y0, x1, y1 in atlas px) with the Vietnamese text drawn, centred on
    xc, its ink (glyph + outline) inside ink_box. Returns (array, size in px)."""
    import numpy as np
    from PIL import Image, ImageDraw
    st = STYLE[kind]
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    R = st['r1'] + st['fade']
    bx0, by0, bx1, by1 = ink_box
    jp_mid = (by0 + by1) / 2.0
    avail = 2 * min(xc - bx0, bx1 - xc)                  # the ink is centred on xc: the nearer edge rules

    best = None
    px = st['max_px']
    while px >= 12:
        placed, (l, t, r, b) = layout(text, px)
        ink_w = r - l
        base = jp_mid + cap_height(px) / 2.0               # baseline: cap-height band centred on the JP row
        top, bot = base + t - R, base + b + R
        if top < by0:
            base += by0 - top
        elif bot > by1:
            base -= bot - by1
        top, bot = base + t - R, base + b + R
        if ink_w + 2 * R <= avail and top >= by0 - 1e-6 and bot <= by1 + 1e-6:
            best = (px, placed, (l, t, r, b), base)
            break
        px -= 0.5
    if best is None:
        raise SystemExit('%s: no size fits %r' % (text, ink_box))
    px, placed, (l, t, r, b), base = best

    mask = Image.new('L', (w * SS, h * SS), 0)             # glyph mask at SS, then down to 1x
    dr = ImageDraw.Draw(mask)
    f = font_at(px)
    ox = (xc - x0) * SS - (l + r) * SS / 2.0               # centre the ink on the screen centre
    oy = (base - y0) * SS
    for p, x in placed:
        dr.text((ox + x, oy), p, 255, font=f, anchor='ls', stroke_width=stroke_w(), stroke_fill=255)
    M = np.asarray(mask.resize((w, h), Image.BOX), dtype=np.float64) / 255.0

    r1, fade = st['r1'], st['fade']
    ramp = np.zeros_like(M)                                # 1 inside r1, falling to ~0 over `fade` px
    for j in range(1, fade + 1):
        ramp += disc_max(M, r1 + j)
    A = np.maximum(ramp / fade, M)
    fill = np.array(st['fill'], dtype=np.float64)
    halo = np.array(st['halo'], dtype=np.float64)
    rgb = halo[None, None, :] * (1.0 - M[:, :, None]) + fill[None, None, :] * M[:, :, None]
    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[:, :, :3] = np.clip(np.rint(rgb), 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(np.rint(A * 255.0), 0, 255).astype(np.uint8)
    clear = out[:, :, 3] == 0                              # clear pixels carry the halo colour, like the JP art
    out[clear, :3] = st['halo']
    if (~clear).any():
        ys, xs = np.where(~clear)
        got = (xs.min() + x0, ys.min() + y0, xs.max() + 1 + x0, ys.max() + 1 + y0)
        if not (got[0] >= bx0 - 1 and got[1] >= by0 - 1 and got[2] <= bx1 + 1 and got[3] <= by1 + 1):
            raise SystemExit('%s: ink %r leaves %r' % (text, got, ink_box))
    return out, px


def encode_dxt5_strip(rgba):
    from PIL import Image
    h, w = rgba.shape[:2]
    buf = io.BytesIO()
    Image.fromarray(rgba, 'RGBA').save(buf, 'DDS', pixel_format='DXT5')
    data = buf.getvalue()
    if data[:4] != b'DDS ' or data[0x54:0x58] != b'DXT5':
        raise SystemExit('Pillow did not write a plain DXT5 DDS')
    body = data[128:]
    if len(body) != w * h:
        raise SystemExit('unexpected DDS payload size %d for %dx%d' % (len(body), w, h))
    return body


def encode_dxt5(rgba):
    """DXT5 blocks of a (h, w, 4) uint8 array, h and w multiples of 4, in raster block order.
    Pillow 11.2's encoder crashes the interpreter (heap corruption) on anything but small images, so
    the array goes in as strips of 4 rows (one block row each)."""
    import numpy as np
    h = rgba.shape[0]
    return b''.join(encode_dxt5_strip(np.ascontiguousarray(rgba[y:y + 4])) for y in range(0, h, 4))


def block_run(d, info, rect):
    """[(offset in the CL3, bytes)] of the block rows of `rect` in the atlas payload."""
    x0, y0, x1, y1 = rect
    per_row = info['w'] // 4
    bw = (x1 - x0) // 4
    out = []
    for by in range((y1 - y0) // 4):
        at = info['pay'] + ((y0 // 4 + by) * per_row + x0 // 4) * 16
        out.append((at, d[at:at + bw * 16]))
    return out


def sha_of(runs):
    return hashlib.sha1(b''.join(b for _at, b in runs)).hexdigest()


def plan_card(key, d, info, data, text=None):
    """One card -> ([(offset in the CL3, old bytes, new bytes) per block row], meta, RGBA of the rect)."""
    atlas, row = key.split('#')
    row = int(row)
    rows = data['atlases'][atlas]['rows']
    rect, ink, xc = geometry(atlas, rows, row, info['h4'])
    x0, y0, x1, y1 = rect
    assert x0 % 4 == y0 % 4 == x1 % 4 == y1 % 4 == 0 and y1 <= info['h4'] and x1 <= info['w'], key
    jp, vi = TEXTS[key]
    rgba, px = draw_row(kind_of(atlas), text or vi, rect, xc, ink)
    blocks = encode_dxt5(rgba)
    bw = (x1 - x0) // 4
    old = block_run(d, info, rect)
    edits = [(at, o, blocks[i * bw * 16:(i + 1) * bw * 16]) for i, (at, o) in enumerate(old)]
    if kind_of(atlas) == 'sub':                            # move the object so the text stays where the JP was
        want = data['atlases'][atlas]['keys'][row]
        objs = atlas_objects(d, atlas)
        i, name, at, _x = objs[row]
        if name != want['name'] or at != want['at']:
            raise SystemExit('%s: object %r is not what jp_rows.json measured (%r)' % (key, name, want['name']))
        jp_x = want['x']
        c_jp = (rows[row][0] + rows[row][1]) / 2.0
        new = struct.pack('<f', jp_x + (c_jp - SUB_C) / 2.0)
        edits.append((at, d[at:at + 4], new))
    return edits, dict(key=key, rect=rect, centre=xc, px=px, ink=ink), rgba


# ---------------------------------------------------------------- the file
def load_data():
    if not os.path.exists(DATA):
        raise SystemExit('%s is missing: run with --measure' % DATA)
    return json.load(open(DATA, encoding='utf-8'))


def revert_with(d, base, blocks):
    """Copy of the CL3 bytes with the backup's original blocks put back (absolute file offsets)."""
    out = bytearray(d)
    for at, b64 in blocks:
        if base <= at < base + len(d):
            raw = base64.b64decode(b64)
            out[at - base:at - base + len(raw)] = raw
    return bytes(out)


def measure(c, rows, backup_blocks):
    """Rebuild jp_rows.json from the Japanese art (blocks this tool wrote are put back first)."""
    import numpy as np
    out = {'atlases': {}, 'jp_sha1': {}}
    cache = {}
    for atlas, (num, _key, (cx0, cx1)) in ATLASES.items():
        path = cl3_path(atlas)
        if path not in cache:
            r = rows[path]
            cache[path] = revert_with(c.read(r), c.base + r['FileOffset'], backup_blocks)
        d = cache[path]
        info = atlas_info(d, atlas)
        a = np.asarray(decode_atlas(d, info))[:, cx0:cx1, 3] > 8
        ink = a.any(axis=1)
        runs, s = [], None
        for y, v in enumerate(ink):
            if v and s is None:
                s = y
            if not v and s is not None:
                runs.append((s, y))
                s = None
        if s is not None:
            runs.append((s, len(ink)))
        if len(runs) != EXPECT_ROWS[atlas]:
            raise SystemExit('%s: found %d ink rows, expected %d' % (atlas, len(runs), EXPECT_ROWS[atlas]))
        rws = []
        for y0, y1 in runs:
            xs = np.where(a[y0:y1].any(axis=0))[0]
            rws.append([int(xs.min()) + cx0, int(xs.max()) + 1 + cx0, y0, y1])
        out['atlases'][atlas] = dict(cl3=path, tid=info['name'], size=[info['w'], info['h']], rows=rws)
        if kind_of(atlas) == 'sub':
            objs = atlas_objects(d, atlas)
            if len(objs) != len(rws):
                raise SystemExit('%s: %d title objects for %d rows' % (atlas, len(objs), len(rws)))
            out['atlases'][atlas]['keys'] = [dict(name=n, at=at, x=x) for _i, n, at, x in objs]
        for i in range(len(rws)):
            rect, _ink, _xc = geometry(atlas, rws, i, info['h4'])
            out['jp_sha1']['%s#%d' % (atlas, i)] = sha_of(block_run(d, info, rect))
    return out


def main(argv=None):
    global FONT_PATH, EMBOLDEN
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # the Windows console is cp932
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('path', help='GAME.cpk')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--in-place', action='store_true')
    ap.add_argument('--backup-dir', default=DEFAULT_BACKUP,
                    help='where the original bytes go (default %(default)s); also tells which blocks this tool wrote before')
    ap.add_argument('--restore', help='a backup .json written by --backup-dir')
    ap.add_argument('--measure', action='store_true', help='rebuild jp_rows.json from the Japanese art')
    ap.add_argument('--only', action='append', help='card key or key prefix, e.g. 23.t01 or 28.head#2 (repeatable)')
    ap.add_argument('--png', help='folder for preview PNGs: each atlas as it would be after the patch')
    ap.add_argument('--text', action='append', default=[], metavar='KEY=TEXT',
                    help='override the Vietnamese text of a card (try wording without editing the table)')
    ap.add_argument('--font', help='TTF to draw with (default: %s)' % FONT_PATH)
    ap.add_argument('--embolden', type=float, help='extra stroke in px around each glyph (default: %g)' % EMBOLDEN)
    ap.add_argument('--force', action='store_true', help='rewrite blocks that are neither the Japanese art nor ours')
    a = ap.parse_args(argv)
    if a.font:
        FONT_PATH = a.font
    if a.embolden is not None:
        EMBOLDEN = a.embolden

    import cpk
    c = cpk.CPK(a.path)
    rows = {full: r for _i, full, r in c.files()}
    bpath = os.path.join(a.backup_dir, BACKUP_NAME)

    if a.restore:
        saved = json.load(open(a.restore))
        with open(a.path, 'r+b') as fh:
            for at, old_b64 in saved['blocks']:          # absolute file offsets
                fh.seek(at)
                fh.write(base64.b64decode(old_b64))
        print('restored %d runs from %s' % (len(saved['blocks']), a.restore))
        return 0

    saved = json.load(open(bpath)) if os.path.exists(bpath) else {'cpk': os.path.basename(a.path), 'blocks': []}
    if a.measure:
        data = measure(c, rows, saved['blocks'])
        json.dump(data, open(DATA, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        print('wrote', DATA, '-', sum(len(v['rows']) for v in data['atlases'].values()), 'rows')
        return 0

    data = load_data()
    texts = dict(t.split('=', 1) for t in a.text)
    for k in texts:
        if k not in TEXTS:
            raise SystemExit('unknown card %r in --text' % k)
    keys = [k for k in TEXTS if not a.only or any(k == o or k.startswith(o) for o in a.only)]
    if not keys:
        raise SystemExit('no card matches %s' % a.only)

    cl3 = {}                                               # CL3 path -> (bytes, base offset in the CPK)
    infos = {}
    all_edits, new_rgba = [], {}
    for key in keys:
        atlas = key.split('#')[0]
        path = cl3_path(atlas)
        if path not in rows:
            raise SystemExit('%s is not in the CPK' % path)
        if path not in cl3:
            r = rows[path]
            if r['FileSize'] != r['ExtractSize']:
                raise SystemExit('%s is stored compressed; this tool only edits plain entries' % path)
            raw = c.read(r)
            cl3[path] = (raw, c.base + r['FileOffset'], revert_with(raw, c.base + r['FileOffset'], saved['blocks']))
        d, base, d_jp = cl3[path]
        if atlas not in infos:
            infos[atlas] = atlas_info(d, atlas)
            want = data['atlases'][atlas]
            if [infos[atlas]['w'], infos[atlas]['h']] != want['size'] or infos[atlas]['name'] != want['tid']:
                raise SystemExit('%s: %s %dx%d is not what jp_rows.json measured' % (
                    atlas, infos[atlas]['name'], infos[atlas]['w'], infos[atlas]['h']))
        edits, meta, rgba = plan_card(key, d, infos[atlas], data, texts.get(key))
        jp_runs = block_run(d_jp, infos[atlas], meta['rect'])    # the same rectangle with the backup applied
        key_is_jp = key_same = True                        # the object's key x: as the Japanese build has it?
        if kind_of(atlas) == 'sub':
            kat = edits[-1][0]
            key_is_jp = d_jp[kat:kat + 4] == struct.pack('<f', data['atlases'][atlas]['keys'][int(key.split('#')[1])]['x'])
            key_same = d[kat:kat + 4] == d_jp[kat:kat + 4]
        live_is_jp = key_same and sha_of([(at, o) for at, o, _n in edits if len(o) > 4]) == data['jp_sha1'][key]
        if all(o == n for _at, o, n in edits):
            state = 'ours'
        elif live_is_jp:
            state = 'japanese'
        elif sha_of(jp_runs) == data['jp_sha1'][key] and key_is_jp:
            state = 'redraw'                               # ours from an earlier run (other text, font or size)
        else:
            state = 'unknown'
            if not a.force:
                raise SystemExit('%s: the blocks are neither the Japanese art nor this tool\'s; --force to overwrite' % key)
        print('%-14s %-8s %5.1f px  %s' % (key, state, meta['px'], TEXTS[key][1].replace('|', ' ')))
        new_rgba[key] = (meta['rect'], rgba)
        all_edits += [(base + at, o, n) for at, o, n in edits]

    if a.png:
        from PIL import Image
        os.makedirs(a.png, exist_ok=True)
        for atlas in sorted(infos):
            d, _base, _dj = cl3[cl3_path(atlas)]
            img = decode_atlas(d, infos[atlas]).convert('RGBA')
            cx0, cx1 = ATLASES[atlas][2]
            for key, (rect, rgba) in new_rgba.items():
                if key.split('#')[0] == atlas:
                    x0, y0, x1, y1 = rect
                    img.paste(Image.new('RGBA', (x1 - x0, y1 - y0), (0, 0, 0, 0)), (x0, y0))
                    img.alpha_composite(Image.fromarray(rgba, 'RGBA'), (x0, y0))
            bg = Image.new('RGBA', img.size, (90, 40, 80, 255))
            bg.alpha_composite(img)
            dst = os.path.join(a.png, atlas + '.png')
            bg.crop((cx0, 0, cx1, img.height)).convert('RGB').save(dst)
            print('preview ->', dst)

    changed = sum(1 for _at, o, n in all_edits if o != n)
    if changed == 0:
        print('already carries the Vietnamese cards')
        return 0
    print('%d of %d block rows to rewrite in %d cards' % (changed, len(all_edits), len(keys)))
    if a.check:
        return 0
    if not a.in_place:
        raise SystemExit('pass --in-place (the file is edited without changing its size)')

    size = os.path.getsize(a.path)
    os.makedirs(a.backup_dir, exist_ok=True)
    have = {at for at, _ in saved['blocks']}               # keep the very first originals
    for at, o, n in all_edits:
        if at not in have and o != n:
            saved['blocks'].append([at, base64.b64encode(o).decode()])
            have.add(at)
    json.dump(saved, open(bpath, 'w'))
    print('backup ->', bpath, '(%d runs)' % len(saved['blocks']))
    with open(a.path, 'r+b') as fh:
        for at, o, n in all_edits:
            fh.seek(at)
            if fh.read(len(o)) != o:
                raise SystemExit('the file changed while this ran; run again')
        for at, o, n in all_edits:
            if o != n:
                fh.seek(at)
                fh.write(n)
    if os.path.getsize(a.path) != size:
        raise SystemExit('size changed?!')
    with open(a.path, 'rb') as fh:
        for at, o, n in all_edits:
            fh.seek(at)
            if fh.read(len(n)) != n:
                raise SystemExit('read-back check failed at %d' % at)
    print('written, read back clean')
    return 0


if __name__ == '__main__':
    sys.exit(main())
