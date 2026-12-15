"""Monochrome Wizard: Vietnamese text in the pictures of pac\\cgsys.ypf (config screen, title screen).

These screens carry their Japanese labels as pixels. This erases each label (the picture is rebuilt
under it) and draws the Vietnamese label over it with a TrueType font, then writes a copy of
cgsys.ypf with those pictures replaced:

  - cgsys\\config\\back_system / back_sound / back_voice / back_voice_ : the labels of the config pages
  - the title in the top-left corner of the config, save, load, backlog, glossary, gallery, ending
    list and scene recall screens (TITLES below)
  - cgsys\\title\\btn_*_bt3 : the red Japanese line of the five title menu buttons (3 states each)
  - cgsys\\title\\back : the subtitle under the logo
  - cgsys\\menu\\btn_*_bt3 and btn_*_na : the white Japanese line of the eight in-game menu buttons
    (save, load, backlog, config, glossary, next / previous choice, back to title)
  - cgsys\\extra\\exmode\\btn_*_bt3 : the white Japanese line of the three Extra screen buttons (gallery,
    ending list, scene recall)
  - cgsys\\saveload\\btn_end_bt3, btn_rpmode_bt3, btn_title_bt3 : the small blue buttons along the bottom of
    the save / load screen

  - cgsys\\confirm\\dialog_*.png : the question of the 8 confirm dialogs (quit, back to title, back / on to a
    choice, delete a save, quick save, quick load, reset settings); the Yes / No buttons stay English

Not covered: the opening logo movie, "no data" thumbnails.

    python uiimages.py --pac "<original game>/ゲームデータ/pac/cgsys.ypf" --font Tinos-Regular.ttf --out cgsys.ypf

Always give it the ORIGINAL cgsys.ypf (it looks for the Japanese text). Edit the label lists below to
change a translation; copy the result over the game's pac/cgsys.ypf.
"""
import argparse
import io
import math
import os
import sys

import numpy as np
from PIL import Image, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ypf  # noqa: E402

BS = chr(92)
PREFIX = 'cgsys' + BS + 'config' + BS

TITLE = 'Cài đặt game'          # ゲーム設定 (the English "Config" under it stays)

# text, scan x0, scan x1, glyph top, glyph bottom, widest the label may be (px)
# The scan range is where the Japanese label can be; the button images the game lays over the
# panel (ON / OFF, sliders) are not part of these pictures, but sliders are, so those pages are
# scanned only up to the slider.
SYSTEM = [
    ('Bỏ qua chưa đọc bằng phím CTRL', 98, 480, 198, 211, 259),
    ('Bỏ qua chưa đọc bằng nút Skip', 98, 480, 235, 248, 259),
    ('Hiện nhanh nhất văn bản đã đọc', 98, 480, 326, 340, 259),
    ('Đổi màu văn bản đã đọc', 98, 480, 363, 377, 259),
    ('Đổi màu lựa chọn đã chọn', 524, 930, 198, 212, 260),
    ('Giữ chế độ Auto sau lựa chọn', 524, 930, 235, 249, 260),
    ('Giữ chế độ Skip sau lựa chọn', 524, 930, 272, 286, 260),
    ('Vẫn chạy khi cửa sổ không hoạt động', 524, 930, 364, 377, 260),
    ('Luôn hiển thị cửa sổ ở phía trước', 524, 930, 401, 414, 260),
    ('Ngăn bật trình bảo vệ màn hình', 524, 930, 438, 451, 260),
    ('Chế độ màn hình', 524, 930, 475, 488, 260),
]
SOUND = [
    ('Tốc độ văn bản', 98, 254, 198, 211, 148),
    ('Tốc độ Auto', 98, 254, 234, 247, 148),
    ('Tốc độ Skip', 98, 254, 270, 284, 148),
    ('Âm lượng tổng', 524, 683, 197, 211, 148),
    ('Âm lượng BGM', 524, 683, 234, 247, 148),
    ('Âm lượng hiệu ứng', 524, 683, 270, 283, 148),
    ('Âm cảnh giường chiếu', 524, 683, 307, 320, 148),
    ('Âm lượng hệ thống', 524, 683, 343, 356, 148),
    ('Âm lượng giọng nói', 524, 683, 379, 392, 148),
    ('Khi Auto, chờ giọng nói phát xong', 524, 800, 417, 431, 260),
]
VOICE_MAIN = [
    ('William', 222, 330, 214, 227, 290),
    ('Leo', 222, 330, 324, 337, 290),
    ('Amelia', 222, 330, 434, 447, 290),
]
PAGES = {
    'back_system.png': SYSTEM,
    'back_sound.png': SOUND,
    'back_voice.png': VOICE_MAIN + [
        ('Thomas', 660, 780, 214, 227, 290),
        ('Nhân vật khác', 606, 800, 434, 447, 290),
    ],
    'back_voice_.png': VOICE_MAIN + [
        ('Nhân vật khác', 606, 800, 214, 227, 290),
    ],
}

