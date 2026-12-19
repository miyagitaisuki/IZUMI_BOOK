# KẾ HOẠCH CHUYỂN ĐỔI LÕI ĐIỀU PHỐI SANG RUST — IZUMI BOOK

**Ngày lập:** 2026-12-19 (cập nhật sau vòng soi `/con-do` chống khóa cứng)  
**Phạm vi:** Kiến trúc lai **Rust Core (Design Tokens, Bake, Layout IR, XML QC) + Thin Python DOCX Renderer** cho `IZUMI_BOOK`, nhằm khóa cứng chuẩn thiết kế bằng trình biên dịch để chống AI tự ý chế giao diện, nhưng vẫn mở đường chính ngạch cho tác giả khi tạo giáo trình mới, đổi style, đổi khổ giấy hay đổi cấu trúc bài.  
**Liên kết liên quan:** [`docs/PUBLISHING_ARCHITECTURE.md`](./PUBLISHING_ARCHITECTURE.md), [`docs/UPGRADE_ARCHITECTURE_PLAN.md`](./UPGRADE_ARCHITECTURE_PLAN.md), [`docs/ECOSYSTEM_INTEGRATION.md`](./ECOSYSTEM_INTEGRATION.md).

---

## 1. Bối cảnh & Nguyên nhân Gốc (Vì sao cần lõi Rust)

Qua quá trình vận hành nhiều PR liên tiếp với nhiều AI agent trên `src/izumi_book/`, tầng lõi Python hiện tại bộc lộ 3 điểm yếu cấu trúc khiến giao diện sách dễ bị trôi (AI drift):

1. **Token thiết kế lỏng lẻo (`src/izumi_book/design.py`):** Màu sắc (`BLUE`, `RED`, `G_BLUE`…), font chữ và độ rộng bảng chỉ là chuỗi `str` / `tuple` thuần kèm chú thích nhắc nhở. Python không chặn ở bước biên dịch nếu AI tự truyền mã hex mới hoặc thay đổi bố cục cục bộ.
2. **Cổng QC (`src/izumi_book/qc.py`) thiếu Whitelist thiết kế:** Bộ kiểm XML hiện mới rà soát cấu trúc cơ bản (`fontTable.xml`, `cantSplit`, `0 dxa tcMar`, `ThumbTab`, footer, `<w:ruby>`, thuật ngữ cấm), chưa đối chiếu toàn bộ màu nền (`w:shd`), màu chữ (`w:color`), viền (`w:bdr`), font chữ và `w:pStyle` thực tế trong `document.xml` với bảng token chuẩn.
3. **Biên giới giữa nội dung và trình bày chưa đóng kín:** `lesson_blocks.py` đang nhúng trực tiếp mã màu (`RED`, `BLUE_LIGHT`, `PLACEHOLDER_FILL`) vào khối JSON trung gian, còn `compose.py` phải phân loại ngược lại thành phần bảng; đồng thời `cli.py` vẫn cho phép nạp script `.py` bài học có thể gọi thẳng API `python-docx`.

**Nguyên tắc thiết kế kép:** **Khóa chặt tay AI** (không cho AI đưa màu/font/bố cục tự do từ dữ liệu bài học), nhưng **mở đường chính ngạch cho tác giả** thông qua `ThemePack`, `PageSpec`, `SectionKind` và `SeriesProfile` được trình biên dịch Rust kiểm tra tính đầy đủ (`exhaustive match`).

---

## 2. Kiến trúc Lai: Rust Core + Thin Python DOCX Renderer

### 2.1. Luồng dữ liệu 4 chặng

