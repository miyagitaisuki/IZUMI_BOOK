# LỘ TRÌNH DÀI HẠN — IZUMI BOOK (N5 → N4 → N3)

**Quy mô toàn khóa:** **21 cuốn** × **8 bài học/cuốn** = **168 bài học** (90 phút/bài) · **780 chữ Hán độc lập**.
**Thương hiệu thống nhất:** `IZUMI BOOK · Giáo trình Tiếng Nhật Hiện đại`.
**Chiến lược triển khai:** **Cuốn chiếu trọn gói theo cấp độ (Vertical Wave-by-Wave: N5 → N4 → N3)** — mỗi cấp độ hoàn thiện đủ 4 trụ cột: **(1) Giáo trình DOCX/PDF chuẩn 14 điểm**, **(2) Audio AivisSpeech + QR**, **(3) Tranh minh họa đồng bộ**, và **(4) Đề kiểm tra QBank + Video Studio**.

```mermaid
flowchart LR
    P0["P0: Setup Repo, Engine, QC & Contracts"] --> W1["Wave 1: Trọn gói N5 (Cuốn 1–5)"]
    W1 --> W2["Wave 2: Trọn gói N4 (Cuốn 6–12)"]
    W2 --> W3["Wave 3: Trọn gói N3 (Cuốn 13–21)"]
    W3 --> W4["Wave 4: Xuất bản đa nền tảng & Mở rộng"]
```

---

## P0 — Nền tảng Kỹ thuật & Hợp đồng Hệ sinh thái *(Hoàn tất)*
- Quy hoạch cây thư mục Public/Local; hợp nhất engine `src/izumi_book/` (`builder`, `kanji`, `postprocess`, `qc`, `contracts`, `cli`).
- Chuẩn hóa **Canonical Lesson Contract v1** (`schemas/lesson_contract.v1.schema.json`) và exporter cho `IZUMI_STUDIO_RUST`/`textts` & `demix`/`QBank`.
- Thiết lập bộ kiểm thử `pytest`, `check_public_guardrails.py`, GitHub Actions CI, `AGENTS.md` và `GEMINI.md`.
- Tài liệu kiến trúc nâng cấp kỹ thuật chi tiết cho Wave 1–4: xem [Kế hoạch Kiến trúc Nâng cấp Kỹ thuật](./UPGRADE_ARCHITECTURE_PLAN.md).

---

## Wave 1 — Trọn gói JLPT N5 (Cuốn 1 – Cuốn 5 · 40 Bài học · 140 Kanji)
- **Mục tiêu học thuật:** Hoàn tất 100% ngữ pháp N5 + 110 chữ Hán N5 + 30 chữ Hán N4 đầu tiên.
- **Hạng mục công việc:**
  1. **Sách & Code:** Khôi phục/số hóa script `.py` cho Cuốn 2–5 (hiện mới có `.docx`/`.pdf`), đồng bộ thương hiệu `IZUMI BOOK`, chạy `izumi-book qc` đạt `0` errors / `0` warnings.
  2. **Audio (AivisSpeech):** Xuất `studio_manifest.json` sang `textts` (bắt buộc `engine="aivis"`), tạo file nghe từng bài và gắn mã QR vào đầu bài.
  3. **Tranh minh họa:** Tận dụng kho **118 ảnh `IMEJI100_v1`** tại `D:\AI\izumi-textbook\IMEJI100_v1` cho Cuốn 1; sinh bổ sung tranh Cuốn 2–5 qua IMEJI/ComfyUI (bong bóng tiếng Nhật có furigana, không tiếng Anh).
  4. **QBank & Video:** Xuất `qbank_chapter_scope.json` nạp vào `demix`/`QBank` tạo bài test định kỳ N5; xuất manifest cho `IZUMI_STUDIO_RUST`.
- **Tiêu chí hoàn thành Wave 1:** 5/5 cuốn build từ `.py` sạch sẽ, QC `0` warnings, đủ Audio QR + tranh + bộ đề kiểm tra N5.

---

