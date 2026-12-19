# KIẾN TRÚC XUẤT BẢN & BÁO CÁO CHẨN ĐOÁN

Vì sao sách từng lệch layout, SSOT hiện nằm ở đâu, và mỗi quyết định trình bày do module nào chịu trách nhiệm.

## 1. Kiến trúc hiện tại — Hybrid Rust Core + Thin Python DOCX Renderer

Từ PR-1 → PR-5 (xem [`RUST_CORE_MIGRATION_PLAN.md`](./RUST_CORE_MIGRATION_PLAN.md)), phần lõi quyết định thiết kế, hợp đồng dữ liệu, bake, Layout IR và QC XML đã chuyển sang Rust (`crates/izumi-book-core`, CLI `izumi-book-rs`). Python chỉ còn là **Thin DOCX Renderer** gọi lại đúng các helper Style v2 đã ổn định (`builder.py`, `kanji.py`, `icons.py`, `postprocess.save_docx`) và giữ vỏ CLI tương thích `python -m izumi_book`.

| Chặng | Module / lệnh | Quyết định gì | Không được làm gì |
|---|---|---|---|
| 1. Design tokens (SSOT) | `crates/izumi-book-core/src/design.rs` · `izumi-book-rs dump-tokens` | ThemePack Style v2: màu, font, 5 role, 9 section, 14 icon, gradient, legacy fill; `PageSpec` A4/B5; hình học cột theo tỉ lệ phần nghìn; 22 style id | AI **cấm sửa** `design.rs`, `schemas/design_tokens.v2.json` hay hằng SHA-256 khi chưa có phê duyệt rõ ràng của tác giả |
| 1b. Snapshot token | `schemas/design_tokens.v2.json` (sinh bằng `dump-tokens`) | Bản JSON khóa cứng của `design.rs`; SHA-256 canonical `826452614b026b1192b479b4a7bf8382f1688306dc425aa968783dd741c24c02` | Không sửa tay; mọi thay đổi phải đến từ `design.rs` + duyệt lại hash |
| 2. Token loader Python | `src/izumi_book/design.py` | Đọc trực tiếp `design_tokens.v2.json` (repo `schemas/` hoặc package-data khi cài wheel); giữ nguyên tên public, kiểu dữ liệu và giá trị cũ | Không hard-code mã màu/font mới; metric dàn trang Python (spacing, line pitch) vẫn ở đây |
| 3. Contract & Bake | `crates/izumi-book-core/src/{series,contract,bake,publication,preflight}.rs` · `izumi-book-rs bake`, `preflight` | Validate Lesson Contract theo `SeriesProfile`, cấp `stable_id` cố định, sinh phụ lục, kiểm tra trước phát hành | Không đổi schema v1 cho bộ 21 cuốn N5–N3 |
| 4. Layout IR | `crates/izumi-book-core/src/layout_ir.rs` · `izumi-book-rs compile-ir` | Biên dịch `BakedBook` + target + theme + page → `layout_ir.v1.json` đóng kín 12 `IrBlock`; không chứa mã hex, font, cm thô hay đường dẫn tuyệt đối | Không tự chèn mã trình bày vào IR; schema sinh bằng `dump-ir-schema` |
| 5. DOCX Renderer | `src/izumi_book/renderer/render_ir.py` (gọi từ `izumi-book-rs publish`) | Đọc `layout_ir.v1.json` + `design_tokens.v2.json`, phủ 12 `IrBlock`, chèn ảnh NetaYume đơn / dải ô `_p01.._p04` (chỉ `.png`/`.jpg`, fallback placeholder, `--require-illustrations`), kết thúc bằng `postprocess.save_docx` | Không tự vẽ lại màu/style/bảng ngoài helper; không hard-code hex mới |
| 6. QC XML & cổng thiết kế | `crates/izumi-book-core/src/qc.rs` · `izumi-book-rs qc` | 14 điểm Format Parity + 4 Whitelist (màu, font, style, geometry/kinsoku) lấy động từ `ThemePack`/`PageSpec`; `--allow-legacy` cho B7–B12 | Không nới gate; bản in phải `0 error, 0 warning` |
| 7. Vỏ Python tương thích | `python -m izumi_book` (`cli.py`), `compose.py`, `n3_builder.py` | Giữ lệnh cũ (`qc`, `bake`, `publish`, `preflight`, `relayout`, `export-contract`, `status`) cho script cục bộ và booklet legacy; **`qc` giờ là wrapper deprecated gọi `izumi-book-rs qc`** | Không xóa API cũ; `design.py` giữ đủ tên/kiểu công khai |
| 8. Kiểm bản in | `scripts/render_check.py` (local, cần Word), CI Linux kiểm QC JSON | Render thật, trang trống, tràn lề, contact sheet | Ảnh/DOCX sinh ra chỉ để ngoài repo hoặc thư mục tạm |

