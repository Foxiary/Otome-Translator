# Thẻ tên chương của Reine des Fleurs (mod Việt, JP ROM): vẽ lại chữ Nhật bằng tiếng Việt

Khi một chương bắt đầu, game hiện thẻ tên chương: dòng trên `第１部　ギスラン－Ⅰ`, dòng dưới
`東の騎士と、揺るぎない誇り`. Chữ này **không nằm trong script, database hay exe** (mod đã dịch
chuỗi tên chương ở `STORY.cpk` nhưng thẻ vẫn hiện tiếng Nhật). Nó được vẽ sẵn vào texture trong
`GAME.cpk`. Công cụ này vẽ lại **cả 117 hàng** (25 heading + 26 subtitle của phần 1/2/màn giữa, và
33 heading + 33 subtitle của phần 3).

| thứ | nằm ở đâu |
|---|---|
| thẻ chương | `ADV/EFFECT/<n>.CL3` trong `GAME.cpk` (không nén): `23` = prologue, phần 1, phần 2, màn giữa; `26` Leon, `27` Louis, `28` Ghislain, `29` Orpheus, `33` Hubert = phần 3 |
| heading của `23.CL3` | texture nhúng `章タイトル＿共通部分見出し01_2`, DXT5 2048x2033: 20 hàng ở cột trái, 5 hàng ở cột phải (`23.head.L`, `23.head.R`) |
| subtitle của `23.CL3` | `章タイトル_共通部分タイトル01_3` (16 hàng, `23.t01`) và `…タイトル02_3` (10 hàng, `23.t02`), 2048x2033 |
| phần 3 | mỗi CL3 một cặp: `章タイトル＿<tên>個別見出し…` (rộng 1024, 6–7 hàng, `<n>.head`) và `章タイトル_<tên>個別タイトル…` (rộng 1136, 6–7 hàng, `<n>.title`) |
| hàng nào là thẻ nào | các hàng xếp **đúng thứ tự chương** trong mọi texture (kiểm bằng dữ liệu CWD: `CW_OBJECT` heading 23–48, subtitle 50–75; vd. object 27 = `見出し_第１部ギスラン_1回目`, object 54 = `タイトル名_第１部ギスラン_1回目`). Phần 3: Ⅰ, Ⅱ, Ⅲ, 忠誠, 愛情(Ⅰ, Ⅱ), エピローグ (Hubert: Ⅰ, Ⅱ, 服従Ⅰ, 服従Ⅱ, 愛情Ⅰ, 愛情Ⅱ, エピローグ) |
| vị trí trên màn hình | object subtitle có **một khoá duy nhất** (loại 0, thời gian 0): word 7 = x, word 8 = y, đơn vị CWD = 2 px. Tâm mực chữ Nhật nằm ở `2*x + tâm_mực` so với tâm màn hình. Quad đầu của mỗi texture subtitle bị lệch `x0 = -45,5` đơn vị, đó là vì sao hàng đầu trông "lệch" |
| khung hiển thị | mỗi hàng subtitle là quad 560x60 đơn vị = 1122x120 px (u 0,002–0,988), nên chữ mới phải nằm trong x = 3..1121 |

Không có hàng cho: Phần 1 chung II–VIII, Phần 2 chung II–IV, và `第１部共通_1回目` (sprite 24, không có hình
trong atlas): các chương này không hiện thẻ riêng trong texture, nên không có gì để vẽ.

## Cách đặt chữ

* **heading**: tìm không ra quad của heading trong CWD, nên chữ Việt căn giữa theo tâm mực chữ Nhật của hàng
  và **không vượt ra ngoài hộp mực chữ Nhật** (cộng/trừ vài px). Cỡ tối đa 72 px, tự thu nhỏ cho vừa
  (vd. `Phần 3  Leon – Trung thành` 54 px, `幕間` → `Giữa màn` 32 px vì hộp chỉ 150 px).
* **subtitle**: chữ Việt dài hơn nhiều nên được dùng cả bề rộng hàng (căn giữa ở x = 562, cỡ tối đa 50 px)
  và **khoá x của object được dời** `(tâm mực Nhật − 562) / 2` đơn vị, để chữ Việt hiện đúng chỗ chữ Nhật
  từng hiện. Đây là chỗ duy nhất công cụ sửa bảng CWD (4 byte/object, kích thước file không đổi). x gốc của mọi
  object nằm trong `jp_rows.json` nên chạy lại không bị trôi.
* Kiểu chữ đo trên bản Nhật: subtitle chữ trắng viền tối `(50,28,38)` ~8 px + 4 px mờ dần; heading chữ
  gần đen `(16,2,8)` viền trắng ~8 px + 4 px mờ dần. Font Tinos (`D:/VE/Font/Tinos/Tinos-Regular.ttf`, chỉ có
  bản Regular nên thêm 1 px nét bằng `--embolden`; đổi font bằng `--font`), phóng 4x rồi thu về; viền và quầng
  bằng đĩa dilation (chỉ cần numpy + Pillow).

