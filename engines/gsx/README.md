# GSX tools

Command-line tools for games on the GSX engine by Madoka (`<game>.exe`, `<game>.sce`, `<game>.gsdb`,
`*.K5`; "GScript" in its messages). Built and tested on *PersonA ~Opera-za no Kaijin~* 1.01 (PC).
They are standalone: not wired into the app's UI or its engine catalogs.

```
tools/gsx_crypt.py   the CRPT container around .sce, .gsdb and the saves
tools/gsx_sce.py     compiled scenario: strings, calls with their arguments, the window's menu bar
tools/gsx_code.py    write functions for a compiled scenario; the operations known so far
tools/gsx_db.py      database: list and replace strings
tools/gsx_k5.py      K5 archives and K4 pictures, read and write
tools/gsx_exe.py     engine patches for Latin text (addresses of the PersonA 1.01 exe; bytes are checked)
tools/gsx_font.py    the font file those patches load
```

Needs Python 3.11, `numpy`, `fonttools`, and for the PersonA scripts `Pillow` and `openpyxl`.

## PersonA in Vietnamese and English

`scripts/persona/` holds the game's own part. `vi/` and `en/` have the same three files: `ui_text.json`
(texts in pictures), `system_text.json` (script, menu bar and exe messages) and `names.json` (speakers,
music, endings). The code is `ui_images.py`, `dialogue.py` (the sheet), `pages.py` (room for long texts)
and `build.py`. Always point them at the **original** files, never at a patched folder.

```powershell
# story -> sheet (a third argument carries the translations of an older sheet over)
python -X utf8 scripts/persona/dialogue.py <original game> PersonA_thoai.xlsx

# everything -> five files to copy over the game folder; without a sheet the story stays Japanese
python -X utf8 scripts/persona/build.py vi|en <original game> <out> <font folder> [PersonA_thoai.xlsx]
```

What is worth knowing:

- `PersonADF.K5` is searched before the other archives, so the redrawn pictures go there and
  `PersonAIF.K5` stays as it is.
- A string of the script may have any length. `SCE.set_argument` gives one call its own string even if
  the original shares it with other calls.
- `\x05` + 3 units is the heroine's name, shown as `{Christine}` / `{Daaé}` in the sheet; `\b` is a line
  break, shown as `<br>`.
- The speaker of a voiced line comes from its voice id (`RIC-KYO-004-001`), `$AA`, `$AB` ... being the
  rows of `CharList` from 19 on.
- A message has room for three lines, about 150 characters. A longer one goes on in a second box; the calls
  of the story stay as they are, so saves do too. Saved on the second box, it starts again with the first.
- Choices that are too wide for their plate (about 42 characters) get smaller letters. All endings do if one of them is long.
- A scene title that is too long for its plate in the memory list scrolls. A save slot cuts it at a word
  (the original cuts at 10 characters; `build.py` changes that number).
- New functions take the place of some that nothing calls (`pages.add_functions`). The game reads the
  functions one after the other, so their space has to be filled exactly: zeros crash it at the start.
- While a scene is replayed from the memory list, saving changes the variable of the open screen for a moment.
- `MsgBoxEx` compares its text with a list to pick the picture of the dialog, so one Japanese text must
  have one translation in all functions.
- Saves made before the patch still load; the name in them stays Japanese until the player picks the
  default name again.
