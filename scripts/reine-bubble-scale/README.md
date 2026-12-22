# Hai quả trứng A / B của Reine des Fleurs (mod Việt): chữ tràn khỏi bong bóng chọn

Trên màn chọn có giới hạn thời gian (Ravir), mỗi đáp án nằm trong một quả trứng có huy hiệu A / B.
Bong bóng được vẽ cho tiếng Nhật: 2–4 chữ xếp dọc. Hộp chữ chỉ rộng cỡ một ký tự, nên bộ ngắt dòng
cho **mỗi chữ cái và mỗi dấu cách một hàng**; bước hàng tỉ lệ với `#Scale`. Ảnh chụp trên Switch ở
`#Scale[1.0]`: "Chấp nhận?" cao 10 hàng × ~28 px = 290 px trong quả trứng chứa được ~6 hàng, hai chữ đầu
chui xuống dưới huy hiệu và dấu `?` thò ra dưới đáy.

Mod 2023 đặt `#Scale[0.7]` cho mọi khối chữ nên phần lớn đáp án còn lọt; lần đổi toàn cục sang 1.0
(`reine-font/set_scale.py`, rồi `--strip` bỏ luôn thẻ) làm chúng tràn.

    python bubble_scale.py <STORY.cpk> --check
    python bubble_scale.py <STORY.cpk> --in-place --backup-dir C:/Otome/reine-vn-font/backup
    python bubble_scale.py <STORY.cpk> --check --rows 6.0 --floor 0.5

`#Scale` của từng đáp án = cỡ lớn nhất (bước 0,1) mà `rows / số ký tự` vẫn vừa, kẹp trong [0.5, 1.0],
`rows = 6.4`:

| số ký tự (kể cả dấu cách) | ≤ 6 | 7 | 8 | 9 | 10 | ≥ 11 |
|---|---|---|---|---|---|---|
| `#Scale` | 1.0 (không thẻ) | 0.9 | 0.8 | 0.7 | 0.6 | 0.5 |

Tool chỉ ghi lại 3 chữ số của thẻ, hoặc đặt thẻ lại vào đầu khối nếu `set_scale.py --strip` đã cắt nó
(11 byte bị cắt luôn nằm lại cuối khối dưới dạng NUL, nên thẻ luôn vừa). Độ dài khối không đổi, không
offset nào dời; dùng được khi Ryujinx đang giữ file. Chạy lại thì không đổi gì.

Phạm vi: lệnh chọn `0x17e48` có 4 tham số (khoá 1/2, chữ, cờ, nhãn `sureN`): 278 lệnh gọi trong 49
script. Không đụng: `0x17e98` (`282.DAT`, câu trả lời 30–39 ký tự, cửa sổ khác), đáp án dài hơn
`--max-chars` (18; các câu trích dẫn của `969.DAT`), khối có thẻ khác (`#Name[1]`) hay khối dùng chung
với lệnh khác.

## Giới hạn của cách này

Mô hình "một ký tự một hàng" chỉ khớp một tấm ảnh; chưa thử trong game. Ở cỡ nhỏ (≤ 0.5) vài chữ cái
có thể ghép đôi trên một hàng, nên kết quả ngắn hơn dự tính chứ không dài hơn. Mod Anh dùng
`#Scale[0.8]` cho cả 278 đáp án (dài tới 24 ký tự) và vẽ lại `RAVIR_SELECT.tid` không có hai vòng
xoáy ở đáy quả trứng; mod Việt giữ `RAVIR_SELECT.tid` gốc. Nếu 0.5 vẫn quá nhỏ hay vẫn tràn với
đáp án dài (≥ 13 ký tự, ~60 câu) thì cách đúng là rút ngắn câu dịch, hoặc đổi chiều rộng hộp chữ trong
exe (chưa tìm ra nơi đặt `[x19+0x88]` của hộp này).

Trạng thái 2026-12-16: 215 đáp án đã ghi vào `STORY.cpk` đang cài (bản cũ:
`C:\Otome\reine-vn-font\backup\STORY.before-bubble-scale.cpk`). Chưa xem trong game.

## Nguyên nhân thật: chữ dọc (2026-12-17) → `bubble_layout.py`

Ảnh trong game sau khi đã chỉnh `#Scale`: "Gật đầu" ở `#Scale[0.9]` vẫn là G / ậ / t / (cách) / đ / ầ / u,
chữ đầu nằm dưới huy hiệu, chữ cuối thò khỏi đáy. Lý do không phải bề rộng hộp chữ mà là **chế độ viết
dọc**: chữ bong bóng do bộ chữ UI vẽ (template 0x38 byte, `ADV_UI_RAVIR_SELECT_TEXT`), trường +0x24 của
template là chế độ bố cục; 1–2 là chữ ngang, 3–5 là chữ dọc kiểu Nhật (hàm xuống dòng `0xc1f80` mở cột
mới bên trái khi chế độ > 2). Hàm tạo chữ bong bóng đặt `mov w8, #5` ở `0x55cf4` (dọc, căn giữa); loại
bong bóng còn lại dùng sẵn `#2` (ngang, căn giữa). Mod Anh không sửa code chỗ này.

    python bubble_layout.py <exefs/main> --check
    python bubble_layout.py <exefs/main> --install --backup-dir C:/Otome/reine-vn-font/backup
    python bubble_layout.py <exefs/main> --install --undo      # trả về chữ dọc

