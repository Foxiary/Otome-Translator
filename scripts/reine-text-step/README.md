# Khoảng cách chữ của Reine des Fleurs bản Việt hoá (JP ROM)

Mod Việt hoá của `0100B5800C0E4000` (bản JP, v0) vẽ chữ trên màn Option/UI trong ô cố định: mỗi
chữ có dấu (đa byte) chiếm trọn một `size`, chữ ASCII chiếm một tỉ lệ cố định, nên "Cài đặt" thành
`C à i  đ ặ t` và nhãn "Quyết định" đè lên nút Cancel. Cùng routine với Collar×Malice VI và
Code:Realize CHT; `text_step.py` sửa đúng chỗ đó cho build ID `61C457E1…0000` của Reine.

Cách làm giống `engines/otomate/tools/textstep.py` (Virche), không giống CxM/CR: nhánh "cờ kerning
xóa" của drawer 1 được viết lại thành `bước = size/getSize() × advance` cho mọi chữ, pass xuống
dòng dùng ước lượng tỉ lệ, và text slot save/load bước theo advance của chính chữ. **Không** trừ
12 đơn vị như CxM/CR vì font của mod đóng gói sát khung mực (advance − ink ≈ 2–9). 17 word, mỗi chỗ
đều kiểm tra word cũ; chạy lại trên file đã vá thì không đổi gì, file nửa vá thì từ chối.

    python text_step.py <main gốc> --check
    python text_step.py <main gốc> <main mới>
    python text_step.py <main gốc> --ips <thư mục>        # ra <BUILD ID>.ips
    python text_step.py <main gốc> --ips <thư mục> --install

`<main gốc>` là `exefs/main` của NSP JP v0 (`python engines/otomate/tools/exefs.py extract <nsp> <thư mục>`).
`--install` ghi `main`/`.ips` vào `%APPDATA%\Ryujinx\mods\contents\0100b5800c0e4000\<mod-name>\exefs`
(mặc định `vn-translation`); xoá thư mục đó là gỡ. Chỉ cài khi game đã tắt.

**`--tighten N`** (mặc định 0): trừ N cột bitmap của font khỏi bước của mọi chữ trên màn UI
(nhánh cờ xóa của drawer 1: Option, dòng help, hộp xác nhận, thông báo tự lưu). Thoại truyện đi
đường cờ-bật nên không đổi. Bước ngắn hơn bề rộng glyph thì quad của chữ sau đè lên mép phải
chữ trước; với font có viền đen 2 cột (`ffugen --stroke 2 --fit-advance`) mép đó chỉ là viền, viền
của chữ sau tô lên viền chữ trước, hai chữ sát nhau mà không dính. Kiểm trên toàn bộ 34.596 cặp
chữ Latin + Việt: N=2 không tô đè lên pixel sáng nào; N=3 đã tô đè 1.147 cặp (chủ yếu `A…`),
N=4 là 2.013 cặp (một vài px viền của chữ sau tô lên mép chữ trước, chưa tới mức dính chữ).
N=2,5 cho kết quả giống hệt font dựng `--clip-outline 2` (độ rộng dòng Option lệch 5 px trên 520), nên
người dùng nhìn thấy "y chang"; N=5 là mức bắt đầu thấy rõ (dòng ngắn hơn khoảng 7%). **Đừng dùng cùng font dựng với `--clip-outline`** vì font đó
đã cắt viền rồi, trừ thêm sẽ đè lên nét chữ. Chạy được trên `main` đã vá bằng bất kỳ N nào
(tự nhận ra N cũ và ghi lại), IPS vẫn áp lên `main` gốc.

    python text_step.py <main> <main mới> --tighten 2.5 --ips <thư mục>

**`--tighten-set N`** (mặc định không đụng): cùng việc ấy cho nhánh cờ-BẬT của record builder, là
nhánh mà menu Option và dòng help thật sự đi qua (`--tighten` chỉ sửa nhánh cờ-xóa nên ảnh Option y hệt
qua ba lần thử 2,5 → 5). Ở nhánh này chữ một byte (ASCII) bước `size × advance / [font+0x10]` nhưng
được vẽ rộng `size × advance / getSize()`; với font này hệ số ~101/92, nên "c n h g a m e t" hở thêm
khoảng 3 px (ở cửa sổ 2000 px), chữ có dấu thì đúng. `--tighten-set 0` chỉ sửa chỗ ấy, N > 0 trừ thêm
N cột như `--tighten`.

