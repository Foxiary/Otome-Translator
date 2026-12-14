# YU-RIS tools

Command-line tools to translate a game on the YU-RIS engine (YPF archives, `.ypf`). Built and
tested on *Monochrome Wizard*; other YU-RIS games with the same script conventions may work
(the file names the tools look for are constants at the top of `tools/ysheet.py`).

These tools are standalone. They are not wired into the app's UI or its engine catalogs.

```
tools/ypf.py           read / write YPF archives (v500)
tools/ystb.py          read / patch the compiled scripts (.ybn) inside ysbin.ypf
tools/ysheet.py        what the sheet is made of (shared by the tools below)
tools/extractsheet.py  game  -> translation sheet (.xlsx)
tools/applysheet.py    filled sheet -> patched game files
tools/lexfix.py        teaches the game's story lexer to read half-width katakana (applysheet.py calls it)
tools/buildfont.py     character map -> the font the patched game needs (.ttf), and with --proportional the letter widths
tools/exepatch.py      game exe -> exe that spaces letters by their real widths and loads the font file by itself
tools/linewrap.py      breaks story lines between words (applysheet.py --wrap calls it)
tools/enginetexts.py   the engine's own Windows texts (tray menu, restore-size question, version box, start-up errors) in English
                       (applysheet.py calls it; it can also patch a finished ysbin.ypf by itself)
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
| System | `pac/ysbin.ypf` | ending and scene titles, confirm dialogs (messages and their title bar), weekdays, quit dialog, the BackLog's label of a choice |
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

### A story line must be one word: spaces and punctuation get stand-ins too

*Monochrome Wizard* does not read its story with the engine's own parser. A script in `ysbin.ypf`
(`es.SCENARIO.LEXER`, `yst00053.ybn`) cuts every story line into tokens and treats as one **word**
the Shift-JIS double-byte characters and the single-byte `A-Z a-z 0-9 _ . /`. Anything else ends
the word: a space, a comma, a quote, a bracket, a half-width katakana. The line is then handed to
the text engine **one word at a time and only the first word is used**, so a Japanese line (one
word) shows completely, and a translation with spaces would show only its first word. Commas have a
second effect: the script that runs a line counts the `,` tokens as command arguments, and a few
dozen of them overflow its 64-entry argument array (`YU-RIS Debug Info`, "array element exceeds the
array size", in `es_scenario_text.yst`). This was seen in the real engine, not only read from the code.

So `applysheet.py` keeps a translated story line (dialogue, thought, narration, choice) a single
word:

- `--suggest-map` also ranks the **space and the ASCII punctuation** (`, ! ? : ; " ' ( ) - ~ & ...`)
  and gives them stand-ins; the font draws the space stand-in as an empty glyph. Letters, digits,
  `_ . /` stay as they are. A line that still holds a separator is reported ("the game would cut
  the line at ...") and counted in the summary.
- Inline codes (`\r`, `\TXSG(101)`, ...) are never mapped, and a letter right after `\r` / `\n` gets
  a joiner (the stand-in space), because the game would read `\rToday` as a macro named `rToday`.
- `lexfix.py` makes the lexer count half-width katakana as word characters. It rewrites the two
  expressions of `yst00053.ybn` that test for the first byte of a word and for a byte inside a word
  (3 places) and does nothing unless it finds them exactly as the game has them. No Japanese line
  of the game holds a half-width katakana, so nothing that worked changes. It runs whenever the map
  has a half-width stand-in; `--no-lexfix` skips it. A kanji-only map (`--no-halfwidth`) needs no lexer
  change.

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
another font and the stand-ins show as katakana and kanji. (A game exe patched with `exepatch.py
--font-file` loads the font by itself and needs no installing; see the next section.) The player's
own choice on the in-game font screen replaces this face the same way. Build the font again whenever
the map changes (it is drawn from the map), and uninstall the old copy first: both carry the same face name.

**Text Windows draws itself** (the name-entry window's prompt, default and caption, the quit dialog,
and every confirmation dialog: its message `$T(13,..)` and its title bar) uses the system font, not
the game's, so a stand-in would show as the katakana or kanji it really is. Those rows get plain
letters instead (accents removed, nothing mapped) and a warning says so. **Write them in English**:
Vietnamese without its accents reads badly. Names the player types are stored in Shift-JIS and
lose their accents too.

The title bar of the confirmation dialogs (`確認`) exists only in the compiled scripts, once in every
script that opens a message box (opcode 10; 9 scripts in Monochrome Wizard). `extractsheet.py` finds
it and gives it one `confirm_caption` row in the System tab, and `applysheet.py` sets it everywhere.
Not translated, and not in the sheet: the developer-only "デバッグ機能" dialogs, the script-error messages and the
`es.MakeLog` lines, which a player never gets.

**The engine's own Windows texts** are in no sheet tab either; `enginetexts.py` holds them (plain English, like the
rest of what Windows draws) and `applysheet.py` applies them after the System rows (`--no-engine-texts` skips it):
the popup menu of the tray icon (`yst00031.ybn`: `終了`, `元のサイズに戻す(&R)`, `閉じる(&C)` -> Exit, &Restore, &Close),
the "restore the original size?" question and the title of the version box (`yst00038.ybn`), and the three reasons the
game refuses to start (`yst00037.ybn`: under 65536 colours, no sound, read-only media). Edit `ENGINE_TEXTS` to change a
wording. A finished `ysbin.ypf` can be patched as it is: `python enginetexts.py --ysbin ysbin.ypf --out new.ypf`
(it refuses a file whose Japanese is already gone). `scripts/test_yuris_enginetexts.py` tests it.

