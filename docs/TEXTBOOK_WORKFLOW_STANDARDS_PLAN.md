# KẾ HOẠCH ÁP DỤNG WORKFLOW & TIÊU CHUẨN SÁCH GIÁO KHOA LỚN — IZUMI BOOK

**Ngày lập:** 2026-12-18  
**Hợp đồng khóa phạm vi:** [`contracts/HD-20261218-izumi-book-textbook-standards.md`](../contracts/HD-20261218-izumi-book-textbook-standards.md)  
**Đối tượng đọc:** Toàn bộ tác giả và AI agents vận hành `IZUMI_BOOK` (Nagi, Izumi, Aoi, Claude).  
**Quan hệ với tài liệu hiện có:** Kế hoạch này bổ sung tầng **workflow biên soạn, tiêu chuẩn sư phạm/QA, quản trị phát hành và liên thông dữ liệu** (được chắt lọc từ các dự án làm sách giáo khoa lớn), chạy song song và bổ trợ cho [`docs/UPGRADE_ARCHITECTURE_PLAN.md`](./UPGRADE_ARCHITECTURE_PLAN.md) (3 trụ cột kỹ thuật DOCX/Ruby, QC 14 điểm, Typst/H5P) và [`docs/ROADMAP.md`](./ROADMAP.md) (Wave 1–4).

**Hiện trạng phải giải quyết trước (kiểm ngày 2026-12-18):**
- Chỉ bài mẫu public dùng Lesson Contract v1. Cuốn 2–6 dựng từ JSON dạng khối qua `compose.py`, Cuốn 1 từ script riêng. Làm `bake` ngay thì chỉ bake được bài mẫu.
- Schema trước Chặng 1 bắt buộc đúng 4 mục tiêu và 5 chữ Hán mỗi bài. Cả 8 bài Cuốn 2 (3 hoặc 5 mục tiêu; 4 bài không có thẻ chữ Hán) và 1 bài Cuốn 4 (5 mục tiêu) không đạt.

Vì vậy có thêm **Chặng 0** (mục 5): chuyển thử một bài Cuốn 6 sang contract trước khi chốt schema.

**Quyền với nội dung riêng:** `booklets/`, `sources/`, `dist/`, `assets/`, `archive/` được **đọc cục bộ để kiểm tương thích**, nhưng **cấm sửa, cấm commit**, và cấm trích nội dung vào file public. Báo cáo chỉ nêu tên trường và số đếm.

---

## 1. Kiến trúc Hybrid 3 lớp cho `IZUMI_BOOK`

Giữ nguyên nền tảng `src/izumi_book/` thuần Python (`>=3.10`, giấy phép permissive MIT/BSD/Apache), `schemas/lesson_contract.v1.schema.json` làm Single Source of Truth (SSOT) cho **nội dung**, `src/izumi_book/design.py` làm SSOT cho **trình bày**, và mô hình **Public Engine / Private Content**. Không bê hạ tầng nặng (Docker/Concourse) và tuyệt đối không sao chép mã nguồn GPL/AGPL.

```mermaid
flowchart LR
    SRC["Lesson JSON\n(lesson_contract.v1)"] --> VAL["1. Validate\n(Schema + Validation Plus)"]
    VAL --> BAKE["2. Bake Pass\n(stable_id, 780 Kanji, Phụ lục A-F)"]
    PUB["book_publication.yaml\n(student/teacher, print/screen)"] --> RENDER
    DESIGN["design.py\n(SSOT khổ trang/lề/style)"] --> RENDER
    SPEC["print_spec.yaml\n(bleed, dấu xén, đóng gáy)"] --> RENDER
    BAKE --> RENDER["3. Multi-Target Render\n(DOCX, QBank, Audio; Wave 4: Typst, H5P)"]
    RENDER --> PRE["4. Preflight & QA 3 Pass\n(Sư phạm -> Copy Edit -> Proofread/A11y)"]
    PRE --> REL["5. Versioning 2 nhịp\n(Bản số vá nhanh | Bản in theo đợt)"]
```