# Screens whose Japanese title (top-left, white, with the orange English name under it) is replaced.
# The title may be at most TITLE_MAX_W wide (flourishes start at x 255); it shrinks to fit.
TITLE_SIZE = 32
TITLE_MAX_W = 200
TITLES = {
    'saveload/back_save.png': 'Lưu game',               # セーブ
    'saveload/back_load.png': 'Tải game',               # ロード
    'backlog/back.png': 'Lịch sử hội thoại',            # バックログ
    'backlog/back_.png': 'Lịch sử hội thoại',
    'tips/back.png': 'Thuật ngữ',                       # 用語解説
    'extra/cgmode/back.png': 'Thư viện',                # ギャラリー
    'extra/endmode/back.png': 'Kết thúc',               # エンディング
    'extra/rpmode/back.png': 'Hồi tưởng cảnh',          # シーン回想
}

# Title screen. Every button picture is 3 states (normal, over, pressed) of 150 x 80 side by side:
# the English name (kept) and under it the red Japanese line (replaced).
TITLE_PREFIX = 'cgsys' + BS + 'title' + BS
BUTTONS = {
    'btn_start_bt3.png': 'Bắt đầu từ đầu',            # 最初から始める
    'btn_load_bt3.png': 'Tiếp tục chơi',               # 続きから始める
    'btn_extra_bt3.png': 'Chế độ thưởng thức',         # 各鑑賞モード
    'btn_config_bt3.png': 'Cài đặt game',              # ゲームの設定
    'btn_end_bt3.png': 'Thoát game',                   # 終了する
}
FRAME_W = 150
BTN_BAND = (48, 69)            # rows of the red line (the English name ends at row 47)
BTN_COLOR = (168, 24, 24)
BTN_ALPHA = (0.9, 0.8, 0.8)    # text opacity in the three states (the original's is 0.83 / 0.65 at full stroke)
BTN_BOOST = 1.6                # a thin serif at 14 px covers its pixels only partly: make the strokes heavier
BTN_SIZE = 14
BTN_MAX_W = 125
# 〜黒の讃歌、白の鎮魂歌〜 under the logo, in title\back.png
SUBTITLE = 'Bài Thánh Ca Đen, Bản Cầu Hồn Trắng'      # the 〜 round it are left out: the font's ~ is tiny
SUB_BOX = (50, 347, 222, 257)  # x0, x1, y0, y1 where the Japanese line is (the black coat starts at x 352)
SUB_INK_MAX = 125              # on the painting, luminance below this is ink
SUB_COAT_UP = (287, 0.72)      # the coat's left edge is a V pointing left (tip near x 268, y 233): above the
SUB_COAT_DOWN = (280, 0.72)    # tip x = 287 - 0.72 * (y - 207), below it x = 280 + 0.72 * (y - 250)
SUB_HALO_MIN = 38              # over the coat (lum ~27), anything brighter is halo, glow or ink

# In-game menu (the eight buttons laid over the picture when the player opens the menu). Every
# btn_*_bt3.png is 3 states (normal, over, pressed) of 220 x 62 side by side, btn_*_na.png is the one-frame
# disabled look (the same picture at alpha 128). The white Japanese line (rows 13-28) lies over a smooth
# vertical gradient with nothing else in it; the gold English name from row 35 on is kept.
MENU_PREFIX = 'cgsys' + BS + 'menu' + BS
MENU_BUTTONS = {
    'save': 'Lưu game',                        # セーブ
    'load': 'Tải game',                        # ロード
    'backlog': 'Lịch sử hội thoại',            # バックログ
    'config': 'Cài đặt game',                  # ゲーム設定
    'tips': 'Thuật ngữ',                       # 用語解説
    'nextsel': 'Đến lựa chọn tiếp theo',       # 次の選択肢に移動
    'prevsel': 'Đến lựa chọn trước',           # 前の選択肢に移動
    'title': 'Về màn hình tiêu đề',            # タイトル画面に戻る
}
MENU_FRAME_W = 220
MENU_BAND = (10, 33)           # rows that may hold the Japanese line or its shadow
MENU_REF_COLS = (24, 30, 192, 197)   # columns the line never reaches (x 32-187 at the widest): the clean gradient
MENU_CX = 110                  # centre of the Japanese line and of the English name
MENU_BASELINE = 27             # the Japanese glyphs span rows 13-28
MENU_SIZE = 17
MENU_MIN_SIZE = 13
MENU_MAX_W = 156               # as wide as タイトル画面に戻る
MENU_BOOST = 1.3               # a thin serif at 17 px: make the strokes heavier
MENU_SHADOW = 0.6              # opacity of the soft dark shadow one pixel down and right

