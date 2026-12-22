# Màn chọn người nghe chuyện của Reine des Fleurs (mod Việt, JP ROM): câu hỏi và Help còn tiếng Nhật

Hai chỗ trên các màn chọn ("Bạn muốn nghe chuyện từ ai?") vẫn hiện tiếng Nhật sau khi cài mod Việt:

| chỗ | nằm ở đâu | trước | sau |
|---|---|---|---|
| câu hỏi trên thanh đen | `STORY.cpk`, tham số duy nhất của lệnh gọi hàm `0x15474` (`0x154c4` trong `119.DAT`): 54 lệnh gọi, 9 câu | `誰の話を聞きに行きますか` | `Bạn muốn nghe chuyện từ ai?` |
| cửa sổ Help | `SYSTEM.cpk`: `DATABASE/strKeyHelp.gstr` (3 record, 2 chuỗi) và `GLOBAL/COMMON.tid` (tiêu đề, nút B) | `✉Chạm vào biểu tượng` / `Lựa chọn nhân vật・Quyết định`, `Help`, `Close Help Window` | dịch lại toàn bộ, xem [Cửa sổ Help](#cửa-sổ-help-dịch-lại-phong-thư-đứng-sau-biểu-tượng) |

Câu hỏi **không** nằm trong texture: `COLLECT_BG02.tid` (nền của màn có 5 chân dung) chỉ có chữ
"Trợ giúp"; câu hỏi do script vẽ lên thanh đen. `COLLECT_BG01.tid` có sẵn câu hỏi tiếng Việt vẽ
chết nhưng màn này không dùng nó. Bản fan TL tiếng Anh trỏ lại lệnh gọi sang chuỗi tiếng Anh
(`Who should I go ask?`), mod Việt thì để nguyên khối tiếng Nhật.

    python question_text.py <STORY.cpk> --check
    python question_text.py <STORY.cpk> --in-place --backup-dir C:/Otome/reine-vn-font/backup

* `question_text.py` ghi đè đúng khối chữ tiếng Nhật tại chỗ, đệm NUL đến độ dài cũ của khối, nên
  không con trỏ STCM2L và không offset CPK nào dời. Chữ có dấu dùng code point "giả" của mod
  (`reine-font/vn_alias.py`); Ê/Ô không có ô trong font nên bị từ chối. Câu dài hơn khối là lỗi,
  không bị cắt ngầm. Khối tiếng Nhật chứa 28–44 byte, các câu Việt dùng 21–37 byte.
* Độ rộng (đơn vị font, bảng `advfont.ffu` đang cài): câu dài nhất 1373, trong khi câu Nhật dài nhất
  là 1330 / 1386, nên không cần thẻ `#Scale` (câu Nhật cũng không có). Thanh đen rộng ~1500.
* Dùng được khi Ryujinx đang giữ file (kích thước không đổi). Chạy lại thì không đổi gì.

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
`C:\Otome\reine-vn-font\backup\STORY.before-question-text.cpk`). Chưa xem trong game.

## Cửa sổ Help: dịch lại, phong thư đứng sau "biểu tượng"

Cửa sổ Help của các màn chọn (nút ▼) có chữ ở hai nơi:

| chỗ | nằm ở đâu | mod / bản Anh | bây giờ |
|---|---|---|---|
| tiêu đề | `GLOBAL/COMMON.tid`, vẽ chết (bản JP `【ヘルプ】`) | `Help` | `Trợ giúp` |
| nội dung màn chọn nhân vật | `strKeyHelp.gstr`, `HELP_TARGET_SELECT` | `✉Chạm vào biểu tượng` / `Lựa chọn nhân vật, quyết định` | `Chạm vào biểu tượng ✉` / `để chọn và xác nhận nhân vật` |
| nội dung màn chọn chuyện | `HELP_COLLECT_SELECT` = `HELP_STANDBY_SELECT` (chung 1 chuỗi) | `Chạm vào biểu tượng để chọn,` / `Chọn và kéo lên để quyết định` | `Chạm vào biểu tượng để chọn,` / `rồi vuốt lên để xác nhận` |
| hàng phím | cuối mỗi chuỗi trên | `✥Chọn Ⓐ Quyết định` | `✥Chọn Ⓐ Xác nhận` |
| nút đóng | `GLOBAL/COMMON.tid`, vẽ chết (bản JP `ヘルプウィンドウを閉じる`) | `Close Help Window` | `Đóng cửa sổ trợ giúp` |

`#Icon[12]` là phong thư. Mod để nó đầu dòng theo trật tự tiếng Nhật (`✉をタッチして`), nên câu đọc thành
"✉ Chạm vào biểu tượng". Tiếng Việt đặt hình sau danh từ chỉ nó, như bản Anh `Tap the ✉ icon`;
`#Icon[n]` vẽ được ở bất cứ đâu trong dòng (hàng phím vốn đã có icon giữa dòng). Nút A đổi
"Quyết định" (dịch từng chữ 決定) thành "Xác nhận"; các màn khác đổi theo bằng `confirm_text.py`
(mục dưới).

    python help_text.py <SYSTEM.cpk> --check
    python help_text.py <SYSTEM.cpk> --in-place --backup-dir C:/Otome/reine-vn-font/backup
    python help_art.py  <SYSTEM.cpk> --check --png preview.png
    python help_art.py  <SYSTEM.cpk> --in-place --backup-dir C:/Otome/reine-vn-font/backup