```text
[Lesson JSON + registry.json + book_publication.yaml]
   │
   ▼  Chặng 1 — Contract & Bake (Rust: izumi-book-core)
      • Validate Lesson Contract theo SeriesProfile (#[serde(deny_unknown_fields)])
      • Cấp & khóa permanent stable_id (có namespace series cho bộ mới), sinh phụ lục
      • Xuất studio_manifest.json & qbank_chapter_scope.json
   │
   ▼  Chặng 2 — Layout IR Compiler (Rust: izumi-book-core)
      • Biên dịch BakedBook + Target + ThemePack + PageSpec -> layout_ir.v1.json + design_tokens.v2.json
      • IR ĐÓNG KÍN theo ngữ nghĩa: tuyệt đối KHÔNG chứa mã màu hex, tên font, độ rộng cm thô
   │
   ├──► Chặng 3a — Thin DOCX Renderer (Python: src/izumi_book/renderer/render_ir.py)
   │       • Đọc layout_ir.v1.json + design_tokens.v2.json
   │       • Gọi trực tiếp helper trong builder.py / kanji.py / postprocess.py
   │       • Xuất *.docx + build_warnings.json
   │
   ├──► Chặng 3b — Typst PDF Renderer (Wave 4, thuần Rust)
   │       • Biên dịch thẳng layout_ir.v1.json -> .typ -> PDF in ấn (facing pages)
   │
   ▼  Chặng 4 — XML & Token QC Gate (Rust: izumi-book-cli qc)
      • Quét ZIP/XML bằng `zip` + `roxmltree`
      • Toàn bộ luật 14 điểm của qc.py + 4 Whitelist lấy trực tiếp từ ThemePack & PageSpec
```

### 2.2. Chi tiết các module Rust (`crates/izumi-book-core`)

| Module | Trách nhiệm chính | Cơ chế chống AI drift & chống tự trói tay |
| :--- | :--- | :--- |
| `design.rs` | SSOT tách 2 lớp: (1) Lớp ngữ nghĩa đóng kín (`PedagogyRole`, `StyleId` 22 style, `IconToken`, `SectionKind`, `TableKind`); (2) **`ThemePack` (`enum ThemeId`)** chứa bảng màu/font/gradient cụ thể (mặc định `IzumiStyleV2`) và **`PageSpec`** (`A4` 16.7 cm, `B5`…) với độ rộng cột lưu theo **tỉ lệ phần trăm** thay vì cm cứng hay chuỗi tiêu đề tiếng Việt. Kèm khóa **SHA-256 snapshot** cho `design_tokens.v2.json`. | AI không thể chế màu/font/style mới. Khi tác giả tạo `ThemeId` mới hay thêm `SectionKind` mới, `match` vét cạn của Rust ép khai báo đủ 100% màu, font, icon và tiêu đề. Bất kỳ thay đổi lén nào trong `design.rs` đều làm đổi mã SHA-256 và làm nổ đỏ `cargo test` ngay lập tức. |
| `series.rs` *(PR-2)* | **`SeriesProfile`** định nghĩa quy chuẩn riêng cho từng bộ giáo trình: `series_code`, regex `book_id`, `kanji_ceiling` (N5/N4 = 5, N3 = 6 theo `n3_builder.py`, Du lịch = 0), `goals_per_lesson`, `section_order` (danh sách & thứ tự `SectionKind` tự đánh số `1..N`), danh sách phụ lục, `locale` nhãn UI (`vi`/`en`/`ja`), `banned_terms`, `cast_policy`, `illustration_style`, `art_direction`, `preview_code_range`. | Cho phép mở bộ giáo trình mới (ví dụ: Tiếng Nhật Du lịch, N2 học thuật) mà không sửa code lõi; giữ nguyên tương thích ngược 100% cho bộ 21 cuốn N5–N3 (kể cả `n3_builder.py`). |
| `contract.rs` *(PR-2)* | Struct tương thích `schemas/lesson_contract.v1.schema.json` (bất biến cho 21 cuốn N5–N3 để bảo vệ `IZUMI_STUDIO_RUST` và `demix`) + hỗ trợ mở rộng `v2` cho các bộ ngoài JLPT (các khối `dialogues`, `kanji`, `reading`, `audio_manifest` kiểm bắt buộc theo `SeriesProfile`). | `#[serde(deny_unknown_fields)]` chặn trường tự chế; `course_code` và `stable_id` của bộ sách mới có tiền tố `series_code` tránh đụng độ trên `demix`/`QBank`. |
| `bake.rs` *(PR-2)* | Chuyển đổi logic `bake.py`: nhận diện entity theo nội dung (`SAME = 0.85`, `MAYBE = 0.60`), trả lỗi `BakeDoubt` khi mơ hồ, khóa file registry trước khi ghi, sinh phụ lục theo `SeriesProfile`. | Bảo toàn tính bất biến `stable_id` khi thêm/xóa/đảo vị trí câu hỏi. |
| `publication.rs` & `preflight.rs` *(PR-2)* | Đọc `book_publication.yaml` (chọn `series`, `theme`, `page_spec`; cấm trùng key; cấm bản `student` lộ đáp án/ghi chú giáo viên; cấm trùng tên target không phân biệt hoa thường trên Windows) và chạy kiểm tra trước phát hành. | Chặn lỗi cấu hình trước khi dựng DOCX. |
| `layout_ir.rs` *(PR-3)* | Biên dịch `BakedBook` thành `LayoutDocument` gồm các `IrBlock` ngữ nghĩa đóng kín (`LessonBanner`, `AudioStrip`, `SectionHeader`, `PatternBox`, `KanjiCard`, `SemanticTable`, `CultureSplit`, `Paragraph`, và 2 khối mở rộng có kiểm soát `CalloutCard` / `FormGrid` cho phiếu mẫu/bảng biểu thực tế), kèm sinh `schemas/layout_ir.v1.schema.json` bằng `schemars`. | Cắt đứt hoàn toàn đường truyền mã màu/cm tự do, vẫn có lối thoát an toàn cho mẫu biểu thực tế (dùng đúng token của `ThemePack`). |
| `qc.rs` *(PR-1)* | Thực thi toàn bộ luật hiện có của `src/izumi_book/qc.py` kèm **4 cổng Whitelist thiết kế** lấy động từ `ThemePack` + `PageSpec`. Hỗ trợ cờ `--theme`, `--page`, `--kanji-ceiling`, `--allow-legacy` (cho cuốn cũ B7–B12) và `--json`. | Bất kỳ màu, font, style hoặc độ rộng bảng ngoài chuẩn nào đều bị trả `FAIL` đỏ lập tức. |

