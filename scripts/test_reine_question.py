"""Checks for scripts/reine-question-text/{question_text,help_text,target_conf}.py.
Run: python -I scripts/test_reine_question.py"""
import importlib.util
import os
import struct
import sys

here = os.path.dirname(os.path.abspath(__file__))


def load(name, *path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(here, *path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


qt = load('question_text', 'reine-question-text', 'question_text.py')
ht = load('help_text', 'reine-question-text', 'help_text.py')

# --- the nine questions -------------------------------------------------------------------
assert len(qt.QUESTIONS) == 9
# byte capacity of the Japanese block each one overwrites (the block's own length, one is the NUL)
CAP = {
    '誰の話を聞きに行きますか': 40, '誰の話を聞きますか': 28, 'どの記憶を思い出しますか': 40,
    'どのページを見ますか': 32, '彼の真実のヒントとなるのは？': 44, '誰の報告書を読みますか': 36,
    '女神・ミレーヌの話とは': 36, '女神の存在が不可欠な理由とは': 44, '聞いて欲しい話は？': 28,
}
assert CAP.keys() == qt.QUESTIONS.keys()
for jp, vn in qt.QUESTIONS.items():
    enc = qt.ENCODED[jp]
    assert len(enc) < CAP[jp], (jp, vn, len(enc))
    assert not enc.decode('utf-8').isascii() or vn.isascii()
    assert vn.endswith('?') or jp.endswith('とは'), vn

# accented letters become pseudo code points, plain letters stay
assert qt.encode('ai?') == b'ai?'
assert qt.encode('ạ') != 'ạ'.encode('utf-8')
assert qt.encode('đ').decode('utf-8') == '⑰' and qt.encode('Đ').decode('utf-8') == '⑱'
for bad in ('Ê', 'Ô', '誰'):
    try:
        qt.encode(bad)
    except ValueError:
        pass
    else:
        raise AssertionError('accepted %r' % bad)

# padding keeps the block size and always leaves a NUL
assert qt.pad_to(b'abc', 8) == b'abc' + b'\x00' * 5
for n in (8, 9):
    try:
        qt.pad_to(b'x' * n, 8)
    except ValueError:
        pass
    else:
        raise AssertionError('accepted an overlong question')

# a re-run recognises its own output as done
for jp, enc in qt.ENCODED.items():
    assert qt.DONE[enc] == jp

# --- the Help window punctuation --------------------------------------------------------------
comma = '、'.encode('utf-8')
dot = '・'.encode('utf-8')
a = b'Cham vao de chon' + comma + b'#nChon'
assert ht.fix_string(a) == b'Cham vao de chon,#nChon'
b = b'nhan vat' + dot + b'Quyet dinh'
assert ht.fix_string(b) == b'nhan vat, quyet dinh'
for s in (a, b):
    assert len(ht.fix_string(s)) < len(s)
assert ht.fix_string(ht.fix_string(b)) == ht.fix_string(b)            # idempotent
assert ht.fix_string(b'plain') == b'plain'

# --- the "whose story?" yes/no box: name goes after the question ------------------------------
tc = load('target_conf', 'reine-question-text', 'target_conf.py')
assert tc.format_ok(tc.NEW_TEXT) and not tc.format_ok(tc.OLD_TEXT)
assert not tc.format_ok('%s %s') and not tc.format_ok('%d %s') and not tc.format_ok('%s 100%')
assert tc.NEW_TEXT % 'Ghislain' == 'Bắt đầu câu chuyện của Ghislain?'
assert tc.NEW.encode('utf-8') == qt.encode(tc.NEW_TEXT) and '%s' in tc.NEW

# a tiny GSTL with the record next to two others: only that record changes
import gbnl  # noqa: E402  (on sys.path through target_conf)


def gstl(texts):
    keys = ['IDS_GAME_TOP', tc.KEY, 'IDS_GAME_TAIL']
    pool, rel = bytearray(), {}
    for s in [k for pair in zip(keys, texts) for k in pair]:
        if s not in rel:
            rel[s] = len(pool)
            pool += s.encode('utf-8') + b'\x00'
    tbl = b''.join(struct.pack('<QIIQ', rel[k], 0x7530 + i, 0, rel[t])
                   for i, (k, t) in enumerate(zip(keys, texts)))
    schema = struct.pack('<6H', 5, 0, 0, 8, 5, 16)
    hdr = bytearray(0x40)
    hdr[:4] = b'GSTL'
    struct.pack_into('<7I', hdr, 0x14, 0x40, 3, 24, 3, 0x40 + len(tbl), 6, 0x40 + len(tbl) + len(schema))
    return bytes(hdr + tbl + schema + pool)


small = gstl(['', tc.OLD, 'x'])
assert gbnl.GBNL(small).build({}) == small
assert tc.gstr_state(small)[0] == 'stock'
grown = tc.new_gstr(small)
assert tc.gstr_state(grown)[0] == 'done' and len(grown) == len(small) + len(tc.NEW.encode()) - len(tc.OLD.encode())
assert gbnl.GBNL(grown).record(0) == gbnl.GBNL(small).record(0)
assert gbnl.GBNL(grown).record(2) == gbnl.GBNL(small).record(2)
assert tc.new_gstr(grown) == grown                                        # re-run: no change
for bad in (gstl(['', 'something else', 'x']), gstl([tc.OLD, tc.OLD, 'x'])):
    try:
        tc.new_gstr(bad)
    except ValueError:
        pass
    else:
        raise AssertionError('rewrote an unexpected gstr')

# the exe record: three consecutive words, stock -> patched, IPS merge keeps other records
off, data = tc.record()
assert off == 0x5F9F8 + 0x100 and len(data) == 12
stock = bytearray(0x60000)
for addr, old, _new, _w in tc.SITES:
    struct.pack_into('<I', stock, addr, old)
assert tc.text_state(stock) == 'stock'
patched = bytearray(stock)
patched[0x5F9F8:0x5F9F8 + 12] = data
assert tc.text_state(patched) == 'patched'
struct.pack_into('<I', patched, 0x5FA00, 0)
assert isinstance(tc.text_state(patched), list)
other = b'PATCH' + (0x3AE2C).to_bytes(3, 'big') + b'\x00\x04' + b'\x01\x02\x03\x04' + b'EOF'
m = tc.merge(other)
assert tc.ips_has_mine(m) and not tc.ips_has_mine(other)
assert [r[0] for r in tc.parse_ips(m)] == [0x3AE2C, off]
assert tc.merge(m) == m                                                   # re-run: no change
clash = b'PATCH' + (off + 4).to_bytes(3, 'big') + b'\x00\x04' + b'\x00' * 4 + b'EOF'
try:
    tc.merge(clash)
except ValueError:
    pass
else:
    raise AssertionError('merged over a foreign record')
print('ok')
