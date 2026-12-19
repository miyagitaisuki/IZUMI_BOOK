# HƯỚNG DẪN QC GIÁO TRÌNH CHO AI — IZUMI BOOK

Sổ tay thao tác cho mọi AI agent (Nagi, Izumi, Aoi, Claude) và người biên soạn khi làm giáo trình trong repo này.
Quy chuẩn gốc vẫn là [`STYLE_GUIDE.md`](./STYLE_GUIDE.md) (trình bày, 14 điểm Format Parity), [`WORKFLOW_AND_QC.md`](./WORKFLOW_AND_QC.md) (5 checkpoint, 3 pass QA) và [`VERSIONING_AND_ERRATA.md`](./VERSIONING_AND_ERRATA.md) (phiên bản, đính chính). Tài liệu này không thay thế các tài liệu đó; nó gom thành **một đường chạy duy nhất**: chạy gì → đọc gì → đạt khi nào → hỏng thì sửa ở đâu.

## 0. Thứ tự đọc & bốn luật sắt

Đọc trước khi làm: `AGENTS.md` → `GEMINI.md` → `STYLE_GUIDE.md` → `WORKFLOW_AND_QC.md` → tài liệu này. Khi nâng cấp sách cũ → mới, đọc thêm [`CONTENT_MODERNIZATION_PLAYBOOK.md`](./CONTENT_MODERNIZATION_PLAYBOOK.md).

1. **Chỉ báo PASS khi đã chạy thật.** Luôn kèm lệnh + exit code thật; không suy kết luận từ output bị cắt (`| tail`, `| head`).
2. **Không làm yếu cổng kiểm.** Cấm sửa test cho xanh, cấm `check=False` để che furigana thiếu, cấm sửa `.github/workflows/*.yml` hoặc `scripts/check_public_guardrails.py` khi chưa được thầy duyệt.
3. **Sửa gốc rồi dựng lại.** Không sửa tay trên DOCX đã xuất; sửa dữ liệu/template/engine rồi build lại. Màu, font, cỡ chữ, khoảng cách, độ rộng cột chỉ khai báo trong `src/izumi_book/design.py`.
4. **Repo PUBLIC.** Sáu thư mục cục bộ bị `.gitignore` và bị rào chắn chặn: `booklets/`, `sources/`, `dist/`, `assets/`, `archive/`, `local_docs/` (cùng mọi file `.docx .pdf .mp3 .wav .zip .7z .rar .webp .psd .blend .db .sqlite`). Được đọc để QC tương thích, nhưng **cấm commit** và **cấm trích nội dung/đáp án vào file public** (docs, tests, examples, mô tả PR, Sổ Cái).

## 1. Sáu bộ kiểm QC

Tính đến 2026-12-19, `tests/` có 15 file / 195 ca; gom theo lớp kiểm thành **6 bộ** (cùng cổng Rust `cargo test --workspace --locked`: 107 ca = 79 core + 22 `qc_audit` + 6 cli):

