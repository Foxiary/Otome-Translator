# Màn Option của Reine des Fleurs (mod Việt, JP ROM): bỏ chữ bị dư

Mod Việt hoá của `0100B5800C0E4000` để lại chữ thừa trên màn Option. Tất cả nằm trong
`DATABASE/strOption.gstr` của `SYSTEM.cpk`:

| record | trước | sau | lỗi trên màn hình |
|---|---|---|---|
| `IDS_OPTION_SKIP_ALL` | `強制  Buộc skip hết` | `Buộc skip hết` | chữ Nhật 強制 đứng trước nhãn, đẩy "Buộc skip hết" sát mép khung |
| `IDS_OPTION_SOUND_TEXT_BGM` | `ＢＧＭ Back ground music - Nhạc nền` | `Nhạc nền` | nhãn dài đè lên thanh trượt âm lượng nhạc nền |
| `IDS_OPTION_KEY_CONFIG_SKIP_TYPE` | `Hoán đổi chế độ đã đọc/buộc skip` | `Hoán đổi đã đọc/buộc skip` | màn cài nút: nhãn dài nhất, chạm vào cột "Nút ZL" bên cạnh |
| `IDS_OPTION_RET` | `Quyết định` | `OK` | màn Option chính: "Quyết định" và "Cancel" nằm chung một dòng, con bướm (con trỏ) đứng trước "Cancel" đè lên đuôi chữ "Quyết định". Dòng trợ giúp `IDS_OPTION_RET_HELP` giữ nguyên |
| 10 nhãn ON/OFF (`IDS_OPTION_ON/OFF`, `SKIP_FLAG_`, `LOVE_`, `FACE_`, `VOICE_ITEM_`) | `ＯＮ Bật` / `ＯＦＦ Tắt` | `ON` / `OFF` | bản dịch kèm sau mỗi lựa chọn, đã bỏ theo yêu cầu; chữ full-width `ＯＮ`/`ＯＦＦ` được vẽ bằng bộ chữ Nhật của font (nét mảnh, không chân, giãn rộng "O N", "O F F"), khác hẳn các nhãn khác, nên đổi sang chữ ASCII |
| `IDS_OPTION_VOICE_ITEM`, `IDS_OPTION_VOICE_EACH_ITEM` | `ＯＮ　　 ＯＦＦ    Bật    Tắt` | `ON　　 OFF` | cả hai lựa chọn nằm trong một chuỗi; chỉ cắt phần đuôi và đổi chữ, khoảng trắng giữa giữ nguyên (exe không đọc hai chuỗi này qua hàm lấy chuỗi của strOption, có lẽ không dùng) |

Chữ có dấu trong file là mã "giả" của mod (xem `scripts/reine-font/vn_alias.py`), nên script chỉ **cắt
bằng pattern**, không gõ lại chuỗi: phần giữ lại không đổi một byte. Chạy lại trên file đã sửa thì
không đổi gì. Một chuỗi mà nhiều record dùng chung (`ＯＮ Bật` có ở 3 record) đổi cho cả nhóm; script
từ chối nếu có record ngoài danh sách cũng dùng chung chuỗi đó.

    python option_text.py <SYSTEM.cpk của mod> <SYSTEM.cpk mới>
    python option_text.py <SYSTEM.cpk của mod> <SYSTEM.cpk mới> --install

`gbnl.GBNL.build()` được kiểm tra trước là dựng lại `strOption.gstr` giống hệt từng bit; sau khi sửa,
script kiểm tra đúng 16 record đổi. `cpk.py repack` chép 51 file còn lại nguyên dạng, nên font và mọi
thứ khác của mod giữ như cũ.

`--install` lưu `SYSTEM.cpk` cũ vào `--backup-dir` (mặc định `C:/Otome/_backup_reine_option_text`,
tên file đặt bằng `--backup-name`) rồi ghi đè file của mod. Từ chối nếu Ryujinx đang chạy, hoặc nếu
file bị đổi trong lúc script chạy. `--in-place` thì chỉ ghi vào file của mod những trang 4 KiB khác
nhau (bản repack giữ nguyên cỡ file và offset của mọi mục khác, chỉ dòng TOC và ô của
`strOption.gstr` đổi), chạy được cả khi Ryujinx đang giữ file; game đọc database lúc khởi động nên
phải mở lại game mới thấy. Muốn quay lại thì chép file backup về chỗ cũ.

**Dựng lại `SYSTEM.cpk` từ đầu (ví dụ đổi font bằng `scripts/reine-font`) sẽ làm mất các sửa này**: chạy
lại script sau mỗi lần như vậy.

