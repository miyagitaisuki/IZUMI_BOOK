HỢP ĐỒNG GIAO VIỆC HD-20261219-izumi-book-rust-pr1-v3 — PR-1: Cargo Workspace, ThemePack/SHA-256 Lock & XML QC Gate
[1] MỤC TIÊU & PHẠM VI
- Mục tiêu: Dựng Rust workspace (`izumi-book-core`, `izumi-book-cli`) khóa `ThemePack` (Style v2) + chốt SHA-256 snapshot cho `design_tokens.v2.json`, `PageSpec` (A4/B5, cột tỉ lệ %), `SectionKind` và cổng QC XML Whitelist (`qc.rs`); chưa đụng Python hay `SeriesProfile` (để PR-2).
- Được sửa: `Cargo.toml`, `Cargo.lock`, `crates/**`, `.gitignore`, `.github/workflows/ci.yml` | Cấm đụng: `src/izumi_book/**`, `schemas/**`, `booklets/**`, `dist/**`, `sources/**`, `assets/**`.
[2] REQ ĐẠT/HỎNG (rớt 1 [BẮT BUỘC] = FAIL)
- REQ-01 [BẮT BUỘC]: `design.rs` khóa `ThemeId::IzumiStyleV2` (màu/font/22 `StyleId`/5 `PedagogyRole`/14 `IconToken`), `PageSpec` (`A4` 16.7 cm, `B5`, cột tỉ lệ %), `SectionKind`, lệnh `dump-tokens` (`--sha256`) và unit test khóa **SHA-256 snapshot** của `design_tokens.v2.json` — Kiểm: `cargo test -p izumi-book-core` exit 0.
- REQ-02 [BẮT BUỘC]: `izumi-book-rs qc` kiểm đủ luật `qc.py` + 4 Whitelist lấy từ `ThemePack` (màu `w:shd`/`w:color`/`w:bdr`, font, style, tổng độ rộng bảng & `w:kinsoku`), có cờ `--allow-legacy`, `--kanji-ceiling` (mặc định 5, N3 dùng 6) & `--json` — Kiểm: `cargo test --workspace` gồm test bắt màu/font/style lạ.
- REQ-03 [BẮT BUỘC]: Kết quả `izumi-book-rs qc` trên bài mẫu khớp `python -m izumi_book qc` (`PASS`, 0 error, 0 warn) — Kiểm: build `examples/sample_lesson/build_sample_lesson.py` rồi chạy cả 2 lệnh QC.
- REQ-04 [BẮT BUỘC]: Build/lint Rust sạch, thêm `/target/` vào `.gitignore`, thêm job Rust vào `.github/workflows/ci.yml` — Kiểm: `cargo fmt --check && cargo clippy --workspace --all-targets -- -D warnings`.
- REQ-05 [BẮT BUỘC]: Rào chắn Public Repo và bộ test Python cũ xanh 100% — Kiểm: `python scripts/check_public_guardrails.py && pytest -q` exit 0.
[3] CẤM (ràng buộc âm)
- CẤM-01: Không dùng `todo!()`, `unimplemented!()`, placeholder, `#[allow(dead_code)]` che lỗi, không mock/bỏ qua kiểm tra XML, không tính hash lỏng (non-deterministic key order) hay tự đổi mã khóa SHA-256 khi chưa có lệnh duyệt.
- CẤM-02: Không sửa bất kỳ file nào trong `src/izumi_book/` hoặc xóa/skip test Python hiện có; không ôm `SeriesProfile` hay đổi `schemas/lesson_contract.v1.schema.json` vào PR-1.
- CẤM-03: Không commit `target/`, file nhị phân > 5 MB, hay dữ liệu thư mục cấm (R05); cấm `git clean -fdx` (R08).
- CẤM-04: Không tự ý `git push` hoặc báo ĐẠT khi chưa chạy lệnh kiểm thật sau lần sửa cuối.
[4] BẰNG CHỨNG KHI NỘP
- Chạy SAU lần sửa cuối: output thật của `cargo fmt --check`, `cargo clippy`, `cargo test`, `izumi-book-rs dump-tokens --sha256`, so sánh 2 lệnh QC trên `izumi_sample.docx`, `check_public_guardrails.py`, `pytest -q`, kèm `git status --short` & `git diff --stat`.
- Bảng khai REQ-01..05: ĐẠT/HỎNG/BLOCKED + đường dẫn file/lệnh tái lập (chỉ là lời khai).
[5] ĐIỂM DỪNG & NGHIỆM THU
- Chặng 1 (duy nhất của PR-1): hoàn tất REQ-01..05 → DỪNG CỨNG, nộp bằng chứng, chờ duyệt (cấm nhảy sang PR-2).
- Không làm được mục nào: ghi `BLOCKED: <lý do + đã thử gì>`; khai ĐẠT sai = vi phạm nặng.
- Nghiệm thu: `/con-do` đọc trực tiếp `contracts/HD-20261219-izumi-book-rust-pr1-v3.md`, tự chạy lại từng REQ và kiểm CẤM-01..04.

## KẾT QUẢ NGHIỆM THU 2026-12-19
- **Trạng thái cuối:** `PASS-L1` (tự kiểm 3 vai, 0 vòng vá, 0 `KHAI SAI`, 0 Blocker, 0 Warning, 3 Nitpick).
- **Ma trận rút gọn:**
  - `REQ-01` [BẮT BUỘC]: ✓ Đạt (`cargo test --workspace --locked`: 10 core lib tests PASS gồm `tokens_sha256_snapshot_is_locked`, SHA-256 A4 = `826452614b026b1192b479b4a7bf8382f1688306dc425aa968783dd741c24c02`).
  - `REQ-02` [BẮT BUỘC]: ✓ Đạt (22 `qc_audit` + 5 `cli` tests PASS; kiểm đủ 4 Whitelist, `--allow-legacy`, `--kanji-ceiling`, `--json`).
  - `REQ-03` [BẮT BUỘC]: ✓ Đạt (Python QC và Rust QC cùng PASS 0/0 trên `izumi_sample.docx`, khớp 10/10 stat lõi).
  - `REQ-04` [BẮT BUỘC]: ✓ Đạt (`cargo fmt --all -- --check` exit 0, Clippy G9 + all-targets exit 0, `/target/` trong `.gitignore`, CI 5-job + `cargo deny` exit 0).
  - `REQ-05` [BẮT BUỘC]: ✓ Đạt (`check_public_guardrails.py` PASS 85 file; `python -m pytest -q` 161 passed).
  - `CẤM-01..04` [BẮT BUỘC]: ✓ Đạt (0 `todo!`/`unimplemented!`/`allow(dead_code)`/`unsafe`; 0 thay đổi trong `src/izumi_book/` và `schemas/`; không commit/push).