| Bộ | Kiểm cái gì | Gốc (SSOT) | Test | Lệnh kiểm | Đạt khi |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **T1 — Rào chắn Public** | File/thư mục riêng tư, đuôi cấm, >5 MB, marker bản quyền lọt vào cây Git | `.gitignore`, `scripts/check_public_guardrails.py`, `AGENTS.md` | `tests/test_public_guardrails.py` | `python scripts/check_public_guardrails.py` | `[GUARDRAIL PASS] ... 0 violations`, exit 0 |
| **T2 — Hợp đồng dữ liệu** | Lesson Contract v1: schema, trường bắt buộc, `tone` chỉ `alert`/`muted` (cấm mã màu/XML), `audio_engine = aivis`, xuất manifest | `schemas/lesson_contract.v1.schema.json`, `src/izumi_book/contracts.py`, `scripts/validate_source_map.py`, `scripts/validate_curriculum_map.py` | `tests/test_contracts.py`, `tests/test_kb_and_validators.py` | `python -m pytest -q tests/test_contracts.py tests/test_kb_and_validators.py`; `python -m izumi_book export-contract <bài.py hoặc bài.json> --out-dir <dir>` | test xanh; xuất đủ `lesson_contract.json`, `studio_manifest.json`, `qbank_chapter_scope.json` |
| **T3 — Trình bày** | Compose/layout: ô bảng luôn kết thúc bằng đoạn văn, không bảng dính nhau, không đoạn rỗng làm khoảng cách, `w:cantSplit`, Style v2 (AAA ≥ 7:1, Inter, Gemini gradient, 1:1 Kanji), 1-1 parity design token, renderer Layout IR (12 `IrBlock`) | `compose.py`, `layout.py`, `design.py`, `builder.py`, `kanji.py`, `postprocess.py`, `renderer/render_ir.py`, `schemas/design_tokens.v2.json` | `tests/test_layout_and_compose.py`, `tests/test_style_v2.py`, `tests/test_design_tokens_sync.py`, `tests/test_preview_and_icons.py`, `tests/test_render_ir.py` | `python -m pytest -q tests/test_layout_and_compose.py tests/test_style_v2.py tests/test_design_tokens_sync.py tests/test_preview_and_icons.py tests/test_render_ir.py` | test xanh; không tái sinh lỗi `tcMar 0 dxa`, bảng dính, ô thiếu `<w:p>` |
| **T4 — Nhân vật & minh họa** | 4 nhân vật chính Đại học IMEJI (`izumi`, `hana`, `fumi`, `nagi`); nhân vật phụ không chân dung/LoRA; tranh anime 2D tỉ lệ người trưởng thành (non-chibi, NetaYume v4 + 4 LoRA v4), cấm chibi | `src/izumi_book/config.py`, `design.py` | `tests/test_characters.py` | `python -m pytest -q tests/test_characters.py` | test xanh; không có `【Tên】` trong hội thoại |
| **T5 — Build & QC DOCX 14 điểm** | OOXML hợp lệ (Word mở được), phân cấp heading, `w:ruby`, không thuật ngữ cấm, `cantSplit`, `ThumbTab`, footer `IZUMI BOOK`, fontTable; bất biến Pha A/B/C N5–N3; cổng Strict Style v2 (whitelist màu/font/style/geometry) | `crates/izumi-book-core/src/qc.rs` (SSOT cổng chính thức), `src/izumi_book/builder.py` | `tests/test_builder_and_qc.py`, `tests/test_phase_a_n5.py`, `tests/test_phase_b_n4.py`, `tests/test_phase_c_n3.py`, `tests/test_parity_rust_py.py` | `cargo run --locked -p izumi-book-cli -- qc <file.docx> --require-brand "IZUMI BOOK" --json` (**cổng chính thức**); `python -m izumi_book qc ...` chỉ còn là wrapper deprecated gọi cổng Rust (sẽ xóa) | cổng Rust `passed: true`, **0 error, 0 warning** (đọc cả `build_warnings.json` cạnh file); wrapper Python trả cùng exit code + `ERROR:` trên stderr khi hỏng |
| **T6 — Bake, phát hành & bản in** | `stable_id` cấp một lần và bất biến; bake Kanji lũy kế + phụ lục A–F; `publish` theo `book_publication.yaml` (bản học viên không lộ đáp án); `preflight`; parity Rust–Python (`bake`, `preflight`, `qc`, publish `docx_student`/`docx_teacher`); kiểm PDF bản in | `bake.py`, `publication.py`, `preflight.py`, `crates/izumi-book-core/src/{bake,publication,preflight}.rs`, `scripts/render_check.py` | `tests/test_bake_and_publication.py`, `tests/test_parity_rust_py.py` | `python -m pytest -q tests/test_bake_and_publication.py tests/test_parity_rust_py.py`; `izumi-book-rs bake ...` → `izumi-book-rs publish --baked ... --target docx_student --out ...`; `python -m izumi_book bake ...`; `python -m izumi_book preflight <baked_book.json> --publication <yaml> --docx <file.docx> --strict`; `python scripts/render_check.py <docx> --out <thư mục ngoài repo> --sheet` | preflight `PASS` 0 lỗi/0 cảnh báo khi `--strict`; bake xong hoặc exit 3 chờ người quyết; publish Rust exit 0 kèm `build_warnings.json` = `[]` và cổng qc PASS; `render_check` **0 dòng `ERROR`** + đã xem contact sheet bằng mắt |

Chạy trọn bộ trước mọi commit/push:

```bash
python scripts/check_public_guardrails.py
python -m pytest -q
python -m ruff check .
cargo test --workspace --locked
```

Dùng `python` (interpreter đã cài package editable + deps trên máy dev), không phải `python3`.

## 2. Quy trình 8 bước khi làm một cuốn/bài mới

**Bước 0 — Kiểm nền trước khi sửa.** Chạy 3 lệnh ở §1 trên cây sạch. Nếu đã đỏ sẵn thì dừng, báo thầy (có thể là lỗi môi trường: `git` trong PATH trỏ binary MSYS/WindowsApps → `WinError 5`; xem `scripts/check_public_guardrails.py` (`_git_exe()`)).