**The BackLog's line for a choice** (`＜選択肢：` + the text the player picked + `＞`, drawn with the game
font) is built by an expression in `yst00032.ybn`, so its two pieces are not arguments of their own and
`Ystb.strings()` never lists them: `Ystb.literals()` scans the resources for every string token, also
inside an expression, and `set_literal()` replaces one (the argument ranges are mapped as for any other
string). `extractsheet.py` gives each text a `backlog_label` row in the System tab (key = the script's file
name, `jp_text` = the exact string): the opening label, the closing mark and the label of "nothing chosen
yet"; `applysheet.py` replaces every copy of it in that script. The text goes between the two with nothing
else, and a spreadsheet cell keeps no spaces at its ends, so the tool adds one after the opening label and
one before the closing mark: write `<Lựa chọn:` and `>` in the sheet. The choice text itself is composed
at run time and the engine wraps it at the right edge of the window letter by letter, so a long choice can
break inside a word in the BackLog (not fixed).

## Letter spacing and line breaks (the game exe is patched)

With the fixed-cell font above every letter sits in a half cell, so `l` and `i` float apart and `m`
and `w` are squeezed, and the engine ends a line wherever the cell count runs out, often inside a
word. Collar x Malice and Code:Realize (the other engines in this repo) are drawn at the glyph's own
width; this is the same thing for YU-RIS, in three parts. Use the same font name in all three, and
it **must start with `VN`** (the exe patch only touches text drawn in such a face):

```powershell
python buildfont.py --map map.json --game patch --name "VN Mincho P" --latin Newsreader_14pt-Regular.ttf --japanese SourceHanSerifCN-Regular.otf --proportional --scale 1.05 --bracket-quotes --latin-ellipsis --latin-quotes --latin-marks --latin-symbols --choice-marker 侖 --out patch/ゲームデータ/VNMinchoP.ttf
python applysheet.py --sheet S.xlsx --game G --out patch --map map.json --font "VN Mincho P" --wrap widths.json --apply
python exepatch.py --exe G/ゲームデータ/MonochromeWizard.exe --widths widths.json --out patch/ゲームデータ/MonochromeWizard.exe --font-file VNMinchoP.ttf
```

(`--proportional` writes `<out>.widths.json` next to the font; move it out of the patch folder, it is
only an input of the other two tools. The order matters the first time: `buildfont.py --game` reads a
patched folder to cover its kanji, and `--wrap` needs the widths. So run `applysheet.py` once without
`--wrap`, build the font from that folder, then run `applysheet.py` again with `--wrap` into an empty
folder. The widths depend on the map and the Latin font only, so a later text change does not need a
new font.)

