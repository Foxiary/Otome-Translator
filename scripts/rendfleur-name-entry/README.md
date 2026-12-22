# Rendfleur (Switch, JP ROM) - Latin name-entry keyboard + English labels

The 2023 Vietnamese patch draws the name-entry grid as romaji by **redrawing the
katakana glyphs in `advfont.ffu`** ("ア" is a picture of "A", "カ" of "KA"), so the
grid is still a kana keyboard and can only type kana. This replaces it with a real
Latin keyboard and turns the Vietnamese words baked into the two name-entry textures
into English.

    python name_entry.py "<...>/romfs/CONTENTS" --parts-from <English TL NAME_ENTRY_PARTS.tid> \
        --backup-dir C:/Otome/_backup_rendfleur_name_entry

Three same-size entries are overwritten in place (no repack, so anything else in the
4.9 GB `GAME.cpk` / 78 MB `SYSTEM.cpk` is untouched). `--dry-run` reports only; re-running
is harmless. `--parts-from` is the fan TL's `NAME_ENTRY_PARTS.tid` (`Clear / Reset /
Title / Done`); it is not copied into this repo.

| entry | change |
|---|---|
| `SYSTEM.cpk` `DATABASE/dbWordInput.gbin` | the grid |
| `GAME.cpk` `ADV/PARTS/NAME_ENTRY/NAME_ENTRY_BG.tid` | footer: Select / Confirm / Clear / Back |
| `GAME.cpk` `ADV/PARTS/NAME_ENTRY/NAME_ENTRY_PARTS.tid` | buttons: Clear / Reset / Title / Done |

## How the grid is built (JP `main`, title id 0100B5800C0E4000)

* The layout is **not** in `strNameEntry.gstr` (its `KANA_*` rows are unused here). The exe
  holds an id table (rodata `0x249b8c`, 15 columns x 5 rows) and each id selects a record of
  `dbWordInput.gbin`; the labels are drawn from the records' key strings, five per group.
* `dbWordInput.gbin` is **Shift-JIS**, 55 records x 48 bytes, string columns at +8 (key) and
  +24 (variants). `gbnl.GBNL.build()` decodes UTF-8 and must not be used on it.
* Record fields: `+0` id, `+16` type, `+32` variant count. Type `2` = plain key (typed
  straight away), `0` / `3..6` = opens a popup listing the variant string (lines are cut every
  32 bytes, one 2-byte char per slot), `-1` = blank, `7..10` = the Delete / Default / Title /
  Confirm buttons (records 51-54, ids 91-94; left alone).
* Only ids `0-35, 37, 39-45, 47, 49` (46 cells) are selectable plain keys, plus id `50` (the old
  `記`). The id table sits in the exe and this patch has no exefs, so the grid size is fixed.
  52 letters do not fit, hence the six rarest (J K Q V X Z) share one popup key each.

```
row 0   A B C D E F G H I J* K* L M N O        * = key shows the capital,
row 1   P Q* R S T U V* W X* Y Z* a b c d        pressing it lists  Ｊ ｊ
row 2   e f g h i l _ m _ n o p r s t
row 3   u _ w _ y #                            # = popup: 0-9 ! ? . , - + & @ # $ % = ~ / ( ) ・ and a space
```

Letters are full-width (`Ａ` U+FF21, cp932 `0x8260`), because the grid text is laid out for
full-width cells.

## Cursor alignment depends on the font, not on this patch

The yellow cursor box moves a fixed distance per column (set by the exe), while the letters
are placed by the text engine: pen step = `(size / cell height) * (advance + C)` with
`size` about 62 px and `C` about 47 font units in this window's style (layout text, "drawer 2"
in `reine-text-step/README.md`). Measured on screenshots:

| font | FW glyph adv | cell height | letter pitch | cursor |
|---|---|---|---|---|
| JP original / English fan TL | 99 | 115 | 74.8 screen px | on the letter |
| the first Vietnamese `advfont` (all glyphs squeezed) | 72 | 75 | 92.7 screen px | drifts right, +18 px per column |

So the "box between two letters" seen with the first Vietnamese font was that font's 72 px
advance, not the keyboard. A font whose full-width letters and digits keep `adv 99` at cell
115 (the current `reine-font` one does) lines up exactly like the fan TL. Corollaries:

* The cursor is only right if every glyph in a five-key group has the original advance;
  `reine-font` narrows the full-width **punctuation** (`！ ？ ． ， － ＋ ＆ ＠ ＃ ＄ ％ ＝ ～ ／ （ ） ・`
  are now adv 25-83) for dialogue. In the `#` popup (a single flow of 16 chars per line) those
  cells cluster together while the popup cursor still steps one cell, so that popup needs a
  uniform-width character set (digits, letters and the full-width space stay at 99) or the
  punctuation drifts. The `＃` key itself sits alone in its group, so only its glyph is off-centre.
