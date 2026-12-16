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

## Không đổi

* **Ô đã lưu từ trước giữ tên chương và dòng thoại cũ.** Ô Save hiện tên chương và dòng thoại cuối
  được **lưu trong file save** lúc ghi; sửa script không đổi file save cũ. Phải Save lại ở một chương đã
  bắt đầu sau bản vá (hàm `0x1990` chỉ chạy lúc chương bắt đầu).
* **`#Scale[1.0]Violette` hiện nguyên chữ ở dòng thoại của ô Save.** Đó là thẻ cỡ chữ mà mod đặt đầu
  mọi khối thoại (xem `reine-font/set_scale.py`); routine vẽ chữ của ô Save/Load không đọc thẻ nên in
  ra luôn. Trước đây nó hiện `#Scale[0.7]`. Không sửa ở đây.
* `390/490/590.DAT` có vài lệnh gọi `0xf0c8` kèm tên chương (danh sách chọn chương), chưa lần ra chỗ
  dùng nên chưa đụng.

Trạng thái 2026-12-16: 72 tên chương đã ghi vào `STORY.cpk` đang cài (bản cũ:
`C:\Otome\reine-vn-font\backup\STORY.before-save-text.cpk`; `set_scale.py --check` vẫn 0 thẻ `[0.7]`).
`exefs/main` đã cài bằng `exe --install` sau khi đóng Ryujinx (bản cũ:
`C:\Otome\reine-vn-font\backup\main.before-save-text`; so với bản cũ chỉ 27 byte của chuỗi đổi). Lúc
cài, `main` đã bị một phiên khác sửa thêm 40 byte so với bản dựng sẵn từ trước, nên `--install` vá
thẳng file hiện tại chứ không chép bản dựng sẵn (`...\exefs-save-text\main` đã cũ, bỏ). Chưa xem trong game.
