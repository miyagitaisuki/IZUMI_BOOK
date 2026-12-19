# IZUMI BOOK

**IZUMI BOOK** là hệ thống biên soạn, chuẩn hóa định dạng và kiểm định chất lượng (QC) tự động cho bộ giáo trình tiếng Nhật **21 cuốn (JLPT N5 → N4 → N3)** thuộc **Hệ sinh thái Izumi**.

> **Lưu ý về Public Repo:** Repo GitHub `miyagitaisuki/IZUMI_BOOK` chỉ lưu mã nguồn engine (`src/izumi_book/`, `crates/`), JSON Schema & token snapshot (`schemas/`), tài liệu quy chuẩn & lộ trình (`docs/`), bài mẫu minh họa (`examples/`), bộ test (`tests/`) và CI. Toàn bộ nội dung chi tiết 21 cuốn (`booklets/`), sách nguồn bản quyền (`sources/`), thành phẩm xuất bản (`dist/`), kho ảnh (`assets/`) và bản lưu trữ (`archive/`) được giữ cục bộ ngoài cây Git qua `.gitignore`.

## Kiến trúc hiện tại — Hybrid Rust Core + Thin Python DOCX Renderer

- **Rust core** (`crates/izumi-book-core`, CLI `izumi-book-rs`): SSOT thiết kế `design.rs` (ThemePack Style v2 + PageSpec A4/B5 + 22 style + 14 icon), `SeriesProfile`, Lesson Contract, `bake` (stable_id cố định), `preflight`, Layout IR (`layout_ir.rs`), `publish` (Rust → IR → Python renderer → Rust QC Strict Style v2) và `qc` XML 14 điểm + 4 Whitelist.
- **Token snapshot khóa cứng:** `schemas/design_tokens.v2.json` sinh bằng `izumi-book-rs dump-tokens`; SHA-256 canonical `826452614b026b1192b479b4a7bf8382f1688306dc425aa968783dd741c24c02`. `src/izumi_book/design.py` nạp trực tiếp từ file này; **cấm AI tự sửa** `crates/izumi-book-core/src/design.rs`, `schemas/design_tokens.v2.json` hay hằng SHA-256 khi chưa có phê duyệt của tác giả.
- **Thin Python renderer:** `src/izumi_book/renderer/render_ir.py` đọc `layout_ir.v1.json` + `design_tokens.v2.json`, phủ 12 `IrBlock` qua helper `builder.py`/`kanji.py`/`icons.py`, chèn ảnh NetaYume đơn hoặc dải ô `_p01.._p04` (chỉ `.png`/`.jpg`, fallback `[HÌNH <code>]`, `--require-illustrations`), kết thúc bằng `postprocess.save_docx`.
- **Vỏ tương thích:** `python -m izumi_book` (`cli.py`), `compose.py`, `n3_builder.py` và các booklet legacy vẫn chạy như cũ.

## Kiến trúc thư mục