### Lệnh `izumi-book-rs` (chạy từ gốc repo)

```bash
# Tokens: xem payload JSON hoặc chỉ in SHA-256 canonical (phải khớp hằng khóa)
cargo run --locked -p izumi-book-cli -- dump-tokens --theme izumi-style-v2 --page a4 --sha256
cargo run --locked -p izumi-book-cli -- dump-tokens > schemas/design_tokens.v2.json

# Hợp đồng, bake, kiểm trước phát hành
cargo run --locked -p izumi-book-cli -- bake examples/sample_publication/lesson_01.json examples/sample_publication/lesson_02.json --registry /tmp/registry.json --new-registry --out-dir /tmp/baked
cargo run --locked -p izumi-book-cli -- preflight /tmp/baked/baked_book.json --publication examples/sample_publication/book_publication.yaml --docx /tmp/published/student.docx --strict --json

# Layout IR + phát hành (Rust → IR → Python renderer → Rust Strict Style v2 QC)
cargo run --locked -p izumi-book-cli -- compile-ir --baked /tmp/baked/baked_book.json --publication examples/sample_publication/book_publication.yaml --target docx_student --out /tmp/layout_ir.v1.json
cargo run --locked -p izumi-book-cli -- publish --baked /tmp/baked/baked_book.json --publication examples/sample_publication/book_publication.yaml --target docx_student --out /tmp/published/student.docx
cargo run --locked -p izumi-book-cli -- qc /tmp/published/student.docx --require-brand "IZUMI BOOK" --json
```

- `publish` chỉ trả exit 0 khi `audit_docx` PASS với **0 error, 0 warning** (đọc cả `build_warnings.json` cạnh DOCX); có `--assets-dir`, `--require-illustrations`, `--allow-legacy`, `--kanji-ceiling`, `--theme`, `--page`, `--series`.
- `publish` dispatch theo `target.format`: `docx` đi `compile_layout_ir` → `render_ir` → `audit_docx`; `qbank_json` / `studio_manifest` gọi `export_lesson_targets`, ghi JSON vào `<out>/<stable_id>/` (`qbank_chapter_scope.json`, `qbank_questions.json`, hoặc `studio_manifest.json`) — không ghi DOCX; format khác fail-fast. `--assets-dir`/`--require-illustrations` chỉ dành cho target `docx`.
- `compile-ir` từ chối `asset_key` chứa đường dẫn tuyệt đối; minh họa NetaYume tìm theo thứ tự `--assets-dir` → `IZUMI_BOOK_EXTERNAL_ASSETS` → `<repo>/assets`.

### Khóa Design Tokens — luật cứng cho AI

- **Cấm tuyệt đối** tự sửa `crates/izumi-book-core/src/design.rs`, `schemas/design_tokens.v2.json` hoặc hằng `DESIGN_TOKENS_V2_SHA256` (`826452614b026b1192b479b4a7bf8382f1688306dc425aa968783dd741c24c02`) khi chưa có chỉ thị/phê duyệt rõ ràng của tác giả.
- Mọi thay đổi palette/font/style/geometry hợp lệ phải sửa `design.rs` trước, chạy lại `dump-tokens` để sinh `schemas/design_tokens.v2.json`, cập nhật hằng SHA-256 **sau khi tác giả duyệt**, rồi chạy `cargo test --workspace --locked` và `python -m pytest -q tests/test_design_tokens_sync.py`.
- `tests/test_design_tokens_sync.py` khóa 1-1: file JSON khớp live `dump-tokens` + SHA-256; 14 icon `icons.py` (`ICON_META` + `_DRAWERS`) khớp `theme.icons`; 22 `STYLE_SPECS`, 5 `ROLES`, 9 `SECTION_ROLE`/`SECTION_ICON`, `CONTENT_W` và mọi cột bảng trong `design.py` khớp JSON.
- CI job `parity-smoke` chạy `dump-tokens --sha256` và so `schemas/design_tokens.v2.json` với output live để chặn trôi token.

## 2. Pipeline legacy (trước khi chuyển Rust) — vẫn dùng cho booklet cũ

