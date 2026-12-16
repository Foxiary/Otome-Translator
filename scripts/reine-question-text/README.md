# Màn chọn người nghe chuyện của Reine des Fleurs (mod Việt, JP ROM): câu hỏi và Help còn tiếng Nhật

Hai chỗ trên các màn chọn ("Bạn muốn nghe chuyện từ ai?") vẫn hiện tiếng Nhật sau khi cài mod Việt:

| chỗ | nằm ở đâu | trước | sau |
|---|---|---|---|
| câu hỏi trên thanh đen | `STORY.cpk`, tham số duy nhất của lệnh gọi hàm `0x15474` (`0x154c4` trong `119.DAT`): 54 lệnh gọi, 9 câu | `誰の話を聞きに行きますか` | `Bạn muốn nghe chuyện từ ai?` |
| dấu câu trong cửa sổ Help | `SYSTEM.cpk`, `DATABASE/strKeyHelp.gstr` (3 record, 2 chuỗi) | `…để chọn、` / `nhân vật・Quyết định` | `…để chọn,` / `nhân vật, quyết định` |

Câu hỏi **không** nằm trong texture: `COLLECT_BG02.tid` (nền của màn có 5 chân dung) chỉ có chữ
"Trợ giúp"; câu hỏi do script vẽ lên thanh đen. `COLLECT_BG01.tid` có sẵn câu hỏi tiếng Việt vẽ
chết nhưng màn này không dùng nó. Bản fan TL tiếng Anh trỏ lại lệnh gọi sang chuỗi tiếng Anh
(`Who should I go ask?`), mod Việt thì để nguyên khối tiếng Nhật.

    python question_text.py <STORY.cpk> --check
    python question_text.py <STORY.cpk> --in-place --backup-dir C:/Otome/reine-vn-font/backup
    python help_text.py     <SYSTEM.cpk> --check
    python help_text.py     <SYSTEM.cpk> --in-place --backup-dir C:/Otome/reine-vn-font/backup

* `question_text.py` ghi đè đúng khối chữ tiếng Nhật tại chỗ, đệm NUL đến độ dài cũ của khối, nên
  không con trỏ STCM2L và không offset CPK nào dời. Chữ có dấu dùng code point "giả" của mod
  (`reine-font/vn_alias.py`); Ê/Ô không có ô trong font nên bị từ chối. Câu dài hơn khối là lỗi,
  không bị cắt ngầm. Khối tiếng Nhật chứa 28–44 byte, các câu Việt dùng 21–37 byte.
* Độ rộng (đơn vị font, bảng `advfont.ffu` đang cài): câu dài nhất 1373, trong khi câu Nhật dài nhất
  là 1330 / 1386, nên không cần thẻ `#Scale` (câu Nhật cũng không có). Thanh đen rộng ~1500.
* `help_text.py` cắt chuỗi tại chỗ: phần sau chỗ sửa dịch sang trái, đuôi chuỗi thành NUL, nên pool và
  mọi offset giữ nguyên. Trước khi sửa nó kiểm `gbnl.GBNL.build()` tái tạo file bit-for-bit.
* Cả hai dùng được khi Ryujinx đang giữ file (kích thước không đổi). Chạy lại thì không đổi gì.
  Màn Help đọc `strKeyHelp.gstr` lúc nạp database: cần vào lại game để thấy chữ mới.

## Bảng dịch

| Nhật | Việt | bản Anh (tham chiếu) |
|---|---|---|
| 誰の話を聞きに行きますか (35 chỗ) | Bạn muốn nghe chuyện từ ai? | Who should I go ask? |
| 誰の話を聞きますか | Nghe chuyện của ai? | Who should I ask? |
| どの記憶を思い出しますか | Bạn muốn nhớ lại ký ức nào? | Which memory should I recall? |
| どのページを見ますか | Bạn muốn xem trang nào? | Which page should I read? |
| 彼の真実のヒントとなるのは？ | Manh mối về sự thật của anh ấy? | What is the Clue to His Truth? |
| 誰の報告書を読みますか | Đọc báo cáo của ai? | Which report should I read? |
| 女神・ミレーヌの話とは | Chuyện về Nữ thần Milene | The story of Goddess Milene. |
| 女神の存在が不可欠な理由とは | Vì sao Nữ thần không thể thiếu? | Why the Goddess Is Essential. |
| 聞いて欲しい話は？ | Nói chuyện với ai? | Who should I talk to? |

