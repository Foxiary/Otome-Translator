# Màn Save / Load của Reine des Fleurs (mod Việt, JP ROM): bỏ tiếng Nhật còn sót

Hai chỗ trên màn Save/Load vẫn hiện tiếng Nhật sau khi cài mod Việt:

| chỗ | nằm ở đâu | trước | sau |
|---|---|---|---|
| nhãn ô trống | `exefs/main`, `.rodata` `0x232bb3`, chuỗi UTF-8 27 byte + NUL, chuỗi kế tiếp sát ngay sau | `新しいセーブデータ` | `New Save Data` (đệm NUL, y như bản fan TL tiếng Anh) |
| tên chương đầu mỗi ô đã lưu | `STORY.cpk`, tham số đầu của lệnh gọi hàm `0x1990` mà mọi script chương gọi lúc bắt đầu: 72 lệnh gọi trong 70 file (`101`, `103`, `111`… `728`, `960`, `968`) | `プロローグ－Ⅰ　天上の姫と、地上の騎士` | `Prologue I: The Princess Above, the Knight Below` |

Mod không dịch các tên chương này, và bản fan TL tiếng Anh cũng để nguyên tiếng Nhật, nên bảng
dịch (`TITLES` trong `save_text.py`, 69 tên) là mới. Tên nhân vật theo fan TL: Leon, Louis, Ghislain,
Orpheus, Hubert. Chỉ dùng ASCII.

    python save_text.py story <STORY.cpk> --check
    python save_text.py story <STORY.cpk> --in-place --backup-dir C:/Otome/reine-vn-font/backup
    python save_text.py exe   <exefs/main> --check
    python save_text.py exe   <exefs/main> --out <main mới>
    python save_text.py exe   <exefs/main> --install --backup-dir C:/Otome/reine-vn-font/backup

* `story` ghi đè đúng khối chữ tại chỗ, đệm NUL đến độ dài cũ của khối, nên không con trỏ STCM2L và
  không offset CPK nào dời (mod ghi `STORY.cpk` không nén). Tên dài hơn khối là lỗi, không bị cắt
  ngầm. Ghi xong đọc lại để kiểm; chạy lại thì không đổi gì. Dùng được khi Ryujinx đang mở file
  (kích thước không đổi), giống `reine-font/set_scale.py`.
* `exe` không thể thay khi Ryujinx đang chạy: `--out` để dựng file sẵn, rồi đóng Ryujinx và `--install`
  (tự từ chối nếu Ryujinx còn chạy). Chỉ 27 byte đổi.

## Save đã có từ trước: lệnh `saves`

Ô Save hiện tên chương và dòng thoại cuối **được lưu trong file save**. Tải một save là nạp lại tên
chương cũ (hàm `0x1990` chỉ chạy lúc chương bắt đầu), nên save làm trước bản vá giữ tên tiếng Nhật
dù Load rồi Save lại bao nhiêu lần. `saves` sửa thẳng file save (cùng kích thước, đệm NUL):

    python save_text.py saves <thư mục save của game> --check
    python save_text.py saves <thư mục save của game> --apply [--backup-dir DIR]

* `GameData*.sav` và `SaveInfos.bin`: tên chương tiếng Nhật thành tiếng Anh theo `TITLES` (đúng chuỗi
  nguyên một NUL-delimited, không đụng chữ khác).
* `SaveInfos.bin`: cắt thẻ `#Scale[x.y]` ở đầu chữ của dòng cuối (ô Save in thẻ nguyên văn). Log hội
  thoại trong `GameData` giữ thẻ vì màn log đọc được thẻ.
* Sửa cả `0/` (bản đã commit) lẫn `1/` (bản làm việc, sinh ra từ `0/` mỗi lần vào game). Từ chối khi
  Ryujinx chạy; chép cả thư mục save sang `--backup-dir` (mặc định `C:/Otome/_backup_reine_saves`)
  trước khi ghi, đọc lại để kiểm. Thư mục save của Reine trên máy này:
  `%APPDATA%\Ryujinx\bis\user\save\0000000000000005`.
* Save mới tạo sau bản vá `story` đã có tên chương tiếng Anh. Tên người nói sạch thẻ cần thêm
  `reine-font/set_scale.py --strip`.

## Không đổi

* `390/490/590.DAT` có vài lệnh gọi `0xf0c8` kèm tên chương (danh sách chọn chương), chưa lần ra chỗ
  dùng nên chưa đụng.
* Thẻ khác trong dòng thoại của ô Save (ví dụ `#Name[1]` còn nguyên) chưa gặp, chưa xử lý.

Trạng thái 2026-12-16: 72 tên chương đã ghi vào `STORY.cpk` đang cài (bản cũ:
`C:\Otome\reine-vn-font\backup\STORY.before-save-text.cpk`; `set_scale.py --check` vẫn 0 thẻ `[0.7]`).
`exefs/main` đã cài bằng `exe --install` sau khi đóng Ryujinx (bản cũ:
`C:\Otome\reine-vn-font\backup\main.before-save-text`; so với bản cũ chỉ 27 byte của chuỗi đổi). Lúc
cài, `main` đã bị một phiên khác sửa thêm 40 byte so với bản dựng sẵn từ trước, nên `--install` vá
thẳng file hiện tại chứ không chép bản dựng sẵn (`...\exefs-save-text\main` đã cũ, bỏ). Chưa xem trong game.