| Bước | Module / hàm | Quyết định gì |
|---|---|---|
| Nguồn | `booklets/bNN/*.json` (local) hoặc script dùng `builder` | Nội dung, thứ tự các mục |
| Trích DOCX có sẵn | `scripts/codify_docx.py` → `extract_docx_blocks` | DOCX → khối JSON (style, run đậm/nghiêng/màu, ảnh, độ rộng cột) |
| Dựng thành phần | `src/izumi_book/compose.py` → `classify_table`, `render_table`, `compose_booklet` | Nhận diện banner, audio, hộp mẫu câu, thẻ chữ Hán, bảng… rồi vẽ bằng đúng một renderer |
| Token thiết kế | `src/izumi_book/design.py` | Nạp từ `schemas/design_tokens.v2.json` (Rust sinh); metric dàn trang Python giữ tại chỗ |
| Sinh DOCX | `src/izumi_book/builder.py`, `kanji.py` | Section, footer, tab bài, ruby, bảng |
| Layout pass | `src/izumi_book/layout.py` → `apply_layout` (gọi từ `postprocess.save_docx`) | Nơi duy nhất quyết định khoảng trắng dọc và ngắt trang quanh bảng |
| QC cấu trúc | `src/izumi_book/qc.py` → `audit_structure` + `izumi-book-rs qc` | File mở được, phân cấp, không đoạn rỗng, màu/font/style/geometry đúng token |

## 3. Nguyên nhân gốc (lịch sử — đã xử lý)

| # | File · hàm | Nguyên nhân | Ảnh hưởng | Cách sửa |
|---|---|---|---|---|
| 1 | `kanji.py` · `kanji_entry` | Xóa sạch ô luyện viết mà không thêm lại đoạn văn; `w:tc` phải kết thúc bằng `w:p` | Word báo file hỏng, QC cũ vẫn PASS | Ô luôn có đoạn văn; `ensure_cell_paragraphs`; QC báo lỗi |
| 2 | `codify_docx.py` · `_get_p_style` | So style **ID** (Word đổi) với **tên** | Toàn bộ đoạn rơi về `GT_Body` | Tra ID → tên qua `styles.xml` |
| 3 | `codify_docx.py` · `BUILDER_TEMPLATE` | Mọi bảng vẽ lại thành lưới chung, độ rộng đoán | Hộp/banner/thẻ chữ Hán biến mất | `compose.py` dùng chung; script mỗi cuốn còn một lời gọi |
| 4 | `codify_docx.py` · `_detect_lesson_section` | Đếm cả banner lẫn tiêu đề là đầu bài | Sai số bài, trang gần trống | Chỉ banner là ranh giới bài |
| 5 | Script sách · `gap()` | Khoảng cách bằng đoạn rỗng | Nhịp dọc không đều | `normalize_flow`, `_paginate_table` |
| 6 | `builder.py` · `setup_document` | Thiếu `compatibilityMode` nên Word chạy kiểu 2007 | Tab bài hụt mép giấy | Chế độ 15; `posOffset` tuyệt đối |
| 7 | `builder.py` · `cell_margins` | Truyền `0.15` (cm) bị cắt thành 0 dxa | Chữ dính viền/tràn lề | Đổi cm sang dxa kèm cảnh báo; `clamp_hanging_indents` |
| 8 | `qc.py` | Chỉ kiểm XML có mặt, không kiểm cấu trúc/bản in | Lỗi 1–5 đều lọt | `audit_structure` + `izumi-book-rs qc` (Whitelist) + `render_check.py` |

## 4. Tương thích & giới hạn đã biết

- Lesson Contract v1 và schema không đổi; JSON khối cũ (thiếu `runs`, `widths_cm`, `img`) vẫn dựng được.
- `python -m izumi_book` giữ nguyên các lệnh cũ; `design.py` giữ nguyên 66 tên công khai, kiểu và giá trị (đã đối chiếu trước/sau PR-5).
- `ROLE_PASTELS` vẫn nhận 4 màu wash v2.0 cũ (`E8F0FE`, `E6F4EA`, `FEF7E0`, `FCEFED`) để phân loại header bảng booklet cũ; 4 mã này chưa có trong payload `dump-tokens`.
- Ảnh minh họa NetaYume và DOCX nháp/phát hành luôn nằm ngoài repo public (`assets/`, `dist/`, hoặc thư mục tạm) theo R05.
- B7–B12 chưa codify hết; QC legacy cần `--allow-legacy` cho 4 màu cũ.
