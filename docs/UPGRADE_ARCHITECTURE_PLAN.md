# KẾ HOẠCH KIẾN TRÚC NÂNG CẤP KỸ THUẬT — IZUMI BOOK

**Ngày lập:** 2026-12-15  
**Phạm vi:** Tài liệu thiết kế kiến trúc cho 3 trụ cột nâng cấp `IZUMI_BOOK` trên cơ sở engine `src/izumi_book/` hiện tại, phục vụ lộ trình **Wave 1 – Wave 4** trong [`docs/ROADMAP.md`](./ROADMAP.md).  
**Trạng thái:** Bản thiết kế đã khóa phạm vi (không thay đổi mã nguồn `src/`, `schemas/`, `tests/` trong đợt này).

---

## 1. Tổng quan Kiến trúc 3 Trụ cột

Hệ thống `IZUMI_BOOK` hiện vận hành trên Python `>=3.10` (`python-docx>=1.1.0`, `jsonschema>=4.20.0`, `Pillow>=10.0.0`, `PyYAML>=6.0.0`) với các module lõi trong `src/izumi_book/`: `builder.py`, `kanji.py`, `postprocess.py`, `qc.py`, `contracts.py`, `n3_spec.py`, `syllabus.py`, `cli.py`, `compat.py`, `config.py`.

Để xử lý triệt để các nút thắt ở Wave 1–4 (số hóa Cuốn 2–8, sửa lỗi định dạng Cuốn 9–12, dựng `n3_builder.py` 9 mục cho Wave 3, và xuất bản đa nền tảng PDF in ấn / QES Moodle H5P ở Wave 4), kiến trúc nâng cấp được chia làm 3 trụ cột liên kết qua **Canonical Lesson Contract v1** (`schemas/lesson_contract.v1.schema.json`):

```
[Lesson JSON / Contract v1]
   ├──► Trụ cột 1: DOCX + <w:ruby> XML (lxml + SudachiPy/fugashi + 780-Kanji filter)
   ├──► Trụ cột 2: QC 14 điểm tự động (OOXML ET pre-flight + JLREQ + PyMuPDF/OpenCV + pdfplumber)
   └──► Trụ cột 3: Đa nền tảng (Pydantic v2 + H5P Moodle + JSON -> Typst .typ PDF tĩnh cục bộ)
```

---

## 2. Trụ cột 1 — Nâng cấp DOCX & Xử lý Furigana (`<w:ruby>`)

### 2.1. Hiện trạng & Nút thắt
- `src/izumi_book/qc.py` (`audit_docx`) đã kiểm tra số lượng thẻ `<w:ruby>` (cảnh báo nếu bằng 0) và bắt chuỗi thô `漢字{かな}` còn sót; tầng dựng DOCX đã có helper `_ruby_run` trong `builder.py` sinh `<w:r><w:ruby>...`, nhưng **chưa có** bộ gán furigana tự động kèm bộ lọc cấp độ Kanji cho toàn pipeline.
- `ROADMAP.md` ghi nhận Cuốn 9 còn thiếu một số furigana và Cuốn 10–12 gặp lỗi định dạng lề bảng (`cell_margins` truyền `float` thay vì đơn vị nguyên `dxa` gây `0 dxa` trong `tcMar`).

### 2.2. Giải pháp Kiến trúc
1. **Sinh `<w:ruby>` chuẩn OOXML bằng `lxml`:**
   - Theo đặc tả `DocumentFormat.OpenXml.Wordprocessing` (`w:ruby`, `w:rubyPr`, `w:rt`, `w:rubyBase`) và mẫu chuẩn `<w:r><w:ruby><w:rubyPr>...<w:rt>...<w:rubyBase>`, đóng gói hàm helper tạo run `<w:ruby>` dùng chung cho cả `builder.py`, `kanji.py` và bộ dựng N3 (`n3_builder.py` tương lai).
   - Hỗ trợ phân biệt **Mono ruby** (1 Kanji – 1 đọc), **Group ruby** (cụm từ ghép / từ ngoại lai) và **Jukugo ruby** theo chuẩn W3C JLREQ để tránh kéo giãn khoảng cách dòng bất thường trong Word/LibreOffice.