### 2.3. Bốn cổng Whitelist mới trong `qc.rs`

1. **Color Whitelist:** Quét mọi `w:shd/@w:fill`, `w:color/@w:val`, `w:bdr/@w:color` trong `word/document.xml`, header và footer. Mặc định (**Strict Style v2**) chỉ chấp nhận bảng màu của `ThemePack` đang chọn (cùng giá trị trung tính `auto`, `FFFFFF`, `000000`). Cờ `--allow-legacy` mở thêm 4 màu cũ (`LEGACY_RED`, `LEGACY_BLUE`, `LEGACY_BLUE_LIGHT`, `LEGACY_PLACEHOLDER_FILL`) chỉ dùng tạm cho B7–B12 chưa codify xong.
2. **Font Whitelist:** Mọi `w:rFonts` trong `word/document.xml` chỉ được phép thuộc danh sách font của `ThemePack` (mặc định họ `UD Digi Kyokasho NP` và `Inter 18pt`).
3. **Style Whitelist:** Mọi `w:pStyle` tham chiếu phải ánh xạ về đúng 22 style chuẩn trong `StyleId` của `design.rs`.
4. **Geometry & Kinsoku Check:** Tổng độ rộng cột bảng không vượt `PageSpec.content_width_cm()` (kèm dung sai làm tròn dxa) và xác nhận `w:kinsoku` trong `word/settings.xml`.
5. **Design-Token SHA-256 Snapshot Lock (chống AI tự sửa `design.rs`):** Một unit test bắt buộc trong `izumi-book-core` xuất chuỗi JSON chuẩn hóa (deterministic key order) của `design_tokens.v2.json`, tính **SHA-256** và so sánh với hằng số khóa cứng đã được tác giả duyệt (kèm lệnh `dump-tokens --sha256` để tác giả kiểm tra). Mọi chỉnh sửa dù chỉ 1 ký tự mã màu, font hay tỉ lệ cột trong `design.rs` đều làm `cargo test` báo **FAIL**; AI bị cấm tự cập nhật hằng số SHA-256 này nếu không có chỉ thị rõ ràng của tác giả.

### 2.4. Thin Python DOCX Renderer (`src/izumi_book/renderer/render_ir.py`)

