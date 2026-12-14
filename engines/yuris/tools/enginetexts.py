# -*- coding: utf-8 -*-
"""enginetexts.py - the YU-RIS engine's own Windows texts that the sheet does not carry.

A few texts live only in the compiled scripts (`ysbin.ypf`), outside every story, glossary and System row, and a
player can still meet them: the menu of the tray icon, the question that comes with "restore the window size", the
title of the version box, and the three reasons the game refuses to start. Windows draws them with the system font,
so (like the confirm dialogs) they are plain English: a stand-in letter would show as the katakana or kanji it
really is, and Vietnamese without accents reads badly.

  - yst00031.ybn  the tray icon's popup menu: its caption and the two items
  - yst00038.ybn  the "restore the original size?" question (its title bar is already 'Confirm') and the title of
                  the version box (its text, 'ERIS LIB', is not Japanese)
  - yst00037.ybn  the start-up checks: fewer than 65536 colours, no sound, read-only media

Not touched: the developer-only messages (script errors, the debug dialogs, `es.MakeLog` lines), which a player
never gets.

applysheet.py calls apply() after the System rows (`--no-engine-texts` skips it). It can also patch a
`ysbin.ypf` that is already built, as it is, without the sheet or the original game:

    python enginetexts.py --ysbin <ysbin.ypf> --out <new ysbin.ypf>
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ypf  # noqa: E402
import ystb  # noqa: E402

# (compiled script, Japanese text, English text). ASCII only, no double quote (a compiled string cannot hold one).
ENGINE_TEXTS = (
    ('yst00031.ybn', '終了', 'Exit'),
    ('yst00031.ybn', '元のサイズに戻す(&R)', '&Restore'),
    ('yst00031.ybn', '閉じる(&C)', '&Close'),
    ('yst00038.ybn', '元のサイズに戻しても宜しいですか？', 'Restore the window to its original size. Are you sure?'),
    ('yst00038.ybn', 'バージョン情報', 'Version information'),
    ('yst00037.ybn', '動作には65536色以上表示可能な環境が必要です。',
     'This game needs a display set to 65536 colors (16-bit) or more.'),
    ('yst00037.ybn', 'サウンド機能がないため起動できません。',
     'The game cannot start because no sound device is available.'),
    ('yst00037.ybn', '読み取り専用メディア、または書き込み権限のない環境からの起動です。',
     'The game is running from read-only media or from a folder without write permission. '
     'Move it to a folder you can write to.'),
)


def apply(ybn, rep, texts=ENGINE_TEXTS):
    """Replace every place of each Japanese text in its script. `ybn` is applysheet.Ybn, `rep` its Report.
    -> the number of strings changed."""
    done = 0
    have = {name.replace('\\', '/').split('/')[-1] for name in ybn.Y}
    for script, jp, en in texts:
        if script not in have:      # another game, or a test game: nothing to translate here
            continue
        places = ybn.literal_places(jp, script)
        if not places:
            rep.add('stale', 'Engine', script, 'engine_text', 'no string "%s" in %s' % (jp, script))
            continue
        for sc, off, ai in places:
            err = ybn.set(sc, ai, en) if ai is not None else ybn.set_literal(sc, off, en)
            if err:
                rep.add('problem', 'Engine', script, 'engine_text', '"%s": %s' % (jp, err))
            else:
                rep.add('applied', 'Engine', script, 'engine_text')
                done += 1
    return done


class _Archive:
    """What applysheet.Ybn asks of a game: the ysbin archive."""
    def __init__(self, path):
        self._arc = ypf.Ypf(path)

    def archive(self, name):
        if name != 'ysbin':
            raise KeyError(name)
        return self._arc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--ysbin', required=True, help='the ysbin.ypf to patch (it is not modified)')
    ap.add_argument('--out', required=True, help='where to write the patched ysbin.ypf')
    a = ap.parse_args(argv)
    import applysheet
    if os.path.abspath(a.out) == os.path.abspath(a.ysbin):
        raise SystemExit('--out must be a different file than --ysbin')
    game = _Archive(a.ysbin)
    ybn = applysheet.Ybn(game)
    rep = applysheet.Report()
    n = apply(ybn, rep)
    for status, tab, ref, cat, msg in rep.rows:
        print('  %s  %s %s [%s] %s' % (status, tab, ref, cat, msg))
    changed = ybn.changed()
    if rep.count['problem'] or rep.count['stale'] or not changed:
        print('%d string(s) changed, %d problem(s), %d not found: nothing written' % (n, rep.count['problem'], rep.count['stale']))
        return 1
    game.archive('ysbin').write(a.out, changed)
    # read it back: every string must be the planned one and every other script byte-identical
    new = ypf.Ypf(a.out)
    old = {e.name: game.archive('ysbin').read(e) for e in game.archive('ysbin').entries}
    got = {e.name: new.read(e) for e in new.entries}
    if set(got) != set(old):
        raise SystemExit('the written archive lists other files than the source')
    for name, data in got.items():
        if name not in changed:
            if data != old[name]:
                raise SystemExit('%s changed but was not patched' % name)
            continue
        z, o = ystb.Ystb(data, ybn.key), ybn.Y[name]
        if len(z.args) != len(o.args) or z.insts != o.insts:
            raise SystemExit('%s: the script structure changed' % name)
        wanted = {off: t for (sc, off), t in ybn.lit_expect.items() if sc == name}
        wanted.update({o.args[ai][3]: t for (sc, ai), t in ybn.expect.items() if sc == name})
        if [t for _, t in z.literals()] != [wanted.get(off, t) for off, t in o.literals()]:
            raise SystemExit('%s: a string does not read back as planned' % name)
        for (sc, ai), text in ybn.expect.items():
            if sc == name and z.string(ai) != text:
                raise SystemExit('%s: string %d reads back differently' % (name, ai))
        for i, (u, w) in enumerate(zip(o.args, z.args)):
            if (u[0], u[1]) != (w[0], w[1]) or ((u[0], u[1]) == (0, 0) and u[2] != w[2]):
                raise SystemExit('%s: argument %d changed kind or a jump target moved' % (name, i))
    print('%d string(s) changed in %d compiled script(s); written %s' % (n, len(changed), a.out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
