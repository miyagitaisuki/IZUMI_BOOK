HỢP ĐỒNG GIAO VIỆC HD-20261219-izumi-book-rust-pr2 — PR-2: SeriesProfile, Contract, Bake, Publication, Preflight & Parity
[1] MỤC TIÊU & PHẠM VI
- Mục tiêu: Chuyển tầng `SeriesProfile` + Contract v1 + Bake + Publication + Preflight sang Rust Core (`izumi-book-core` & `izumi-book-cli`) và đối chiếu 100% JSON parity với Python, giữ nguyên pipeline Python & schema v1.
- Được sửa: `Cargo.toml`, `Cargo.lock`, `crates/**`, `tests/test_parity_rust_py.py`, `.github/workflows/ci.yml` | Cấm đụng: `src/izumi_book/**`, `schemas/**`, `booklets/**`, `dist/**`, `sources/**`, `assets/**`.
[2] REQ ĐẠT/HỎNG (rớt 1 [BẮT BUỘC] = FAIL)
- REQ-01 [BẮT BUỘC]: `series.rs` khóa `SeriesProfile` (bộ 21 cuốn N5–N3 mặc định phủ N3 `6 kanji` + register, và hỗ trợ tạo bộ mới có namespace `series_code`) — Kiểm: `cargo test -p izumi-book-core` exit 0.
- REQ-02 [BẮT BUỘC]: `contract.rs` + `bake.rs` port đủ `contracts.py` & `bake.py` (`stable_id`, `SAME=0.85`/`MAYBE=0.60`, `BakeDoubt`, registry lock, phụ lục A–F, `aivis` only) — Kiểm: `cargo test --workspace --locked` exit 0.
- REQ-03 [BẮT BUỘC]: `publication.rs` + `preflight.rs` + CLI (`export-contract`, `bake`, `preflight`) port đủ luật kiểm YAML/Windows case-collision/print_spec/alt_text/raw ruby — Kiểm: `cargo test --workspace --locked` exit 0.
- REQ-04 [BẮT BUỘC]: `tests/test_parity_rust_py.py` chứng minh JSON đầu ra Rust (`baked_book`, `studio_manifest`, `qbank_chapter_scope`, `preflight`) khớp 100% với Python trên bài mẫu — Kiểm: `python -m pytest -q` exit 0.
- REQ-05 [BẮT BUỘC]: Đạt chuẩn an toàn Rust G9 (`#![forbid(unsafe_code)]`, Clippy G9, `fmt`, `cargo deny`) & Public Guardrails (không đổi `DESIGN_TOKENS_V2_SHA256`) — Kiểm: chạy đủ 5 lệnh gate exit 0.
[3] CẤM (ràng buộc âm)
- CẤM-01: Không dùng `todo!()`, `unimplemented!()`, `unsafe`, `unwrap`/`expect`/`panic` trong production (`--lib --bins`), không mock parity test hay sửa mã khóa SHA-256 của `design.rs`.
- CẤM-02: Không sửa `src/izumi_book/**`, `schemas/lesson_contract.v1.schema.json`, không xóa/skip test Python hiện có; không ôm `layout_ir.rs` (PR-3).
- CẤM-03: Không commit `.docx`/`.zip`/file `.py` rác ngoài danh mục (`check_public_guardrails.py`), không dùng `git clean -fdx` (R08).
- CẤM-04: Không tự ý `git push` hoặc báo ĐẠT khi chưa chạy lệnh kiểm thật sau lần sửa cuối.
[4] BẰNG CHỨNG KHI NỘP
- Chạy SAU lần sửa cuối: output thật `cargo fmt --all -- --check`, Clippy G9 + all-targets, `cargo test --workspace --locked`, `cargo deny check bans licenses sources`, `check_public_guardrails.py`, `python -m pytest -q`, `git status --short`, `git diff --stat`.
- Bảng khai REQ-01..05: ĐẠT/HỎNG/BLOCKED + đường dẫn file/lệnh tái lập (chỉ là lời khai).
[5] ĐIỂM DỪNG & NGHIỆM THU
- Chặng 1 (duy nhất của PR-2): hoàn tất REQ-01..05 → DỪNG CỨNG, nộp bằng chứng, chờ duyệt (cấm nhảy sang PR-3).
- Không làm được mục nào: ghi `BLOCKED: <lý do + đã thử gì>`; khai ĐẠT sai = vi phạm nặng.
- Nghiệm thu: `/con-do` đọc trực tiếp `contracts/HD-20261219-izumi-book-rust-pr2.md`, tự chạy lại từng REQ và kiểm CẤM-01..04.

## KẾT QUẢ NGHIỆM THU 2026-12-19
- **Trạng thái cuối:** `PASS-L1 (độ tin cậy thấp — tự kiểm)` · 0 vòng vá · 0 `KHAI SAI` · 0 Blocker · 0 Warning · 3 Nitpick.
- **Ma trận rút gọn:**
  - `REQ-01` [BẮT BUỘC]: ✓ Đạt (`series.rs` + 7 unit tests PASS, gồm `IzumiJlpt21` phủ N3 6 kanji + 3 nhãn register và bộ mới Du lịch có `series_code`).
  - `REQ-02` [BẮT BUỘC]: ✓ Đạt (`contract.rs` + `bake.rs` với `deny_unknown_fields`, `aivis`, `SAME=0.85`/`MAYBE=0.60`, `BakeDoubt` exit 3, `registry_lock`, phụ lục A–F; `cargo test --workspace --locked` 97 passed, 0 failed).
  - `REQ-03` [BẮT BUỘC]: ✓ Đạt (`publication.rs` + `preflight.rs` + 3 subcommand CLI `export-contract`, `bake`, `preflight`; đủ luật YAML trùng key, case-collision Windows, student không lộ đáp án/ghi chú, `print_spec`, `alt_text`, raw ruby).
  - `REQ-04` [BẮT BUỘC]: ✓ Đạt (`tests/test_parity_rust_py.py` 8 byte-level parity tests PASS trong `python -m pytest -q`: 171 passed).
  - `REQ-05` [BẮT BUỘC]: ✓ Đạt (`cargo fmt`, Clippy G9, Clippy all-targets, `cargo deny`, `check_public_guardrails.py` 92 files 0 violations, SHA-256 `design.rs` giữ nguyên `826452614b026b1192b479b4a7bf8382f1688306dc425aa968783dd741c24c02`).
  - `CẤM-01..04` [BẮT BUỘC]: ✓ Đạt (0 `todo!`/`unimplemented!`/`allow(dead_code)`/`unsafe`; 0 thay đổi trong `src/izumi_book/` và `schemas/`; không commit/push).