* Nhận `layout_ir.v1.json` và `design_tokens.v2.json` do `izumi-book-rs` sinh ra.
* Điều phối theo `match block["kind"]` gọi trực tiếp các helper dựng XML đã ổn định trong `builder.py`, `kanji.py`, và kết thúc bằng `postprocess.save_docx` (`layout.apply_layout`).
* Đối chiếu 1-1 danh sách 14 icon trong `src/izumi_book/icons.py` với `IconToken` từ `design_tokens.v2.json` trong CI.
* Giữ nguyên `compose.py` và `n3_builder.py` trong thời gian chuyển đổi cho các cuốn legacy / N3 tới khi đường IR thay thế hoàn toàn.

---

## 3. Cấu trúc Thư mục Mục tiêu

```text
IZUMI_BOOK/
├── Cargo.toml                       # Rust workspace (resolver = "2")
├── Cargo.lock                       # Khóa phiên bản dependency
├── crates/
│   ├── izumi-book-core/             # Thư viện lõi thuần Rust
│   │   ├── Cargo.toml
│   │   └── src/
│   │       ├── lib.rs
│   │       ├── design.rs            # PR-1: ThemePack, PageSpec, SectionKind, TableKind, StyleId, Whitelist
│   │       ├── qc.rs                # PR-1: OOXML 14-point + 4 Whitelist
│   │       ├── series.rs            # PR-2: SeriesProfile (21 cuốn N5-N3, N3 6-kanji, giáo trình mới)
│   │       ├── contract.rs          # PR-2: Lesson Contract v1 (+ nền v2) & exporters
│   │       ├── bake.rs              # PR-2: Permanent stable_id + registry lock
│   │       ├── publication.rs       # PR-2: book_publication.yaml parser
│   │       ├── preflight.rs         # PR-2: Pre-release checks
│   │       └── layout_ir.rs         # PR-3: BakedBook -> LayoutDocument IR
│   └── izumi-book-cli/              # Binary `izumi-book-rs`
│       ├── Cargo.toml
│       └── src/main.rs              # PR-1: qc, dump-tokens | PR-2+: bake, preflight, compile-ir, publish
├── schemas/
│   ├── lesson_contract.v1.schema.json
│   └── layout_ir.v1.schema.json     # PR-3: Sinh tự động từ Rust (schemars)
├── src/izumi_book/                  # Python package (giữ tương thích ngược)
│   ├── design.py                    # PR-5: đọc từ design_tokens.v2.json do Rust sinh
│   ├── renderer/
│   │   ├── __init__.py
│   │   └── render_ir.py             # PR-4: Thin DOCX renderer nhận layout_ir.v1.json
│   ├── builder.py
│   ├── kanji.py
│   ├── layout.py
│   ├── postprocess.py
│   ├── compose.py                   # Giữ cho booklet legacy
│   ├── n3_builder.py                # Giữ tương thích cho tới khi PR-4 phủ đủ 9 mục N3
│   └── cli.py                       # Giữ tương thích lệnh `python -m izumi_book`
├── tests/
│   ├── test_parity_rust_py.py       # PR-2: Golden parity test Rust vs Python
│   └── ...
└── .github/workflows/ci.yml         # Chạy song song Rust (fmt/clippy/test) & Python (guardrails/pytest)
```

**Rào chắn Public Repo (R05 & R08):**
* Thêm `/target/` vào `.gitignore` ngay từ PR-1 để không bao giờ đẩy artifact biên dịch Rust vượt ngưỡng 5 MB lên GitHub Public.
* Toàn bộ thư mục nội dung riêng tư (`booklets/`, `sources/`, `dist/`, `assets/`, `archive/`, `local_docs/`) giữ nguyên chính sách ngoài Git.

---

## 4. Lộ trình 5 PR Cuốn chiếu (Không Gián đoạn Làm Sách)

Mọi PR tuân thủ mô hình *Strangler Fig*: giữ xanh toàn bộ CI hiện có (`scripts/check_public_guardrails.py`, `pytest -q`, smoke test bài mẫu) và không cắt đường cũ cho tới khi đường mới chứng minh đạt 100% tương đương.