- **`buildfont.py --proportional`** keeps every Latin letter's own shape, side bearings and advance
  (`--tracking N` adds N/1000 em after each letter; `--min-gap PX` adds only what a letter lacks so that the ink of two neighbouring letters is about PX px apart, 2.0 recommended: the engine draws a character at a time with a one pixel black outline, so the outline of the next letter eats the edge of the last one when the ink is closer than that and "ll", "il", "nh" melt together. In the story text 45% of the letter pairs were under 1 px apart with the plain advances; with 2.0 the text is about 5% wider, so a few more rows wrap to a new line and 4 more texts than before need 4 rows) and writes `widths.json`: the advance of every
  character the game stores, in 1/16 px at the 23 px text size, keyed by its Shift-JIS code. A stand-in
  has the width of the letter it stands for; the space and its stand-in are marked `blank`.
- **`exepatch.py`** adds a section `.vnfix` to the exe. The engine draws story text one character per
  call at positions from its own fixed grid (11 px per single-byte, 23 px per double-byte character; the
  layout ignores the X stored by `\TD.SIZE`, so that could not be changed from the scripts). The patch keeps
  the grid for the engine's bookkeeping and shifts what is *drawn*: per text line (found by its y) it
  sums `real width - step` of the characters before and adds that to x. The step is read from the x
  values the engine asks for (the first of a character's nine draw calls is at its exact x; the others
  are the outline, one pixel either side), **not** worked out from the font cell: the backlog steps 10 px
  per half-width character with the same 23 px cell, and a cell-based step made the text pack tighter
  with every letter until the outlines covered the letters before. A step that is far from the
  previous character's grid width (a gap, a new line) starts the line again without drift. Menus and labels that are
  drawn as whole strings are advanced by the real widths. A blank at the start of a line has no width.
  A string that starts with the marker (below) is drawn centred on x = 512 by its real width
  (`--choice-center PX` changes the 512). **Speaker names** (the name box, drawn in a cell 23 wide and 24
  high) were broken for names of more than 8 bytes, which are common in Vietnamese ("Tên lưu manh 1"): the
  engine squeezes the cell to 184 / bytes wide (not under 16) and, as if the name were right-aligned, starts
  it `6 * (22 - cell)` px (12, 24, 36) to the right, so the letters were squeezed to a third while
  hook 2 still spaced them by the full width, and a long name ran out of its box. Hook 1 now moves such a name
  back to the left edge and draws it in the full cell; only a name whose real width passes `--name-width PX`
  (default 208, the box shows about 217; 0 leaves the names to the engine) gets a narrower cell, `width / real
  width` of 23, never under 14. The cell table is left as the engine set it (the passes of a name and the
  next draw read it again): the cell of this string is a variable that hook 4 (the read of the cell width
  in the draw loop) hands to the engine and hook 1 clears at the start of every string, and hook 2 spaces
  the letters by it, so a squeezed name keeps its letter shapes and gaps. A name of up to 8 bytes is not touched. With `--font-file` the call that lists the installed fonts first loads that file as a private font
  (`AddFontResourceExA`, `FR_PRIVATE`: for the game process only), so the player installs nothing; the
  file goes next to the exe. The hooks are found by their exact bytes (the build of `MonochromeWizard.exe`
  with the 2,117,632-byte size): another build is refused, not guessed at. The original is never
  modified. `--listing` prints a disassembly (needs `capstone`).
- **`linewrap.py` / `applysheet.py --wrap`** puts an in-game line break `\r` before the space that ends
  each line, so a line breaks between words. A line must fit two limits: what the engine counts (781
  grid px from the left edge, 11 per single-byte character, or it breaks by itself in a word) and what
  is drawn (759 px with the real widths, so the text stays in the window frame); a quoted line starts
  its continuation lines under the opening bracket (with the marker, see below). The `\r` macro name reads
  letters and `.`, so a space stand-in is put after `\r` when the next word starts with one (the patch gives
  it no width); narration does that, quoted text uses the marker instead.
  Names filled in by the game (`\TXSG(101)`) are counted as 88 px. `--wrap-grid-px` / `--wrap-prop-px`
  change the limits. A break the translator typed (`\r`) is kept when it ends a stretch of one row, which is
  the translator's own row. One that follows a stretch which already takes more than one row is dropped
  (`flow()`): it is the Japanese script's own hand wrap copied over (`敷い\rて――`), and next to a Vietnamese
  stretch that wraps by itself it leaves a short ragged row in the middle of the paragraph (`Tôi sẽ trải /
  thứ gì đó / dưới sàn rồi――`); the words flow on instead (175 texts in the current sheet). Typed breaks are
  also dropped when the text would take more than 3 rows (the game shows 3 rows of one text and the BackLog
  cuts the fourth off): its words flow and a row ends only at the frame, when that saves rows (`--wrap-max-lines N`,
  0 = never); a text that still takes more than N rows is listed in the report ("takes 4 rows") for the
  translator to shorten.
