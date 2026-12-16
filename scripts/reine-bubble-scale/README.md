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