## Dùng

    python chapter_cards.py <GAME.cpk> --check [--png DIR] [--only 23.t01]
    python chapter_cards.py <GAME.cpk> --in-place --backup-dir C:/Otome/reine-vn-font/backup
    python chapter_cards.py <GAME.cpk> --restore C:/Otome/reine-vn-font/backup/GAME.before-chapter-cards.json
    python chapter_cards.py <GAME.cpk> --check --text "26.title#0=Mối tình định mệnh"
    python chapter_cards.py <GAME.cpk> --measure      # chỉ khi cần đo lại jp_rows.json

* Khoá thẻ là `<texture>#<hàng>`: `23.head.L#4` (= `第１部　ギスラン－Ⅰ`), `23.t01#4`, `26.title#0`, `33.head#2`…
  `--only` nhận khoá hoặc tiền tố (`--only 28.` = cả phần 3 của Ghislain). Bảng chữ nằm ở `TEXTS`
  trong `chapter_cards.py` (`|` tách hai nửa của heading).
* `jp_rows.json` là hộp mực của hàng gốc tiếng Nhật (x0, x1, y0, y1), khoá x gốc của từng object subtitle và
  SHA-1 khối gốc (`jp_sha1`). Đo bằng `--measure` trên file còn chữ Nhật (khối đã được công cụ ghi sẽ được
  trả về bản gốc trong bộ nhớ nhờ file sao lưu, nên đo trên file đã vá cũng ra đúng).
* Vẽ lại từ đầu mỗi lần (xoá hình chữ nhật rồi vẽ), nên chạy lại không đổi gì. Trạng thái mỗi hàng: `japanese`
  (còn gốc), `ours` (đã đúng), `redraw` (của công cụ lần trước, đổi chữ/font/cỡ), `unknown` (từ chối, trừ `--force`).
  Hình chữ nhật của các hàng cùng texture không bao giờ dùng chung một dòng khối.
* Bản sao lưu là JSON chứa byte gốc của những khối bị ghi (giữ bản gốc đầu tiên nếu chạy nhiều lần);
  `--restore` ghi lại đúng chỗ cũ. Ghi tại chỗ được khi Ryujinx đang mở file (kích thước không đổi);
  thẻ nạp lúc chương bắt đầu, nên cần vào lại chương để thấy. Luôn vá file đang chạy (các phiên khác cũng sửa
  `GAME.cpk`).
* Encoder DXT5 của Pillow 11.2 làm hỏng heap (crash) với ảnh lớn, nên `encode_dxt5` đưa vào từng dải 4 hàng.
* `--png DIR` xuất từng atlas sau khi vá, trên nền tím, để xem trước.
* Test: `python -I scripts/test_reine_chaptercards.py` (không cần file game).

## Bảng dịch

Heading: `プロローグ－Ⅰ/Ⅱ` → `Mở đầu – I/II`; `第１部／第２部／第３部　<tên>－Ⅰ` → `Phần 1|2|3  <tên> – I`;
`エピローグ` → `Hồi kết`; `第２部` → `Phần 2`; `幕間` → `Giữa màn`; `忠誠` → `Trung thành`;
`愛情` → `Tình yêu`; `服従` → `Phục tùng`. Tên người giữ nguyên chữ Latin (Leon, Louis, Ghislain, Orpheus,
Hubert), "Kỵ sĩ", "hạ giới", "Reine" theo bảng thuật ngữ của nhóm dịch.

Subtitle (tên chương chưa có trong Google Sheet nên tự dịch, tham chiếu bản tiếng Anh trong
`scripts/reine-save-text/save_text.py`): xem `TEXTS` trong `chapter_cards.py`; ví dụ
`東の騎士と、揺るぎない誇り` → `Kỵ sĩ phương Đông và niềm kiêu hãnh không lay chuyển`,
`運命の恋` → `Mối tình định mệnh`, `誓え。愛を、服従を――` → `Hãy thề. Yêu thương, phục tùng...`.
Muốn chữ to hơn thì rút ngắn câu. Dòng nào dài (vd. `23.t01#4`) hạ xuống ~47 px, còn lại 50 px.

## Chưa làm / chưa chắc

* **Chưa xem trong game.** Cần vào lại từng chương để kiểm: vị trí của subtitle (dựa vào khoá x), cỡ chữ
  heading (dựa vào hộp mực chữ Nhật vì chưa tìm được quad của heading).
* Chuỗi tên chương ở `STORY.cpk`/`SYSTEM.cpk` (Save/Load, backlog) là việc khác, xem `reine-save-text`.
