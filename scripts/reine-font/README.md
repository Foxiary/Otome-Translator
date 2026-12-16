# Font Việt cho Reine des Fleurs (JP ROM) – chữ to ngang bản JP

Mod Việt hiện có cho bản JP (`0100B5800C0E4000`) không có chữ Việt trong font: nó đặt từng chữ có
dấu lên một mã "giả" (Hy Lạp/Cyrillic/số tròn) và dùng font cell 75.

**Cỡ chữ trên màn hình do hai thứ, và font chỉ là một nửa.**

1. **Thẻ `#Scale[0.7]` trong script.** `STORY.cpk` của mod mở đầu gần như mọi khối thoại bằng
   `#Scale[0.7]` (90.858 thẻ trong 184 file; script JP không có thẻ nào). Nó ép cả chữ lẫn khoảng
   cách dòng xuống 0,7: đo trên ảnh chụp, hộp thoại có tên Hubert có dòng cách nhau 33 px (khung
   1000 px) ở bản JP, 23,1 px ở bản Việt, và con số 23,1 không đổi dù font là cell 84 hay cell 115.
   Vì vậy font to đến đâu cũng không thể đưa chữ Việt lên cỡ chữ Nhật: phải đổi thẻ này
   (`set_scale.py`, bên dưới).
2. **Cell của font.** Theo mã engine (`setFont` 0x109420, `f(font)` 0x100A50) tỉ lệ vẽ =
   cỡ yêu cầu / cell của font (byte 0x0E − 0x0D của header, bằng byte 0x0A với mọi font ở đây), nên
   cùng một bitmap thì cell càng nhỏ chữ càng to; font cell 75 của mod gốc vẽ to hơn font cell 115
   (khoảng 1,5 lần mỗi pixel bitmap). Chưa tách riêng được tác động này bằng thực nghiệm.

Bài học đã trả giá: đợt đầu mình kết luận "cỡ chữ gắn với pixel bitmap, bản cell 84 nhỏ hơn JP 30%"
từ việc so ảnh JP với ảnh Việt, nhưng ảnh Việt lúc đó mang `#Scale[0.7]` còn ảnh JP thì không, và
sau đó có một ảnh được dùng lại là ảnh cũ. So cỡ chữ chỉ có nghĩa khi cùng loại cửa sổ, cùng thẻ
scale và là ảnh chụp từ bản dựng đang xét.

Font mới dựng trên **font JP gốc** (cell 115, `H` cao 76, byte header 0x09 = 101, đủ kana/
kanji), để header giống hệt font JP và engine vẽ cùng tỉ lệ như chữ Nhật; chữ Latin + 146 chữ Việt
vẽ từ **Newsreader 24pt Medium** (`D:\VE\Font\Newsreader\static\Newsreader_24pt-Medium.ttf`), viền đen 2 px
như font gốc:

    python engines/otomate/tools/ffugen.py --template advfont.ffu --out advfont.ffu \
        --font D:/VE/Font/Newsreader/static/Newsreader_24pt-Medium.ttf --px 90 --cell 115 --stroke 2 --fit-advance
    cp advfont.ffu advfont2.ffu
    python scripts/reine-font/vn_alias.py advfont.ffu advfont2.ffu
    python engines/otomate/tools/cpk.py repack <SYSTEM.cpk của mod> <SYSTEM.cpk mới> <thư mục chứa 2 file .ffu>

`advfont.ffu` (template) lấy từ `SYSTEM.cpk` của bản JP (`cpk.py unpack <cpk> advfont <thư mục>`).
`advfont2` dùng chung file với `advfont` (cùng hình học) để chọn font nào trong Option cũng ra cỡ
chữ giống nhau; font JP gốc của nó chỉ cell 64 nên chữ nhỏ hơn hẳn.

**Cần `--fit-advance`.** Engine chỉ vẽ `advance` cột đầu của bitmap mỗi chữ, nên ink nào nằm quá
advance bị cắt thẳng đứng. Font JP gốc không có chữ Latin nào như vậy (0/52), nhưng Newsreader có
65/219 chữ vượt: ế +6 cột (mất đầu dấu sắc, thấy trong game là dấu sắc bị cụt), ấ ể +4, Ư Ừ Ứ… +6,
ư ứ ừ +3, đ k +2, `f` +12 (móc chữ f). Cũng chính vì thế bản Tinos bị cụt dấu giống hệt. Dòng
`--fit-advance` nới advance cho vừa ink; chi phí khoảng +1% bề rộng câu tiếng Việt, và chữ `f` rộng
hơn nên chữ sau `f` cách xa hơn một chút ("Drifter off after" +8%). Mặc định tắt nên các bản dựng
khác (Virche, CxM…) không đổi.