**Bước 1 — Nguồn & Can-do (Checkpoint 0–1).** Đọc tài liệu nguồn trong `sources/` (local). Chốt: **4 mục tiêu Can-do** (ít nhất 2 loại `skill_type`: `reception`/`production`/`interaction`; `action` phải quan sát được), **≤ 4 điểm ngữ pháp**, **5 chữ Hán mới**, thiết kế **90 phút/bài**.

**Bước 2 — Viết dữ liệu bài học.**
- Số hóa từ DOCX mẫu: `python scripts/codify_docx.py <docx gốc> --book N --level N5` → sinh `booklets/bNN/booklet{N}_data.json` + `build_booklet{N}.py` (local-only). Nếu cảnh báo "Chữ Hán thiếu furigana" mang nhãn bài sai (cuốn ≥ 7 chưa có bảng), bổ sung `BOOK_TAUGHT_KANJI` trong `scripts/codify_docx.py` **trước** khi codify.
- Viết mới theo contract: dữ liệu đúng `schemas/lesson_contract.v1.schema.json`; không tự đặt `stable_id` (để `bake` cấp); `tone` chỉ `alert`/`muted`; không nhúng mã màu hay XML Word.
- Tuyệt đối không dùng thuật ngữ ngôn ngữ học cấm: `主語`, `目的語`, `修飾語`, `品詞`, `活用形`, `機能語`, `受け手`, `話し手`.
- Audio chỉ **AivisSpeech** (`engine: "aivis"`); tranh chỉ 4 nhân vật chính IMEJI, phong cách anime 2D tỉ lệ người trưởng thành (non-chibi).

**Bước 3 — Build.** `python booklets/bNN/build_booklet{N}.py` → DOCX trong `dist/bNN/` kèm `build_warnings.json`. **Đọc hết warning in ra; mục tiêu 0 cảnh báo.** Không dọn cảnh báo bằng `check=False`.

**Bước 4 — QC DOCX.** Cổng chính thức là Rust Strict Style v2:

```bash
cargo run --locked -p izumi-book-cli -- qc dist/bNN/<file>.docx --require-brand "IZUMI BOOK" --json
```

Phải ra `"passed": true`, `"errors": []`, `"warnings": []`. Đỏ → tra bảng §3, sửa ở gốc, build lại từ Bước 3. (`python -m izumi_book qc ...` vẫn chạy được nhưng chỉ là **wrapper deprecated** gọi cổng Rust; sẽ bị xóa sau khi chốt.)

**Bước 5 — Ba pass QA độc lập** (người/agent **không viết bài đó**, làm riêng theo thứ tự; pass sau phát hiện lỗi thuộc pass trước thì trả về pass đó, không sửa gộp):
1. **Sư phạm:** mỗi Can-do có hoạt động luyện tương ứng; **tự giải lại mọi bài tập rồi mới đối chiếu đáp án**; không thuật ngữ cấm. Đạt khi không đáp án nào sai.
2. **Biên tập:** nhất quán chính tả tiếng Nhật (表記ゆれ), tiêu đề, nhãn bậc ①②③, thuật ngữ tiếng Việt; đủ 14 điểm Format Parity (N5–N4) hoặc 9 mục N3 (`STYLE_GUIDE.md`).
3. **Soát bản in & trợ năng:** `izumi-book qc` sạch; `render_check.py` không có dòng `ERROR` và đã xem contact sheet; mọi hình có `alt_text`; không chỉ dùng màu để truyền ý nghĩa; furigana đúng cách đọc.

Sửa nội dung sau Pass 3 → chạy lại Pass 3. Sửa đáp án/kiến thức → chạy lại từ Pass 1.

**Bước 6 — Bake & phát hành (bản số).**
- Lần đầu của cuốn: `python -m izumi_book bake <các bài> --registry <đường dẫn sổ ID> --new-registry --out-dir <dir>` (có `--prior <baked_book cuốn trước>` để cộng dồn Kanji). Sổ ID và dữ liệu bake chứa đáp án: **giữ cùng dữ liệu riêng của cuốn, không commit**.
- `python -m izumi_book publish <book_publication.yaml> --baked-book <baked_book.json> --out-dir <dir>`.
- `python -m izumi_book preflight <baked_book.json> --publication <book_publication.yaml> --docx <file.docx> --strict` → PASS.

**Bước 7 — Kiểm bản in (chỉ khi có bản in).** `python scripts/render_check.py <docx> --out <thư mục tạm ngoài repo> --sheet` (cần Microsoft Word + `pywin32` + `pymupdf`, chỉ chạy local). Đọc hết dòng `ERROR`, rồi **xem contact sheet PNG bằng mắt**. QC PASS chưa đủ để kết luận sách in được.