2. **Tự động gắn furigana có kiểm soát (`SudachiPy` / `fugashi` + `UniDic`):**
   - Kết hợp tokenizer tiếng Nhật (`SudachiPy` hoặc `fugashi` + `UniDic`) với **bộ lọc danh sách 780 chữ Hán cốt lõi** của `IZUMI_BOOK` (học theo mô hình cờ `-k` lọc theo cấp độ JLPT của `furigana-generator`): chữ nào đã học ở bài trước hoặc dưới ngưỡng cấp độ hiện tại có thể tắt/bật furigana có chủ đích theo từng Wave.
   - Bổ sung từ điển ghi đè cục bộ **`user_dict.csv`** (theo mô hình `auto-jrubby`) để khóa cứng cách đọc đặc thù của giáo trình (tên riêng nhân vật Izumi/Hana/Fumi, thuật ngữ ngữ pháp, ngoại lệ *okurigana*), tránh lỗi đoán sai của bộ phân tích hình thái học.
3. **Sửa triệt để lỗi `tcMar` (`0 dxa`):**
   - Chuẩn hóa helper ép kiểu nguyên `int` (đơn vị `dxa` / `twips`, `1 pt = 20 dxa`) tại `builder.py` (`cell_margins`) và `postprocess.py` trước khi ghi `w:tcMar`, ngăn chặn hoàn toàn lỗi truyền `float` cm ở Cuốn 10–12.

---

## 3. Trụ cột 2 — Hệ thống QC 14 Điểm Tự động & Kiểm chứng Hình ảnh

### 3.1. Hiện trạng & Nút thắt
- `src/izumi_book/qc.py` (`audit_docx`) hiện kiểm tra tốt cấu trúc cơ bản (`word/fontTable.xml` với `UD Digi Kyokasho NP`, `evenAndOddHeaders`, `w:cantSplit`, `ThumbTab` `#C8102E`, footer `IZUMI BOOK`, `BANNED_LINGUISTIC_TERMS`, `0 dxa tcMar`), nhưng chưa kiểm tra được luật xuống dòng tiếng Nhật (*Kinsoku*), tính nhất quán chính tả (*hyoukiyure*), và chưa có lớp kiểm chứng PDF sau khi render.

### 3.2. Giải pháp Kiến trúc 3 Tầng (Zero-Dependency → Ngôn ngữ → Thị giác)
1. **Tầng 1 — OOXML Pre-flight siêu tốc (`zipfile` + `xml.etree.ElementTree`):**
   - Tách thành lớp kiểm tra nhanh không phụ thuộc `python-docx` khi chạy batch trên 21 cuốn: mở trực tiếp `.docx` như file ZIP để quét `word/document.xml`, `word/settings.xml`, `word/fontTable.xml` trong vài mili-giây.
   - Khẳng định sự hiện diện của thẻ `w:kinsoku` trong `word/settings.xml` và rà soát các ký tự cấm đầu/cuối dòng theo **W3C JLREQ** (`cl-01` dấu mở ngoặc cấm cuối dòng, `cl-02` dấu đóng ngoặc/ngắt câu cấm đầu dòng, `cl-03..cl-11`).
2. **Tầng 2 — Kiểm tra Ngôn ngữ & Biến thể Chính tả (*Hyoukiyure*):**
   - Dùng bộ tách từ (`fugashi` + `UniDic`) kết hợp bảng chuẩn hóa để phát hiện *hyoukiyure* (cùng 1 từ nhưng lúc viết Kanji lúc viết Kana không nhất quán trong cùng bài hoặc giữa các bài cùng Wave).
   - Bổ sung kiểm tra cho `kanji.py`: hiện `_validate_kanji_tuples` chỉ kiểm tuple 3 phần tử và chữ đọc không chứa Latin/khoảng trắng, hằng `KANJI_PER_LESSON = 5` chưa được nối vào luồng kiểm — sẽ bổ sung kiểm đếm đúng 5 thẻ Kanji/bài để tự động chặn lỗi thiếu thẻ ở Cuốn 11–12.
3. **Tầng 3 — Kiểm chứng PDF Sau Render (`pdfplumber` + `PyMuPDF` + `OpenCV`):**
   - **Kiểm tra hình học (`pdfplumber`):** Đo bounding-box của khung bài tập, bảng 2 cột tự đánh giá, và 6 ô viết chữ (`WRITE_BOXES = 6`) trên trang PDF xuất ra để phát hiện tràn lề, rớt trang mồ côi, hoặc chữ đè khung trước khi đi in.
   - **Visual Regression Diff (`PyMuPDF` + `OpenCV`):** Render từng trang PDF ra ảnh raster khi chạy QC cục bộ, so sánh sai khác pixel với bản chuẩn (*golden snapshot*) và xuất báo cáo HTML trực quan chỉ ra đúng vùng thay đổi (phục vụ kiểm tra hồi quy khi sửa Cuốn 9–12 và dựng Cuốn 13–21).