# Extra screen: the three big buttons (gallery, ending list, scene recall) are the same kind of picture as
# the in-game menu buttons (3 states of 220 x 62, white Japanese line over a gradient, gold English name).
EXTRA_PREFIX = 'cgsys' + BS + 'extra' + BS + 'exmode' + BS
EXTRA_BUTTONS = {
    'btn_cgmode_bt3.png': 'Thư viện',            # ギャラリー (same word as the gallery's title)
    'btn_endmode_bt3.png': 'Kết thúc',           # エンディング
    'btn_rpmode_bt3.png': 'Hồi tưởng cảnh',      # イベント回想
}

# Save / Load screen: three small light-blue buttons along the bottom. Every picture is 3 states (normal,
# over, disabled) of 51 x 24 side by side with a bold dark-blue Japanese label. The face is a smooth gradient
# whose blue channel is 255 everywhere except under the ink, so that tells the letters from the face.
SMALL_PREFIX = 'cgsys' + BS + 'saveload' + BS
SMALL_BUTTONS = {
    'btn_end_bt3.png': 'Thoát',                  # 終了
    'btn_rpmode_bt3.png': 'Hồi tưởng',           # 回想メニュー
    'btn_title_bt3.png': 'Tiêu đề',              # タイトル画面
}
SMALL_FRAME_W = 51
SMALL_BOX = (2, 48, 3, 20)     # x0, x1, y0, y1: where the label can be (ink spans x 2-47, rows 6-17; the outline is outside)
SMALL_BASELINE = 15
SMALL_SIZE = 12
SMALL_MIN_SIZE = 8
SMALL_MAX_W = 45               # nearly as wide as 回想メニュー
SMALL_STROKE = 0.5             # the Japanese is bold; grow a regular serif by this many px all round
SMALL_BLUE_MAX = 251           # face pixels have blue 255; anything below is ink or its soft edge

# Confirm dialogs, cgsys\confirm\dialog_*.png: 1024 x 576 pictures, a dark band with one white line of text in
# the middle (kana and kanji, or English for Quick Save / Quick Load) over a small ornament, and the Yes / No
# buttons (English, kept) are separate pictures. The eight pictures are the same band and ornament with a
# different line, so the text-free band is rebuilt from them: the line casts a soft shadow that only ever
# raises a pixel's alpha (the white strokes raise it most), so the picture with the lowest alpha at a pixel is
# the one that has no text or shadow there. The band rows of every picture are replaced by that, and the
# Vietnamese line is drawn in the same place as the old one: baseline 230, centred on x 511.5 (where the
# originals are centred). A second, smaller piece of text goes behind the first on the same baseline (the
# "(既読のみ)" of the jump question).
# dialog_cfginit.png says "Quick Save?" in the original (a copy of dialog_qsave.png that was never redrawn), but
# the scripts show it for ES.CONFIGINITCONF.DIALOG, "reset the settings", so it gets that question.
DIALOGS = {
    'dialog_end.png': ('Thoát game?', None),                                           # ゲームを終了しますか？
    'dialog_title.png': ('Trở về màn hình tiêu đề?', None),                            # タイトル画面に戻りますか？
    'dialog_prevsel.png': ('Quay lại lựa chọn trước?', None),                          # 前の選択肢に戻りますか？
    'dialog_nextsel.png': ('Nhảy đến lựa chọn tiếp theo?', '(chỉ phần đã đọc)'),       # 次の選択肢にジャンプしますか？（既読のみ）
    'dialog_savedelete.png': ('Xóa dữ liệu lưu này?', None),                           # このセーブデータを削除しますか？
    'dialog_qsave.png': ('Lưu nhanh?', None),                                          # Quick Save?
    'dialog_qload.png': ('Tải nhanh?', None),                                          # Quick Load?
    'dialog_cfginit.png': ('Khôi phục cài đặt mặc định?', None),                       # (Quick Save?) settings reset
}
DLG_BAND = (195, 250)          # rows the line and its shadow can be in (the pictures agree outside them)
DLG_BASELINE = 230
DLG_CENTER = 511.5
DLG_SIZE = 34                  # Latin cap height 23 px, like the originals' "Quick Save?"
DLG_MIN = 24
DLG_NOTE_SIZE = 21             # the small "(...)" after the question
DLG_NOTE_GAP = 9
DLG_MAX_W = 760

SS = 4                 # supersampling for the text
THRESH = 70            # panel texture never exceeds 60; text is white
TEXT_SIZE = 17         # px, the biggest the labels are drawn at
MIN_SIZE = 13
TEXT_BOOST = 1.25      # thin serif strokes: make the coverage a little heavier


def lum(a):
    return (a[..., 0] * 299 + a[..., 1] * 587 + a[..., 2] * 114) / 1000.0


