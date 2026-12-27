# TÍCH HỢP HỆ SINH THÁI IZUMI

`IZUMI_BOOK` đóng vai trò **Single Source of Truth (SSOT)** về nội dung học thuật N5–N3, cung cấp dữ liệu chuẩn hóa qua **Canonical Lesson Contract v1** (`schemas/lesson_contract.v1.schema.json`) cho các repo trong hệ sinh thái:

```mermaid
flowchart LR
    IB["IZUMI_BOOK\n(SSOT Giáo trình + Schema v1)"] -->|"studio_manifest.json"| ST["IZUMI_STUDIO_RUST & textts\n(AivisSpeech QR + IMEJI + Remotion)"]
    IB -->|"qbank_chapter_scope.json"| QB["demix / QBank\n(Phạm vi chương + Đề kiểm tra)"]
    EXT["D:\\AI\\izumi-textbook\\IMEJI100_v1\n(Kho 118 ảnh Cuốn 1)"] -.->|"Tham chiếu local"| IB
    IB -.->|"Wave 4 (Mở rộng)"| TK["IZUMI_TALK_RUST & zoom-zalo-grader"]
```

## 1. Kết nối `IZUMI_STUDIO_RUST` & `textts`
- **Lệnh xuất:** `python -m izumi_book export-contract <lesson_source> --out-dir <dir>` tạo ra `studio_manifest.json`.
- **Audio:** Bắt buộc `audio_engine: "aivis"` (**AivisSpeech**), tuyệt đối không dùng VOICEVOX.
- **Mỹ thuật & Nhân vật:** Sách giữ dàn nhân vật hiện có (`ミン`, `ゆい`, `ジョン`, `リー`, `田中先生`...) và liên kết kho `D:\AI\izumi-textbook\IMEJI100_v1`; khi chuyển thể sang Video Studio dùng bộ host **Izumi / Hana / Fumi** theo chuẩn Art Direction **Lemo-Opuscar**.

## 2. Kết nối `demix` / `QBank`
- **Lệnh xuất:** cùng lệnh `export-contract` tạo ra `qbank_chapter_scope.json`.
- **Dữ liệu bàn giao:** `course_code` (`IZUMI_N5_B01`..), `textbook_name: "IZUMI BOOK"`, `can_do_goals`, `vocab_items`, `grammar_points`, `kanji_list` — sẵn sàng nạp vào `import_chapter_scopes` / `ptc_scope_ingest` của QBank.

## 3. Kết nối World Building SSOT (`izumi-world` — lane `story`)
- **Ranh giới rõ ràng:** 12 cuốn giáo trình hiện hành (`b01`–`b12`) tiếp tục giữ nguyên dàn nhân vật Đại học IMEJI (`ミン`, `ゆい`, `ジョン`, `リー`, `田中先生`...) ở Mục 1; không ép thay đổi cast giáo trình.
- **Chuỗi truyện đọc nhiều chương (`story` series):** dùng chung SSOT đa vũ trụ `worlds/<universe_id>/` (mặc định `worlds/izumi_main/`, hoặc mở vũ trụ mới `worlds/<story_universe>/`) từ `IZUMI_STUDIO_RUST` qua crate lá độc lập `izumi-world` (`0` phụ thuộc nội bộ, địa điểm thuần `story` không yêu cầu `stage_preset`):
  - **Đầu chương:** gọi MCP `get_world_brief(cast, lane="story", location_id?, universe?)` hoặc CLI `izumi world brief --root <izumi_studio_rust_root> --cast ... --lane story` (`<= 4096 B`, fail-closed ẩn `author_truth`; cần `--root` hoặc env `IZUMI_ROOT` khi chạy ngoài `IZUMI_STUDIO_RUST`).
  - **Trước chốt chương / bake:** gọi MCP `check_world_continuity(lane="story", script_text=<nội_dung_chương>, episode_id?, cast?, universe?)` (**bắt buộc dùng `script_text`** vì `script_path` bị path jail trong `IZUMI_STUDIO_RUST`, chỉ truyền 1 trong 2; kiểm `W05..W09` với `W07` chỉ cho lane video), hoặc chạy CLI `izumi world check --root <izumi_studio_rust_root> --script <chapter_file> --lane story --episode-id <chXX>` (kiểm đủ SSOT `W01..W04` + kịch bản `W05..W09`). **Cú pháp speaker cho parser `story`:** `<character_id>: ...` / `<character_id>：...` (id chữ thường khớp `characters/<id>.toml`, vd `nagi: ...`, `izumi: ...`) hoặc `<japanese_name>「...」` / `『...』` (vd `なぎ「...」`, `いずみ「...」`); đoạn văn xuôi thuần chỉ kiểm `W05`/`W09` (không gán speaker cho `W06`).
  - **Sau khi chốt chương:** cập nhật `continuity.toml` bằng `izumi world close-episode --root <izumi_studio_rust_root> --episode <chXX> --lane story --dry-run --json` (qua skill `worldbuilder`) và chỉ ghi thật sau khi tác giả xác nhận.