**Bước 8 — Chốt trước commit/push.** Guardrails + pytest + ruff xanh; `git status --short` và `git diff --stat` sạch rác (file nháp để trong scratch của phiên); ghi Sổ Cái tab `IZUMI_BOOK`; giữ CI xanh. File cũ hỏng/lệch khoảng cách (không sửa nội dung): `python -m izumi_book relayout <cũ.docx> --out <mới.docx>`.

## 3. Bảng tra lỗi QC → nguyên nhân → sửa ở đâu

| Thông báo (nguyên văn từ tool) | Nghĩa | Sửa ở gốc | Cấm |
| :--- | :--- | :--- | :--- |
| `File not found: ...` / `Not a Word document: ...` | Sai đường dẫn hoặc file không phải DOCX có `word/document.xml` | Kiểm đường dẫn, build lại | Sửa đuôi file |
| `Missing word/fontTable.xml` / `fontTable.xml missing font: UD Digi Kyokasho NP...` | Thiếu khai báo font bắt buộc | `postprocess.save_docx` (vá `fontTable.xml`) + token font trong `design.py` | Thêm font tay trong Word |
| `word/settings.xml missing evenAndOddHeaders` (warning) | Thiếu đối xứng chẵn/lẻ | `builder.setup_document` | — |
| `N table cells do not end with a paragraph: Word reports the file as corrupted` | Ô bảng không kết thúc bằng `<w:p>` → Word báo hỏng | Renderer bảng/`kanji.py`, `ensure_cell_paragraphs`; file cũ: `relayout` | Mở Word "sửa nhanh" rồi lưu đè |
| `Flat hierarchy: lessons found but no GT_Section heading` | Mất phân cấp tiêu đề (Word đổi style ID) | `codify_docx._style_names` tra ID→tên | So ID thay vì tên style |
| `Lesson banner is not followed by its GT_LessonTitle` / `... in different sections` | Banner không liền tiêu đề / khác section | `compose.py`, `builder.start_section` | `add_page_break()` |
| `N pairs of tables touch: Word merges them into one grid` | Hai bảng liền nhau | `layout.apply_layout` (chèn `GT_Spacer`) | Chèn đoạn rỗng tay |
| `N empty paragraphs used as spacing` (warning) | Dùng đoạn rỗng làm khoảng cách | Xóa, để layout pass lo; file cũ `relayout` | — |
| `N long tables do not repeat their header row` (warning) | Bảng dài thiếu lặp hàng tiêu đề | Renderer bảng bật `tblHeader` | — |
| `w:cantSplit missing on X/Y table rows` | Hàng bảng có thể vỡ giữa trang | Renderer bảng / `postprocess` | Tắt kiểm |
| `No <w:ruby> furigana elements found in document.xml` (warning) | Không có ruby nào | Dữ liệu `{よみ}` + `builder` ruby | — |
| `Unparsed {ruby} syntax in document text: [...]` | Còn chuỗi `漢字{かな}` thô | Dữ liệu gắn đủ ruby, renderer đổi sang `<w:ruby>` | — |
| `Banned linguistic meta-term found: 主語/...` | Dùng thuật ngữ ngôn ngữ học cấm | Viết lại hành vi/mô tả, xem `STYLE_GUIDE.md` §4 | Đổi chữ để lách kiểm |
| `Detected N non-empty table cells with 0 dxa margins (possible float cm bug)` | Ô bảng có lề 0 dxa (script cũ truyền float cm `0.15`) | Truyền **dxa nguyên** (int) cho `builder.cell_margins`; float <5.0 bị cảnh báo & quy đổi 567 dxa/cm; build lại từ nguồn | Sửa XML tay trong DOCX |
| `No ThumbTab headers found` | Thiếu tai lề `課 n` | `builder.start_section(..., lesson_no=n)` | Dán ảnh tab tay |
| `Required brand 'IZUMI BOOK' not found in footers` | Sai thương hiệu chân trang | `BookConfig` / footer trong builder | — |
| `Possible bracket dialogue anti-pattern: 【...】` (warning) | Hội thoại dùng `【Tên】` | `dialogue(doc, lines)` | — |
| `[Bài n] Chữ Hán thiếu furigana: X trong ...` (builder warning, `qc` đọc từ `build_warnings.json`) | Chữ Hán chưa học & thiếu ruby | Điền vào `BOOK_TAUGHT_KANJI` trong `scripts/codify_docx.py` rồi regenerate builder (đồng bộ `learned_kanji`) | Sửa JSON, thêm ruby giả, `check=False` |
| `print_spec: missing or not a mapping` / `print_spec.<k> is required` / `print_spec.<k> is not a print spec setting` | `print_spec.yaml` thiếu/sai/thừa | Chỉ 5 khoá: `bleed_mm`, `crop_marks`, `binding`, `color_mode`, `page_count_multiple` | Khai lại khổ/lề/font (thuộc engine) |
| `print_spec.bleed_mm must be a number from 0 to 10` (và các lỗi kiểu/giá trị khác) | Giá trị sai kiểu/khoảng | Sửa theo `preflight.check_print_spec` | — |
| `lesson N: picture X has no alt_text` | Hình thiếu chữ thay thế | Điền `illustration_cues[].alt_text` | Để rỗng |
| `... has no stable_id (run izumi-book bake)` / `stable_id X is already used by ...` | Chưa bake / trùng ID | Bake lại; giữ sổ ID | Tự bịa ID |
| `<file>: N raw ruby left in the text` | DOCX còn `漢字{...}` thô | Sửa dữ liệu/renderer, build lại | — |
| `lesson N: X can-do goals, the standard is 4` / `kanji, the standard is 5` | Lệch chuẩn 4 mục tiêu / 5 chữ Hán (warning; error khi `--strict`) | Bổ sung cho đủ chuẩn (hoặc thầy duyệt ngoại lệ) | Giấu cảnh báo |
| `book_id is IZUMI_... but the baked book is IZUMI_...` | `book_id` không khớp dữ liệu bake | Sửa `book_publication.yaml` | — |
| `A student folder must hold only the student edition...` | Thư mục bản học viên còn file lần dựng khác | Chuyển file lạ đi rồi publish lại | Xóa bừa file khác |
| `bake` exit 3 (`needs the author's decision`) | Không phân biệt được "sửa chữ" hay "thay mục khác" | Đọc danh sách `looks like ... alike`: cùng mục thì ghi `stable_id` cũ vào bài, mục mới thì chạy lại với `--accept-new-ids` | Đoán bừa |
| `... is not an ID registry of format ..., or it is damaged: restore a backup` | Sổ ID hỏng/mất | Khôi phục backup | Tạo sổ mới đè |
| `... exists: another bake is using this registry` | Lượt bake khác đang chạy | Chờ lượt kia xong | Xóa lock tay |
| `render_check.py` báo `ERROR` (text outside margins / Word không mở được / ...) | Tràn lề, trang trắng, tiêu đề mồ côi | Sửa layout/ngắt trang (`PUBLISHING_ARCHITECTURE.md`), xem contact sheet | Chỉ tin QC PASS |

