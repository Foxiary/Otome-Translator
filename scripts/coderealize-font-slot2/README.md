# Font riêng cho màn Option của Code:Realize bản CHT Việt hoá (font slot 2)

Engine có 3 slot font nhưng game chỉ nạp 2 slot: slot 0 là `sysfont.ffu`, slot 1 là
`advfont1_BG2312_40_7_7.ffu` (font của mod). Font được chọn theo từng dòng chữ. Bộ 1 (Option,
dòng hướng dẫn, cửa sổ xác nhận, thông báo autosave) và bộ 2 (lựa chọn, kiểu message) đều dùng
slot 1. Các script ở đây nạp font kiểu ENG (`../coderealize-eng-vi-font`) vào slot 2 và chuyển
bộ 1 sang dùng slot 2. Bộ 2 vẫn dùng font của mod.

- `font_slot2.py <main> <main mới> 0x5a8000`: sửa exe.
  - Đoạn code tăng từ 0x202f90 lên 0x203000 (phần trống trước rodata) để chứa 2 đoạn code chèn:
    - Đoạn 1: sau lần nạp slot 1, nạp thêm slot 2 từ `sysfont.ffu`.
    - Đoạn 2: khi dựng font cho slot 2, bắt đầu đọc từ vị trí `0x5a8000` trong file.
  - Đổi 19 chỗ gọi của bộ 1 từ slot 1 sang slot 2.
  - Nếu slot 2 không nạp được, engine tự dùng slot 0 (chữ nhỏ), game không crash.
- `pack_slot2.py <SYSTEM.CPK> <SYSTEM.CPK mới> mod_sysfont.ffu <font.ffu>`: nối font slot 2 vào
  sau `WINDOW/FONT/sysfont.ffu`, căn theo 0x1000, rồi in ra vị trí bắt đầu.
  - Exe bản phát hành không đọc file rời trong romfs, còn thêm file vào CPK phải dựng lại bảng
    TOC/GTOC/ETOC, nên font mới được nối vào file có sẵn.
  - Bỏ chữ Hán/Hàn, trừ khối U+3000–30FF (có dấu ・) và những chữ còn xuất hiện trong các
    file `.gstr`.
  - Bước chữ của mọi ký tự −2, dấu cách thêm −2. Số này đo so với màn Option bản ENG.
- `option_text.py <SYSTEM.CPK> <SYSTEM.CPK mới>`: đổi chuỗi trong `strOption.gstr`, dùng mã giả
  của mod (chữ Việt đặt ở mã Hy Lạp/Kirin; Ả = У):
  - "Ảnh đại diện nhân vật chính" → "Avatar nhân vật chính" (chữ cũ đè lên mũi tên giá trị)
  - "Cài đặt tua nhanh・Tự động phát" → "Cài đặt tua nhanh/tự động phát"
- `option_panel.py <main> <main mới> [rộng]`: nới khung đen của trang "Chế độ tua nhanh / Tốc độ
  chữ / Avatar nhân vật chính" trong Option.
  - Mỗi khung là một text object có kích thước cố định lúc tạo. UI chạy trong hệ 960×540 rồi vẽ
    gấp đôi. Khung trang này rộng 658, cao 204 (lệnh `movk x9,#0x4424,lsl #16` ở 0x5d6ec).
  - Giá trị nằm ở x + 350 / x + 600 nên "Bắt buộc" chạm mép phải. Mặc định nới lên 682 (+24,
    tức +48 px trên màn hình). Chỉ mép phải (góc bánh răng) dời ra, chữ giữ nguyên chỗ.
  - Chiều rộng phải là 658 + bội số 4.

Thứ tự build (`main.before` là exe bản port bàn phím; `SYSTEM.CPK` gốc của mod):

    python3 ../coderealize-text-spacing/text_spacing.py main.before main.spacing
    python3 font_slot2.py main.spacing main.slot2 0x5a8000
    python3 option_panel.py main.slot2 main
    python3 pack_slot2.py SYSTEM.CPK SYSTEM.slot2.CPK mod_sysfont.ffu ../coderealize-eng-vi-font/advfont1_BG2312_40_7_7.ffu
    python3 option_text.py SYSTEM.slot2.CPK SYSTEM.out.CPK

Chỉ thay `exefs/main` và `romfs/SYSTEM.CPK` khi game đã tắt.

Trạng thái 2026-12-03: exe `aa44315e…` cài lúc 19:27, SYSTEM.CPK `31850665…` cài lúc 19:49.
Đã thấy trong game font slot 2 hiện đúng. Bản thu bước chữ và hai chuỗi đổi tên chưa thử trong game.
