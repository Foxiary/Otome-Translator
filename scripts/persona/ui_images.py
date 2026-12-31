#!/usr/bin/env python3
"""Draw the Vietnamese UI pictures of PersonA (texts: ui_text.json).

Each picture is made from the game's own: the Japanese text is taken out and the
Vietnamese drawn in the same colours. Where several pictures share a background
(menu buttons, option buttons, page headers) the clean background is put together
from them; elsewhere the text is filled in from what surrounds it.

draw(pictures) -> {name: RGBA array}, pictures = {name: RGBA array} of the game.
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SCALE = 4
FONTS = {"bold": "SourceSerif4-Bold.ttf", "semi": "SourceSerif4-SemiBold.ttf"}

LIGHT = dict(fill=[(253, 247, 195)], glow=(214, 160, 30), radius=2.6, strength=1.5)
GOLD = dict(fill=[(226, 198, 156), (214, 177, 118), (190, 134, 54), (140, 99, 36), (200, 163, 105)],
            glow=(12, 9, 6), radius=1.0, strength=1.6)
STYLES = {
    "light": LIGHT,
    "gold": GOLD,
    "menu": dict(GOLD, fill=[(172, 150, 116), (170, 145, 100), (155, 114, 51), (128, 94, 39), (167, 142, 100)],
                 glow=(16, 16, 18)),
    "grey": dict(fill=[(92, 92, 92), (84, 85, 85), (62, 62, 62), (80, 80, 80)], glow=(18, 18, 18), radius=1.0, strength=1.2),
    "ink": dict(fill=[(44, 23, 16)]),
    "title": dict(fill=[(255, 248, 244)], glow=(120, 14, 24), radius=2.0, strength=1.5),
    "title_h": dict(fill=[(255, 252, 226)], glow=(255, 158, 0), radius=2.4, strength=1.4),
    "header": dict(fill=[(245, 187, 110), (240, 182, 107), (232, 172, 101)]),
    "dialog": dict(fill=[(220, 183, 140)], glow=(12, 2, 2), radius=1.0, strength=1.0),
    "brown": dict(fill=[(73, 49, 15)]),
    "log": dict(fill=[(146, 94, 20)]),
    "carved": dict(fill=[(42, 29, 8)], glow=(176, 140, 70), radius=0.7, strength=0.7),
    "caution": dict(fill=[(212, 200, 185)]),
    "faint": dict(fill=[(205, 160, 165)]),
    "pause": dict(fill=[(196, 204, 0)]),
    "staff": dict(fill=[(255, 255, 255)], glow=(120, 120, 120), radius=1.6, strength=0.8),
}


def _blur(a, radius):
    """Gaussian blur of a 2-D array, zero outside."""
    n = int(3 * radius + 0.5)
    kernel = np.exp(-0.5 * (np.arange(-n, n + 1) / radius) ** 2).astype(np.float32)
    kernel /= kernel.sum()
    for _ in range(2):
        wide = np.pad(a.astype(np.float32), ((n, n), (0, 0)))
        a = sum(k * wide[i:i + len(a)] for i, k in enumerate(kernel)).T
    return a


class Painter:
    def __init__(self, fonts):
        self.folder, self.cache = fonts, {}

    def font(self, weight, size):
        key = weight, size
        if key not in self.cache:
            self.cache[key] = ImageFont.truetype(os.path.join(self.folder, FONTS[weight]), round(size * SCALE))
        return self.cache[key]

    def width(self, text, weight, size):
        return self.font(weight, size).getlength(text) / SCALE

    def text(self, picture, text, x, baseline, size, style, weight="bold", align="center", most=None):
        """Draw onto an RGBA array; the size shrinks until the text is at most `most` wide."""
        while most and self.width(text, weight, size) > most:
            size -= 0.25
        x -= self.width(text, weight, size) * {"left": 0, "center": 0.5, "right": 1}[align]
        left, top = max(0, int(x - 12)), max(0, int(baseline - 1.3 * size - 8))
        picture = picture[top:int(baseline + 0.5 * size + 8), left:int(x + self.width(text, weight, size) + 12)]
        x, baseline = x - left, baseline - top
        h, w = picture.shape[:2]
        sheet = Image.new("L", (w * SCALE, h * SCALE))
        ImageDraw.Draw(sheet).text((round(x * SCALE), round(baseline * SCALE)), text, 255, self.font(weight, size), "ls")
        ink = np.asarray(sheet.resize((w, h), Image.BOX)).astype(np.float32) / 255
        look = STYLES[style]
        if "glow" in look:
            halo = np.clip(_blur(np.asarray(sheet.filter(ImageFilter.MaxFilter(SCALE + 1)).resize((w, h), Image.BOX))
                                 .astype(np.float32) / 255, look["radius"]) * look["strength"], 0, 1)
            _over(picture, np.array(look["glow"], np.float32), halo)
        fill = np.array(look["fill"], np.float32)
        top, bottom = baseline - size * 0.7, baseline + size * 0.05
        at = np.clip((np.arange(h) + 0.5 - top) / (bottom - top), 0, 1) * (len(fill) - 1)
        low = np.minimum(at.astype(int), len(fill) - 1)
        high = np.minimum(low + 1, len(fill) - 1)
        colour = fill[low] + (fill[high] - fill[low]) * (at - low)[:, None]
        _over(picture, colour[:, None, :], ink)


def _over(picture, colour, cover):
    """Lay a colour with coverage 0..1 over an RGBA array of floats."""
    under = picture[..., 3] / 255
    total = cover + under * (1 - cover)
    safe = np.where(total > 0, total, 1)[..., None]
    picture[..., :3] = np.where(total[..., None] > 0, (colour * cover[..., None] +
                                picture[..., :3] * (under * (1 - cover))[..., None]) / safe, picture[..., :3])
    picture[..., 3] = total * 255


def _grow(mask, n):
    return np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(2 * n + 1))) > 0


NEAR = ((0, 37), (0, -41), (9, 23), (-9, -29), (11, 5), (-11, 13), (13, -61), (-13, 71), (5, 97), (3, -113))


def fill_in(picture, box, threshold=22, grow=2, mask=None, grain_from=NEAR):
    """Take the text out of a box: what differs from the median around it (or `mask`) is
    replaced by the colours next to it, with the grain found at the given distances."""
    x0, y0, x1, y1 = box
    m = 14
    X0, Y0, X1, Y1 = max(0, x0 - m), max(0, y0 - m), min(picture.shape[1], x1 + m), min(picture.shape[0], y1 + m)
    part = picture[Y0:Y1, X0:X1, :3].copy()
    inside = np.zeros(part.shape[:2], bool)
    inside[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = True
    if mask is None:
        smooth = np.asarray(Image.fromarray(part.astype(np.uint8)).filter(ImageFilter.MedianFilter(19))).astype(np.float32)
        mask = np.abs(part - smooth).max(2) > threshold
    hole = _grow(mask & inside, grow) & inside
    known = (~hole).astype(np.float32)
    new, done = np.zeros_like(part), np.zeros(part.shape[:2], bool)
    for radius in (2, 4, 8, 16, 40):
        weight = _blur(known, radius)
        guess = np.stack([_blur(part[..., c] * known, radius) for c in range(3)], 2) / np.maximum(weight, 1e-6)[..., None]
        use = ~done & (weight > 0.12)
        new[use] = guess[use]
        done |= use
    new = np.stack([_blur(np.where(hole, new[..., c], part[..., c]), 1.5) for c in range(3)], 2)
    grain = part - np.stack([_blur(part[..., c] * known, 2) for c in range(3)], 2) / np.maximum(_blur(known, 2), 1e-3)[..., None]
    grain[~(_blur(known, 1) > 0.98)] = np.nan
    left = hole.copy()
    for dy, dx in grain_from:
        moved = np.roll(grain, (dy, dx), (0, 1))
        use = left & np.isfinite(moved[..., 0])
        new[use] += np.clip(moved[use], -14, 14)
        left &= ~use
    part[hole] = np.clip(new[hole], 0, 255)
    picture[Y0:Y1, X0:X1, :3] = part
    alpha = picture[Y0:Y1, X0:X1, 3]
    alpha[hole] = np.median(alpha[~hole])       # text can be more solid than the paper under it


def _plain_buttons(pictures, box, dark):
    """The background of small buttons that differ only in their text: each pixel from the
    pictures without ink there, the rest filled in."""
    stack = np.stack(pictures)
    x0, y0, x1, y1 = box
    level = stack[..., :3].mean(3)
    if dark:
        level = -level
    ground = _blur(np.pad(np.sort(level, 0)[1], 20, "edge"), 5)[20:-20, 20:-20]
    inked = np.stack([_grow(l - ground > 14, 1) for l in level])
    clear = (~inked).astype(np.float32)[..., None]
    count = clear.sum(0)
    out = np.where(count > 0, (stack * clear).sum(0) / np.maximum(count, 1), stack[0])
    inside = np.zeros(level.shape[1:], bool)
    inside[y0:y1, x0:x1] = True
    out[~inside] = stack[0][~inside]
    wide = np.pad(out, ((14, 14), (14, 14), (0, 0)), "edge")
    fill_in(wide, (x0 + 14, y0 + 14, x1 + 14, y1 + 14), grow=1,
            mask=np.pad(count[..., 0] < 1, 14)[y0:y1 + 28, x0:x1 + 28], grain_from=())
    return wide[14:-14, 14:-14]


def _wipe(picture, box, dy):
    """Replace a whole box by the colours around it, with the grain of the area dy above it."""
    x0, y0, x1, y1 = box
    grain = picture[y0 + dy:y1 + dy, x0:x1, :3].copy()
    fill_in(picture, box, grow=0, mask=np.ones((y1 - y0 + 28, x1 - x0 + 28), bool), grain_from=())
    smooth = np.stack([_blur(np.pad(grain[..., c], 12, "edge"), 4)[12:-12, 12:-12] for c in range(3)], 2)
    picture[y0:y1, x0:x1, :3] = np.clip(picture[y0:y1, x0:x1, :3] + np.clip(grain - smooth, -16, 16), 0, 255)


def _recolour(source, like, keep):
    """The picture `source` in the colours of `like` (a linear map fitted where keep is true)."""
    a = np.concatenate([source[keep][:, :3], np.ones((keep.sum(), 1))], 1)
    fit, *_ = np.linalg.lstsq(a, like[keep][:, :3], rcond=None)
    return np.clip(np.concatenate([source[..., :3], np.ones(source.shape[:2] + (1,))], 2) @ fit, 0, 255)


HEADERS = {     # box of the bracketed title, x and baseline of the new one
    "IF_EL01": (216, 22, 332, 46), "IF_CG01": (218, 22, 334, 46), "IF_MU01": (198, 22, 276, 46),
    "IF_RE01": (236, 22, 346, 46), "IF_SV01": (166, 22, 258, 46), "IF_PRF1": (206, 22, 330, 46),
    "IF_LD01": (166, 22, 258, 46),
}
OPTION_LABELS = {       # box of the Japanese label, middle of the new one
    "config": ((139, 82, 208, 103), 173), "skip": ((78, 122, 184, 143), 132), "screen": ((94, 199, 170, 219), 132),
    "skip_after_choice": ((30, 276, 228, 297), 132), "effects": ((46, 355, 217, 376), 132),
    "hide_cursor": ((34, 434, 230, 455), 132), "text": ((376, 82, 477, 103), 426), "font": ((336, 124, 436, 145), 386),
    "speed": ((336, 199, 438, 219), 386), "auto": ((336, 277, 438, 297), 386), "sound": ((667, 82, 738, 103), 702),
    "master": ((605, 124, 707, 145), 656), "music": ((621, 194, 692, 215), 656), "se": ((615, 264, 694, 285), 654),
    "hse": ((609, 334, 705, 355), 650), "voice": ((622, 404, 690, 425), 646),
}


def draw(pictures, fonts, texts=None):
    texts = texts or json.load(open(os.path.join(HERE, "ui_text.json"), encoding="utf-8"))
    say, paint, out = texts["images"], Painter(fonts), {}
    get = lambda name: pictures[name].astype(np.float32).copy()

    for group, size in (("IF_TLB", 15.5), ("IF_EXB", 15.5)):
        for i in range(1, 6):
            name = "%s%02d" % (group, i)
            p = get(name + "n")
            p[:, 196:] = 0
            paint.text(p, say[name], 275, 29, size, "title", align="right")
            out[name + "n"] = p
            p = get(name + "h")
            p[:, 196:] = np.median(p[1:4, 196:], 0)
            paint.text(p, say[name], 275, 29, size, "title_h", align="right")
            out[name + "h"] = p

    for state, style in (("n", "menu"), ("h", "light"), ("d", "grey")):
        blank = get("IF_MNB01" + ("n" if state == "h" else state))
        clean = blank.copy()        # the checks repeat every 15.5 pixels: 62 to the side is the same check
        clean[16:39, 80:134] = blank[16:39, 18:72]
        clean[16:39, 70:80] = clean[16:39, 132:142]
        blank = clean
        small = np.asarray(Image.fromarray(blank.astype(np.uint8)).resize((184, 45), Image.LANCZOS)).astype(np.float32)
        for i in range(1, 13):
            name = "IF_MNB%02d" % i
            p = get(name + state)
            if i < 10:
                p[14:39, 16:183] = blank[14:39, 16:183]
                paint.text(p, say[name], 99.5, 34, 17, style, most=164)
            else:
                p[13:36, 15:169] = small[13:36, 15:169]
                paint.text(p, say[name], 92, 31, 16.5, style, most=152)
            out[name + state] = p

    for state, style in (("n", "ink"), ("p", "light")):
        blank = _plain_buttons([get("IF_PRFB_%s%s" % (k, state)) for k in ("1_1", "1_2", "2_1", "2_2", "3_1", "3_2")], (4, 3, 80, 26), state == "n")
        wide = np.asarray(Image.fromarray(blank.astype(np.uint8)).resize((98, 30), Image.LANCZOS)).astype(np.float32)
        for k in ("1_1", "1_2", "2_1", "2_2", "4_1", "4_2"):
            name = "IF_PRFB_" + k
            p = (wide if k[0] == "4" else blank).copy()
            paint.text(p, say[name], p.shape[1] / 2 - 0.5, 19.5, 15.5, style, most=p.shape[1] - 14)
            out[name + state] = p

    for name in ("IF_PRFB_6", "IF_PRFB_7", "IF_PRFB_8", "IF_CGB_01", *("IF_%sB%02d" % (k, i) for k in ("LD", "SV") for i in range(1, 5))):
        p = np.zeros_like(get(name + "n"))
        middle_x = p.shape[1] / 2
        paint.text(p, say[name], middle_x, 21.5, 14, "gold", most=p.shape[1] - 8)
        out[name + "n"] = p
        p = get(name + "h")
        mask = np.zeros(p.shape[:2], bool)
        mask[6:-6, 6:-6] = True
        _hole(p, mask)
        paint.text(p, say[name], middle_x, 21.5, 14, "light", most=p.shape[1] - 14)
        out[name + "h"] = p

    for name, base, size in (("IF_PRFB_9", 19.5, 14.5), ("IF_NIB01", 19.5, 14.5), ("IF_NIB02", 29, 18)):
        for state in "nh":
            p = get(name + state)
            h, w = p.shape[:2]
            fill_in(p, (8, 5, w - 8, h - 5), 14, 3, grain_from=())
            style = "light" if state == "h" else "carved" if name == "IF_PRFB_9" else "ink"
            paint.text(p, say[name], w / 2 - 0.5, base, size, style, most=w - 16)
            out[name + state] = p

    for name in ("IF_DLGB01", "IF_DLGB02"):
        for state, style in (("n", "gold"), ("h", "light")):
            p = get(name + state)
            p[:, 30:] = 0
            paint.text(p, say[name], 34, 21, 16.5, style, align="left", most=48)
            out[name + state] = p

    p = get("IF_AR01")
    p[:, 15:75] = np.median(p[1:4, 15:75], 0)
    paint.text(p, say["IF_AR01"], 48, 18.5, 14.5, "faint")
    out["IF_AR01"] = p

    p = get("IF_Paused")
    p[:] = p[2, 2]
    paint.text(p, say["IF_Paused"], 400, 310, 54, "pause")
    out["IF_Paused"] = p

    red = [get(n)[:60, :420] for n in HEADERS if n != "IF_LD01"]
    clean = np.min(red, 0)
    option = None
    for name, (x0, y0, x1, y1) in HEADERS.items():
        p = get(name)
        if name == "IF_LD01":
            keep = np.zeros((60, 420), bool)
            keep[4:44, 262:415] = True
            p[y0:y1, x0:x1, :3] = _recolour(clean, p[:60, :420], keep)[y0:y1, x0:x1]
        else:
            p[y0:y1, x0:x1] = clean[y0:y1, x0:x1]
        label = texts["option_screen"]["title"] if name == "IF_PRF1" else say[name]
        paint.text(p, label, x0 + 6, 39, 16.5, "header", "semi", "left")
        out[name] = p
        option = p if name == "IF_PRF1" else option

    for key, (box, x) in OPTION_LABELS.items():
        fill_in(option, box, 16, 2)
    for key, (box, x) in OPTION_LABELS.items():
        head = key in ("config", "text", "sound")
        paint.text(option, texts["option_screen"][key], x, box[1] + 15.5, 14.5 if head else 15, "brown", "semi",
                   most={"master": 128, "sound": 82, "config": 84, "text": 84}.get(key, 196))

    p = get("IF_ML01")
    _wipe(p, (238, 58, 412, 79), 22)
    paint.text(p, say["IF_ML01"], 325, 74, 16.5, "log", "semi")
    out["IF_ML01"] = p

    base = get("IF_DLG01")
    for name in say:
        if name.startswith("IF_DLG02_"):
            p = get(name)
            keep = np.zeros(p.shape[:2], bool)
            keep[27:67, 500:780] = True
            clean = _recolour(base, p, keep) if np.abs(p[keep] - base[keep]).max() > 6 else base[..., :3]
            p[27:67, 130:495, :3] = clean[27:67, 130:495]
            paint.text(p, say[name], 312, 50, 17, "dialog", most=345)
            out[name] = p

    p = get("IF_PRF2")
    for x, label in zip((476, 610), texts["voice_screen"]):
        _wipe(p, (x, 516, x + 82, 550), -36)
        for i, line in enumerate(label):
            paint.text(p, line, x + 5, 529 + 16 * i, 14, "light", align="left", most=73)
    out["IF_PRF2"] = p

    p, label = get("IF_NI01"), texts["name_screen"]
    for box in ((118, 119, 296, 137), (82, 234, 124, 251), (82, 298, 124, 314)):
        fill_in(p, box, 16, 2)
    paint.text(p, label["title"], 205, 134, 16, "brown", "semi")
    paint.text(p, label["family"], 103, 247, 13, "brown", "semi")
    paint.text(p, label["first"], 103, 310, 13, "brown", "semi")
    out["IF_NI01"] = p

    p = get("IF_NT01")
    bright = p[..., :3].min(2) > 118
    mask = np.zeros_like(bright)
    mask[172:392, 130:680] = bright[172:392, 130:680]
    mask[415:492, 235:600] = bright[415:492, 235:600]
    m = 14
    box = (130, 172, 680, 492)
    fill_in(p, box, grow=2, mask=mask[box[1] - m:box[3] + m, box[0] - m:box[2] + m])
    for i, line in enumerate(texts["caution"]["large"]):
        paint.text(p, line, 404, 199 + 35.5 * i, 22.5, "caution", "semi", most=550)
    for i, line in enumerate(texts["caution"]["small"]):
        paint.text(p, line, 416, 433 + 24 * i, 14, "caution", "semi", most=480)
    out["IF_NT01"] = p

    p = get("IF_SR01a")
    ink = p[..., 3] > 40
    rows = [r for r in _runs(ink[:, :395].any(1)) if not ink[r[0]:r[1], 396:408].any() and r[1] - r[0] < 40]
    if len(rows) != len(texts["staff_roles"]):
        raise ValueError("the staff roll has %d roles" % len(rows))
    for (y0, y1), role in zip(rows, texts["staff_roles"]):
        p[y0 - 3:y1 + 3, :398] = 0
        paint.text(p, role, 385, (y0 + y1) / 2 + 5.5, 16.5, "staff", "semi", "right")
    y0, y1 = [r for r in _runs(ink.any(1)) if r[0] > 4100 and r[1] - r[0] < 40][-1]
    p[y0 - 3:y1 + 3] = 0
    paint.text(p, texts["staff_production"], 400, (y0 + y1) / 2 + 6, 19, "staff", "bold")
    out["IF_SR01a"] = p
    return {n: np.clip(np.rint(a), 0, 255).astype(np.uint8) for n, a in out.items()}


def _hole(p, mask):
    """Fill a masked area smoothly from its rim."""
    known = (~mask & (p[..., 3] > 200)).astype(np.float32)
    for radius in (30, 12, 5):
        weight = _blur(known, radius)
        for c in range(3):
            value = _blur(p[..., c] * known, radius) / np.maximum(weight, 1e-6)
            p[..., c] = np.where(mask & (weight > 0.02), value, p[..., c])
    p[mask, 3] = 255


def _runs(row):
    edges = np.flatnonzero(np.diff(np.concatenate([[0], row.astype(int), [0]])))
    return list(zip(edges[::2], edges[1::2]))