def dilate(m, n):
    for _ in range(n):
        p = np.pad(m, 1)
        m = (p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
             | p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:])
    return m


def diffuse(sub, m, iters=600):
    """Fill the masked pixels of sub (h, w, 4 floats) by letting the surrounding values flow in."""
    sub[m] = sub[~m].mean(axis=0)
    for _ in range(iters):
        p = np.pad(sub, ((1, 1), (1, 1), (0, 0)), mode='edge')
        avg = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4.0
        sub[m] = avg[m]


def diffuse_side(sub, gap, side, iters=800):
    """Like diffuse, but a gap pixel only takes values from neighbours on the same side (side is a
    boolean picture: two regions that must not bleed into each other)."""
    known = side & ~gap
    if not known.any():
        return
    sub[gap] = sub[known].mean(axis=0)
    h, w = side.shape
    ps = np.pad(side, 1, mode='edge').astype(float)
    offsets = ((0, 1), (2, 1), (1, 0), (1, 2))              # up, down, left, right in the padded picture
    weights = [ps[dy:dy + h, dx:dx + w] for dy, dx in offsets]   # 1 where that neighbour is on this side
    den = np.maximum(sum(weights), 1e-6)
    for _ in range(iters):
        p = np.pad(sub, ((1, 1), (1, 1), (0, 0)), mode='edge')
        num = sum(p[dy:dy + h, dx:dx + w] * wt[..., None] for (dy, dx), wt in zip(offsets, weights))
        sub[gap] = (num / den[..., None])[gap]


def texture_source(sys_img):
    """High-pass of a text-free piece of the panel: the stone grain, to put back in the filled gaps."""
    ref = sys_img[400:515, 300:480, :3].mean(axis=2)
    im = Image.fromarray(np.clip(ref, 0, 255).astype(np.uint8))
    blur = np.array(im.filter(ImageFilter.GaussianBlur(2.0))).astype(float)
    return np.tile(ref - blur, (1, 3))      # wide enough for the longest label


def erase_label(a, tex, box, rng):
    x0, x1, y0, y1 = box
    sub = a[y0:y1, x0:x1]
    m = lum(sub) > THRESH
    if not m.any():
        return None
    m = dilate(m, 2)
    work = sub.copy()
    diffuse(work, m)
    h, w = m.shape
    oy = rng.integers(0, tex.shape[0] - h)
    ox = rng.integers(0, tex.shape[1] - w)
    grain = tex[oy:oy + h, ox:ox + w]
    work[..., :3] = np.clip(work[..., :3] + grain[..., None], 0, 255)
    sub[m] = work[m]
    return m


def text_layer(text, size, font_path, stroke=0.0):
    """Alpha picture (L, final scale) of the text, and the pixel its origin (left, baseline) sits on.
    stroke > 0 grows the letters by that many px all round (an outline layer)."""
    f = ImageFont.truetype(font_path, size * SS)
    sw = int(round(stroke * SS))
    l, t, r, b = f.getbbox(text, anchor='ls', stroke_width=sw)
    pad = 3
    ox = pad + max(0, -int(math.floor(l / SS)))
    oy = pad + int(math.ceil(-t / SS))
    w = ox + int(math.ceil(r / SS)) + pad
    h = oy + int(math.ceil(b / SS)) + pad
    big = Image.new('L', (w * SS, h * SS), 0)
    from PIL import ImageDraw
    ImageDraw.Draw(big).text((ox * SS, oy * SS), text, font=f, fill=255, anchor='ls',
                             stroke_width=sw, stroke_fill=255)
    small = big.resize((w, h), Image.LANCZOS)
    return small, ox, oy


def fit_size(text, max_w, font_path, start=TEXT_SIZE, lo=MIN_SIZE):
    for size in range(start, lo - 1, -1):
        f = ImageFont.truetype(font_path, size * SS)
        if f.getlength(text) / SS <= max_w:
            return size
    return lo


def text_width(text, size, font_path):
    return ImageFont.truetype(font_path, size * SS).getlength(text) / SS


def put(img, alpha_img, ox, oy, x, baseline, color, opacity=1.0, boost=1.0):
    """Composite a text_layer onto img (RGBA) in one colour; (x, baseline) is where its origin goes."""
    cov = np.clip(np.array(alpha_img).astype(float) / 255.0 * boost, 0, 1) * opacity
    rgba = np.zeros(cov.shape + (4,), np.uint8)
    rgba[..., :3] = color
    rgba[..., 3] = (cov * 255 + 0.5).astype(np.uint8)
    img.alpha_composite(Image.fromarray(rgba), (int(x) - ox, int(baseline) - oy))


def rank_filter(a, k, fn):
    """Running max (fn = np.maximum) or min (np.minimum) over a k x k window."""
    pad = k // 2
    p = np.pad(a, pad, mode='edge')
    h, w = a.shape
    out = None
    for dy in range(k):
        for dx in range(k):
            s = p[dy:dy + h, dx:dx + w]
            out = s if out is None else fn(out, s)
    return out