- `crates/izumi-book-core/` — Lõi Rust: `design`, `series`, `contract`, `bake`, `publication`, `preflight`, `layout_ir`, `qc`.
- `crates/izumi-book-cli/` — Binary `izumi-book-rs`: `dump-tokens`, `qc`, `export-contract`, `bake`, `preflight`, `compile-ir`, `dump-ir-schema`, `publish`.
- `src/izumi_book/` — Package Python tương thích (`design`, `renderer/render_ir`, `compose`, `layout`, `builder`, `kanji`, `postprocess`, `syllabus`, `qc`, `contracts`, `cli`, `config`).
- `schemas/lesson_contract.v1.schema.json`, `schemas/layout_ir.v1.schema.json`, `schemas/design_tokens.v2.json` — Hợp đồng dữ liệu & snapshot token khóa cứng.
- `docs/` — Bộ tài liệu Single Source of Truth:
  - [ROADMAP.md](docs/ROADMAP.md) — Lộ trình dài hạn cuốn chiếu N5 → N4 → N3 (21 cuốn, 168 bài, 640 Kanji theo OpenJLPT).
  - [STYLE_GUIDE.md](docs/STYLE_GUIDE.md) — Quy chuẩn 14 điểm Format Parity (N5–N4) & kiến trúc 9 mục N3.
  - [PUBLISHING_ARCHITECTURE.md](docs/PUBLISHING_ARCHITECTURE.md) — Kiến trúc Hybrid Rust Core + Thin Python Renderer, lệnh `izumi-book-rs` & luật khóa Design Tokens.
  - [RUST_CORE_MIGRATION_PLAN.md](docs/RUST_CORE_MIGRATION_PLAN.md) — Kế hoạch 5 PR chuyển lõi điều phối sang Rust.
  - [CURRICULUM_21_BOOKS.md](docs/CURRICULUM_21_BOOKS.md) — Tổng quan phân bổ 21 cuốn & ma trận trạng thái.
  - [WORKFLOW_AND_QC.md](docs/WORKFLOW_AND_QC.md) — Quy trình biên soạn 5 checkpoint & kiểm định tự động.
  - [QC_GUIDE_FOR_AI.md](docs/QC_GUIDE_FOR_AI.md) — Sổ tay QC cho AI: 6 bộ kiểm, lệnh thật, bảng tra lỗi & điều kiện PASS.
  - [CONTENT_MODERNIZATION_PLAYBOOK.md](docs/CONTENT_MODERNIZATION_PLAYBOOK.md) — Quy trình nâng cấp giáo trình cũ → mới: 3 mức L1–L3, 8 chặng, thang severity, scorecard & nguồn tham khảo.
  - [MULTI_SOURCE_CURRICULUM_PLAN.md](docs/MULTI_SOURCE_CURRICULUM_PLAN.md) — Kế hoạch 21 cuốn từ nhiều nguồn: chốt 1–6 N5 / 7–12 N4 / 13–21 N3, quy trình R0–R5, 4 mode chuyển đổi & tích hợp test.
  - [ECOSYSTEM_INTEGRATION.md](docs/ECOSYSTEM_INTEGRATION.md) — Tích hợp `IZUMI_STUDIO_RUST`, `textts` (AivisSpeech) và `demix`/`QBank`.
- `examples/sample_publication/` — Bài mẫu 2 bài cho luồng `bake` → `compile-ir` → `publish` (Rust core + renderer).
- `examples/sample_lesson/` — Bài mẫu Public sạch (0 cảnh báo, không chứa nội dung bản quyền).
- `tests/` & `scripts/check_public_guardrails.py` — Bộ kiểm thử tự động (gồm `tests/test_design_tokens_sync.py` khóa 1-1 token/icon/design) & rào chắn chống rò rỉ file nặng/bản quyền.

## Khởi chạy nhanh

```bash
# Cài đặt môi trường phát triển
python -m pip install -e ".[dev]"

# Rust core: kiểm SHA-256 token khóa cứng & đồng bộ design_tokens.v2.json
cargo run --locked -p izumi-book-cli -- dump-tokens --sha256
python -m pytest -q tests/test_design_tokens_sync.py

# Dựng banner + 2 bài mẫu Rust → IR → DOCX → Rust Strict Style v2 QC (0 error, 0 warning)
TMP="$(mktemp -d)"
cargo run --locked -p izumi-book-cli -- bake examples/sample_publication/lesson_01.json examples/sample_publication/lesson_02.json --registry "$TMP/registry.json" --new-registry --out-dir "$TMP/baked"
cargo run --locked -p izumi-book-cli -- publish --baked "$TMP/baked/baked_book.json" --publication examples/sample_publication/book_publication.yaml --target docx_student --out "$TMP/published/student.docx"
cargo run --locked -p izumi-book-cli -- qc "$TMP/published/student.docx" --require-brand "IZUMI BOOK" --json

# Vỏ Python tương thích: dựng bài mẫu Public + xuất 3 JSON contracts
python examples/sample_lesson/build_sample_lesson.py --out "$TMP/izumi_sample.docx" --contracts-dir "$TMP/izumi_contracts"
python -m izumi_book qc "$TMP/izumi_sample.docx" --require-brand "IZUMI BOOK"

# Kiểm tra rào chắn Public & toàn bộ pytest
python scripts/check_public_guardrails.py
python -m pytest -q
```
