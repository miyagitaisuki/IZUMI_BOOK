HỢP ĐỒNG GIAO VIỆC HD-20261218-izumi-book-textbook-standards (v2.1, thầy duyệt 2026-12-18) — Áp dụng chuẩn SGK lớn Hybrid 3 lớp cho IZUMI_BOOK
[1] MỤC TIÊU & PHẠM VI
- Mục tiêu: Nối lesson_contract.v1 vào sách thật, rồi áp dụng mô hình Hybrid 3 lớp (Baking/Manifest, QA 3 pass + JF Can-do + Versioning 2 nhịp, CJK Preflight) cho IZUMI_BOOK; Typst, H5P, QTI, cảnh báo văn phong AI để Wave 4
- Được sửa: Chặng 0: chỉ thư mục scratch ngoài repo | Chặng 1: docs/, schemas/, tests/ (chỉ thêm test) | Chặng 2: src/izumi_book/, tests/, examples/ | Cấm sửa/commit (được đọc cục bộ để kiểm tương thích): booklets/, sources/, dist/, assets/, archive/ | Cấm đụng: main, repo IZUMI_STUDIO_RUST và demix
[2] REQ ĐẠT/HỎNG (rớt 1 [BẮT BUỘC] = FAIL)
- REQ-00 [BẮT BUỘC] (Chặng 0): Đọc 1 bài Cuốn 6, chuyển thành lesson contract rồi dựng DOCX qua compose.py trong scratch; báo cáo trường schema thiếu/quá chặt, chỉ nêu tên trường và số đếm — Kiểm: content_fingerprint khớp bản gốc, izumi_book qc 0/0, render_check không ERROR
- REQ-01 [BẮT BUỘC]: Tạo docs/VERSIONING_AND_ERRATA.md (2 nhịp bản số/bản in; sai đáp án hoặc sai kiến thức phải đính chính ngay, không chờ đợt in) — Kiểm: mở file, đủ quy tắc số hóa, errata & ngoại lệ
- REQ-02 [BẮT BUỘC]: Nâng docs/WORKFLOW_AND_QC.md (QA 3 pass BCcampus + JF Standard Can-do + mẫu book_publication.yaml & print_spec.yaml; print_spec chỉ chứa thông số nhà in, không lặp lại khổ/lề đã có trong engine) — Kiểm: git diff, không thông số nào khai báo 2 nơi
- REQ-03 [BẮT BUỘC]: Mở rộng lesson_contract.v1 chỉ theo hướng thêm (optional), theo kết quả REQ-00: stable_id, alt_text, can_do_structured, exercises[].items[], reading.question_items[] (question, answer, explanation, audio_ref); nới số can_do_goals/kanji ở schema; đủ danh sách trường Chặng 0 đã duyệt; culture_note nhận đoạn văn lẫn bảng; nhấn mạnh theo tone alert|muted, cấm mã màu hex/XML; ratio, studio_host_bridge, tên track thành optional — Kiểm: pytest -q tests/test_contracts.py exit 0, contract v1 cũ vẫn hợp lệ, key cũ của studio_manifest.json & qbank_chapter_scope.json giữ nguyên
- REQ-04 [BẮT BUỘC]: Cài pha bake (stable_id cấp 1 lần, lưu sổ ID, không đổi khi chèn/xóa mục, không tái sử dụng; gom 780 Kanji/phụ lục) + đọc book_publication.yaml (student/teacher, print/screen) + QC đủ 4 mục tiêu/5 Kanji (mặc định warning, --strict báo error) + exporter điền "" cho key cũ bị thiếu (ratio, title track) — Kiểm: pytest có ca chèn mục giữ nguyên ID cũ, ca bản student không lộ đáp án, ca warning/--strict, ca manifest đủ key cũ khi thiếu ratio/title
- REQ-05 [BẮT BUỘC]: Cài src/izumi_book/preflight.py thuần Python, chỉ 4 kiểm tra: print_spec, alt_text, sót ruby thô, trùng stable_id; gọi lại qc.py khi đã có sẵn, không viết trùng; dọn 106 lỗi ruff có sẵn trong 1 commit riêng — Kiểm: pytest -q & ruff check exit 0
- REQ-06 [BẮT BUỘC]: Sạch guardrails Public Repo & Git trên nhánh riêng ở cuối mỗi chặng — Kiểm: python scripts/check_public_guardrails.py & pytest -q exit 0
[3] CẤM (ràng buộc âm)
- CẤM-01: Cấm phá vỡ tương thích ngược lesson_contract.v1 hoặc sửa/skip test cũ để vượt kiểm
- CẤM-02: Cấm chép mã GPL/AGPL (PreTeXt, Electric Book, OpenStax AGPL) vào src/izumi_book/; cấm trích nội dung booklets/ hay sources/ vào file public (docs/, tests/, examples/, schemas/, mô tả PR, sổ cái) hoặc vi phạm R05 Public Guardrails
- CẤM-03: Cấm để TODO/placeholder, dùng git clean -fdx, hoặc sang chặng sau khi chưa duyệt chặng trước
[4] BẰNG CHỨNG KHI NỘP
- Chạy SAU lần sửa cuối mỗi chặng: check_public_guardrails.py, pytest -q, ruff check, git status --short, git diff --stat; kèm bảng khai REQ-xx: ĐẠT/HỎNG/BLOCKED + bằng chứng tái lập được (chỉ là lời khai)
[5] ĐIỂM DỪNG & NGHIỆM THU
- Chặng 0 (REQ-00) → DỪNG CỨNG, chờ duyệt; Chặng 1 (REQ-01..03 + REQ-06) → DỪNG CỨNG, chờ duyệt; Chặng 2 (REQ-04..06) → nộp bằng chứng. Không làm được: ghi BLOCKED + lý do + đã thử gì; khai ĐẠT sai = vi phạm nặng
- Nghiệm thu: /con-do đọc contracts/HD-20261218-izumi-book-textbook-standards.md, kiểm từng REQ và CẤM
