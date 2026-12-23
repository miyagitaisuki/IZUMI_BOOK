HỢP ĐỒNG GIAO VIỆC HD-20261219-izumi-book-rust-pr3 — PR-3: Layout IR v1, 12 IrBlock, NetaYume Asset Keys & Schema
[1] MỤC TIÊU & PHẠM VI
- Mục tiêu: Xây dựng tầng `layout_ir.rs` trong `izumi-book-core` để biên dịch `BakedBook` + `Target` + `SeriesProfile` + `ThemePack` + `PageSpec` thành `layout_ir.v1.json` đóng kín theo ngữ nghĩa (gồm đủ 12 biến thể `IrBlock` và metadata minh họa `asset_key`/`aspect_hint` theo Mục 2.5), kèm lệnh CLI `compile-ir` và sinh tự động `schemas/layout_ir.v1.schema.json` bằng `schemars`. Chưa thay đổi lệnh `publish` hay viết `render_ir.py` (để PR-4).
- Được sửa: `Cargo.toml`, `Cargo.lock`, `crates/**`, `schemas/layout_ir.v1.schema.json`, `docs/RUST_CORE_MIGRATION_PLAN.md` | Cấm đụng: `src/izumi_book/**`, `schemas/lesson_contract.v1.schema.json`, `tests/test_*.py` cũ, `booklets/**`, `dist/**`, `sources/**`, `assets/**`.
[2] REQ ĐẠT/HỎNG (rớt 1 [BẮT BUỘC] = FAIL)
- REQ-01 [BẮT BUỘC]: `crates/izumi-book-core/src/layout_ir.rs` định nghĩa `LayoutDocument`, `LayoutSection`, `TextSpan`/`TextTone` và đủ 12 biến thể đóng kín của `enum IrBlock` (`LessonBanner`, `AudioStrip`, `SectionHeader`, `Paragraph`, `PatternBox`, `ReadingPassage`, `KanjiCard`, `SemanticTable`, `CultureSplit`, `IllustrationCue`, `CalloutCard`, `FormGrid`), `#[serde(tag = "kind", rename_all = "snake_case")]` và `#[serde(deny_unknown_fields)]` — Kiểm: `cargo test -p izumi-book-core` exit 0.
- REQ-02 [BẮT BUỘC]: `IllustrationCue` và `CultureSplit` xuất đủ `code`, `alt_text`, `aspect_hint` (`single` | `strip_3` | `strip_4`) và `asset_key` chuẩn hóa tất định từ `book_id` + `cue.code` (theo Mục 2.5 `docs/RUST_CORE_MIGRATION_PLAN.md`), tuyệt đối **không** ghi đường dẫn tuyệt đối của máy cá nhân — Kiểm: unit test `layout_ir::tests` kiểm cả ảnh đơn và khung siêu ngang (`>= 3.5:1`).
- REQ-03 [BẮT BUỘC]: Lệnh CLI `izumi-book-rs compile-ir --baked <path> --target <name> --out <path>` (hỗ trợ `--theme`, `--page`, `--series`) chạy tất định (2 lần cho ra cùng 1 SHA-256) và `schemas/layout_ir.v1.schema.json` được sinh tự động bằng `schemars` khớp 100% struct Rust (crate mới phải qua `deny.toml`) — Kiểm: `cargo test --workspace --locked` + `cargo deny check bans licenses sources` exit 0.
- REQ-04 [BẮT BUỘC]: Test tự động **Zero Raw Style** quét toàn bộ JSON đầu ra `layout_ir.v1.json` của bài mẫu khẳng định: `0` mã hex màu (`#[0-9A-Fa-f]{6}` hoặc token màu thô), `0` tên font (`UD Digi Kyokasho`, `Inter 18pt`), `0` trường `widths_cm` / `dxa`, `0` đường dẫn ổ đĩa máy cá nhân (`D:\`, `C:\`, `/Users/`, `/home/`) — Kiểm: `cargo test --workspace --locked` exit 0.
- REQ-05 [BẮT BUỘC]: Đạt chuẩn an toàn Rust G9 (`#![forbid(unsafe_code)]`, Clippy G9 `--lib --bins`, Clippy `--all-targets`, `fmt`, `cargo deny`), giữ nguyên `DESIGN_TOKENS_V2_SHA256` của `design.rs` (`826452614b026b1192b479b4a7bf8382f1688306dc425aa968783dd741c24c02`), Public Guardrails và toàn bộ `pytest` cũ xanh 100% — Kiểm: chạy đủ 7 cổng kiểm exit 0.
[3] CẤM (ràng buộc âm)
- CẤM-01: Không dùng `todo!()`, `unimplemented!()`, `unsafe`, `unwrap`/`expect`/`panic` trong production (`--lib --bins`), không hard-code đường dẫn máy cá nhân hoặc mã màu/cm thô trong `layout_ir.rs`.
- CẤM-02: Không sửa `src/izumi_book/**`, `schemas/lesson_contract.v1.schema.json`, `design.rs`, không xóa/skip test Python hiện có; không ôm `render_ir.py` hay `publish` (PR-4).
- CẤM-03: Không commit `.docx`/`.zip`/file `.py` rác ngoài danh mục (`check_public_guardrails.py`), không dùng `git clean -fdx` (R08).
- CẤM-04: Không tự ý `git push` hoặc báo ĐẠT khi chưa chạy lệnh kiểm thật sau lần sửa cuối.
[4] BẰNG CHỨNG KHI NỘP
- Chạy SAU lần sửa cuối: output thật `cargo fmt --all -- --check`, Clippy G9 + all-targets, `cargo test --workspace --locked`, `cargo deny check bans licenses sources`, `dump-tokens --sha256`, `check_public_guardrails.py`, `python -m pytest -q`, `git status --short`, `git diff --stat`.
- Bảng khai REQ-01..05: ĐẠT/HỎNG/BLOCKED + đường dẫn file/lệnh tái lập (chỉ là lời khai).
[5] ĐIỂM DỪNG & NGHIỆM THU
- Chặng 1 (duy nhất của PR-3): hoàn tất REQ-01..05 → DỪNG CỨNG, nộp bằng chứng, chờ duyệt (cấm nhảy sang PR-4).
- Không làm được mục nào: ghi `BLOCKED: <lý do + đã thử gì>`; khai ĐẠT sai = vi phạm nặng.
- Nghiệm thu: `/con-do` đọc trực tiếp `contracts/HD-20261219-izumi-book-rust-pr3.md`, tự chạy lại từng REQ và kiểm CẤM-01..04.
