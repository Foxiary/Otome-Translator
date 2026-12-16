"""Checks for scripts/reine-question-text/{question_text,help_text}.py.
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
print('ok')