## Không đổi

* `Message window` và vài nhãn `Cancel` vẫn là tiếng Anh, chưa dịch.
* Các chuỗi tiếng Nhật còn lại trong `SYSTEM.cpk` (`dbAdvParam`, `dbLibEnding`, `strDebug`,
  `strTest`…) là tên nội bộ hoặc menu debug, người chơi không thấy.

Trạng thái 2026-12-16: đã cài vào `%APPDATA%\Ryujinx\mods\contents\0100b5800c0e4000\vn-translation\
romfs\CONTENTS\SYSTEM.cpk` (bản cũ ở `C:\Otome\_backup_reine_option_text`). Kiểm tra tĩnh: 52 mục,
chỉ `strOption.gstr` khác. **Chưa xem trong game**, nhất là vị trí con trỏ ở hai dòng chọn ON/OFF
của màn giọng nói.

## Vị trí Chậm / Nhanh, Nhạt / Đậm (`option_layout.py`)

Màn Option > cài đặt game (Chế độ skip, Tốc độ chạy chữ, Message window, Face icon…): chữ hai đầu
thanh trượt dài hơn chữ Nhật (遅い/速い, 薄い/濃い) nên "Chậm" đè lên hoa văn đầu trái thanh trượt,
"Nhạt" chạm vào nó, còn "Nhanh" lấn qua viền hồng của khung sang tấm sọc phía sau.

Vị trí không nằm trong chuỗi mà trong exe: hàm `0x7C8A0` ghép cả màn thành một đoạn text, mỗi nhãn
đứng sau `#FontPos[%d,%d]` với x, y là số tức thời (`mov w3, #x` / `mov w4, #y`):

| nhãn | chỗ | x gốc | x mới |
|---|---|---|---|
| `IDS_OPTION_TEXT_SPEED_SLOW` "Chậm" | `0x7CA60` | 350 | 330 |
| `IDS_OPTION_TEXT_SPEED_FAST` "Nhanh" | `0x7CAAC` | 680 | 662 |
| `IDS_OPTION_TEXT_FRAME_LIGHT` "Nhạt" | `0x7CB44` | 350 | 330 |
| `IDS_OPTION_TEXT_FRAME_SHADE` "Đậm" | `0x7CB90` | 680 | 662 |

Một đơn vị ≈ 1,9 px ở cửa sổ Ryujinx rộng 2000 px (2 px ở 1920×1080). Đo trên ảnh của người dùng:
hoa văn thanh trượt từ ~1039 đến 1514 px, viền khung bắt đầu ở 1676 px, "Chậm" có mực từ 939 đến
1053, "Nhanh" từ 1565 đến 1695. Với 330 thì "Chậm" cách hoa văn ~22 px; với 662 thì "Nhanh" cách hoa văn
~15 px và nằm trong viền ~15 px. Các nhãn khác cùng cột (Đã đọc, ON ở 350; Buộc skip hết, OFF ở 500)
không đổi. `--left` / `--right` chọn giá trị khác.

    python option_layout.py <exefs/main> --check --merge-into <thư mục exefs của mod>
    python option_layout.py <exefs/main> --merge-into <thư mục exefs của mod> --backup-dir DIR
    python option_layout.py <exefs/main> --ips <file.ips>

Bốn record IPS 4 byte (offset = địa chỉ .text + 0x100) gộp vào file `<BUILD ID>.ips` chung của mod như
`target_conf.py`: record của chính nó (cùng offset, 4 byte) thì thay, chồng lên record khác thì từ chối.
`exefs/main` chỉ được đọc để kiểm tra bốn chỗ đúng là đoạn code này, nên không phải tính lại hash NSO.
Exe đọc lúc game khởi động: mở lại game mới thấy. Trên Switch thật IPS nằm ở
`atmosphere/exefs_patches/<thư mục>/<BUILD ID>.ips`.

Màn con "Cài đặt skip và đọc tự động" có Chậm / Nhanh riêng ở x 150 / 480 (sau "Tốc độ" ở 64); công cụ này
không đụng tới, vì dời trái ở đó sẽ đè lên "Tốc độ".

Kiểm tra: `python -I scripts/test_reine_option.py`.

Trạng thái 2026-12-18: ON/OFF bằng chữ ASCII đã ghi vào `SYSTEM.cpk` của mod bằng `--in-place` (bản cũ
`C:\Otome\reine-vn-font\backup\SYSTEM.before-onoff-ascii.cpk`), bốn record vị trí đã gộp vào
`exefs\61C457E1….ips` (bản cũ `…ips.before-option-layout` cùng thư mục backup). **Chưa xem trong game.**