---

## 4. Trụ cột 3 — Hợp đồng Đa nền tảng & Pipeline Typst (PDF Tĩnh Cục bộ)

### 4.1. Hiện trạng & Nút thắt
- `src/izumi_book/contracts.py` hiện xác thực `schemas/lesson_contract.v1.schema.json` qua `jsonschema` và xuất `studio_manifest.json` (`ALLOWED_AUDIO_ENGINE = "aivis"`) cùng `qbank_chapter_scope.json`.
- Tuy nhiên, hệ sinh thái đang cần: (a) model Python có kiểu tĩnh (type-safe) sinh trực tiếp từ JSON Schema để chia sẻ cho QES Moodle / `IZUMI_TALK_RUST`; (b) đóng gói chuẩn H5P cho Moodle 5.0; (c) cơ chế xuất PDF bản in sắc nét, tốc độ cao ở Wave 4 mà không phụ thuộc thủ công vào Microsoft Word.

### 4.2. Giải pháp Kiến trúc
1. **Single Source of Truth cho Hợp đồng (`json-schema-to-pydantic`):**
   - Giữ `schemas/lesson_contract.v1.schema.json` làm chuẩn gốc duy nhất; dùng `json-schema-to-pydantic` sinh tự động các lớp Pydantic v2 phục vụ kiểm tra kiểu tĩnh ở tầng exporter (`contracts.py`), đảm bảo đồng bộ trường dữ liệu giữa `IZUMI_BOOK`, `IZUMI_STUDIO_RUST`, `demix`/`QBank` và `IZUMI_TALK_RUST`.
   - Bắt buộc gắn thuộc tính ngôn ngữ `lang="ja"` cho mọi khối tiếng Nhật xuất ra Web/HTML/LMS và khóa font chuẩn JIS2004 (tránh lỗi hiển thị biến thể chữ Hán kiểu Trung Quốc — *Han unification* — trên trình duyệt).
2. **Đóng gói Tương tác QES Moodle (`h5p.json`):**
   - Bổ sung exporter tạo gói H5P hợp lệ với đủ 5 trường bắt buộc của `h5p.json` (`title`, `mainLibrary`, `language`, `embedTypes`, `preloadedDependencies`) từ dữ liệu từ vựng/Kanji/bài tập trong `lesson_contract.v1`.
   - Đối với tài liệu HTML tĩnh nhúng LMS (Coursework-as-Code), áp dụng quy trình inline CSS (mô hình `Pandoc` + `Juice`) để Moodle không làm vỡ định dạng `<ruby>`.
3. **Pipeline Xuất PDF Bản in Cục bộ (`JSON -> .typ` với Typst `0.15.1`):**
   - Thiết kế nhánh xuất bản song song ở Wave 4: biên dịch trực tiếp từ Lesson JSON sang file `.typ` và render PDF qua `typst-py` / Typst CLI (`0.15.1`).
   - Áp dụng cơ chế *facing pages* (trang chẵn/lẻ đối xứng lề gáy cho sách in), kết hợp gói Typst hỗ trợ furigana/glossing (`auto-jrubby` WASM + Lindera + `user_dict.csv`, `ruby-typ`, hoặc `leipzig-glossing` tùy loại trang; riêng `Andrew15-5/rubby` đã xác minh qua GitHub API: repo public, giấy phép AGPL-3.0-only).

---

## 5. Bảng Ánh xạ Module Thật & Lộ trình Wave 1–4

