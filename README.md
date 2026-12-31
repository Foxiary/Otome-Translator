# Otome Translator (OTM)

Ứng dụng Electron để Việt hóa game otome trên Switch. Cách vào nhanh nhất: **thả file game** (`.nsp`, `.xci`, thư mục RomFS, thư mục mod hoặc một file lẻ) vào cửa sổ, app tự nhận engine, chuyển sang bộ công cụ đó và điền sẵn đường dẫn vào các ô còn trống. Lần đầu mở app (chưa từng chọn engine), app mở vào màn hình bắt đầu chỉ hỏi file game; ai đã biết engine thì mở mục **Tự chọn engine** ở đó để vào thẳng bộ công cụ. Bước tiếp theo là thư mục dự án: **bắt đầu từ đầu** (app tự giải nén toàn bộ RomFS và ExeFS từ `.nsp`/`.xci` bằng `prod.keys`, hoặc chép thư mục mà Ryujinx đã giải nén qua Extract Data → RomFS), **tiếp tục bản mod có sẵn** (chép bản mod vào `mod/` của dự án mới), hoặc **mở dự án đã có**. Một dự án gồm bộ công cụ của engine, file game gốc (engine Otomate đặt RomFS ở gốc dự án như VE-ES quy ước; engine khác ở `game/romfs/`; ExeFS ở `game/exefs/`) và `mod/romfs/`, `mod/exefs/` chỉ chứa file mod. Sau đó danh sách ba engine nằm ở mục **Chọn thủ công** trên thanh bên trái:

