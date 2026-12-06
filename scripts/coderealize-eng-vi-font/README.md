# Font `advfont` của Code:Realize bản CHT Việt hoá, kiểu chữ bản ENG

Font của mod Việt hoá chừa lề hai bên chữ rộng, nên mọi dòng trông giãn so với bản ENG (USA).
`build_font.py` giữ nguyên font ENG (`advfont1.ffu` của bản USA) và vẽ thêm 134 chữ Việt theo
đúng nét chữ đó, đặt vào các mã giả (Hy Lạp/Kirin) mà mod dùng cho chữ Việt.

- Ô chữ 76 (thêm 9 hàng trên font ENG 68) để chữ hoa chồng được dấu thanh lên trên dấu mũ/ă,
  nên chữ trong game nhỏ hơn ENG khoảng 10%.
- Độ rộng chữ = nét xa nhất của thân chữ + 7 px như ENG; dấu thanh không tính, móc ơ/ư có tính.
  Mọi chữ thêm 2 px vì game ép chữ sát lại một lượng gần như cố định trên màn hình, và ở cỡ nhỏ
  hơn thì lượng đó ăn nhiều px font hơn.
- `advfont1_BG2312_40_7_7.ffu` ở đây là bản cài lúc 17:50 ngày 2026-12-03 (sha1 `305a1212…`),
  bản cuối cùng đã thử trong game. `preview_game.png` mô phỏng cách game đặt chữ.

Build (cần Pillow; đặt `usa_advfont1.ffu` = `WINDOW/FONT/advfont1.ffu` trong SYSTEM.CPK bản USA và
`mod_advfont1.ffu` = `WINDOW/FONT/advfont1_BG2312_40_7_7.ffu` của mod vào cùng thư mục):

    python3 build_font.py                 # -> out/advfont1_BG2312_40_7_7.ffu + ảnh preview

Đưa vào game (chỉ khi game đã tắt): thay đúng file font trong SYSTEM.CPK đang cài, các file khác giữ
nguyên byte:

    python3 pack_font.py <SYSTEM.CPK đang cài> out/SYSTEM.CPK [font.ffu]

Truyền `mod_advfont1.ffu` làm `font.ffu` để trả lại font gốc của mod.

Trạng thái 2026-12-03: game đang dùng lại font gốc của mod. Font này chưa được dùng.