| PR | Mục tiêu & Phạm vi | Ảnh hưởng tới việc làm sách | Điều kiện PASS (Gate) |
| :--- | :--- | :--- | :--- |
| **PR-1 (Gọn)** | Dựng Cargo workspace, `design.rs` (`ThemePack` Style v2 + `PageSpec` A4/B5 với cột tỉ lệ % + `SectionKind` + `dump-tokens` + test khóa **SHA-256 snapshot** cho `design_tokens.v2.json`), `qc.rs` (14 điểm + 4 Whitelist + `--allow-legacy` + `--kanji-ceiling`), cập nhật `.gitignore` (`/target/`) và CI. **Chưa đưa `SeriesProfile` hay đổi schema v1.** | **Không đụng 1 dòng Python nào.** Dùng ngay `izumi-book-rs qc` làm cổng chặn AI chế giao diện cho bộ 21 cuốn và chặn luôn việc AI tự sửa `design.rs`. | `cargo fmt --check`, `cargo clippy -- -D warnings`, `cargo test` xanh (gồm test khóa SHA-256); `izumi-book-rs qc` khớp `qc.py` trên `izumi_sample.docx` và bắt 100% test bơm màu/font/style lạ; `check_public_guardrails.py` & `pytest -q` xanh. |
| **PR-2** | Thêm `series.rs` (`SeriesProfile` cho 21 cuốn N5–N3, phủ quy tắc N3 `6 kanji` + nhãn register của `n3_builder.py`, và mở đường cho giáo trình mới), chuyển `contract.rs`, `bake.rs`, `publication.rs`, `preflight.rs` sang Rust + thêm `tests/test_parity_rust_py.py`. | Pipeline Python vẫn hoạt động song song làm chuẩn đối chiếu; `lesson_contract.v1` giữ nguyên tương thích 100%. | Đầu ra JSON (`baked_book.json`, `studio_manifest.json`, `qbank_chapter_scope.json`) của Rust khớp 100% với Python trên bộ bài mẫu. |
| **PR-3** | Xây dựng `layout_ir.rs` (gồm `CalloutCard`/`FormGrid`), lệnh `compile-ir` và sinh `schemas/layout_ir.v1.schema.json`. | Chưa thay đổi lệnh `publish` hiện hành. | `baked_book.json` bài mẫu biên dịch ra `layout_ir.v1.json` hợp lệ 100% theo schema, 0 mã hex màu, 0 độ rộng cm thô. |
| **PR-4** | Viết `src/izumi_book/renderer/render_ir.py` (phủ cả N5–N4 và 9 mục N3) và nối `izumi-book-rs publish` gọi Python renderer + tự chạy `qc` ở cuối lệnh. | Cuốn cũ tiếp tục chạy đường legacy; cuốn mới đi trọn luồng Rust → IR → Python Renderer → Rust QC. | DOCX từ luồng mới đạt `0 error, 0 warning` trên `izumi-book-rs qc` (Strict Style v2) và qua `scripts/render_check.py`. |
| **PR-5** | Cho `src/izumi_book/design.py` đọc trực tiếp từ `design_tokens.v2.json`, đồng bộ test 1-1 `icons.py` với `IconToken`, cập nhật `docs/PUBLISHING_ARCHITECTURE.md` & `AGENTS.md`, giữ `python -m izumi_book` làm vỏ bọc tương thích. | Thói quen gọi lệnh của tác giả và các script cục bộ không bị gãy. | Toàn bộ `cargo test`, `pytest -q`, `check_public_guardrails.py` và CI smoke test đều PASS. |

---

## 5. Khả năng Mở rộng cho Wave 4 (Typst & Đa nền tảng)

Khi `layout_ir.v1.json` đã ổn định sau PR-4:
* **Nhánh PDF in ấn (Typst):** Bổ sung trực tiếp module `typst_emit.rs` trong `izumi-book-core` để biên dịch `LayoutDocument -> .typ` mà không phụ thuộc Python hay Microsoft Word.
* **Nhánh H5P / LMS:** Tái sử dụng trực tiếp struct đã xác thực trong `contract.rs` để xuất gói `h5p.json` và HTML gắn `lang="ja"`.
