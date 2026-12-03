# Font `ui` của Matsurika (ô lưu/tải, xem lại cảnh)

Font Nhật gốc không có chữ cái có dấu. `build_vn.py` lấy chữ gốc trong `ui.font.memfs`, vẽ thêm
dấu (sắc, huyền, hỏi, ngã, nặng, mũ, ă, móc, gạch đ) rồi dò viền thành TTF (cần Pillow, numpy,
fonttools, potracer). `fixname.py` và `fixranges.py` vá bảng tên và khai báo ngôn ngữ cho Font Book.

    python build_vn.py <JP ui.font.memfs> ui_vn.ttf "Matsurika UI JP"
    python fixname.py ui_vn.ttf "Matsurika UI JP" MatsurikaUIJP-Regular
    python fixranges.py ui_vn.ttf

Đưa vào game (mod đang dùng, 2026-11-29): `engines/rrlib/tools/font.py gen --template <thư mục chứa ui và
ui_outline gốc> --font MatsurikaUI-JP.ttf --px-ui 40 --width-ui 65 --map font_map_installed.json --apply`,
rồi mở file ra đặt advance của dấu cách = 7 và `baseInfo.offsetY` = -12 (`Font.glyph(' ').adv`,
`Font.base['offsetY']`). `charHeight` quyết định khoảng cách hàng (giữ 40).

## Bản condensed (đúng như font đang cài trong game)

`memfs_to_ttf.py` dò viền từng glyph trong `ui.font.memfs` đang cài (đã thu 65%, dấu cách 7 px) thành TTF,
gán chữ Việt về Unicode theo `font_map_installed.json`:

    python memfs_to_ttf.py <mod>/romfs/spec_win/font/ui.font.memfs MatsurikaUI-JP-Condensed.ttf "Matsurika UI JP Condensed" font_map_installed.json
    python fixname.py MatsurikaUI-JP-Condensed.ttf "Matsurika UI JP Condensed" MatsurikaUIJPCondensed-Regular
    python fixranges.py MatsurikaUI-JP-Condensed.ttf

Mọi dấu câu ASCII (`string.punctuation`) giữ chiều ngang 100% (cell và advance lấy từ bản không thu): ở 65% dấu phẩy
chỉ còn là một chấm. Ghép cell sau `font.py gen` bằng `Font.cell` / `Font.put` cho cả ui và ui_outline.