| Hạng mục Nâng cấp | Module / Thư mục Tác động (`IZUMI_BOOK`) | Wave | Mục tiêu Giải quyết |
| :--- | :--- | :--- | :--- |
| Chuẩn hóa `<w:ruby>` XML (`lxml`) + `user_dict.csv` | `src/izumi_book/builder.py`, `kanji.py`, `postprocess.py` | **Wave 1–2** | Số hóa Cuốn 2–8; sửa triệt để Cuốn 9 thiếu furigana |
| Sửa lỗi `tcMar` (`0 dxa` float) & thiếu 5 thẻ Kanji | `src/izumi_book/postprocess.py`, `kanji.py`, `qc.py`, `tests/` | **Wave 2** | Dứt điểm lỗi Cuốn 10–12, đạt `0` warnings `izumi-book qc` |
| Bộ lọc 780-Kanji JLPT & kiểm tra *hyoukiyure* | `src/izumi_book/syllabus.py`, `qc.py`, `n3_spec.py` | **Wave 2–3** | Phục vụ `n3_builder.py` (9 mục N3, `使い分け`, dấu `★`) |
| OOXML pre-flight (`zipfile`/`ET`) + W3C JLREQ *Kinsoku* | `src/izumi_book/qc.py`, `cli.py`, `tests/` | **Wave 2–3** | Tăng tốc QC hàng loạt 21 cuốn (168 bài) |
| Kiểm chứng PDF (`pdfplumber`, `PyMuPDF` + `OpenCV`) | Công cụ QC cục bộ mới, nằm ngoài `src/izumi_book/` (giấy phép AGPL — xem mục 6), tiêu thụ kết quả từ Trụ cột 2 mục 3.2 Tầng 3 | **Wave 3–4** | Chống tràn khung, kiểm tra hồi quy thị giác trước khi in |
| `json-schema-to-pydantic` & Exporter `h5p.json` + `lang="ja"` | `schemas/lesson_contract.v1.schema.json`, `src/izumi_book/contracts.py` | **Wave 4** | Đồng bộ QES Moodle 5.0, `demix`, `IZUMI_TALK_RUST` |
| Pipeline `JSON -> .typ` (Typst `0.15.1` + `auto-jrubby`) | Công cụ build PDF tĩnh cục bộ (Wave 4) | **Wave 4** | Xuất PDF bản in chuẩn nhà in, đối xứng lề *facing pages* |

---

## 6. Biên giới Giấy phép (License Boundary) & Nguyên tắc Bảo toàn

Để bảo vệ bản quyền mã nguồn `IZUMI_BOOK` và tuân thủ tuyệt đối quyết định kiến trúc đã khóa:

1. **Chỉ dùng cho công cụ build/QC PDF tĩnh cục bộ:** Các thư viện mang giấy phép **GPL / AGPL** (như `PyMuPDF` AGPL-3.0, hoặc `Andrew15-5/rubby` đã xác minh AGPL-3.0-only qua GitHub API) chỉ được phép chạy như công cụ CLI/script cục bộ phục vụ kiểm tra PDF và dựng bản in tĩnh trên máy tác giả.
2. **Cấm đóng gói thành Web Service / SaaS:** Tuyệt đối không triển khai bất kỳ thành phần GPL/AGPL nào lên máy chủ mạng, API web, hoặc dịch vụ trực tuyến cho người dùng cuối tương tác.
3. **Cấm chép mã nguồn GPL/AGPL vào `src/izumi_book/`:** Không sao chép, nhúng, hoặc chuyển ngữ mã nguồn từ các repo GPL/AGPL (kể cả `LLM-book-generator` GPL-3.0 — chỉ tham khảo kiến trúc ý tưởng) vào thư mục `src/izumi_book/`. Các thành phần nằm trong `src/izumi_book/` chỉ sử dụng thư viện giấy phép tương thích mở (MIT, BSD, Apache-2.0, PSF, CC0).

---

## 7. Danh mục Nguồn Tham khảo Đã Xác minh (2026-12-15)

### Nhóm 1 — DOCX, `<w:ruby>` & Xử lý Tiếng Nhật
- `python-docx` v1.2.0 Documentation: https://python-docx.readthedocs.io/
- Microsoft OpenXML Wordprocessing API (`w:ruby`, `w:kinsoku`, `openxml-3.0.1`): https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing?view=openxml-3.0.1
- Cách tạo Phonetic Guide / Ruby Text trong `python-docx` (`scanny`, StackOverflow): https://stackoverflow.com/questions/56685462/use-python-docx-to-create-phonetic-guide-ruby-text-in-word
- Cấu trúc XML `<w:r><w:ruby><w:rubyPr>...<w:rt>...<w:rubyBase>` (Qiita): https://qiita.com/msattova/items/18ea5d4420369772a5de
- `furigana-generator` (MIT, `SudachiPy` + bộ lọc `-k` JLPT): https://github.com/igorkulman/furigana-generator
- Hướng dẫn tách từ tiếng Nhật & *hyoukiyure* (`fugashi` + `UniDic`): https://www.dampfkraft.com/nlp/how-to-tokenize-japanese.html
- `awesome-japanese-nlp-resources` (CC0-1.0): https://github.com/taishi-i/awesome-japanese-nlp-resources
- `awesome-japanese` (CC0-1.0, `EZFurigana`, `hifumi`): https://github.com/yudataguy/awesome-japanese