## Wave 2 — Trọn gói JLPT N4 (Cuốn 6 – Cuốn 12 · 56 Bài học · Tích lũy 420 Kanji)
- **Mục tiêu học thuật:** Hoàn tất 100% kiến thức JLPT N4, đạt 420 chữ Hán độc lập (310 chữ *Nihongo Challenge* + 55 chữ đọc viết + 55 chữ cốt lõi N4).
- **Hạng mục công việc:**
  1. **Sách & Code:** Khôi phục/số hóa `.py` cho Cuốn 6–8; sửa triệt để các lỗi tồn đọng ở Cuốn 9–12 (`cell_margins` truyền float ở Cuốn 10, bảng tự đánh giá 2 cột, thiếu 5 thẻ Kanji ở Cuốn 11–12, xóa `check=False`, đổi footer sang `IZUMI BOOK`).
  2. **Audio, Tranh & QBank:** Sinh trọn bộ Audio AivisSpeech QR, tranh minh họa, nạp `qbank_chapter_scope.json` cho Cuốn 6–12 vào `demix`/`QBank`.
- **Tiêu chí hoàn thành Wave 2:** 12/12 cuốn N5–N4 đồng bộ 100% Format Parity, QC `0` warnings.

---

## Wave 3 — Trọn gói JLPT N3 (Cuốn 13 – Cuốn 21 · 72 Bài học · Tích lũy 780 Kanji)
- **Mục tiêu học thuật:** Đạt chuẩn JLPT N3 với 72 bài học chuyên biệt và +360 chữ Hán N3.
- **Hạng mục công việc:**
  1. **Nguồn học liệu:** Bổ sung đủ 5/6 tài liệu nguồn N3 còn thiếu vào `sources/n3/` (hiện mới có file OCR *Mimikara 880*).
  2. **Engine N3 (`n3_builder.py`):** Triển khai cấu trúc 9 mục chuyên biệt N3 (Văn bản ngữ cảnh + Hội thoại, Từ vựng + Collocations + Onomatopoeia, Ngữ pháp gắn nhãn văn phong, Phân biệt `使い分け`, Bài tập dấu sao `★` & Cloze, Kanji + Từ đồng âm + Chiến thuật đọc hiểu, Quét thông tin & Thảo luận, Văn hóa xã hội, Tự đánh giá).
  3. **Sản xuất theo lô:** Biên soạn & QC Cuốn 13–15 → 16–18 → 19–21 kèm Audio AivisSpeech, Tranh IMEJI, QBank N3 và `IZUMI_STUDIO_RUST`.
- **Tiêu chí hoàn thành Wave 3:** Đủ 21 cuốn hoàn chỉnh, tổng 780 chữ Hán không trùng lặp, QC `0` warnings.

---

## Wave 4 — Xuất bản Đa nền tảng & Mở rộng Hệ sinh thái
- Tự động hóa xuất PDF bản in chuẩn nhà in, đồng bộ LMS/Web.
- Kết nối mở rộng từ `lesson_contract.json` sang **`IZUMI_TALK_RUST`** (kịch bản hội thoại nhập vai theo bài) và **`zoom-zalo-grader` / QES Moodle** (bài tập về nhà & đáp án).

---

## Bảng Rủi ro & Khoảng trống Hiện tại

| Hạng mục | Thực trạng hiện tại | Hướng xử lý |
| :--- | :--- | :--- |
| Script `.py` Cuốn 2–8 | Mới có file xuất `.docx`/`.pdf`, thiếu mã nguồn `.py` | Tái tạo/số hóa `.py` theo từng Wave (N5 ở Wave 1, N4 ở Wave 2) |
| Nguồn học liệu N3 | Mới có 1/6 file (*Mimikara 880*); thiếu 5/6 nguồn còn lại | Bổ sung vào `sources/n3/` trước khi khởi động Wave 3 |
| Lỗi định dạng Cuốn 9–12 | Cuốn 9 thiếu vài furigana; Cuốn 10–12 thiếu `syllabus.py` chuẩn & có lỗi `cell_margins` | Sửa dứt điểm trong Wave 2, kiểm chứng bằng `izumi-book qc` |
| Rò rỉ Public Repo | Repo GitHub ở chế độ Public | Khóa chặt `.gitignore` + chạy `check_public_guardrails.py` trong CI |
