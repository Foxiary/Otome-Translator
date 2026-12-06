# YU-RIS tools

Command-line tools to translate a game on the YU-RIS engine (YPF archives, `.ypf`). Built and
tested on *Monochrome Wizard*; other YU-RIS games with the same script conventions may work
(the file names the tools look for are constants at the top of `tools/ysheet.py`).

These tools are standalone. They are not wired into the app's UI or its engine catalogs.

```
tools/ypf.py           read / write YPF archives (v500)
tools/ystb.py          read / patch the compiled scripts (.ybn) inside ysbin.ypf
tools/ysheet.py        what the sheet is made of (shared by the two tools below)
tools/extractsheet.py  game  -> translation sheet (.xlsx)
tools/applysheet.py    filled sheet -> patched game files
```

## Use

Needs Python 3 (run with 3.11) and `openpyxl` (see `requirements.txt`). Run from `engines/yuris/tools`.

```powershell
# 1. extract (read-only)
python extractsheet.py --game "D:/Apps/monochrome wizard" --out MonochromeWizard_sheet.xlsx

# 2. translate: fill the yellow vi_text / speaker_vi / title_vi / text_vi / name_vi cells

# 3. dry run: checks every row, prints what would change, writes nothing
python applysheet.py --sheet MonochromeWizard_sheet.xlsx --game "D:/Apps/monochrome wizard" --out patch

# 4. write the patch folder (never the game folder)
python applysheet.py --sheet MonochromeWizard_sheet.xlsx --game "D:/Apps/monochrome wizard" --out patch --apply
```

Copy the contents of `patch/` over the game folder to install (same layout; keep a backup of the
originals). Only files that changed are written. `patch/applysheet_report.csv` lists skipped rows
and warnings.

## What is translated, and where it lives

| Sheet tab | Written to | Notes |
|---|---|---|
| story tabs (`op1`, `will2` ...) | `pac/scenario.ypf` | dialogue, thoughts, narration, choices, name-entry window texts. Speaker names stay as the Japanese key in the script. |
| Names | `pac/ysbin.ypf` | the name shown in the message window. The three heroine names are typed by the player in game; their rows are ignored. `speaker_vi` in a story tab is only a fallback when `name_vi` is empty. |
| Glossary | `pac/ysbin.ypf` | titles and texts. `\N` (line break) is stored the way the game stores it. A translated title also rewrites every `\TIPS.SET(...)` that points at it. |
| System | `pac/ysbin.ypf` | ending and scene titles, confirm dialogs, weekdays, quit dialog |
| bonus tabs, `manual` | text files | UTF-8 (the readme stays Shift-JIS when everything fits). No encoding limit here. |

A translated name-entry default (the "カレン" default of `\INPUT.G`) also rewrites the
`\GO.SG.IF(103, "==", ...)` lines that compare with it.

## Rules for the sheet

- Leave `jp_text`, `line_no`, `key` and `entry` untouched: they find the row's place in the game and
  must still equal the game's current text, otherwise the row is skipped as *stale*.
- Dialogue rows hold the words only; the speaker and the 「」/（） are put back.
- Keep inline codes: `\r` / `\R` (line break), `\TXSG(101)` / `\TXSG(102)` (player's typed names).
  A different set of codes is reported as a warning, not an error.
- A line break typed inside a cell is refused (use `\r`), or pass `--newline "\r"` to convert it.
- Choice and name-entry texts cannot contain `"` (or `,` `(` `)` when the script doesn't quote them).
  A narration line cannot begin with `\`, `//`, `/*` or `#`.
- Glossary titles cannot contain quotes, commas or brackets, and must be unique.

## Encoding: the game reads Shift-JIS

Story text and the compiled scripts are Shift-JIS (cp932), which cannot hold Vietnamese letters with
diacritics (`ế ạ đ ...`). Plain ASCII and Japanese work as they are. For Vietnamese:

```powershell
python applysheet.py --sheet S.xlsx --game G --suggest-map map.json     # unused kanji, one per character
python applysheet.py --sheet S.xlsx --game G --out patch --map map.json --apply
```

`--suggest-map` pairs every character the sheet needs with a level-2 kanji that appears nowhere in
the game's text. The game will draw those kanji until a **font in which those code points show the
Vietnamese letters** is installed and selected (the font name looks to be set by `es.TD.FONT.SET`
in the compiled scripts; not checked). That font step is not part of these tools.

## Safety

- The game folder is only ever read. `--out` may not be the game folder.
- Dry run is the default; `--strict` writes nothing unless every filled row can be applied.
- After writing, every archive is opened again: untouched files must be byte-identical and every
  patched string must read back as planned.
- Compiled scripts are patched by replacing the string bytes and re-mapping every argument range of
  that script (`ystb.py` explains why); an unchanged rewrite of all 266 scripts of the game is
  byte-identical to the original.

## Not verified

- **Nothing has been run in the game yet.** The patch was checked by reading it back, not by playing.
- A longer translation may not fit the message window or a button; the tools do not measure text.
- `ysbin.ypf` also holds tables (script list, labels) that do not store text sizes as far as could
  be seen; if a patched game refuses to start, restore the original `ysbin.ypf` first.

## Tests

```powershell
python scripts/test_yuris.py      # synthetic game, no game data needed
```
