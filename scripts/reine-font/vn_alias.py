"""Point the Vietnamese pseudo-codepoints of the Reine des Fleurs VN mod at real glyphs.

The community Vietnamese mod for Reine des Fleurs (JP ROM 0100B5800C0E4000) has no
Vietnamese range in its fonts.  It parks each accented letter on a code point the
game never uses - Greek, Cyrillic, circled numbers - so its UI strings carry
`Α` where the screen shows `à`.  A font generated with ffugen.py holds the letters
at their real code points, so on its own it would turn those strings into Greek.

This tool makes the pseudo code points share the real glyph's table entry
(advance, height, bitmap offset): nothing is copied, the .ffu keeps its size and
both spellings draw the same letter.

    python vn_alias.py <font.ffu> [<font.ffu> ...]      # edits in place

The table was read off the mod's own advfont.ffu, glyph by glyph; it is strictly
sequential, in this order of letters:

    a  : à á ả ã ạ  ầ ấ ẩ ẫ ậ â  ằ ắ ẳ ẵ ặ ă
    e  : è é ẻ ẽ ẹ  ề ế ể ễ ệ ê
    i  : ì í ỉ ĩ ị
    ơ  : ờ ớ ở ỡ ợ ơ        o : ò ó ỏ õ ọ        ô : ồ ố ổ ỗ ộ ô
    u  : ù ú ủ ũ ụ          ư : ừ ứ ử ữ ự ư      y : ỳ ý ỷ ỹ ỵ

onto Α..Ω, α..ω, Ё, А..Р (66 lower-case letters), then the capitals in the same
order onto С..я, ё, ①.. (no Ê and no Ô: the mod has no slot for them), and
finally ⑰ = đ, ⑱ = Đ.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', 'engines', 'otomate', 'tools'))
from ffu import FFU  # noqa: E402

LOWER = ('àáảãạầấẩẫậâằắẳẵặă' 'èéẻẽẹềếểễệê' 'ìíỉĩị' 'ờớởỡợơ' 'òóỏõọ'
         'ồốổỗộô' 'ùúủũụ' 'ừứửữựư' 'ỳýỷỹỵ')
UPPER = ('ÀÁẢÃẠẦẤẨẪẬÂẰẮẲẴẶĂ' 'ÈÉẺẼẸỀẾỂỄỆ' 'ÌÍỈĨỊ' 'ỒỐỔỖỘ' 'ÒÓỎÕỌ'
         'ỜỚỞỠỢƠ' 'ÙÚỦŨỤ' 'ỪỨỬỮỰƯ' 'ỲÝỶỸỴ')

GREEK_UP = [chr(c) for c in list(range(0x391, 0x3A2)) + list(range(0x3A3, 0x3AA))]
GREEK_LO = [chr(c) for c in list(range(0x3B1, 0x3C2)) + list(range(0x3C3, 0x3CA))]
CYR_UP = [chr(c) for c in range(0x410, 0x430)]
CYR_LO = [chr(c) for c in range(0x430, 0x450)]
SLOTS = (GREEK_UP + GREEK_LO + ['Ё'] + CYR_UP + CYR_LO + ['ё']
         + [chr(c) for c in range(0x2460, 0x2470)])      # ① .. ⑯

# slots are consumed in order: 66 lower case, then the capitals, then đ Đ at ⑰ ⑱.
# Capitals skip Ê and Ô, which the mod never had a slot for; the slot sequence
# is the same either way because their place is simply absent from UPPER above.
PSEUDO = {}
for ch, slot in zip(LOWER + UPPER, SLOTS):
    PSEUDO[slot] = ch
PSEUDO['⑰'] = 'đ'
PSEUDO['⑱'] = 'Đ'


def alias(path):
    data = bytearray(open(path, 'rb').read())
    f = FFU(bytes(data))
    done = miss = 0
    for pseudo, real in PSEUDO.items():
        gp, gr = f.index(pseudo), f.index(real)
        if gp is None or gr is None:
            miss += 1
            continue
        src = f.off_gtab + gr * 8
        dst = f.off_gtab + gp * 8
        data[dst:dst + 8] = data[src:src + 8]
        done += 1
    open(path, 'wb').write(data)
    print('%s: %d pseudo code points aliased, %d missing' % (os.path.basename(path), done, miss))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    for p in sys.argv[1:]:
        alias(p)