def build_button(png_bytes, text, font_path, report, name):
    img = Image.open(io.BytesIO(png_bytes)).convert('RGBA')
    a = np.array(img).astype(int)
    y0, y1 = BTN_BAND
    f0 = a[:, :FRAME_W]
    red = (f0[..., 0] - f0[..., 1] > 60) & (f0[..., 0] > 110) & (f0[..., 3] > 100)
    red[:y0] = False
    ys, xs = np.nonzero(red)
    left, right = int(xs.min()), int(xs.max())
    cx = (left + right) / 2.0
    size = fit_size(text, BTN_MAX_W, font_path, BTN_SIZE, 11)
    width = text_width(text, size, font_path)
    alpha, ox, oy = text_layer(text, size, font_path)
    # the soft dark shadow under the original letters, one pixel down and right
    shadow = Image.fromarray(np.array(alpha)).filter(ImageFilter.GaussianBlur(0.6))
    out = Image.new('RGBA', img.size)
    for f in range(3):
        fr = a[:, f * FRAME_W:(f + 1) * FRAME_W].copy()
        bg = fr[5, 5].copy()
        band = fr[y0:y1]                                  # a view: edits land in fr
        diff = np.abs(band - bg).max(axis=2) > 4
        diff[:, :max(0, left - 5)] = False
        diff[:, right + 6:] = False
        band[dilate(diff, 1)] = bg                       # the state's background is one flat colour
        im = Image.fromarray(fr.astype(np.uint8), 'RGBA')
        x = int(round(cx - width / 2.0))
        put(im, shadow, ox, oy, x + 1, 62, (0, 0, 0), opacity=0.5, boost=BTN_BOOST)
        put(im, alpha, ox, oy, x, 61, BTN_COLOR, opacity=BTN_ALPHA[f], boost=BTN_BOOST)
        out.paste(im, (f * FRAME_W, 0))
    report.append((name, text, size))
    return out


def blend(frame, cov, x, y, color, strength=1.0):
    """Mix a colour into the RGB of frame (h, w, 4 floats, edited in place) through the coverage cov
    (0..1) with its top-left at (x, y). The alpha channel is left alone, so the half-transparent
    disabled picture stays half-transparent."""
    h, w = cov.shape
    fh, fw = frame.shape[:2]
    cx0, cy0 = max(0, -x), max(0, -y)                    # the layer's padding may stick out of the frame
    cx1, cy1 = min(w, fw - x), min(h, fh - y)
    if cx0 >= cx1 or cy0 >= cy1:
        return
    reg = frame[y + cy0:y + cy1, x + cx0:x + cx1, :3]
    c = (cov[cy0:cy1, cx0:cx1] * strength)[..., None]
    reg[:] = reg * (1.0 - c) + np.array(color, float) * c


def build_menu_button(png_bytes, text, font_path, report, name):
    img = Image.open(io.BytesIO(png_bytes)).convert('RGBA')
    a = np.array(img).astype(float)
    y0, y1 = MENU_BAND
    lx0, lx1, rx0, rx1 = MENU_REF_COLS
    size = fit_size(text, MENU_MAX_W, font_path, MENU_SIZE, MENU_MIN_SIZE)
    width = text_width(text, size, font_path)
    alpha, ox, oy = text_layer(text, size, font_path)
    cov = np.array(alpha).astype(float) / 255.0
    shadow = np.array(Image.fromarray(np.array(alpha)).filter(ImageFilter.GaussianBlur(0.8))).astype(float) / 255.0
    cov = np.clip(cov * MENU_BOOST, 0, 1)
    x = int(round(MENU_CX - width / 2.0)) - ox
    y = MENU_BASELINE - oy
    for f in range(a.shape[1] // MENU_FRAME_W):
        fr = a[:, f * MENU_FRAME_W:(f + 1) * MENU_FRAME_W]       # a view: edits land in a
        band = fr[y0:y1]
        ref = np.concatenate([band[:, lx0:lx1], band[:, rx0:rx1]], axis=1)
        if np.abs(ref - ref.mean(axis=1, keepdims=True)).max() > 3:
            raise SystemExit('%s: the columns %s are not a clean gradient (is this the original picture?)' % (name, MENU_REF_COLS))
        bg = np.median(ref, axis=1)                              # one colour per row
        region = band[:, lx0:rx1]
        fill = np.broadcast_to(bg[:, None, :], region.shape)
        diff = np.abs(region[..., :3] - fill[..., :3]).max(axis=2) > 2
        diff = dilate(diff, 1)                                   # the letters and their soft shadow
        if not diff.any():
            raise SystemExit('%s frame %d: no Japanese text found' % (name, f))
        region[diff] = fill[diff]
        blend(fr, shadow, x + 1, y + 1, (0, 0, 0), MENU_SHADOW)
        blend(fr, cov, x, y, (255, 255, 255))
    report.append((name, text, size))
    return Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8), 'RGBA')