**`--overlap`** (mặc định tắt): **không có nó thì `--tighten`/`--tighten-set` chỉ làm chữ hẹp lại chứ không làm
chữ sát lại.** Bộ vẽ glyph (`0x106880`) so bề rộng glyph (`scale × advance`) với bước (`[rec+0x38]`): hẹp hơn
bước thì căn giữa trong ô, **rộng hơn thì ép vừa ô** (`fcvtzs w8,s0` ở `0x1068f8`, quad = ô). Nên bước ngắn
đi N cột chỉ co nét chữ ngang ~N/adv, khe giữa các chữ co theo cùng tỉ lệ, mắt thấy "chữ hẹp lại mà kerning
vẫn vậy". Kiểm chứng trên ảnh Option: sau `--tighten-set 5` mọi chữ rộng nét giảm ~10% (25→22, 16→13 px…),
và bản thử `--squeeze` (nhân thêm bước 0,875, đã bỏ) cũng chỉ co chữ thêm 10% nữa. `--overlap` đổi một
lệnh `fcvtzs w8,s0 → w8,s2`: glyph rộng hơn bước giữ nguyên bề rộng của nó và tràn sang ô kế, chữ sau vẽ
đè viền chữ trước đúng như thiết kế của `--tighten`. Drawer 2 (thoại) có bước `scale × (advance + giãn)` ≥ glyph
nên không bao giờ vào nhánh ép, không đổi.

    python text_step.py <main> <main mới> --tighten 4 --tighten-set 4 --overlap --ips <thư mục>

