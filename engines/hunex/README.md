# Engine HuneX

Công cụ cho game dùng engine HuneX: file `mrgd00`, kho `allpac.nam` / `.hed` / `.mrg`, nén `MZX0`. Rút ra từ dự án [Hana Awase](https://github.com/Foxiary/hana-awase-vi) và mới chỉ thử trên Hana Awase New Moon -Karakurenai Utsutsu Volume- (Switch, `0100380019CD0000`).

Chạy bằng dòng lệnh. Các công cụ này chưa nối vào giao diện app.

| File | Việc |
|---|---|
| `tools/mrg.py` | Liệt kê, tách file `mrgd00`; lấy một file ra khỏi kho `.hed` |
| `tools/mzx0.py` | Nén và giải nén `MZX0` (dùng như module) |
| `tools/scripttext.py` | `script_text.mrg` ↔ CSV: xuất chữ, ghi một cột vào một ô ngôn ngữ |
| `tools/allscr.py` | Giải nén kịch bản trong `allscr.mrg` ra file `.txt` |
| `tools/picture.py` | Ảnh → PNG; lớp `Picture` ghi lại ảnh bằng bảng màu gốc |

## Dùng

Cần Python 3. `picture.py` cần thêm NumPy và Pillow (`requirements.txt`). Chạy trong `engines/hunex/tools`.

```powershell
python mrg.py list romfs\allpac.hed
python mrg.py extract romfs\allpac.hed LANG_SEL.MRG lang_sel.mrg
python mrg.py split lang_sel.mrg lang_sel
python picture.py lang_sel\0001.bin lang_sel.png

python scripttext.py export romfs\script_text.mrg text.csv
python scripttext.py apply romfs\script_text.mrg sheet.csv out\script_text.mrg --slot cht --column "Tiếng Việt"

python allscr.py romfs\allscr.mrg scripts
```

`apply` đòi CSV đủ mọi dòng theo đúng thứ tự, có cột `ID`; ô trống thì lấy câu của ngôn ngữ `--fallback` (mặc định `en`). Số ngôn ngữ và thứ tự (`jp`, `en`, `cht`, `chs`) là của Hana Awase, khai ở đầu `scripttext.py`.

## Chữ Việt trong game

Muốn game hiện được chữ Việt thường còn phải vá file chạy (nạp font, ngắt dòng, nút chọn ngôn ngữ). Bản vá gắn với đúng một bản game nên nằm ở repo của game: xem `tools/vi_exe.py` trong [hana-awase-vi](https://github.com/Foxiary/hana-awase-vi).

Tài liệu định dạng của cộng đồng: [PS-HuneX_Tools](https://github.com/Hintay/PS-HuneX_Tools).
