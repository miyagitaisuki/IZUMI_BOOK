# QUY TRÌNH BIÊN SOẠN & KIỂM ĐỊNH CHẤT LƯỢNG (WORKFLOW & QC)

## 1. Quy trình 5 Checkpoint cho mỗi bài học
1. **Checkpoint 0 — Source Digest:** Đọc tài liệu nguồn trong `sources/` (local), xác định mục tiêu Can-do, từ vựng, ngữ pháp (≤ 4 điểm) và 5 chữ Hán mới.
2. **Checkpoint 1 — Lesson Plan & Contract:** Khai báo dữ liệu chuẩn theo `schemas/lesson_contract.v1.schema.json`.
3. **Checkpoint 2 — Draft & Ruby Check:** Viết nội dung tiếng Nhật gắn đầy đủ `{よみ}`, không dùng `check=False` để che giấu lỗi.
4. **Checkpoint 3 — Build & Automated QC:** Chạy build ra `.docx` và kiểm định bằng `python -m izumi_book qc <file.docx> --require-brand "IZUMI BOOK"` (bắt buộc `0` errors, `0` warnings).
   - **Soát bản in (bắt buộc trước khi phát hành, cần Microsoft Word):** `python scripts/render_check.py <file.docx> --out <thư mục tạm> --sheet`, sửa hết dòng `ERROR` rồi xem bằng mắt các contact sheet PNG. QC PASS chưa đủ để kết luận sách in được.
   - **File cũ không mở được hoặc lệch khoảng cách:** `python -m izumi_book relayout <cũ.docx> --out <mới.docx>` (không sửa file gốc).
5. **Checkpoint 4 — Ecosystem Export:** Xuất `studio_manifest.json` (cho `IZUMI_STUDIO_RUST`/`textts`) và `qbank_chapter_scope.json` (cho `demix`/`QBank`).

## 2. Lệnh kiểm định bắt buộc trước khi Commit / Push

```powershell
# 1. Kiểm tra rào chắn Public (chặn file nặng >5MB, sách bản quyền, nội dung 21 cuốn)
python scripts/check_public_guardrails.py

# 2. Chạy toàn bộ bộ test tự động
pytest -q

# 3. Kiểm tra trạng thái Git sạch sẽ (Cấm tuyệt đối git clean -fdx)
git status --short
```