def build_small_button(png_bytes, text, font_path, report, name):
    img = Image.open(io.BytesIO(png_bytes)).convert('RGBA')
    a = np.array(img).astype(float)
    x0, x1, y0, y1 = SMALL_BOX
    size = fit_size(text, SMALL_MAX_W, font_path, SMALL_SIZE, SMALL_MIN_SIZE)
    width = text_width(text, size, font_path)
    stroke = SMALL_STROKE if size >= SMALL_SIZE else SMALL_STROKE / 2     # a shrunk label needs lighter strokes or the letters touch
    alpha, ox, oy = text_layer(text, size, font_path, stroke=stroke)
    cov = np.array(alpha).astype(float) / 255.0
    cx = None
    for f in range(a.shape[1] // SMALL_FRAME_W):
        fr = a[:, f * SMALL_FRAME_W:(f + 1) * SMALL_FRAME_W]     # a view: edits land in a
        sub = fr[y0:y1, x0:x1]
        ink = sub[..., 2] < SMALL_BLUE_MAX
        if not ink.any():
            raise SystemExit('%s frame %d: no Japanese text found' % (name, f))
        if cx is None:                                           # the first frame is the reference for the centre
            cols = np.nonzero(ink.any(axis=0))[0]
            cx = x0 + (cols[0] + cols[-1] + 1) / 2.0
        L = lum(sub)
        core = ink & (L <= np.percentile(L[ink], 20))            # the heart of the strokes
        color = tuple(float(v) for v in sub[core][:, :3].mean(axis=0))
        m = dilate(ink, 1)
        work = sub.copy()
        diffuse(work, m)                                         # the face is smooth: let it flow in
        sub[m] = work[m]
        x = int(round(cx - width / 2.0)) - ox
        blend(fr, cov, x, SMALL_BASELINE - oy, color)
    report.append((name, text, size))
    return Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8), 'RGBA')


def build_back(png_bytes, text, font_path, report, name):
    img = Image.open(io.BytesIO(png_bytes)).convert('RGBA')
    a = np.array(img).astype(float)
    x0, x1, y0, y1 = SUB_BOX
    sub = a[y0:y1, x0:x1]
    L = lum(sub)
    # The line is brown ink with a white halo. On the light painting the ink is the dark part; the last
    # characters lie over the dark coat (its edge runs down from x ~ 282), where only the halo is bright.
    yy, xx = np.mgrid[y0:y1, x0:x1]
    over_coat = xx >= np.maximum(SUB_COAT_UP[0] - SUB_COAT_UP[1] * (yy - 207),
                                 SUB_COAT_DOWN[0] + SUB_COAT_DOWN[1] * (yy - 250)) + 1
    dark = np.where(over_coat, L > SUB_HALO_MIN, L < SUB_INK_MAX)
    ys, xs = np.nonzero(dark)
    left, right = int(np.percentile(xs, 0.5)) + x0, int(np.percentile(xs, 99.5)) + x0
    top, bottom = int(np.percentile(ys, 1)) + y0, int(np.percentile(ys, 99)) + y0
    core = np.median(sub[dark & (L < 110)][:, :3], axis=0)
    m = dilate(dark, 4)                                   # strokes and the white halo round them
    # fill the gaps from their own side of the coat's edge, so the edge stays sharp
    work = sub.copy()
    for side in (over_coat, ~over_coat):
        gap = m & side
        if gap.any():
            diffuse_side(work, gap, side, iters=800)
    # the painting has a fine grain; a strip of it just below the line is put back into its filled gaps
    strip = a[261:277, 60:270, :3].mean(axis=2)
    blur = np.array(Image.fromarray(np.clip(strip, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.0))).astype(float)
    grain = np.tile(strip - blur, (3, 2))[:sub.shape[0], :sub.shape[1]]
    paint_gap = m & ~over_coat
    work[..., :3] = np.where(paint_gap[..., None], np.clip(work[..., :3] + grain[..., None], 0, 255), work[..., :3])
    sub[m] = work[m]
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')
    size = fit_size(text, right - left + 4, font_path, 22, 12)
    width = text_width(text, size, font_path)
    x = int(round((left + right) / 2.0 - width / 2.0))
    baseline = int(round((top + bottom) / 2.0 + size * 0.32))
    halo, hox, hoy = text_layer(text, size, font_path, stroke=1.6)
    body, box, boy = text_layer(text, size, font_path)
    put(out, halo, hox, hoy, x, baseline, (255, 255, 255), opacity=0.85)
    put(out, body, box, boy, x, baseline, tuple(int(v) for v in core), boost=1.15)
    report.append((name, text, size))
    report.append((name, 'japanese line at x %d-%d y %d-%d, ink %s' % (left, right, top, bottom, tuple(int(v) for v in core)), 0))
    return out