Đổi 5 → 2 (4 byte trong `.text`) và ghi lại SHA-256 của `.text` trong header NSO (thiếu bước này game
không chạy, `ResultLoaderInvalidNso`). Đã xem trong game: "Điều tra" / "Cảm kích" nằm ngang một dòng,
giữa quả trứng (chế độ 2 không căn giữa theo chiều dọc nhưng dòng vẫn nằm đúng chỗ).

## Cỡ chữ theo bề rộng một dòng (thay bảng "số ký tự" ở trên)

`bubble_scale.py` giờ đo bề rộng câu bằng độ rộng ký tự của `WINDOW/FONT/advfont.ffu` (đọc từ
`SYSTEM.cpk` nằm cạnh `STORY.cpk`, hoặc `--system`), rồi lấy cỡ lớn nhất mà dòng ≤ `WIDTH` = 386 đơn vị,
kẹp trong [0.4, 1.0]. Số đo từ ảnh trong game (cửa sổ Ryujinx 1774 px cho màn 1280): ở `#Scale[0.8]`
"Cảm kích" (398 đơn vị) rộng 165 px, "Điều tra" (344) rộng 143 px, tức 0,518 px/đơn vị ở 1.0; phần trắng
của quả trứng ngang dòng chữ ~226 px, dùng 200 px.

| bề rộng (đơn vị advfont) | ≤ 386 | ≤ 428 | ≤ 482 | ≤ 551 | ≤ 643 | ≤ 772 | > 772 |
|---|---|---|---|---|---|---|---|
| `#Scale` | 1.0 (không thẻ) | 0.9 | 0.8 | 0.7 | 0.6 | 0.5 | 0.4 |

Phần lớn câu 7–9 chữ cái lên 1.0–0.9. Bảy câu 17–18 chữ cái chỉ vừa ở 0.4 ("Không có sức mạnh",
"Không cần sức mạnh" ×3 mỗi câu trong `325.DAT`, "Từ vương quốc khác" trong `412.DAT`): nên rút ngắn
bản dịch. 2026-12-17 00:10: 199 đáp án ghi lại trong `STORY.cpk` đang cài (bản cũ:
`backup\STORY.before-bubble-width.cpk`), chưa xem trong game.

## Tách nhiều dòng, không chạm hoa văn (2026-12-18)

Engine không tự xuống dòng; nó chỉ ngắt ở ký tự xuống dòng (LF, CR LF, `\n` hay `#n`). `bubble_scale.py`
giờ thay một số dấu cách bằng LF (độ dài khối không đổi) và chọn cỡ chữ lớn nhất sao cho **mọi dòng**
nằm trong phần trắng của quả trứng. Thử trong game ("Điều⏎tra" ở 1.0, "Cảm⏎kích" ở 0.9): khối nhiều dòng
được căn giữa theo chiều dọc quanh hàng y ≈ 389 (px cửa sổ), mỗi dòng cao 115 đơn vị font × cỡ chữ
(60 px ở 1.0), dòng nào cũng căn giữa ngang.

Phần trắng đo theo từng hàng (2 px một mẫu, bảng `FREE` trong mã): dưới huy hiệu A/B (y 274) chỉ ±57 px,
rộng dần tới ±112 px ở y 390–416, rồi **hai hoa văn xoắn** từ y 418 chỉ chừa khe ±55 px, đáy trứng hết
ở y 508. Một dòng phải có nửa bề rộng + 5 px (`--margin`) ≤ phần trắng ở mọi hàng mà dòng chiếm (từ
đỉnh dấu thanh tới chân chữ; g, p, q, y và dấu nặng tính thêm phần dưới chân).

Chọn cách tách: thử mọi cách ngắt ở dấu cách (tối đa `--max-lines` 4 dòng), lấy cỡ lớn nhất; nếu ít dòng
hơn chỉ kém 0,1 thì lấy ít dòng hơn ("Cảm kích" vẫn một dòng ở 0.9 thay vì hai dòng ở 1.0). Kết quả
trên `STORY.cpk` đang cài: 14 câu một dòng, 44 câu hai dòng, 19 câu ba dòng; bảy câu dài nhất từ 0.4
lên 0.8 ("Không / cần sức / mạnh"). Ghi lúc 2026-12-18 18:56, 90 khối, bản cũ:
`backup\STORY.before-bubble-lines.cpk`.

Cài vào `exefs/main` đang dùng lúc 2026-12-17 00:02 (bản cũ: `backup\main.before-bubble-layout`).
Mỗi lần công cụ khác cài lại `main` (vd. `reine-text-step/text_step.py --install`) phải chạy lại
`bubble_layout.py --check`.
