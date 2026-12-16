# Màn Option của Reine des Fleurs (mod Việt, JP ROM): bỏ chữ bị dư

Mod Việt hoá của `0100B5800C0E4000` để lại chữ thừa trên màn Option. Tất cả nằm trong
`DATABASE/strOption.gstr` của `SYSTEM.cpk`:

| record | trước | sau | lỗi trên màn hình |
|---|---|---|---|
| `IDS_OPTION_SKIP_ALL` | `強制  Buộc skip hết` | `Buộc skip hết` | chữ Nhật 強制 đứng trước nhãn, đẩy "Buộc skip hết" sát mép khung |
| `IDS_OPTION_SOUND_TEXT_BGM` | `ＢＧＭ Back ground music - Nhạc nền` | `Nhạc nền` | nhãn dài đè lên thanh trượt âm lượng nhạc nền |
| `IDS_OPTION_KEY_CONFIG_SKIP_TYPE` | `Hoán đổi chế độ đã đọc/buộc skip` | `Hoán đổi đã đọc/buộc skip` | màn cài nút: nhãn dài nhất, chạm vào cột "Nút ZL" bên cạnh |
| `IDS_OPTION_RET` | `Quyết định` | `OK` | màn Option chính: "Quyết định" và "Cancel" nằm chung một dòng, con bướm (con trỏ) đứng trước "Cancel" đè lên đuôi chữ "Quyết định". Dòng trợ giúp `IDS_OPTION_RET_HELP` giữ nguyên |
| 10 nhãn ON/OFF (`IDS_OPTION_ON/OFF`, `SKIP_FLAG_`, `LOVE_`, `FACE_`, `VOICE_ITEM_`) | `ＯＮ Bật` / `ＯＦＦ Tắt` | `ＯＮ` / `ＯＦＦ` | bản dịch kèm sau mỗi lựa chọn, đã bỏ theo yêu cầu |
| `IDS_OPTION_VOICE_ITEM`, `IDS_OPTION_VOICE_EACH_ITEM` | `ＯＮ　　 ＯＦＦ    Bật    Tắt` | `ＯＮ　　 ＯＦＦ` | cả hai lựa chọn nằm trong một chuỗi; chỉ cắt phần đuôi, khoảng cách giữa ＯＮ và ＯＦＦ giữ nguyên |

Chữ có dấu trong file là mã "giả" của mod (xem `scripts/reine-font/vn_alias.py`), nên script chỉ **cắt
bằng pattern**, không gõ lại chuỗi: phần giữ lại không đổi một byte. Chạy lại trên file đã sửa thì
không đổi gì. Một chuỗi mà nhiều record dùng chung (`ＯＮ Bật` có ở 3 record) đổi cho cả nhóm; script
từ chối nếu có record ngoài danh sách cũng dùng chung chuỗi đó.

    python option_text.py <SYSTEM.cpk của mod> <SYSTEM.cpk mới>
    python option_text.py <SYSTEM.cpk của mod> <SYSTEM.cpk mới> --install

`gbnl.GBNL.build()` được kiểm tra trước là dựng lại `strOption.gstr` giống hệt từng bit; sau khi sửa,
script kiểm tra đúng 16 record đổi. `cpk.py repack` chép 51 file còn lại nguyên dạng, nên font và mọi
thứ khác của mod giữ như cũ.

`--install` lưu `SYSTEM.cpk` cũ vào `--backup-dir` (mặc định `C:/Otome/_backup_reine_option_text`) rồi
ghi đè file của mod. Từ chối nếu Ryujinx đang chạy, hoặc nếu file bị đổi trong lúc script chạy. Muốn
quay lại thì chép file backup về chỗ cũ.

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