**Khoảng cách chữ.** Đo trên màn hình thông báo tự động lưu (ảnh chụp 2000 px): vị trí 23 chữ của
dòng đầu khớp bề rộng advance của font với sai số 0,56 px (tỉ lệ 0,5935 px mỗi đơn vị bitmap) và
không có khoảng cách thừa nào do engine thêm vào, nên độ thưa là do chính font. Màn UI vẽ chữ
to gần gấp đôi thoại (0,59 so với khoảng 0,30 px mỗi đơn vị), nên cùng một khe hở trông thưa gấp
đôi ở UI; ở thoại nó bình thường. Các lời gọi `setFont` của màn UI đều chọn font chỉ số 1 (`advfont`), còn thoại dùng font chọn trong
Option (mặc định cũng là `advfont`), nên không chỉnh riêng cho UI được trong file font; việc đó làm ở `exefs/main`
(`scripts/reine-text-step/text_step.py --tighten`, chỉ nhánh vẽ UI).

Khoảng trắng giữa hai lõi chữ trắng (bản dựng ở trên): 8,4 đơn vị = 4,98 px ở UI. Hai cách làm
hẹp lại, cả hai chỉ cắt/đè phần viền đen chứ không đụng pixel sáng của chữ:

- `ffugen --tracking -4 --clip-outline 2` (trong font, ảnh hưởng cả thoại): 5,7 đơn vị = 3,39 px
  (hẹp hơn 32%). `--tracking` âm đơn thuần chỉ xuống 7,6 vì `--fit-advance` chặn advance không nhỏ hơn
  hộp ink; `--clip-outline N` cho advance dừng N cột ngắn hơn hộp ink nên engine cắt phần viền đen
  bên phải (viền đặc dày 2 cột nên N=2 là tối đa; 229 chữ Latin/Việt: 0 chữ bị cắt pixel sáng, 196
  chữ bị cắt viền). Mặc định tắt; đã thử cài 2026-12-16 nhưng gỡ vì người dùng chỉ muốn UI hẹp.
- `text_step.py --tighten N` (chỉ UI): N=2,5 cho 5,9 đơn vị ≈ 3,5 px, giống hệt cách trên nên nhìn không khác
  (đo trên ảnh Option: dòng 515 px so với 520 px). Đang dùng N=5 (3,4 đơn vị hở ≈ 2 px trước khi trừ
  độ mỏng của nét khi engine thu nhỏ). Engine vẽ nét mảnh nhạt hơn bản dựng thử, nên cùng khoảng
  cách trông thưa hơn trong game; ảnh dựng thử so các mức nằm ở scratchpad `mock_tighten.png`.

Ở cả hai cách chữ `f` vẫn để hở sau nó ("def ault"): móc `f` là ink sáng nhô ra phải, engine chỉ vẽ
`advance` cột nên advance của `f` phải bao hết móc (+12 đơn vị). Muốn bỏ khe này phải vẽ lại `f`.

Đã thử `--mark-lift 10` (nâng dấu trên để tách dấu sắc khỏi dấu mũ, khe 3-5 → 13-17 hàng) nhưng
không phải nguyên nhân dấu bị cắt và người dùng yêu cầu bỏ, nên công thức không dùng nó. Không có
nó, khe giữa hai dấu ở `--px 90` là 3-5 hàng bitmap (~1 px trên màn hình).

Kết quả đo (bitmap): `H` cao 65 (JP 76), `x` cao 44 (JP 55), `g` xuống tới hàng 113 (cell 115). Newsreader
cần nhiều chỗ trên đầu hơn Tinos (dấu hỏi chồng trên mũ): ở px 90 chỉ Ẳ Ẩ Ể Ổ chạm hàng 0 (đỉnh dấu cắt
tối đa một hai hàng), còn lại nằm trọn. Muốn to hơn thì tăng `--px` nhưng cắt thêm: px 92 → 16 chữ hoa
chạm hàng 0, px 94 → 20. Tinos Regular `--px 98` cho `H` 68, `x` 49 và không cắt chữ nào (bản `SYSTEM.tinos.cpk`).

Độ rộng dòng (font Newsreader px 90, tổng advance): dòng Việt trung vị 989, p90 2138, p99 2553,
lớn nhất 3765; dòng JP trong script gốc trung vị 996, p99,9 2278, lớn nhất 2515. So với bố cục của
dịch giả (font mod gốc, thẻ 0.7), font này ở thẻ `1.0` rộng hơn trung bình 7% (p99: 12%); thẻ
`0.93` cho đúng bề rộng cũ. Với thẻ `1.0`, 6,3% dòng rộng hơn p99,9 của JP (cửa sổ hẹp nhất là hộp
thoại; cửa sổ độc thoại rộng hơn nên số tràn thật ít hơn); thẻ `0.9` còn 1,2%.

