# GSX tools

Command-line tools for games on the GSX engine by Madoka (`<game>.exe`, `<game>.sce`, `<game>.gsdb`,
`*.K5`; "GScript" in its messages). Built and tested on *PersonA ~Opera-za no Kaijin~* 1.01 (PC).
They are standalone: not wired into the app's UI or its engine catalogs.

```
tools/gsx_crypt.py   the CRPT container around .sce, .gsdb and the saves
tools/gsx_sce.py     compiled scenario: strings, calls with their arguments, the window's menu bar
tools/gsx_db.py      database: list and replace strings
tools/gsx_k5.py      K5 archives and K4 pictures, read and write
tools/gsx_exe.py     engine patches for Vietnamese (addresses of the PersonA 1.01 exe; bytes are checked)
tools/gsx_font.py    the font file those patches load
```

Needs Python 3.11, `numpy`, `fonttools`, and for the PersonA scripts `Pillow` and `openpyxl`.

## PersonA in Vietnamese

`scripts/persona/` holds the game's own part: `ui_text.json` (texts in pictures), `system_text.json`
(script, menu bar and exe messages), `names.json` (speakers, music, endings), `ui_images.py`,
`dialogue.py`, `build.py`. Always point them at the **original** files, never at a patched folder.

```powershell
# story -> sheet (a third argument carries the translations of an older sheet over)
python -X utf8 scripts/persona/dialogue.py <original game> PersonA_thoai.xlsx

# everything -> five files to copy over the game folder; without a sheet the story stays Japanese
python -X utf8 scripts/persona/build.py <original game> <out> <font folder> [PersonA_thoai.xlsx]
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
- Room: about 150 characters in the message window, 38 in a choice, 24 for a scene title in a save slot
  (the original cuts at 10; `build.py` changes that number).
- `MsgBoxEx` compares its text with a list to pick the picture of the dialog, so one Japanese text must
  have one translation in all functions.
- Saves made before the patch still load; the name in them stays Japanese until the player picks the
  default name again.