| engine | dành cho | công cụ |
|---|---|---|
| **Otomate** | game Otomate / Idea Factory: container CRI `.cpk`, kịch bản `STCM2L`, cơ sở dữ liệu `.gbin`/`.gstr`, font bitmap `.ffu` | 34, từ [VE-ES](https://github.com/Foxiary/VE-ES) |
| **Unity** | game Unity IL2CPP: bundle và `.assets` (UnityPy), TextAsset JSON, khung chữ và font TextMeshPro (cả font tĩnh), hằng chuỗi IL2CPP, bản vá IPS32 | 22, rút từ [ul-vi-patch](https://github.com/Foxiary/ul-vi-patch) |
| **rrlib** | Matsurika no Kei -kEi- Tenmei Iniden: mục lục RSON `script.memfs`, gói `script.membody`, kịch bản `.tat` (KUV), tag `#P`/`#T`/`#KW` | 14 |

Mỗi engine có workspace, giá trị biểu mẫu và tài liệu riêng; đổi engine không làm mất gì của engine kia. Giao diện cung cấp biểu mẫu, chọn tệp, nhật ký trực tiếp và nút dừng cho từng thao tác dòng lệnh.

Ứng dụng không chứa dữ liệu game, font, bảng dịch hoặc khóa. Khi chọn một thư mục dự án, ứng dụng chép script và tài liệu của engine đang chọn còn thiếu vào đó. Tệp người dùng đã sửa được giữ nguyên.

## Tải về

Bản đóng gói nằm ở [Releases](https://github.com/Foxiary/Otome-Translator/releases).

### Cảnh báo khi cài: cứ chấp nhận

Bản cài **chưa được ký số**, nên Windows và macOS sẽ cảnh báo "không rõ nhà phát hành". Cảnh báo này chỉ có nghĩa là file chưa có chữ ký số. Nó không có nghĩa là hệ điều hành phát hiện ra virus. **Otome Translator không chứa virus hay mã độc.** Toàn bộ mã nguồn công khai trong repo này, và app không gửi dữ liệu của bạn đi đâu (xem [Quyền riêng tư](#quyền-riêng-tư)).

- **Windows (SmartScreen):** bấm **More info** (Thông tin thêm) → **Run anyway** (Vẫn chạy).
- **macOS (Gatekeeper):** mở app một lần cho tới khi bị chặn, rồi vào **System Settings → Privacy & Security** và bấm **Open Anyway**.
- Một số phần mềm diệt virus có thể báo nhầm với file `.exe` mới, chưa ký. Nếu gặp, hãy cho phép file hoặc dùng bản portable.

Muốn tự kiểm chứng thì:

- **Đối chiếu SHA-256** trong ghi chú phát hành với file đã tải. Trên Windows dùng `certutil -hashfile <file> SHA256`.
- **Xem nơi build:** bản cài được build bằng GitHub Actions (`.github/workflows/build.yml`) từ đúng mã nguồn của tag phát hành, và nhật ký build công khai trong tab Actions.

## Chính sách ký số

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

- Người commit và duyệt mã: [Foxiary](https://github.com/Foxiary)
- Người duyệt phát hành (approver): [Foxiary](https://github.com/Foxiary)

Chỉ những bản build trên GitHub Actions từ mã nguồn công khai của repo này mới được gửi đi ký. Trong thời gian chờ SignPath duyệt dự án, bản cài vẫn **chưa được ký số**.

## Quyền riêng tư

Ứng dụng không gửi thông tin nào lên mạng, trừ ba trường hợp sau:

- Khi mở app và mỗi ngày một lần, app hỏi API công khai của GitHub (`api.github.com/repos/Foxiary/VE-ES/commits`) xem commit mới nhất của VE-ES là gì. Yêu cầu này không kèm dữ liệu nào của người dùng.
- Khi người dùng bấm **Install the packages** trong hộp thoại Python, `pip` tải thư viện từ PyPI.
- Khi người dùng bấm **Download Python**, trình duyệt mở `python.org/downloads`.
- Khi người dùng bấm **View changes**, trình duyệt mở trang commit trên GitHub.

Workspace, bảng dịch và dữ liệu game chỉ nằm trên máy người dùng.

## Chạy từ mã nguồn

1. Cài Node.js và Python 3.
2. Clone kèm engine Otomate: `git clone --recurse-submodules=engines/otomate https://github.com/Foxiary/Otome-Translator.git`. Nếu đã clone rồi thì chạy `git submodule update --init engines/otomate`. Hai submodule trong `projects/` không cần để chạy app.
3. Trong thư mục repo, chạy `npm install` rồi `npm start`.
4. Nếu Python chưa chạy được công cụ của engine đang dùng, app tự mở hộp thoại Python. Khi máy chưa có Python, hộp thoại chỉ chỗ tải về rồi kiểm tra lại. Khi thiếu thư viện, bấm **Install the packages** để tạo môi trường riêng và cài thư viện cho mọi engine (Pillow, fontTools, openpyxl, NumPy, UnityPy, pycryptodome, lz4). Bạn cũng có thể chọn một Python đã cài các thư viện này. Hộp thoại mở lại được bằng nhãn trạng thái Python ở góc trên hoặc nút **Python environment**.
5. Chọn thư mục chứa dữ liệu dự án trong **Workspace**. Xem **Source documentation** để biết bố cục và quy trình dịch.

Nếu npm chặn bước cài Electron, chạy `npm approve-scripts electron` và `node node_modules/electron/install.js` một lần.

Đến bản 1.2.1 app có tên **VE-ES Desktop**. Lần đầu mở bản mới, app chép `settings.json` từ thư mục dữ liệu cũ (`%APPDATA%\ve-es-desktop` trên Windows) sang, nên workspace và môi trường Python cũ vẫn dùng được; workspace cũ trở thành workspace của engine Otomate.

## Đóng gói

- macOS: `npm run dist:mac`
- Windows x64: `npm run dist:win -- --x64`
- Linux: `npm run dist:linux`

## Engine

- `engines/otomate/` là submodule của [Foxiary/VE-ES](https://github.com/Foxiary/VE-ES), hiện ở commit `08807f7`.
- `engines/unity/` nằm ngay trong repo này. Xem `engines/unity/README.md`; mỗi công cụ đã được chạy trên dữ liệu UNLOGICAL thật và so với bản Việt hóa đã phát hành (`engines/unity/tools/README.md`).
- `engines/rrlib/` là bộ công cụ cho Matsurika no Kei -kEi- Tenmei Iniden, game có kịch bản dạng `script.memfs` / `script.membody`. Xem `engines/rrlib/README.md`, và `engines/rrlib/CLAUDE.md` cho định dạng file.
- `scripts/trouble-magia/` dựng bản tiếng Anh của Trouble Magia (cũng engine rrlib) bằng một lệnh, chưa nối vào app. Xem `scripts/trouble-magia/README.md`.
- `engines/hunex/` là công cụ dòng lệnh cho game engine HuneX (Hana Awase), chưa nối vào app. Xem `engines/hunex/README.md`.
- `projects/ul-vi-patch/` là submodule của [Foxiary/ul-vi-patch](https://github.com/Foxiary/ul-vi-patch). `projects/CxM-VI/` là submodule của [Foxiary/CxM-VI](https://github.com/Foxiary/CxM-VI). Cả hai không được đóng vào bản cài. Lấy về bằng `git submodule update --init projects/ul-vi-patch projects/CxM-VI`.

Danh mục công cụ của từng engine nằm ở `src/catalog-otomate.js`, `src/catalog-unity.js` và `src/catalog-rrlib.js`; `src/engines.js` khai báo engine, thư mục chép vào workspace, tài liệu và thư viện Python cần có.

Công cụ chạy từ bản chép trong workspace, không chạy từ `engines/`. Mỗi lần mở app hoặc chọn workspace, `src/engine-copy.js` chép file còn thiếu và thay file chưa bị sửa. Một file được coi là chưa bị sửa khi nó giống một bản cũ có trong `src/engine-update*.json`, hoặc giống đúng bản app đã chép vào đó lần trước (ghi trong `engine-copies.json` ở thư mục dữ liệu của app). File người dùng đã sửa thì được giữ. Sau khi sửa file nào mà unity hoặc rrlib chép vào workspace, chạy `node scripts/update-engine-hashes.js` rồi commit cùng; `npm run check` báo lỗi nếu quên.

Phần nhận diện engine nằm ở `src/detect-engine.js`. Nó chỉ đọc tên file và vài byte đầu file. Với `.nsp` và `.xci`, nó chỉ giải mã header NCA và mục lục RomFS bằng `prod.keys` (tìm ở `~/.switch/` và thư mục `system` của Ryujinx, hoặc chọn tay), nên file game 4–6 GB cũng chỉ mất dưới 0,1 giây. XCI đi qua header `HEAD` và hai lớp HFS0 (gốc → `secure`) rồi dùng chung phần đọc NCA. Chưa đọc được `.nsz`, `.xcz`, và file cập nhật tách riêng (cần bản game gốc). Phần giải nén nằm ở `src/game-extract.js`: đọc theo khối 8 MB để cửa sổ không bị treo, có tiến độ, dừng được, kiểm dung lượng trống trước; bản USA của Code: Realize (3,55 GB) giải nén trong khoảng 6 giây. `scripts/test-detect-engine.js` tự dựng một NSP và một XCI mã hoá bằng khoá ngẫu nhiên để kiểm cả đường giải mã lẫn giải nén. Muốn thêm engine mới vào phần nhận diện thì thêm dấu hiệu tên file và byte đầu vào `PATH_RULES` và `magicOf()`.

Để lên bản VE-ES mới:

1. `git -C engines/otomate pull origin master`, rồi chạy `node scripts/update-engine-hashes.js` để ghi hash của mọi bản cũ vào `src/engine-update.json`, và commit cùng con trỏ submodule mới. Workspace nào còn giữ đúng một bản cũ sẽ được chép bản mới khi mở app.
2. Sửa `SOURCE_COMMIT` trong `src/main.js` thành commit đó.

## Thông báo cập nhật

Khi mở ứng dụng và mỗi ngày một lần, ứng dụng so phiên bản của nó với [release mới nhất](https://github.com/Foxiary/Otome-Translator/releases/latest) trên GitHub. Commit mới trong repo không tạo thông báo. Khi release mới có số phiên bản cao hơn, ứng dụng hiển thị thông báo trong cửa sổ và, nếu hệ điều hành hỗ trợ, một thông báo desktop. Nút **Check updates** kiểm tra ngay. Ứng dụng không tự tải hay cài bản mới. Lỗi mạng hoặc giới hạn API không cản trở công việc.

## Cách hoạt động

Mỗi thao tác chạy script Python gốc với danh sách tham số, không qua shell. Các giá trị lặp như `--font` và `--sheet` dùng mỗi dòng một giá trị. Đường dẫn tương đối được tính từ workspace đã chọn. Nhật ký hiển thị đầu ra; **Stop** dừng tiến trình đang chạy.

Với engine Otomate, `build.py` dành riêng cho bố cục dự án Virche Evermore. Các công cụ khác nhận dữ liệu từ game Otomate khác như tài liệu nguồn mô tả; với `ffugen.py`, đổi game chỉ cần đổi `--template`. Biểu mẫu của `translate_glossary.py` ghi rõ các bản dịch mẫu có sẵn trong repo nguồn.

## Giấy phép

MIT — xem [LICENSE](LICENSE).
