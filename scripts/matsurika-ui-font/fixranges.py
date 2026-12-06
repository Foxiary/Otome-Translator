import sys
from fontTools.ttLib import TTFont
for p in sys.argv[1:]:
    f = TTFont(p)
    f.recalcUnicodeRanges = False
    o = f['OS/2']
    print(p.split('/')[-1], 'before', hex(o.ulUnicodeRange1), hex(o.ulUnicodeRange2), hex(o.ulCodePageRange1))
    # Basic Latin, Latin-1, Latin Ext-A, Ext-B, IPA no, Latin Ext Additional (Vietnamese), punctuation
    o.ulUnicodeRange1 = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 29)
    o.ulUnicodeRange2 = 1 << (40 - 32)      # general punctuation is bit 31 of range1 actually; keep simple
    o.ulUnicodeRange2 = 0
    o.ulUnicodeRange1 |= (1 << 31)          # General Punctuation
    o.ulUnicodeRange3 = 0; o.ulUnicodeRange4 = 0
    o.ulCodePageRange1 = (1 << 0) | (1 << 8)    # Latin 1 + Vietnamese
    o.ulCodePageRange2 = 0
    f.save(p)
    print('  after', hex(o.ulUnicodeRange1), hex(o.ulCodePageRange1))