def paste_text(layer_img, text, x, baseline, size, font_path, boost=TEXT_BOOST, shadow=False):
    alpha, ox, oy = text_layer(text, size, font_path)
    arr = np.array(alpha).astype(float) / 255.0
    arr = np.clip(arr * boost, 0, 1)
    px, py = x - ox, baseline - oy
    if shadow:
        sh = Image.fromarray((arr * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.6))
        sa = np.clip(np.array(sh).astype(float) / 255.0 * 2.2, 0, 1) * 0.95
        shadow_rgba = np.zeros(sa.shape + (4,), np.uint8)
        shadow_rgba[..., 3] = (sa * 255).astype(np.uint8)
        layer_img.alpha_composite(Image.fromarray(shadow_rgba), (px + 1, py + 1))
    rgba = np.zeros(arr.shape + (4,), np.uint8)
    rgba[..., :3] = 255
    rgba[..., 3] = (arr * 255).astype(np.uint8)
    layer_img.alpha_composite(Image.fromarray(rgba), (px, py))


def build_page(name, png_bytes, labels, tex, font_path, report):
    img = Image.open(io.BytesIO(png_bytes)).convert('RGBA')
    a = np.array(img).astype(float)
    rng = np.random.default_rng(7)
    found = []
    for text, sx0, sx1, gt, gb, maxw in labels:
        y0, y1 = gt - 5, gb + 8
        box = (sx0, sx1, y0, y1)
        region = lum(a[gt - 1:gb + 2, sx0:sx1]) > 150
        cols = np.nonzero(region.any(axis=0))[0]
        if not len(cols):
            raise SystemExit('%s: no Japanese text found at y %d-%d' % (name, gt, gb))
        left, right = cols[0] + sx0, cols[-1] + sx0
        # only the text's own extent (plus a margin) is erased, so a neighbour is never touched
        ebox = (max(sx0, left - 4), min(sx1, right + 5), y0, y1)
        erase_label(a, tex, ebox, rng)
        found.append((text, left, gb, maxw, sx0))
    # labels of one column start on the same x (the Japanese glyphs have different side bearings)
    column = {}
    for text, left, gb, maxw, sx0 in found:
        column[sx0] = min(column.get(sx0, left), left)
    found = [(text, column[sx0], gb, maxw) for text, left, gb, maxw, sx0 in found]
    clear_title(a)
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')
    for text, left, gb, maxw in found:
        size = fit_size(text, maxw, font_path)
        paste_text(out, text, left, gb - 1, size, font_path)
        report.append((name, text, size))
    draw_title(out, TITLE, font_path, report, name)
    return out


def clear_title(a):
    """Erase the Japanese title in the top-left corner (in place). Its pixels and its soft shadow are
    the only ones that differ from the flat (0, 0, 0, 128) the corner is made of; the orange English
    name under it is left alone."""
    white = a[30:80, 30:300, 0] > 200
    xs = np.nonzero(white.any(axis=0))[0]
    if not len(xs):
        raise SystemExit('no title found in the top-left corner')
    x0, x1 = max(30, int(xs.min()) + 30 - 8), min(245, int(xs.max()) + 30 + 8)
    a[42:80, x0:x1] = (0, 0, 0, 128)
    a[80:82, max(x0, 130):x1] = (0, 0, 0, 128)


def draw_title(img, text, font_path, report, name):
    size = fit_size(text, TITLE_MAX_W, font_path, TITLE_SIZE, 24)
    paste_text(img, text, 48, 70, size, font_path, shadow=True)
    report.append((name, text, size))


def build_titled(png_bytes, text, font_path, report, name):
    """A screen whose only Japanese text is the title in the top-left corner."""
    img = Image.open(io.BytesIO(png_bytes)).convert('RGBA')
    a = np.array(img).astype(float)
    clear_title(a)
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')
    draw_title(out, text, font_path, report, name)
    return out


def dialog_background(arc, by_low):
    """The text-free band (rows DLG_BAND, uint8 RGBA) of the confirm dialogs, see DIALOGS. Refuses
    pictures that differ outside the band: then they are not the originals this was written for."""
    y0, y1 = DLG_BAND
    pics = []
    for fname in DIALOGS:
        e = by_low[('cgsys' + BS + 'confirm' + BS + fname).lower()]
        pics.append(np.array(Image.open(io.BytesIO(arc.read(e))).convert('RGBA')))
    stack = np.stack(pics)
    outside = np.concatenate([stack[:, :y0], stack[:, y1:]], axis=1)
    if (outside != outside[:1]).any():
        raise SystemExit('the confirm dialogs differ outside rows %d-%d (not the original cgsys.ypf?)' % (y0, y1))
    band = stack[:, y0:y1]
    pick = band[..., 3].argmin(axis=0)                     # the picture with the lowest alpha at each pixel
    return np.take_along_axis(band, pick[None, ..., None], axis=0)[0]