* `help_text.py` ghi đè chuỗi tại chỗ, đệm NUL tới chuỗi kế tiếp mà một ô trỏ vào (ô 114 và 122 byte,
  câu mới 109 và 107 byte, chữ có dấu theo code point giả như `question_text.py`), nên pool, offset
  và CPK giữ nguyên. Trước khi ghi nó kiểm `gbnl.GBNL.build()` tái tạo file bit-for-bit, và từ chối
  nếu chuỗi dùng chung với record khác. Độ rộng (đơn vị font, `advfont.ffu` đang cài): dòng dài nhất
  1274, dòng cũ dài nhất 1284 (vừa khung); dòng có phong thư 918 + hình.
* `help_art.py` vẽ lại hai hình chữ nhật của `COMMON.tid` (896×1024 DXT5, lưu không nén):
  * tiêu đề: Newsreader 24pt SemiBold giữa thanh đen, chữ hoa cao 33 px như `H` của bản Anh; thanh đen
    dựng lại từ hàng 653. Cần thư mục font Newsreader (`--font-dir`, mặc định `D:/VE/Font/Newsreader/static`).
  * nút B: vẽ bằng chính glyph của `WINDOW/FONT/advfont.ffu` trong cùng `SYSTEM.cpk` (lõi trắng, viền
    đen), nên trông như hàng "✥Chọn Ⓐ Xác nhận" mà engine vẽ ngay trên. Số đo lấy từ ảnh chụp game
    (khung 1080p rộng 1816 px trong ảnh 2000 px): chữ của cửa sổ này vẽ 0,516 px màn hình mỗi pixel glyph,
    bước chữ = advance + 0,5 (khớp 4 dòng, sai lệch trung bình dưới 10 mức xám), bút bắt đầu 6 px sau mép
    icon, tâm icon ngang hàng 58 của ô glyph 115 hàng. Ảnh vẽ 1:1 ở 1080p nên trong texture là tỉ lệ
    0,5455 và khe 6,3 px.
  * cụm icon B + chữ (~554 px) được căn giữa cửa sổ, tại x=321,5 của sprite: cụm chữ Nhật gốc (icon x=29
    tới hết chữ x=615) cũng căn ở đó. Cụm mới nằm ở x 45..598, trong khoảng 29..615 mà hình Nhật chứng
    minh sprite hiển thị được. Icon B được dời bằng cách chép nguyên 17×18 khối DXT5 (bước 4 px), không
    mã hoá lại; công cụ tìm icon ở bất cứ đâu nên chạy lại cho đúng kết quả cũ.
  * chỉ các khối 4×4 của hai hình được mã hoá lại (Pillow ≥ 11.2 ghi được DXT5).
* `COMMON.tid` và `strKeyHelp.gstr` được nạp lúc game khởi động: cần khởi động lại game để thấy.

## "Quyết định" → "Xác nhận" ở các màn khác (`confirm_text.py`)

Mod dịch 決定 từng chữ thành "Quyết định". Dùng làm nhãn nút hay câu hỏi xác nhận thì tiếng Việt nói
"Xác nhận" (bản Anh: `Confirm` / `Are you sure?`). Đã tìm trong mọi database của `SYSTEM.cpk` (cả code
point giả lẫn Unicode thật):

| database | record | trước | sau |
|---|---|---|---|
| `strKeyHelp.gstr` | `HELP_OK` (nhãn nút A trên thanh phím) | Quyết định | Xác nhận |
| `strSystem.gstr` | `IDS_ENTER` | Quyết định | Xác nhận |
| `strNameEntry.gstr` | `IDS_NAME_CHECK` | Quyết định dùng tên này? | Xác nhận dùng tên này? |
| `strOption.gstr` | `IDS_OPTION_RET_HELP` | Quyết định thay đổi cài đặt rồi trở về | Xác nhận thay đổi cài đặt rồi trở về |
| `strGame.gstr` | `IDS_GAME_ADV_SELECT_COLLECT_CONF` = `_STANDBY_CONF` (chung 1 chuỗi) | Quyết định chọn? | Xác nhận lựa chọn? |

Giữ nguyên: "quyết định" (danh từ, một quyết định) trong `dbAdvRavirCondition.gbin` và 262 chỗ trong lời thoại
của `STORY.cpk`; `exefs/main` không có chữ này. Chữ vẽ chết trong texture thì không tìm được bằng cách
này: nếu còn thấy "Quyết định" trên một hình nào trong game thì đó là texture.

    python confirm_text.py <SYSTEM.cpk> --check
    python confirm_text.py <SYSTEM.cpk> --in-place --backup-dir C:/Otome/reine-vn-font/backup

* Chuỗi vừa ô thì ghi đè tại chỗ, đệm NUL. "Xác nhận lựa chọn?" dài hơn ô của "Quyết định chọn?" 1 byte,
  nên `strGame.gstr` được dựng lại bằng `gbnl.build()` và ghi vào phần đệm 0 sau entry (như
  `target_conf.py`), sửa 2 ô `FileSize`/`ExtractSize` của TOC. `SYSTEM.cpk` giữ kích thước và mọi offset
  khác. Trước khi ghi, cả file đã vá được so byte-by-byte với `CPK.repack()` cùng các entry; chỉ các
  trang 4 KiB khác nhau được ghi, mỗi trang được kiểm lại so với lúc đọc.
* Độ rộng (đơn vị font): "Xác nhận" 392 (cũ 479), "Xác nhận lựa chọn?" 816 (cũ 749, vẫn ngắn hơn
  nhiều "Bắt đầu câu chuyện của …?" trong cùng loại hộp Có/Không), hai câu còn lại ngắn đi 87.
* Chạy lại sau mọi công cụ dựng lại các database này từ bản cũ (ví dụ `option_text.py` với
  `strOption.gstr`). Database được nạp lúc game khởi động.

Trạng thái 2026-12-18: đã ghi vào `SYSTEM.cpk` đang cài (bản cũ:
`C:\Otome\reine-vn-font\backup\SYSTEM.before-confirm-text.cpk`). Chưa xem trong game.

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