Dựng thử (bitmap font + bảng màu thật trong file, bước `0,52 × (adv − N)`): N = 3 và 4 đẹp và rõ chữ,
N = 5 bắt đầu sát ("Quyết định"). Nhánh cờ-bật là nhánh UI (Option, help); thoại không đổi. Bản cũ ở
`C:\Otome\reine-vn-font\backup\exefs\` (`main.tighten4-set4-squeeze875` là bản `--squeeze`).

Chỗ còn hở kiểu "def ault", "Quyế t", "t h" là hình dạng glyph (móc f, ngang chữ t, dấu của ế phình ra
bên phải thân chữ): font đóng gói advance = hộp mực, mà engine cắt mực ngoài advance, nên chỉ vẽ lại glyph
mới sửa được, bước đều tay không chạm tới.

**`--zero-spacing`** (mặc định tắt): bỏ khoảng cách chữ riêng của từng *đối tượng chữ* (drawer 1).
Đối tượng có `[+0x15c]` (đặt cùng giãn dòng `[+0x160]` qua `0x1094f0`), cộng vào bút sau mỗi chữ
(`0x107840`), và bản sao `[+0x4c]` trong pass xuống dòng (`0x107450`, `0x1074ac`). Ba lệnh `ldr s1,…`
thành `fmov s1,wzr`, đúng ba chỗ CxM-VI vá (CxM `0x17C2D0`, `0x17C32C`, `0x17C720`, xem
`scripts/coderealize-text-spacing/text_spacing.py`). Chỗ đọc thứ tư (`0x108040`) là khoảng sau icon chèn
trong chữ, để nguyên. **Nó không chạm màn thư**: ảnh chụp lại sau khi cài giống hệt từng pixel, vì
màn thư là chữ layout (drawer 2), xem `--invite-spacing`. Màn Option có giá trị 0 nên cũng không đổi;
chưa thấy màn nào cần nó, giữ lại vì vô hại.

**`--invite-spacing N`** (mặc định: để nguyên 16): màn thư mời của các hiệp sĩ (`AdvUiInvite`, chữ
trong `DATABASE/dbAdvInvite.gbin` của SYSTEM.cpk, "Ta cần thu thập đầy đủ thông tin…") là chữ layout
(drawer 2). Nó chép cfg chữ 56 byte từ .rodata `0x24E980` (`0x4b0c0`, rồi `0xc0bf0` dựng chữ): word 3 = 2
(bước = bề rộng glyph + giãn), **word 4 = giãn ngang 16 đơn vị font**, vòng layout cộng vào mỗi chữ
(`0xc26f8 ldr w9,[x21,#0x64]`). Kana cần vậy, chữ Latin thì cách nhau ~15 px ở ảnh 2000 px. Đo trên ảnh
(scale glyph 0,495 px/đơn vị từ chiều cao T và n): phần dư mỗi cặp chữ trung bình 16,4 đơn vị, đúng word
này. Chỉ màn này đọc cfg đó (một lần `adrp/add` tới `0x24E980`). Sửa .rodata nên `main` được tính lại hash
.rodata; IPS ghi word ở `0x24EA90` (địa chỉ + 0x100). Thoại là drawer 2 nhưng cfg khác, không đổi.
Đã xem trong game (2026-12-18): khe chữ như thoại. Đo lại với giãn 0 thì bước = **advance** của glyph
(0,5228 px/đơn vị ở ảnh 2000 px, sai số ≤ 2 px), không phải bề rộng bitmap.

**`--invite-buffer`**: cũng màn thư đó cắt mọi lá thư ở **byte thứ 255**. Trong game dòng ký tên chỉ còn
"Kỵ sĩ p", và chữ "p" kết thúc đúng ở byte 255 của chuỗi. Bản dịch cũ mất hẳn dòng ký tên, vì byte 255
rơi vào giữa các dấu cách toàn khổ. Lý do: `0x4b108` lấy bộ đệm 256 byte trong đối tượng (`x19+0x20`),
`0x4b118` gọi snprintf(bộ đệm, 0x100, "%s", thư), `0x4b124` gọi `0x27000` để thay `#Name[..]` bằng tên
nhân vật chính (bỏ qua tham số kích thước, nới chuỗi tại chỗ), rồi `0xc2df0` chép kết quả vào vùng nhớ
riêng (cấp phát theo strlen, không giới hạn). Thư tiếng Việt dài 256–399 byte (chữ có dấu là mã giả
3 byte), thư JP và EN dưới 240. Đối tượng được cấp phát 0x168 byte ở `0x4ad90` và các trường dừng ở
0x164. Không chỗ nào khác đọc bộ đệm: hàm vẽ `0x4ac50` chỉ dùng +0x10/+0x18/+0x120/+0x124/+0x160.
Tool sửa 4 lệnh:

| địa chỉ   | gốc                 | vá                   |
|-----------|---------------------|----------------------|
| `0x4ad90` | `mov w1,#0x168`     | `mov w1,#0x568` (cấp phát thêm 0x400 byte) |
| `0x4b108` | `add x20,x19,#0x20` | `add x20,x19,#0x168` (bộ đệm ở cuối đối tượng) |
| `0x4b118` | `mov w1,#0x100`     | `mov w1,#0x400` (kích thước snprintf) |
| `0x4b124` | `mov w1,#0x100`     | `mov w1,#0x400` (`0x27000` không dùng) |

Giới hạn còn lại: phần chữ **sau** thẻ `#Name[..]` phải dưới 450 byte, vì `0x27000` chép đuôi vào bộ
đệm stack 0x1c2 byte. Các lá thư đặt tên ở cuối nên đuôi bằng 0.

    python text_step.py <main> <main mới> --tighten 4 --tighten-set 4 --overlap --zero-spacing --invite-spacing 0 --invite-buffer --ips <thư mục> --merge-ips

**`--merge-ips`**: mod chỉ có một file IPS cho mỗi build id, và phiên ô nhập tên
(`scripts/rendfleur-name-entry/name_field.py --merge-into`) ghép các word của nó vào chính file này
(các word đó chỉ có trong IPS, không có trong `main`). Có `--merge-ips` thì bản ghi không chạm site nào
của tool này được giữ lại, bản ghi của tool được thay; bản ghi đè lên một site của mình mà không phải
của mình thì bị từ chối.

Test: `python scripts/test_reine_textstep.py`.

Trạng thái 2026-12-16: kiểm tra tĩnh (từng word, hash SHA256, IPS áp lên .text gốc ra đúng .text
đã vá). **Chưa chạy trong game** — cần mở Option, dòng help, save/load, hộp xác nhận và xem chữ
xuống dòng sớm hơn bao nhiêu (ước lượng dòng dùng advance ASCII lớn nhất nên dư khoảng 20–30%).
Nếu vẫn thấy rộng/hẹp thì chỉnh thêm như CxM (trừ một lượng nhỏ mỗi bước).
