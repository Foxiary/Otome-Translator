# Trouble Magia (トラブル・マギア), bản tiếng Anh: dựng cả mod bằng một lệnh

Game Switch `01000BB01CB8A000`, bản v0, engine rrlib (cùng họ với Matsurika no Kei). Tool lấy file gốc từ
`.nsp` của bạn rồi dựng mod: thoại, tên người nói, lựa chọn, từ điển, thông báo hệ thống, tên chương, font và
hình giao diện. Mod dựng sẵn nằm ở [Foxiary/Trouble-Magia-EN](https://github.com/Foxiary/Trouble-Magia-EN/releases).
Thư mục này không chứa file game, kịch bản tiếng Nhật hay hình của game.

    pip install pillow numpy openpyxl pycryptodome
    python build.py --nsp "<file game .nsp>"

Cần `prod.keys` ở `~/.switch/` (hoặc `--keys`). Chỉ chạy trên Windows, vì hình được vẽ bằng Algerian,
Times New Roman Bold và Candara. Lần đầu khoảng 40 giây; các lần sau không cần `--nsp`. Kết quả ở `mod/`.

## Sửa bản dịch

| File trong `text/` | Nội dung |
|---|---|
| `script.tsv` | thoại: mã dòng (`kịch bản\|offset`), mã kiểm của câu Nhật, tiếng Anh |
| `lines.tsv` | câu bổ sung hoặc sửa tay, thắng `script.tsv` |
| `replace.tsv` | thay từ hàng loạt để thống nhất tên, thuật ngữ (cột 3: chữ Nhật phải có trong câu) |
| `names.tsv`, `choices.tsv` | tên người nói; lựa chọn (nút chứa khoảng 34 ký tự) |
| `glossary.tsv` | 153 mục từ điển trong game; `glossary_jp.tsv` giữ thứ tự gốc, không sửa |
| `main.tsv` | chữ trong `exefs/main`: thông báo, tên chương, tên nhạc, tên kết |

Người dịch làm việc trên bảng Excel có cả câu Nhật thì đặt `Translation_EN_v3.xlsx` cạnh `build.py` (hoặc
`--sheet`), bảng này được dùng thay `script.tsv`. Sau đó chạy `python sheet2tsv.py Translation_EN_v3.xlsx` để cập
nhật `script.tsv`; file Excel chứa nguyên kịch bản Nhật nên không commit. Mã kiểm giữ cho một dòng bị lệch không
bao giờ ghi nhầm vào câu khác.

## Vì sao tool cũ lỗi

- **Treo khi patch đoạn đầu.** 9 kịch bản mở đầu có mục lục viết bằng số 2 byte trong `script.memfs`; tool cũ chỉ
  tìm cặp số 4 byte nên bỏ sót, game đọc sai chỗ. Ở đây cả mục lục được đọc và ghi lại đúng kiểu RSON. (Rút ra từ
  file, chưa dựng lại đúng cảnh treo.)
- **Mất hết chữ.** Tool cũ dời chuỗi mà không ghi lại độ dài trong bảng chuỗi. Lỗi này đã tái hiện trên giả lập.

## Các file

- `build.py` gọi các bước còn lại; `build_script.py` (thoại), `build_main.py` (chương trình), `magia_text.py`
  (ngắt dòng theo bề rộng thật của font), `shrink_font.py` (thu chữ Latin còn 80%), `mkterms.py` (khoá từ điển).
- `art/` vẽ lại chữ trên hình giao diện, logo, trang đầu và bong thoại từ hình gốc trong game. Muốn dùng hình tự
  vẽ thì đặt vào `ui_en/` hoặc `pics_en/`.
- Đọc/ghi `memfs`, `KUV`, sprite, `exefs/main`: dùng chung `engines/rrlib/tools`.
- Test: `python scripts/test_trouble_magia.py`.

## Giới hạn của game

- Khung thoại 3 dòng, 1160 đơn vị font. Dòng thứ ba dừng ở 1095, vì biểu tượng chờ đứng từ đó.
- Câu trích ở ô lưu chỉ có 20 ký tự (cấu trúc file lưu không còn chỗ).
- Từ điển xếp lại theo A–Z, nên với file lưu từ bản Nhật, dấu đã mở / NEW có thể nằm nhầm mục.
- Phim mở đầu và phim kết giữ nguyên tiếng Nhật.

Đã chơi thử trên Ryujinx 1.4.0 (31/12/2026): đoạn mở đầu, tuyến chung và 16/16 kết, tua nhanh. Chưa thử trên Eden
và máy thật.