def build_dialog(png_bytes, text, note, bg, font_path, report, name):
    """A confirm dialog: replace the band that holds its line by the text-free one `bg` and draw `text`
    (and the smaller `note` after it) in the same place."""
    img = Image.open(io.BytesIO(png_bytes)).convert('RGBA')
    a = np.array(img)
    a[DLG_BAND[0]:DLG_BAND[1]] = bg
    out = Image.fromarray(a, 'RGBA')
    note_w = text_width(note, DLG_NOTE_SIZE, font_path) + DLG_NOTE_GAP if note else 0
    size = DLG_SIZE
    while size > DLG_MIN and text_width(text, size, font_path) + note_w > DLG_MAX_W:
        size -= 1
    width = text_width(text, size, font_path)
    x = int(round(DLG_CENTER - (width + note_w) / 2.0))
    paste_text(out, text, x, DLG_BASELINE, size, font_path, shadow=True)
    report.append((name, text, size))
    if note:
        paste_text(out, note, int(round(x + width + DLG_NOTE_GAP)), DLG_BASELINE, DLG_NOTE_SIZE, font_path, shadow=True)
        report.append((name, note, DLG_NOTE_SIZE))
    return out


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')   # the console may be cp932
    ap = argparse.ArgumentParser()
    ap.add_argument('--pac', required=True, help='original cgsys.ypf')
    ap.add_argument('--font', required=True)
    ap.add_argument('--out', required=True, help='new cgsys.ypf')
    ap.add_argument('--png-dir', help='also write the new pictures here (for a look)')
    args = ap.parse_args()

    arc = ypf.Ypf(args.pac)
    by_low = {e.name.lower(): e for e in arc.entries}
    sysimg = np.array(Image.open(io.BytesIO(arc.read(by_low[(PREFIX + 'back_system.png').lower()]))).convert('RGBA')).astype(float)
    tex = texture_source(sysimg)
    replacements = {}
    report = []

    def keep(entry, picture, label):
        buf = io.BytesIO()
        picture.save(buf, 'PNG', optimize=True)
        replacements[entry.name] = buf.getvalue()
        if args.png_dir:
            dest = os.path.join(args.png_dir, *label.split('/'))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            picture.save(dest)

    for fname, labels in PAGES.items():
        e = by_low[(PREFIX + fname).lower()]
        keep(e, build_page(fname, arc.read(e), labels, tex, args.font, report), 'config/' + fname)
    for rel, text in TITLES.items():                       # rel uses '/', the archive uses backslashes
        e = by_low[('cgsys' + BS + rel.replace('/', BS)).lower()]
        keep(e, build_titled(arc.read(e), text, args.font, report, rel), rel)
    for fname, text in BUTTONS.items():
        e = by_low[(TITLE_PREFIX + fname).lower()]
        keep(e, build_button(arc.read(e), text, args.font, report, fname), 'title/' + fname)
    for key, text in MENU_BUTTONS.items():
        for suffix in ('_bt3', '_na'):
            fname = 'btn_%s%s.png' % (key, suffix)
            e = by_low[(MENU_PREFIX + fname).lower()]
            keep(e, build_menu_button(arc.read(e), text, args.font, report, 'menu/' + fname), 'menu/' + fname)
    for fname, text in EXTRA_BUTTONS.items():
        e = by_low[(EXTRA_PREFIX + fname).lower()]
        keep(e, build_menu_button(arc.read(e), text, args.font, report, 'exmode/' + fname), 'extra/exmode/' + fname)
    for fname, text in SMALL_BUTTONS.items():
        e = by_low[(SMALL_PREFIX + fname).lower()]
        keep(e, build_small_button(arc.read(e), text, args.font, report, 'saveload/' + fname), 'saveload/' + fname)
    e = by_low[(TITLE_PREFIX + 'back.png').lower()]
    keep(e, build_back(arc.read(e), SUBTITLE, args.font, report, 'title/back.png'), 'title/back.png')
    dlg_bg = dialog_background(arc, by_low)
    for fname, (text, note) in DIALOGS.items():
        e = by_low[('cgsys' + BS + 'confirm' + BS + fname).lower()]
        keep(e, build_dialog(arc.read(e), text, note, dlg_bg, args.font, report, 'confirm/' + fname), 'confirm/' + fname)
    for r in report:
        print('%-16s size %2d  %s' % (r[0], r[2], r[1]))
    arc.write(args.out, replacements)
    print('wrote', args.out, '(%d pictures replaced)' % len(replacements))


if __name__ == '__main__':
    main()