### Nhóm 2 — QC 14 Điểm, JLREQ & Kiểm chứng PDF
- W3C Requirements for Japanese Text Layout (JLREQ — *Kinsoku* `cl-01`..`cl-11`, Mono/Group/Jukugo ruby): https://www.w3.org/TR/jlreq/?lang=en
- Kiểm tra OOXML không phụ thuộc thư viện bằng `zipfile`/`ET` (Zenn): https://zenn.dev/adachi_builds/articles/9d0df65dc3c22b
- PDF Visual Diff bằng `PyMuPDF` + `OpenCV` & báo cáo HTML (Qiita): https://qiita.com/ymgc3/items/26f4500528dc008171ab
- `awesome-pdf` (BSD-3-Clause, `pdfplumber`, `pypdfium2`): https://github.com/py-pdf/awesome-pdf
- `awesome-python` (CC BY 4.0): https://github.com/vinta/awesome-python
- Kiểm thử đơn vị cho hàm vẽ đồ họa PDF (StackOverflow): https://stackoverflow.com/questions/4672945/how-to-unit-test-a-python-function-that-draws-pdf-graphics
- Automate the Boring Stuff with Python (tham khảo xử lý file/tự động hóa): https://automatetheboringstuff.com/

### Nhóm 3 — Hợp đồng Dữ liệu, LMS/H5P & Typst
- `json-schema-to-pydantic` (MIT, v0.5.0): https://github.com/richard-gyiko/json-schema-to-pydantic
- Đặc tả `h5p.json` (5 trường bắt buộc): https://h5p.org/documentation/developers/json-file-definitions
- Coursework as Code & LMS inline CSS (`Pandoc` + `Juice`): https://arjankc.com.np/blog/coursework-as-code-ci-cd-guide-educators/
- Hướng dẫn làm sách tương tác với H5P (Pressbooks, CC BY 4.0): https://oer.pressbooks.pub/usingpressbooks/chapter/make-your-book-interactive-with-h5p/
- Phân tích `lang="ja"` & bẫy font JIS2004 / ID bất biến (Reddit `r/LearnJapanese`): https://www.reddit.com/r/LearnJapanese/comments/1tc50vd/kanji_breakdown_and_mnemonics_directly_inside/
- Typst `0.15.1` Tutorial & Page Setup: https://typst.app/docs/tutorial/ và https://typst.app/docs/guides/page-setup/
- `awesome-typst` (CC0-1.0, `typst-py`, `Oicana`, `ruby-typ`): https://github.com/qjcg/awesome-typst
- `auto-jrubby` (Typst WASM + Lindera + `user_dict.csv` + `#show-analysis-table`, Qiita): https://qiita.com/rice8y/items/09788c27c3eff7a09a32
- Typst inline annotation & *facing pages* (`leipzig-glossing`, Typst Forum): https://forum.typst.app/t/inline-annotation-with-transliteration-furigana-grammar-etc/10157
- Kinh nghiệm dùng Typst xuất bản sách (`r/typst`): https://www.reddit.com/r/typst/comments/1mxzqml/typst_for_book_publishing/
- Quarto Books Documentation (tham khảo đối chiếu xuất bản đa định dạng): https://quarto.org/docs/books/
- `chinese-textbook-generator` (MIT, tham khảo mô hình sinh giáo trình): https://github.com/shengdabai/chinese-textbook-generator
- `LLM-book-generator` (GPL-3.0 — **chỉ tham khảo kiến trúc, cấm sao chép mã**): https://github.com/fangfufu/LLM-book-generator
- `Andrew15-5/rubby` (đã xác minh qua GitHub API ngày 2026-12-18: repo public, license AGPL-3.0-only, không archived; nếu dùng chỉ giới hạn ở bước dựng PDF tĩnh cục bộ): https://github.com/Andrew15-5/rubby