Nguyên tắc vàng vận hành với AI agents: **AI chỉ sinh/chỉnh sửa dữ liệu có cấu trúc theo JSON Schema; Renderer và Spec quyết định 100% trình bày và dàn trang.**

---

## 2. Lớp 1 — Xương sống Kỹ thuật: Pha `bake`, `stable_id` & `book_publication.yaml`

*(Học kiến trúc từ MyST AST/Transformers, Quarto project metadata và PreTeXt Publication File / Validation Plus — không chép code GPL.)*

### 2.1. Quy ước `stable_id` bất biến
Mọi thực thể có thể tái sử dụng hoặc liên kết chéo giữa sách in (`DOCX`/`PDF`), `QBank`/`demix`, `Moodle H5P` và audio `AivisSpeech` đều mang một `stable_id` duy nhất theo mẫu:
- Bài học: `B{booklet:02d}_L{lesson:02d}` (ví dụ `B01_L03`)
- Hội thoại / Audio track: `B01_L03_DLG01`
- Điểm ngữ pháp: `B01_L03_GRM02`
- Từ vựng / Kanji: `B01_L03_VOC05`, `KANJI_U5B66` (hoặc `B01_L03_KNJ01`)
- Bài tập / Câu hỏi: `B01_L03_EX02_Q01` (câu hỏi nằm trong `exercises[].items[]`)

**Quy tắc bất biến:** số trong ID là số cấp phát, không phải vị trí hiện tại.
- Mỗi ID cấp đúng một lần và lưu lại; chèn, xóa hay đổi thứ tự mục khác không làm ID cũ thay đổi.
- ID của mục đã xóa không được tái sử dụng.
- ID mới lưu trong sổ ID cạnh dữ liệu bake. Việc ghi ngược vào `booklets/` chỉ làm ở Wave 1–2, khi thầy cho phép.

### 2.2. Pha trung gian `bake` (`src/izumi_book/bake.py` — Chặng 2)
Tách bước tiền xử lý ra khỏi `builder.py` và `contracts.py`:
1. Kiểm tra tính duy nhất của `stable_id` trong phạm vi bài và toàn cuốn (*Validation Plus*).
2. Đọc sổ ID rồi chỉ cấp `stable_id` mới cho mục chưa có ID; chạy lại trên cùng dữ liệu cho cùng kết quả.
3. Tổng hợp tự động bảng lũy kế **780 Kanji**, danh mục từ vựng, ngữ pháp và dữ liệu cho **Phụ lục `A–F`** (thay vì gom tay rải rác).
4. Xuất file trung gian đã chuẩn hóa (`baked_lesson.json` / `baked_book.json`) để mọi exporter (`docx`, `qbank`, `audio`; về sau `typst`, `h5p`) đọc cùng một dữ liệu đã kiểm chứng.

### 2.3. Tệp cấu hình đa biến thể `book_publication.yaml`
Cho phép dựng nhiều biến thể từ cùng một nguồn JSON mà không nhân bản nội dung:

Mẫu chuẩn nằm ở [`WORKFLOW_AND_QC.md`](./WORKFLOW_AND_QC.md#4-cấu-hình-phát-hành), không chép lại ở đây.

Hai target `typst_pdf` (facing pages, dấu xén) và `h5p_json` (bắt buộc `alt_text`) bổ sung ở Wave 4. Bản học viên phải có test chứng minh không lộ đáp án.

---

## 3. Lớp 2 — Kỷ luật Biên tập, Sư phạm Nhật ngữ & Versioning 2 nhịp

*(Học từ BCcampus Self-Publishing Guide, Japan Foundation JF Standard và OpenStax Revision Policy.)*

### 3.1. Quy trình QA 3 Pass độc lập (cập nhật vào `docs/WORKFLOW_AND_QC.md`)
Thay vì để 1 lượt AI duyệt gộp cả sư phạm lẫn trình bày, tách thành 3 pass rõ ranh giới:
- **Pass 1 — Pedagogical & JF Standard Review (Sư phạm):**
  - Đối chiếu 4 mục tiêu `can_do_goals` theo mô hình **JF Standard Tree**: tách rõ hoạt động giao tiếp (`reception` / `production` / `interaction`) với năng lực nền (từ vựng, ngữ pháp ≤ 4 điểm/bài, đúng 5 chữ Hán/bài).
  - Kiểm tra không dùng thuật ngữ ngôn ngữ học hàn lâm cấm trong `STYLE_GUIDE.md`.
- **Pass 2 — Copy Edit (Nhất quán biên tập):**
  - Rà soát nhất quán chính tả tiếng Nhật (*hyoukiyure*), cách viết tiêu đề, cấu trúc 14 điểm Format Parity (N5–N4) hoặc 9 mục chuyên biệt (N3), và thống nhất thương hiệu `IZUMI BOOK`.
- **Pass 3 — Proofread, Accessibility & Final Check (Soát lỗi & Trợ năng):**
  - Chạy `izumi-book qc` (0 errors, 0 warnings), kiểm tra bắt buộc `alt_text` cho tranh minh họa, không phụ thuộc đơn thuần vào màu sắc để truyền đạt ý nghĩa, và chạy cổng `preflight`.

### 3.2. Chính sách Versioning 2 nhịp (tạo mới `docs/VERSIONING_AND_ERRATA.md`)
Áp dụng chuẩn `Edition.Revision.Patch` (ví dụ `1.2.3`) với 2 nhịp phát hành tách biệt để bảo vệ trải nghiệm người học:
- **Nhịp Bản số (Digital / QBank / Moodle H5P / Audio):** Lỗi chính tả, furigana sai, bổ sung giải thích đáp án được ghi nhận vào nhật ký `ERRATA`, tăng `Patch` (`1.0.1`) và cập nhật ngay theo chu kỳ học kỳ hoặc đợt giảng dạy.
- **Nhịp Bản in (DOCX / Print PDF):** Chỉ nâng `Revision` (`1.1.0`) và xuất lại bản in **theo đợt cố định** (cuối học kỳ hoặc cuối năm học) khi có đủ thay đổi đáng kể — tránh tình trạng sửa 1 lỗi nhỏ làm nhảy số trang hàng loạt giữa học kỳ.
- **Ngoại lệ — đính chính khẩn:** sai đáp án, sai kiến thức hoặc sai cách đọc làm người học học nhầm thì phát phiếu đính chính ngay cho cả người dùng bản in, không chờ đợt in. Bản in sửa ở đợt kế tiếp.
- **New Edition (`2.0.0`):** Chỉ tăng khi tái cấu trúc chương trình hoặc đổi hệ thống bài học quy mô lớn.

---

## 4. Lớp 3 — Cổng Preflight CJK & Mở rộng Schema theo BITS 2.2 / QTI 3.0

*(Học từ thực chiến xuất bản sách kỹ thuật Nhật Bản TOKIUM, NLM BITS 2.2 và 1EdTech QTI 3.0.)*

### 4.1. Thông số nhà in `print_spec.yaml` & Module `preflight`
- Khổ trang, lề, font và khoảng cách đã có trong engine (`builder.py`, `design.py`). `print_spec.yaml` **chỉ** chứa thông số nhà in chưa có ở đâu: bleed `3 mm`, dấu xén, kiểu đóng gáy, hệ màu, số trang chia hết cho bao nhiêu. Không thông số nào được khai báo ở hai nơi.
- Tab đỏ số bài nằm sát mép giấy nên bản in cần bleed; ghi rõ giới hạn của Word và cách xử lý với nhà in.
- `src/izumi_book/preflight.py` (Chặng 2) thuần Python, chỉ có 4 kiểm tra và gọi lại `qc.py` khi đã có sẵn:
  1. `print_spec.yaml` đủ trường, đúng kiểu và giá trị hợp lệ.
  2. Đủ `alt_text` trên mọi `illustration_cues`.
  3. Không còn chuỗi `漢字{かな}` thô trong thành phẩm.
  4. Không trùng `stable_id` trong bài và trong cuốn.
- Kiểm tra trên PDF (tràn lề, trang trống) vẫn dùng `scripts/render_check.py` có sẵn, ngoài phạm vi `preflight`.

### 4.2. Mở rộng tương thích ngược cho `schemas/lesson_contract.v1.schema.json`
Mọi trường bổ sung đều là `optional`, đã chốt theo kết quả Chặng 0 và thầy duyệt ngày 2026-12-18:

| Vị trí trong `lesson_contract.v1` | Trường mới (optional) | Mục đích |
| :--- | :--- | :--- |
| Gốc bài, `dialogues[]`, `vocabulary[]`, `grammar_points[]`, `kanji[]`, `reading`, `exercises[]`, `illustration_cues[]`, `writing`, `culture_note` và từng câu hỏi | `stable_id` | Khóa liên kết Sách ↔ QBank ↔ H5P ↔ Audio |
| `exercises[]` | `section`, `code`, `group`, `example`, `passage`, `table`, `table_position`, `illustration`, `open_answer`, `items[]` | Chứa đủ bài tập như bản in |
| `exercises[].items[]`, `reading.question_items[]` | `question`, `answer`, `explanation`, `audio_ref`, `answer_lines` | Tách đề, đáp án, giải thích. Giữ nguyên `prompt` và `reading.questions` cũ |
| `reading` | `title` | Tiêu đề bài đọc |
| `grammar_points[]` | `notes[]` | Ghi chú `※`, có `tone` |
| Gốc bài | `expression_notes[]`, `kanji_intro`, `kanji_words[]`, `writing`, `culture_note`, `can_do_structured[]` | Các phần v1 chưa có chỗ chứa. `culture_note.blocks[]` trộn được đoạn văn, bảng và hình |
| `illustration_cues[]` | `alt_text`, `placement` | Trợ năng và vị trí đặt hình |

**Nhấn mạnh:** ghi chú là chuỗi thường hoặc mảng `{text, tone}` với `tone` là `alert` hoặc `muted`. Schema từ chối mã màu và XML của Word.

**Nới:** `can_do_goals` (ít nhất 1), `kanji` (không giới hạn số lượng); `illustration_cues[].ratio`, `characters[].studio_host_bridge` và `audio_manifest.tracks[].title` không còn bắt buộc. Chuẩn 4 mục tiêu, 5 chữ Hán chuyển sang tầng QC: mặc định `warning`, cờ `--strict` báo `error`.

Gốc schema đang đặt `additionalProperties: false`, nên bản schema cũ sẽ từ chối contract có `can_do_structured`. Đợt này chỉ thêm trường optional, giữ nguyên mọi key cũ của `studio_manifest.json` và `qbank_chapter_scope.json`, và chưa đụng `IZUMI_STUDIO_RUST` hay `demix`. Khi hai repo đó muốn đọc trường mới thì mới cập nhật bản sao schema.

**Việc của Chặng 2:** exporter chép thẳng `tracks`, `illustration_cues` và `dialogues` vào `studio_manifest.json`. Khi bài học không có `ratio` hoặc tên track, exporter phải tự điền `""` để các key cũ ở tầng trong vẫn đủ.

---

## 5. Lộ trình Thực thi 3 Chặng & Điểm dừng cứng

Toàn bộ công việc triển khai bám sát hợp đồng [`contracts/HD-20261218-izumi-book-textbook-standards.md`](../contracts/HD-20261218-izumi-book-textbook-standards.md) trên một nhánh Git riêng (không sửa trực tiếp trên `main`):

0. **Chặng 0 — Chuyển thử một bài Cuốn 6 (`REQ-00`):**
   - Đọc một bài Cuốn 6, chuyển sang lesson contract, dựng DOCX qua `compose.py`. Làm hoàn toàn trong scratch ngoài repo.
   - Đạt khi: `content_fingerprint` khớp bản gốc, `izumi_book qc` 0 lỗi 0 cảnh báo, `render_check` không có `ERROR`.
   - Kết quả: danh sách trường schema còn thiếu hoặc quá chặt, chỉ nêu tên trường và số đếm.
   - **DỪNG CỨNG:** chờ thầy duyệt danh sách trước khi sửa schema.
1. **Chặng 1 — Quy chuẩn & Schema tương thích ngược (`REQ-01`, `REQ-02`, `REQ-03`, `REQ-06`):**
   - Tạo `docs/VERSIONING_AND_ERRATA.md`.
   - Nâng cấp `docs/WORKFLOW_AND_QC.md` (bổ sung QA 3 pass, JF Standard Can-do, mẫu `book_publication.yaml` và `print_spec.yaml`).
   - Mở rộng `schemas/lesson_contract.v1.schema.json` (thêm trường optional và nới giới hạn theo kết quả Chặng 0, chỉ thêm test mới, đảm bảo `pytest -q tests/test_contracts.py` pass 100%).
   - Chạy `python scripts/check_public_guardrails.py` và `pytest -q`.
   - **DỪNG CỨNG:** Nộp bằng chứng Chặng 1, chờ thầy duyệt và `/con-do` kiểm trước khi sang Chặng 2.
2. **Chặng 2 — Engine `bake`, Manifest & `preflight` (`REQ-04`, `REQ-05`, `REQ-06`):**
   - Cài đặt `src/izumi_book/bake.py` và bộ đọc `book_publication.yaml` trong `src/izumi_book/`.
   - Cài đặt `src/izumi_book/preflight.py` (thuần Python: `print_spec`, `alt_text`, sót ruby thô, trùng `stable_id`) và kiểm tra 4 mục tiêu / 5 Kanji trong QC với cờ `--strict`.
   - Viết đầy đủ unit tests trong `tests/` (có ca chèn mục mà ID cũ giữ nguyên, ca bản học viên không lộ đáp án) và cập nhật bài mẫu `examples/sample_lesson/` nếu cần.
   - Chạy `python scripts/check_public_guardrails.py`, `pytest -q`, `ruff check` và chuyển `/con-do` nghiệm thu toàn hợp đồng.

**Sau hợp đồng này:** đưa Cuốn 7–12 vào cùng hệ thống dựng và đạt QC (Wave 1–2). Typst, H5P, QTI và cảnh báo văn phong AI để Wave 4.

---

## 6. Biên giới Giấy phép & Nguồn Tham khảo Đã Kiểm chứng (2026-12-18)

**Biên giới Giấy phép:** `src/izumi_book/` chỉ sử dụng thư viện permissive (MIT, BSD, Apache-2.0, PSF, CC0). Tuyệt đối không sao chép mã nguồn từ các repo GPL/AGPL (`PreTeXtBook/pretext`, `electricbookworks/electric-book`, các submodule AGPL của OpenStax).

1. `jupyter-book/mystmd` (MIT License) — https://github.com/jupyter-book/mystmd
2. `quarto-dev/quarto-cli` (MIT License) — https://github.com/quarto-dev/quarto-cli
3. The PreTeXt Guide (GFDL — chỉ học kiến trúc Publication File & Validation Plus, không chép code GPL) — https://pretextbook.org/doc/guide/html/part-author.html
4. BCcampus Open Education Self-Publishing Guide (CC BY 4.0) — https://ecampusontario.pressbooks.pub/selfpublishguide/
5. JF Standard for Japanese-Language Education (Japan Foundation, All Rights Reserved — chỉ học khung sư phạm Can-do) — https://www.jfstandard.jpf.go.jp/summaryen/ja/render.do
6. OpenStax Revision Policy (OpenStax / Rice University) — https://help.openstax.org/s/article/When-do-you-publish-revisions
7. 技術同人誌を作る技術 — TOKIUM Product Team (Zenn, tiếng Nhật, 24/04/2026) — https://zenn.dev/tokium_dev/articles/techbookfest20-making-of
8. NLM Book Interchange Tag Suite (BITS) v2.2 Tag Library (Public Domain, NCBI/NLM, 09/2025) — https://jats.nlm.nih.gov/extensions/bits/tag-library/
9. 1EdTech Question & Test Interoperability (QTI) 3.0 Overview (1EdTech, RF RAND) — https://www.imsglobal.org/spec/qti/v3p0/oview
