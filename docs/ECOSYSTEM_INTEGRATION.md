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