`vn_alias.py` cho 132 ký tự giả của mod cũ (Α=à, Κ=ậ, ⑰=đ, ⑱=Đ …, thứ tự đọc thẳng từ glyph của
mod, đối chiếu 16 cặp đã biết) trỏ vào glyph thật trong bảng glyph — không copy bitmap, file không
lớn thêm — nên chuỗi UI của mod hiện có (`strOption.gstr`…) vẫn ra đúng chữ, còn text mới có thể
dùng thẳng mã Unicode thật. Mod cũ không có Ê, Ô hoa ở slot giả nào; hai chữ này chỉ có ở mã thật.

`sysfont.ffu` giữ nguyên.

Mod ENG của bản Trung không tự thêm font: nó dùng `advfont_0926.ffu` của chính bản Trung (cell 84,
`H` cao 51, mọi chữ Latin advance 47, header 0x0E = 29 chứ không bằng 0x0A = 84). Bản dựng đầu tiên
của mình (cell 84, `H` cao 53) khớp hình học đó; đừng nhầm ảnh chụp nó với JP, xem trên.

## set_scale.py – đổi thẻ `#Scale[0.7]`

    python scripts/reine-font/set_scale.py <STORY.cpk của mod> --check
    python scripts/reine-font/set_scale.py <STORY.cpk của mod> --to 1.0 --in-place

Giá trị mới phải đủ ba ký tự (`0.9`, `1.0`, `1.2`) nên file giữ nguyên kích thước và mọi offset
CPK/STCM2L còn đúng; số byte khác biệt đúng bằng 2 mỗi thẻ. `--in-place` ghi đè file đang bị game
giữ mở (không đổi tên được). Công cụ từ chối chạy nếu số thẻ đếm trong file thô khác số thẻ đếm qua
CPK (có mục bị nén). Thẻ `[1.5]`, `[1.3]`, `[0.8]`, `[1.4]` hiếm hoi trong script được giữ nguyên.
Chạy lại sau mỗi lần bản dịch được áp lại, vì công cụ dịch của mod sẽ ghi lại thẻ 0.7.

### `--strip`: bỏ hẳn thẻ `#Scale[1.0]` ở đầu khối chữ

    python scripts/reine-font/set_scale.py <STORY.cpk của mod> --strip --check
    python scripts/reine-font/set_scale.py <STORY.cpk của mod> --strip --in-place

Ô Save/Load in tên người nói của dòng cuối **nguyên văn**, nên `#Scale[1.0]Violette` hiện ra trong ô
(phần dòng thoại thì engine đã gỡ thẻ). Ở 1.0 thẻ chỉ lặp lại cỡ mặc định của engine (script JP
không có thẻ nào ở đầu khối, và đo trên ảnh: 0,7 → 23,1 px một dòng, JP 33 px), nên cắt nó đi cho
cùng hình chữ. Chữ dời trái đè lên thẻ, phần thừa đệm NUL đúng độ dài cũ của khối: kích thước file,
header khối và mọi offset không đổi. Mỗi thẻ cắt phải nằm đầu một khối dữ liệu STCM2L thật (header
`nwords, 1, length = 4·nwords`), khối còn đúng chữ trần + NUL, và script vẫn đi hết như cũ; sai một
chỗ thì không ghi gì. 90.858 thẻ, 184 file. Mười tám thẻ còn lại (`#Scale[1.5]`… của script JP,
đứng sau thẻ khác hoặc giá trị khác 1.0) giữ nguyên. Sau khi cắt, `set_scale.py --to` không còn
thẻ nào để đổi: muốn chữ to/nhỏ khác JP phải thêm thẻ lại.

Trạng thái 2026-12-16: `SYSTEM.cpk` mới ~130 MB (cpk.py ghi file thay thế không nén); từng mục
ngoài hai font đã đối chiếu byte-by-byte với bản đang cài. `STORY.cpk` đã đặt `#Scale[1.0]` (bản
trước khi đổi ở `C:\Otome\reine-vn-font\backup\STORY.before-scale.cpk`). `exefs/main` + `.ips`
dựng với `--tighten 4 --tighten-set 4 --overlap` (các bản trước ở `backup\exefs\`: chỉ text-step, tighten 2,5, tighten 5, tighten 5 + set 5). **Chưa xem trong game**: font
Newsreader px 90 + `--fit-advance`, thẻ 1.0 và `--tighten` mới chỉ được kiểm bằng so sánh byte,
dựng thử và cặp chữ.
