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
tools/buildfont.py     character map -> the font the patched game needs (.ttf)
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
originals). Only files that changed are written, so use an empty `--out` folder each time (the tool
warns when the folder holds files from an earlier run). `patch/applysheet_report.csv` lists skipped
rows and warnings.

Always run the tools on the **original** game files. Once a patch is installed, restore the
originals (or point `--game` at a copy that has them) before extracting or applying again.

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
diacritics (`ế ạ đ ...`). Plain ASCII and Japanese work as they are. For Vietnamese each letter gets
a **stand-in** character that Shift-JIS can hold, and a font draws the stand-in as the letter:

```powershell
python applysheet.py --sheet S.xlsx --game G --suggest-map map.json
python applysheet.py --sheet S.xlsx --game G --out patch --map map.json --font "VN Mincho" --apply
python buildfont.py --map map.json --game patch --name "VN Mincho" --latin Newsreader_24pt-Regular.ttf --japanese SourceHanSerifCN-Regular.otf --out VNMincho.ttf
```

`--suggest-map` ranks the letters by how often the sheet uses them. The most frequent ones (up to
63) get **half-width katakana** (`ｱ ｲ ...`, one byte in Shift-JIS: the engine gives them half a cell, like
a Latin letter, so words are not spread apart); the rest get unused level-2 kanji (a whole cell).
For the 100 letters of Monochrome Wizard the 63 half-width ones are 99.3% of all occurrences. Use
`--no-halfwidth` for kanji only.

The engine lays text out on a fixed grid (`\TD.SIZE(sx, sy)`, half a cell per single-byte character)
and imports no text-measuring call, so the font is built like MS Mincho: 1000 units to the em,
single-byte glyphs 500 wide, others 1000, ascent + descent = 1000, `xAvgCharWidth` 500 (GDI scales
glyphs by the ratio of the requested width to that value). Wide Latin letters (`m w M W`) are
narrowed to fit their half cell; the glyphs are kept inside the cell (750 above the baseline, 250
below, for Vietnamese descenders and stacked accents). `buildfont.py` takes ASCII and the Vietnamese
letters from `--latin`, and kana, punctuation and every kanji the patched scripts still show from
`--japanese` (the patched folder is read with `--game` to find them). Both fonts must allow
modification; their notices are copied into the font, so ship the license files with it.

`--font NAME` points the game at the new face: it replaces `ＭＳ 明朝` in every `es.TD.FONT.SET`
of the compiled scripts (the default of `$T(36,11)` and six text styles; 16 strings in Monochrome Wizard).
The name must be plain ASCII.

**Install the font in Windows** (right-click the `.ttf`, Install for current user): the game asks
GDI for the face by name and has no way to load a font file itself. Without it Windows substitutes
another font and the stand-ins show as katakana and kanji. The player's own choice on the in-game
font screen replaces this face the same way.

## Safety

- The game folder is only ever read. `--out` may not be the game folder.
- Dry run is the default; `--strict` writes nothing unless every filled row can be applied.
- After writing, every archive is opened again: untouched files must be byte-identical and every
  patched string must read back as planned.
- Compiled scripts are patched by replacing the string bytes and re-mapping every argument range of
  that script (`ystb.py` explains why); an unchanged rewrite of all 266 scripts of the game is
  byte-identical to the original. Jump arguments hold an instruction number where a length would
  be, so they are copied as they are: re-mapping them once sent a patched game into an endless loop.
  After writing, every patched script is also compared with the original argument by argument
  (kinds, jump targets, and the bytes of every argument nobody edited).

## Not verified

- **The game itself was not started.** The patch was checked by reading it back. The font was checked
  by drawing the patched story lines through Windows GDI (`CreateFont` with the Shift-JIS charset,
  `TextOutA` on the cp932 bytes, the font loaded for that process only): GDI picks the face, reports
  an average width of half a cell, and whole-string and cell-by-cell drawing give the same picture.
- Line breaking is the engine's. It breaks on a fixed cell count with no knowledge of Vietnamese words,
  so a long line may be cut inside a word; the tools do not measure or re-wrap text.
- A longer translation may not fit the message window or a button; the tools do not measure text.
- Bold (`\TD.BOLD`) is drawn by GDI from the regular face (the font has no bold).
- `ysbin.ypf` also holds tables (script list, labels) that do not store text sizes as far as could
  be seen; if a patched game refuses to start, restore the original `ysbin.ypf` first.

## Tests

```powershell
python scripts/test_yuris.py      # synthetic game, no game data needed
```
