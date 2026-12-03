# Khoảng cách chữ của Code:Realize bản CHT Việt hoá

Font của mod Việt hoá chừa lề hai bên chữ, nên chữ Việt trên các màn UI (slot save/load, lựa chọn,
Option, thông báo autosave...) trông giãn so với bản ENG. `text_spacing.py` sửa `exefs/main` theo
đúng cách Collar×Malice VI (repo Foxiary/CxM-VI, cùng engine) đã làm: mọi dòng bước `độ rộng - 12`
đơn vị font, chữ vẽ đúng độ rộng của nó (không căn giữa, không ép). 20 word, mỗi chỗ đều kiểm tra
word cũ trước khi ghi; docstring ghi từng địa chỉ CR kèm địa chỉ tương ứng bên CxM.

    python3 text_spacing.py <main gốc> <main mới>

`<main gốc>` là bản exe port bàn phím tên (A-Z) chưa sửa khoảng cách. Chạy lại script mỗi khi build
lại bản đó. Chỉ thay file `main` trong mod khi game đã tắt (game chỉ đọc exe lúc khởi động).

Trạng thái 2026-12-03: cài lúc 18:52 (sha1 `19c6a257…`), đã xác nhận trong game trên cả 4 màn.