- **Names next to each other.** Japanese writes a family name and a given name together, and the game fills
  them in with two codes in a row (`\TXSG(101)\TXSG(102)`). `applysheet.py` puts a space between two such
  codes in story text (`Tachiki Karen`, not `TachikiKaren`); the report says so.

Without `exepatch.py` the font still works with a fixed cell (build it without `--proportional`,
install it in Windows), only with the spacing described at the start of this section.

### The glossary window (`--wrap` also fits it)

The glossary (`Thuật ngữ` in the menu) is drawn by a script of the game, not by the story window, and had three faults
of its own with Vietnamese text:

- **Letters 18 px apart, words cut.** A description is drawn one character a call with the fixed step
  `@T(91,63)` (文字間隔, 18 px) for every character. The spacing hook of `exepatch.py` follows a line only while the step
  is about the width of the character before it; 18 px after a 9 px letter looks like a gap, so nothing was spaced.
  `applysheet.py --wrap` sets the step to `--glossary-pitch` (10; accepted: 9..14 at the font size 18).
- **33 characters a row.** The screen script (`yst00127.ybn`) starts a new row after a character count typed into it
  (`@columns = 33`), not at the width `@T(91,35)`. With the step of 10 that was a row of 330 px with the words cut
  where the 33rd character fell. `applysheet.py` writes `--glossary-range // --glossary-pitch` (680 // 10 = 68) there and
  breaks the rows itself, between words (`linewrap.Wrapper.block`): at most `--glossary-px` (592) px and 66 characters.
  A paragraph break (`\N`) is kept.
- **Entries cut off in the list.** The list on the left is drawn into the 210 px picture of its button
  (`tips/btn_bar1`), which cuts the text off at about 200 px (`Năm Đại Gia Tộc Cô`). The list font size
  (`@T(91,71)`/`@T(91,72)`, 20) is made the largest at which every translated title fits `--glossary-list-px` (196),
  14 for the current sheet; `--glossary-list-size N` sets it by hand, `--glossary-list-px 0` leaves it alone.
  The heading's width `@T(91,43)` is raised to `--glossary-title-range` (560): `Năm Đại Gia Tộc Công Tước`
  is 403 px at its size of 30.

`--no-glossary-fit` leaves the whole window as the game has it. The summary line `glossary: ...` lists every value
that was changed. Only `ysbin.ypf` changes (`yst00190`, `yst00127`, `yst00268`).

### Dialogue quotes: `buildfont.py --bracket-quotes`

A dialogue line in the story script is `Name「words」`. The engine needs that `「`: it is how it finds the
speaker and where the line starts, and it indents the continuation lines by one cell under it. So the
script keeps its brackets and the *font* draws them differently: with `--bracket-quotes` U+300C `「` is
the Latin font's straight quote `"` flush right in its full cell, and U+300D `」` the same quote flush
left, each with the quote's own side bearing. The text therefore stays where it was, the opening quote
hangs to the left of the first letter and the next lines line up under it. Nothing but those two glyphs
changes (`widths.json` is the same, so the exe and the scripts need no rebuild; the thought brackets
`（ ）` are untouched). The whole game draws them this way, backlog included, wherever the text uses `「 」`.

#### No quotes at all: `buildfont.py --hide-brackets`

The same reasoning, one step further: with `--hide-brackets` (instead of `--bracket-quotes`) U+300C `「` and
U+300D `」` are blank glyphs in their full cell. A spoken line shows no quote marks; the script, `widths.json`
and the exe stay as they are. The first line of a dialogue starts one cell in (23 px, where the engine puts
its continuation lines), so the text of a speaker block is a little indented against the narration. The
thought brackets `（ ）` are not touched. Quoted words inside a line need their own marks in the sheet (`“ ”`).

### The ellipsis: `buildfont.py --latin-ellipsis`

`…` is stored as Shift-JIS `0x8163`, a full-width character, so by default it is drawn by the Japanese
font: three dots at mid-height filling a whole cell (`má···`). With `--latin-ellipsis` the Latin font
draws it: the dots on the baseline with the font's own spacing. With `--proportional` it also gets a width
in `widths.json` (about 16 px instead of a cell), so unlike the quotes this changes the widths: run
`applysheet.py --wrap` and `exepatch.py` again with the new `widths.json` (the line breaks depend on it;
the exe's table holds up to 255 widths, 231 are used with the quotes, marks and symbols below). The other
Japanese punctuation the translation still uses (`。 ～ ♪`) is drawn by the Japanese font as before.

### The curly quotes: `buildfont.py --latin-quotes`

`“ ” ‘ ’` are stored as Shift-JIS `0x8167 0x8168 0x8165 0x8166`, full-width characters, so by default the
Japanese font draws them: a wide quote that sits in a full 23 px cell with a gap on one side (`“ Rác`).
Choice buttons (`“…”`) and quoted phrases inside narration use them. With `--latin-quotes` the Latin font
draws all four, with their own shapes and, with `--proportional`, their own widths (about 10 px for
`“ ”`, 6 px for `‘ ’` at the 23 px size), so the quote hugs the word it belongs to. In a fixed-cell
font the opening quotes are put flush right and the closing ones flush left in their cell. The font
refuses the option if the Latin font lacks one of the four. Like `--latin-ellipsis` it changes
`widths.json`: run `applysheet.py --wrap` and `exepatch.py` again with the new file.

### The full-width ! and ?: `buildfont.py --latin-marks`

`！` and `？` are Shift-JIS `0x8149` and `0x8148`. The sheet has no cell for the story lines that hold nothing
else (`「！？」`, `「！」`, `「……？」`: 264 lines, plus the speaker `？？？`), so the game keeps the Japanese characters and
the Japanese font draws them, each in a full 23 px cell: `" !  ?  "`. With `--latin-marks` the Latin font draws
them as its own `!` and `?` (with `--proportional` also with their own widths, about 6.8 and 11.4 px at the 23 px
size), so the line reads `"!?"`. Like the quotes it changes `widths.json`; the scripts themselves do not change
(no sheet line is involved), so only the font and the exe need rebuilding.

### The thought brackets, the dash and the rest: `buildfont.py --latin-symbols`

What the translation still shows in the Japanese font after the options above, all Shift-JIS double-byte
characters drawn in a full 23 px cell: `（ ）` around the thoughts (1239 lines), the dash `―` (U+2015, 1137 times,
nearly always as `――`), `・` (9), `≪ ≫` (1 line) and the full-width digits `１ ２` (2 lines). `＆` and the digits also
occur in speaker names such as `不良２＆不良３`, but those are only the key the engine looks the name up by (the name box
draws the name from the name table), so nothing is drawn from them. With `--latin-symbols`:

- `（ ）` become the Latin `( )` but keep the full cell, with no entry in `widths.json`, exactly like `「 」` with
  `--bracket-quotes`: the opening one flush right and the closing one flush left, so a thought line keeps its
  place and its continuation lines (the engine indents them by one cell) hang under the first letter. Giving them
  their own width would put the first line's text left of the continuation lines.
- `― ・ ≪ ≫ ＆ ０-９` become the Latin em dash, `·`, `« »`, `&` and `0-9` with their own widths (15 entries;
  the dash is about 16.8 px instead of 23, so `applysheet.py --wrap` moves a few line breaks). The dash glyph is stretched to fill its advance, because the Latin em
  dash has side bearings and `――` would otherwise show a gap.
- `♪` is left to the Japanese font (the Latin font has no such glyph; 4 places).

The font refuses the option if the Latin font lacks one of these glyphs. Rebuild the font and the exe, then
apply the sheet again with `--wrap`.

### The marker: `buildfont.py --choice-marker KANJI`

One unused kanji (it must not occur in the game's text or the map; `buildfont.py` refuses one that does)
is made a blank glyph about a sixteenth of a pixel wide, with a `blank` entry in `widths.json` and its
code under `"marker"`. `applysheet.py --wrap` puts it to two uses, both because of how the engine lays
text out:

- **Choice buttons.** The script centres a button's text by its grid width (bytes x cell / 2). With
  Vietnamese stand-ins that is wider than the button, so the x it asks for comes out negative and the
  engine clamps it to 0, and the whole string (`“…”`, drawn as one string, not character by character)
  starts at the left edge. Every choice therefore gets the marker as its first character; hook 1 of
  `exepatch.py` sees a string that starts with it and has more characters, adds up their real widths and
  draws the string centred on x = 512 (the buttons are 1024 px wide, at the left edge of the screen),
  whatever x was asked for.
- **Continuation lines of quoted text** (`「…」`, `（…）`). The engine starts line n of a bracketed line at
  the left edge plus the grid width of the *first character of line n-1* (narration has no indent). A
  one-byte space stand-in (11 px) at the start of a line therefore made the next line start 12 px further
  left than the others (the third line of a long reply stuck out to the left of the second). A quoted
  line now continues with the marker, a double-byte character (23 px, like `「`) that is drawn with no width
  like any blank at the start of a line, so every continuation line starts under the first letter after
  the quote. A break the translator typed (`\r`, `\R`, `\n`) gets the marker too; spaces after it are dropped.

Without `--choice-marker` in the widths file the tools behave as before (choices left as they are,
continuation lines start with the space stand-in).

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

- **The game was never played through with a patch.** The patch was checked by reading it back. Single
  translated lines (narration, dialogue, a line with `\r`, one with `\TXSG(101)`) were shown in a
  scratch copy of the game started with the patched `scenario.ypf` and `ysbin.ypf`: each appeared
  complete, which is what the lexer change is for. Choice lines were not looked at; the
  glossary was (below). The font was checked by drawing the patched story lines through Windows GDI
  (`CreateFont` with the Shift-JIS charset, `TextOutA` on the cp932 bytes, the font loaded for that
  process only): GDI picks the face, reports an average width of half a cell, and whole-string and
  cell-by-cell drawing give the same picture.
- **The proportional spacing and `--wrap`** were checked in a scratch copy of the game (patched exe,
  `VNMinchoP.ttf`, the full patched scripts) on narration and dialogue lines, long ones included: no
  letter is clipped, words are not cut and lines stay in the window; the title screen draws as before.
  The backlog is drawn clean too (a first build assumed the engine's step from the font cell and
  garbled it, which a player found; `HookEmulationTests` now runs the hook on both steps).
  The marker (choices centred on the middle of the screen, continuation lines of a quoted line under the first
  letter) was looked at in the same kind of scratch copy: a save made at a choice was loaded, the two buttons
  came out centred, and the three-line reply that had stuck out to the left lined up in the story window and in
  the BackLog. `scripts/test_yuris.py` runs the real hook code for both (`CenterHookTests`). The widest choice
  is about 678 px, which is close to the ornaments at the ends of a button.
  The glossary window was opened in the same kind of scratch copy and entries 1, 2, 4, 7 and 8 were read: letters at
  their real widths, rows ending between words, all eight titles whole in the list, the long heading whole. Rows of
  later pages (scrolling) and entries 3, 5 and 6 were not looked at.
  Not looked at with the patch: the name-entry window and other
  screens that draw whole strings, a long play-through, and whether old saves load. Names filled in by
  the game are only estimated for the wrap (88 px).
- Without `--wrap` line breaking is the engine's: it breaks on a fixed cell count with no knowledge of
  Vietnamese words, so a long line may be cut inside a word.
- A longer translation may not fit a button or a menu; only story lines are measured (`--wrap`).
- Bold (`\TD.BOLD`) is drawn by GDI from the regular face (the font has no bold).
- `ysbin.ypf` also holds tables (script list, labels) that do not store text sizes as far as could
  be seen; if a patched game refuses to start, restore the original `ysbin.ypf` first.

## Tests

```powershell
python scripts/test_yuris.py      # synthetic game, no game data needed
```
