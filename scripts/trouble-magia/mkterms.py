# -*- coding: utf-8 -*-
"""mkterms.py <text dir> - write terms.tsv (the names by which the script asks for a dictionary entry)
from glossary.tsv, so the same English stands in the script and in the program. build.py runs it."""
import os
import sys

d = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'text')
rd = lambda n: [l.rstrip('\n').split('\t') for l in open(os.path.join(d, n), encoding='utf-8') if l.strip() and l[0] != '#']
jp, en = rd('glossary_jp.tsv'), rd('glossary.tsv')
if len(jp) != 153 or [r[0] for r in jp] != [r[0] for r in en]:
    raise SystemExit('glossary.tsv phai du 153 dong, dung thu tu')
out = ['# dictionary term, no ruby\tEnglish - made by mkterms.py from glossary.tsv, do not edit'] + \
      ['%s\t%s' % (j[1], e[1]) for j, e in zip(jp, en)] + \
      ['アイリア鳥\tAilia Bird', 'コルヌマウス\tCornumouse', '魔法生物保護協会\tMagical Creature Protection Society']
open(os.path.join(d, 'terms.tsv'), 'w', encoding='utf-8').write('\n'.join(out) + '\n')
