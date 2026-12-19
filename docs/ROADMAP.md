# LỘ TRÌNH DÀI HẠN — IZUMI BOOK (N5 → N4 → N3)

**Quy mô toàn khóa:** **21 cuốn** × **8 bài học/cuốn** = **168 bài học** (90 phút/bài) · **640 chữ Hán độc lập** (OpenJLPT N5=84, N4=169, N3=387; trần `≤ 5 chữ/bài`).
**Thương hiệu thống nhất:** `IZUMI BOOK · Giáo trình Tiếng Nhật Hiện đại`.
**Chiến lược triển khai:** **Cuốn chiếu trọn gói theo cấp độ (Vertical Wave-by-Wave: N5 → N4 → N3)** — mỗi cấp độ hoàn thiện đủ 4 trụ cột: **(1) Giáo trình DOCX/PDF chuẩn 14 điểm**, **(2) Audio AivisSpeech + QR**, **(3) Tranh minh họa đồng bộ**, và **(4) Đề kiểm tra QBank + Video Studio**.

```mermaid
flowchart LR
    P0["P0: Setup Repo, Engine, QC & Contracts"] --> W1["Wave 1: Trọn gói N5 (Cuốn 1–6)"]
    W1 --> W2["Wave 2: Trọn gói N4 (Cuốn 7–12)"]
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

## Wave 1 — Trọn gói JLPT N5 (Cuốn 1 – Cuốn 6 · 48 Bài học)
- **Mục tiêu học thuật:** Hoàn tất ngữ pháp N5 + bộ chữ Hán N5 theo khung (phân bổ chữ Hán Cuốn 6–12 tái chốt sau crosswalk — xem [`MULTI_SOURCE_CURRICULUM_PLAN.md`](./MULTI_SOURCE_CURRICULUM_PLAN.md) §5); 8 bài/cuốn × 90 phút.
- **Hạng mục công việc:**
  1. **Sách & Code (Pha A):** audit 5 lăng kính + đối chiếu nhiều nguồn N5 cho Cuốn 1–6 (b01 legacy → chuẩn compose; b02–b06 Mode A); tái phân bổ phần N4 của Cuốn 6 sang 7–12 và bù phần N5 còn thiếu; đồng bộ thương hiệu `IZUMI BOOK`, chạy `izumi-book qc` đạt `0` errors / `0` warnings.
  2. **Audio (AivisSpeech):** Xuất `studio_manifest.json` sang `textts` (bắt buộc `engine="aivis"`), tạo file nghe từng bài và gắn mã QR vào đầu bài.
  3. **Tranh minh họa:** Tận dụng kho **118 ảnh `IMEJI100_v1`** tại `D:\AI\izumi-textbook\IMEJI100_v1` cho Cuốn 1; sinh bổ sung tranh Cuốn 2–6 qua IMEJI/ComfyUI (bong bóng tiếng Nhật có furigana, không tiếng Anh).
  4. **QBank & Video:** Xuất `qbank_chapter_scope.json` nạp vào `demix`/`QBank` tạo bài test định kỳ N5; xuất manifest cho `IZUMI_STUDIO_RUST`.
- **Tiêu chí hoàn thành Wave 1:** 6/6 cuốn N5 build từ `.py` sạch sẽ, QC `0` warnings, đủ Audio QR + tranh + bộ đề kiểm tra N5.

---

## Wave 2 — Trọn gói JLPT N4 (Cuốn 7 – Cuốn 12 · 48 Bài học · Tích lũy 253 Kanji)
- **Mục tiêu học thuật:** Hoàn tất kiến thức JLPT N4 theo khung đã chốt; tích lũy **253** chữ Hán độc lập (+169 N4 theo OpenJLPT, nhận 31 chữ N4 tái phân bổ từ Cuốn 6).
- **Hạng mục công việc:**
  1. **Sách & Code (Pha B):** Mode B số hóa Cuốn 7–8 từ DOCX (`codify_docx.py`); Mode C refactor Cuốn 9–12 sang `compose_booklet` và sửa triệt để tồn đọng (`cell_margins` truyền float ở Cuốn 10, bảng tự đánh giá 2 cột, thiếu 5 thẻ Kanji ở Cuốn 11–12, xóa `check=False`, đổi footer sang `IZUMI BOOK`); nhận phần N4 dời từ Cuốn 6 và đối chiếu nguồn N4.
  2. **Audio, Tranh & QBank:** Sinh trọn bộ Audio AivisSpeech QR, tranh minh họa, nạp `qbank_chapter_scope.json` cho Cuốn 7–12 vào `demix`/`QBank`.
  3. **Workbook & Teacher:** Workbook N4 gồm bài tập làm thêm theo bài + **đề luyện thi thực chiến** (blueprint ToS, gắn `stable_id` textbook) cho phần tự học bù 72h lớp; teacher edition (`docx_teacher`) đủ đáp án + notes.
- **Tiêu chí hoàn thành Wave 2:** 12/12 cuốn N5–N4 đồng bộ 100% Format Parity, QC `0` warnings.

---

## Wave 3 — Trọn gói JLPT N3 (Cuốn 13 – Cuốn 21 · 72 Bài học · Tích lũy 640 Kanji)
- **Mục tiêu học thuật:** Đạt chuẩn JLPT N3 với 72 bài học chuyên biệt và **+387** chữ Hán N3 (nhận 7 chữ N3 từ Cuốn 6).
- **Hạng mục công việc:**
  1. **Nguồn học liệu (Pha C — Mode D):** Lập Source Index/Digest/Crosswalk và bổ sung đủ tài liệu nguồn N3 còn thiếu vào `sources/n3/` (hiện mới có file OCR *Mimikara 880*) theo [`MULTI_SOURCE_CURRICULUM_PLAN.md`](./MULTI_SOURCE_CURRICULUM_PLAN.md); viết mới 100% câu chữ.
  2. **Engine N3 (`n3_builder.py`):** Triển khai cấu trúc 9 mục chuyên biệt N3 (Văn bản ngữ cảnh + Hội thoại, Từ vựng + Collocations + Onomatopoeia, Ngữ pháp gắn nhãn văn phong, Phân biệt `使い分け`, Bài tập dấu sao `★` & Cloze, Kanji + Từ đồng âm + Chiến thuật đọc hiểu, Quét thông tin & Thảo luận, Văn hóa xã hội, Tự đánh giá).
  3. **Sản xuất theo lô:** Biên soạn & QC Cuốn 13–15 → 16–18 → 19–21 kèm Audio AivisSpeech, Tranh IMEJI, QBank N3 và `IZUMI_STUDIO_RUST`; mỗi lô có teacher edition + **workbook N3 luyện thi thực chiến** (nặng hơn N4).
- **Tiêu chí hoàn thành Wave 3:** Đủ 21 cuốn hoàn chỉnh, tổng **640** chữ Hán không trùng lặp (OpenJLPT N5–N3), QC `0` warnings.

---

## Wave 4 — Xuất bản Đa nền tảng & Mở rộng Hệ sinh thái
- Tự động hóa xuất PDF bản in chuẩn nhà in, đồng bộ LMS/Web.
- Kết nối mở rộng từ `lesson_contract.json` sang **`IZUMI_TALK_RUST`** (kịch bản hội thoại nhập vai theo bài) và **`zoom-zalo-grader` / QES Moodle** (bài tập về nhà & đáp án).

---

## Bảng Rủi ro & Khoảng trống Hiện tại

| Hạng mục | Thực trạng hiện tại | Hướng xử lý |
| :--- | :--- | :--- |
| Script `.py` Cuốn 7–8 | Chỉ có DOCX trong `dist/`, thiếu mã nguồn `.py` | Pha B Mode B: số hóa từ DOCX bằng `codify_docx.py` |
| Tái phân bổ Cuốn 6–12 (N5/N4) | Đã chốt: tách 42 chữ lẫn của b06 (31 N4 → 7–12, 7 N3 → 13–21, 3 ngoài khung, giữ 1 N5); mốc OpenJLPT 84/253/640 | KB v1 đã dựng (PR #15); thực hiện b06 ở Pha A, b07–b12 ở Pha B |
| Ngân sách giờ N4/N3 | Đã chốt: giữ 72h lớp N4, 108h lớp N3; phần chênh bù bằng tự học + bài tập | Thêm **workbook luyện thi thực chiến** + teacher edition ([plan](./MULTI_SOURCE_CURRICULUM_PLAN.md) §8) |
| Nguồn học liệu N3 | Mới có 1/6 file (*Mimikara 880*); thiếu 5/6 nguồn còn lại | Bổ sung vào `sources/n3/` trước khi khởi động Wave 3 |
| Lỗi định dạng Cuốn 9–12 | Cuốn 9 thiếu vài furigana; Cuốn 10–12 thiếu `syllabus.py` chuẩn & có lỗi `cell_margins` | Sửa dứt điểm trong Wave 2, kiểm chứng bằng `izumi-book qc` |
| Rò rỉ Public Repo | Repo GitHub ở chế độ Public | Khóa chặt `.gitignore` + chạy `check_public_guardrails.py` trong CI |