* Name field. The default name ("Violette", a plain ASCII string in the story script's
  `memory_init`) is drawn with the ASCII glyphs: proportional, pen step
  `(size / cell) * (advance + ~51)`, so it does not sit on the background underscores (77.5
  screen px apart). The fan TL shows the identical row. Letters typed from this keyboard are
  full-width (the key string is converted SJIS -> UCS-2 -> UTF-8 without narrowing, see the
  table at `0x249dd8`), so they should land on the underscores like the TL's typed names;
  that has not been looked at in game yet.
  Status 2026-12-16: tried in game and **reverted** (the full-width name shows as
  "V i o l e t t e" in the confirm box and in dialogue, next to the Vietnamese text); the
  install is back to the ASCII default, the tool below is kept for reference.
  `default_name.py` stores the default name full-width in `STORY.cpk`
  (`SCRIPT/init/0_init.DAT`, opcode `0x3FA0`, second param = a text block at the very end of the
  file), so the default row sits on the underscores like a typed name. It rewrites the CPK with
  `cpk.py` (only that entry changes, checked), needs the game closed, and is idempotent:

      python default_name.py <STORY.cpk> --in-place --backup-dir <dir>
      python default_name.py <STORY.cpk> --name Violet      # 6 letters: marker stays off the text
      python default_name.py <STORY.cpk> --ascii            # back to plain ASCII

  The system save (`SystemData0000.sav`, a table of 64-byte name slots, slot 1 = heroine,
  table offset in header word 8) is loaded over the script's default, so a profile that
  already ran the game keeps the old text. `--save <sav> ... --backup-dir <dir>` rewrites slot
  1 only if it still holds the old default (a typed name is left alone); Ryujinx must be
  closed, it rewrites the save on exit. Found in game: after installing the new `STORY.cpk` the
  row was unchanged until this was done.
  Side effect: a player who keeps the default sees the name full-width in dialogue too (typed
  names already are). The name buffer is 30 bytes, 3 per full-width letter.
* The marker is placed by the exe at `x = base - 2 + 41 * n` (`n` = characters, 2 per char in
  the counter) and, once `n >= 7`, one slot back (`0x3b3a4`), i.e. on top of the last letter.
  Seven characters is the typing limit (a further key replaces the last letter, `0x3f02c`).
  An 8-letter default name puts its last letter on slot 7, which has no underscore and is
  where the marker sits.

## The name field's letter pitch (exe patch, `name_field.py`)

The default name is ASCII and ASCII letters have advances of 29..66 against 99 for the
full-width letters the field was designed for, so "Violette" stepped 60, 40, 52, 40 ... px
instead of one underscore (82 px in `NAME_ENTRY_BG`, 64 wide) per letter. Typing ASCII needs code,
and **an IPS cannot add code** (CxM-VI tried a cave in the page padding and the game crashed:
the emulator does not execute past the text size in the NSO header), so the patch changes the
step instead, in place, 8 words:

* The field is a text object (`0xC0BF0`) made from a 56-byte cfg built in the exe: word 3 is the
  pitch mode, word 4 the horizontal spacing, read from the short at `[screen+0x40BC]`
  (the constructor writes it at `0x3AD34`: `movk x8,#0x30,lsl#32` = 48). The layout loop
  (`0xC26A8`) steps `scale * (spacing + glyph advance)` in mode 2, `scale * (spacing + cell)` in
  mode 0 and the **bare spacing in pixels** in mode 1. Stock is mode 2 / 48: `(99 + 48)` at scale
  64/115 = 81.8 px, the underscore pitch.