Câu cuối theo bản Anh (màn chọn giữa hai người trong `714.DAT`); câu gốc nghĩa đen là "chuyện muốn
(họ) nghe". Sửa trong `QUESTIONS` nếu muốn câu khác, rồi chạy lại: khối đã Việt hoá không còn
khớp tiếng Nhật nên cần `--in-place` từ bản STORY.cpk còn câu Nhật (`STORY.before-question-text.cpk`).

Trạng thái 2026-12-16: 54 lệnh gọi đã ghi vào `STORY.cpk` đang cài (bản cũ:
`C:\Otome\reine-vn-font\backup\STORY.before-question-text.cpk`), 2 chuỗi Help đã sửa
(`SYSTEM.before-help-text.cpk`). Chưa xem trong game.

## Hộp Có/Không sau khi chọn người: tên phải đứng sau (`target_conf.py`)

Hộp hiện "GhislainBắt đầu câu chuyện?": exe ghép **tên + câu** bằng `snprintf(buf, 0x100, "%s%s", tên, câu)`
(hàm 0x5F9A0, câu là `IDS_GAME_ADV_SELECT_TARGET_CONF`, record 11 của `DATABASE/strGame.gstr` trong
`SYSTEM.cpk`; bản Anh dùng thứ tự này: "Ghislain" + "'s story is about to begin…"). Tiếng Việt cần tên ở
cuối, nên chỉ sửa chuỗi là không đủ:

* exe (IPS, 1 bản ghi 12 byte ở 0x5FAF8): câu hỏi trở thành chuỗi format, tên là tham số duy nhất —
  `0x5F9F8 mov x4,x0 → mov x2,x0`, `0x5F9FC adrp x2` và `0x5FA00 add x2` (trỏ `"%s%s"`) → `nop`.
* `SYSTEM.cpk`: câu → `Bắt đầu câu chuyện của %s?` (dài hơn 8 byte). `strGame.gstr` được dựng lại bằng
  `gbnl.build()` và ghi tại chỗ: CPK căn entry theo 2048 byte, sau file có 308 byte đệm. Chỉ entry đó,
  phần đệm và 2 ô kích thước trong TOC đổi; file giữ kích thước, nên chạy được khi Ryujinx đang mở.
  Trước khi ghi, kết quả được so byte-by-byte với `CPK.repack()` cùng thay đổi.

      python target_conf.py system <SYSTEM.cpk> --check
      python target_conf.py system <SYSTEM.cpk> --in-place --backup-dir C:/Otome/reine-vn-font/backup
      python target_conf.py exe <exefs/main> --check --merge-into <thư mục exefs của mod>
      python target_conf.py exe <exefs/main> --merge-into <thư mục exefs của mod> --backup-dir ...

Hai nửa đi cùng nhau. Lệch nhau thì không crash: chuỗi mới + exe gốc in nguyên "Ghislain…của %s?",
exe mới + chuỗi cũ in câu hỏi không có tên. Trên Switch thật IPS phải nằm ở
`atmosphere/exefs_patches/<thư mục>/<BUILD ID>.ips`, `SYSTEM.cpk` ở
`atmosphere/contents/0100B5800C0E4000/romfs/CONTENTS/`.

Trạng thái 2026-12-17: đã ghi vào `SYSTEM.cpk` và IPS đang cài (bản cũ: `SYSTEM.before-target-conf.cpk`,
`61C457E1….ips.before-target-conf` trong `C:\Otome\reine-vn-font\backup`). Chưa xem trong game: cần
khởi động lại game (database và exe chỉ được đọc lúc game bắt đầu).

## Việc còn lại cùng loại (chưa làm)

So `STORY.cpk` đang cài với bản Anh còn ~520 chuỗi mà mod Việt để tiếng Nhật: 214 nhãn `0x52590`
(tên chương/ghi chú, ví dụ `茜の本音／瑠璃`), 4 nhãn `0x525e0`, 123 tên người nói (`0xe81c`: ユベール,
マダム・エンジュ, 紫貴…), ~270 câu thoại (hầu hết trong 970–972.DAT) và vài tên chương `0x19e0` (`119.DAT`) /
`0xf0c8` (`390/490/590/790/890.DAT`).