## 4. Điều kiện PASS đủ (Definition of Done)

- [ ] `python scripts/check_public_guardrails.py` → PASS, 0 violations
- [ ] `python -m pytest -q` → 0 failed
- [ ] `python -m ruff check .` → All checks passed
- [ ] Build: **0 builder warnings** (`build_warnings.json` rỗng)
- [ ] `cargo run --locked -p izumi-book-cli -- qc <docx> --require-brand "IZUMI BOOK" --json` → `passed: true`, 0 error, 0 warning (cổng chính thức; `python -m izumi_book qc` chỉ là wrapper deprecated)
- [ ] `preflight ... --strict` → PASS (khi phát hành bản số)
- [ ] `render_check.py` → 0 dòng `ERROR` + đã xem contact sheet bằng mắt (khi có bản in)
- [ ] 3 pass QA độc lập đã xong, người/agent khác người viết bài
- [ ] Không có nội dung riêng / đáp án lọt file public; `git status --short` sạch rác nháp
- [ ] CI xanh (nếu đã push/PR)

## 5. Ranh giới & escalation

- Lỗi cục bộ trong phạm vi được giao → tự vá, kiểm lại bằng lệnh thật, rồi báo (kèm lệnh + exit code).
- Vượt phạm vi: đổi schema/API công khai, `.github/workflows/*.yml`, `check_public_guardrails.py`, `deny.toml`/bảo mật, kiến trúc, hoặc cần publish/đăng → **dừng, báo rõ lỗi và đề xuất**.
- Một lỗi lặp 2 lần y hệt vẫn không qua → đổi cách an toàn khác; hết cách thì dừng, báo thầy.
- Khai ĐẠT khi chưa chạy thật = vi phạm nặng (CẤM).

## 6. Cập nhật tài liệu này

- Thêm/bớt file test hay cổng QC → sửa bảng §1 ngay trong cùng commit.
- Không chép nội dung sách, đáp án, đường dẫn máy cá nhân hay sổ ID vào đây.
