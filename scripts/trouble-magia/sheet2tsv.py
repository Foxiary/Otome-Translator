# -*- coding: utf-8 -*-
"""sheet2tsv.py - the translators' workbook -> text/script.tsv, the copy this repository keeps.

    python sheet2tsv.py Translation_EN_v3.xlsx

The workbook holds the game's whole Japanese script, so it is not committed.
script.tsv has one line per string: its id (script|byte offset), a check value
of the Japanese line it belongs to, and the English.
"""
import os
import sys

from build_script import read_xlsx
from magia_text import TEXT


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    rows = [(k, m, en) for k, (m, en) in read_xlsx(sys.argv[1]).items() if en]
    bad = [k for k, _, en in rows if set(en) & set('\t\r\n')]
    if bad:
        raise SystemExit('co tab hoac xuong dong trong o tieng Anh: ' + ', '.join(bad[:10]))
    with open(os.path.join(TEXT, 'script.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# id\tcheck value of the Japanese line\tEnglish - made by sheet2tsv.py from the workbook\n')
        f.writelines('%s\t%s\t%s\n' % r for r in rows)
    print(len(rows), 'dong -> text/script.tsv')


if __name__ == '__main__':
    main()