* `name_field.py` sets mode 1 at the seven cfg builders (`mov x10,#0x200000002` ->
  `#0x100000001`; the two other mode-2 objects at `0x3B09C` / `0x3DFFC` are other screens and
  stay) and the spacing to 41. Every letter, full-width or ASCII, now steps exactly one
  underscore; a narrow letter sits at the left of its underscore.

      python name_field.py <exefs/main> --check
      python name_field.py <exefs/main> --ips <dir>          # -> <BUILD ID>.ips, 80 bytes
      python name_field.py <exefs/main> --ips <dir> --pitch 40

  **Install = merge into `vn-translation`'s IPS** (2026-12-16; it was a mod folder of its own,
  `rendfleur-name-field`, before). Both patches carry the same file name, `<BUILD ID>.ips`, so the
  records go into one file:

      python name_field.py <vn-translation/exefs/main> --merge-into <vn-translation/exefs>

  It keeps the other tool's records, replaces its own (so a new `--pitch` / `--shift` merges
  cleanly), refuses any other overlap, and is a no-op when run twice. **`reine-text-step`'s
  `--install` rewrites that IPS from scratch and drops these 11 words: run the merge again after
  it** (check with `python name_field.py <main> --check`, which says `stock` for the exe itself,
  and by looking for 17 records in the IPS: 6 text_step + 11 here). Restart the game after
  merging - the exe is read at start-up. Backups of the IPS before the first merge and of the old
  mod folder are in `C:\Otome\_backup_rendfleur_name_entry\`. Test:
  `python scripts/test_rendfleur_namefield.py`.
  **Real Switch (Atmosphere): the IPS goes to `sd:/atmosphere/exefs_patches/<any name>/<BUILD ID>.ips`**
  (e.g. `exefs_patches/RendfleurVN/61C457E1...00000000.ips`), not next to `main` in
  `atmosphere/contents/0100B5800C0E4000/exefs/` - that folder only supplies NSO replacements
  (`main`), as far as a 2026-12-16 test showed: the merged IPS (identical to the Ryujinx one,
  SHA-256 checked over MTP) sat there and the name letters stayed off the underscores, while
  Ryujinx, which reads `<mod>/exefs/*.ips`, was right. Not yet confirmed on the console after moving it.
* The unit of the spacing is the **layout unit, half a picture pixel**, not a pixel: the first
  try (82) stepped 164 px (155 on a 2000 px screenshot - letters at 673, 818, 979, 1128 ... while
  the underscores are 77.7 apart). 41 = 82 px; it matches the marker's `41 * n`. Stock mode 2 is
  `0.278 * (99 + 48)` = 40.9 units. The IPS loads in Ryujinx next to `vn-translation`'s (log:
  `Matching IPS patch ... in 'rendfleur-name-field'`, 8 `Patching address offset` lines; now the
  same records come from the one `vn-translation` IPS).
* **Centring (`--shift`, default 7 = 14 px).** The glyph is drawn from its left edge, so after the
  pitch fix the ink centres sat 8..18.5 px left of the underscore centres (14.6 on average, 7.7
  layout units, measured off the screenshot). The text is drawn at the shorts `[screen+0x40B8]`
  (x = 298) and `[+0x40BA]` (y) (`bl 0x35a10` at `0x3B430`); the yellow marker is placed from the
  same x (`base - 2 + 41 n`, `0x3B360`..`0x3B3BC`). `name_field.py` moves the base
  (`mov x8,#0x12a` at `0x3AD2C`) and grows the marker's `-2` by the same amount (`0x3B38C`,
  `0x3B394`), so the marker stays where it was (the test emulates the formula for n = 0..8).
  Side effect: a typed full-width letter, which was centred, moves right by 14 px. `--shift 0`
  turns it off; 8 words become 11.
* Status 2026-12-16: pitch 82 run in game (too wide, see above); **pitch 41 confirmed in game**
  (screenshot: V i o l e t t e, one letter per underscore, the 8th `e` on the yellow marker's
  slot). The shift (centring, 7) was run in game and the user reported it OK (no screenshot
  measured). `--pitch` / `--shift` are the numbers to change.

## Not changed

* `strNameEntry.gstr` prompts (Use this name? / Return to title?) are still the patch's
  Vietnamese; the English fan TL's wording is `en/strNameEntry.gstr` if wanted.
* The `.tid` files are raw BGRA32 (fourcc 0), so there is no texture encoder involved.
