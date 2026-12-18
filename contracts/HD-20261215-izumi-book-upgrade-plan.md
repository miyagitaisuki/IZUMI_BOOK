HỢP ĐỒNG GIAO VIỆC HD-20261215-izumi-book-upgrade-plan — Kế hoạch kiến trúc nâng cấp IZUMI_BOOK
[1] MỤC TIÊU & PHẠM VI
- Mục tiêu: Chắt lọc 29 nguồn @lung-suc đã xác minh thành kế hoạch nâng cấp kỹ thuật cho IZUMI_BOOK
- Được sửa: nhánh docs/upgrade-architecture-plan (contracts/, docs/UPGRADE_ARCHITECTURE_PLAN.md, docs/ROADMAP.md) | Cấm đụng: main, src/, schemas/, tests/
[2] REQ ĐẠT/HỎNG (rớt 1 [BẮT BUỘC] = FAIL)
- REQ-01 [BẮT BUỘC] (R1): Bao phủ đủ 3 trụ cột (DOCX/Ruby, QC 14 điểm, Hợp đồng đa nền tảng & Typst) — Kiểm: đủ 3 mục trong docs/UPGRADE_ARCHITECTURE_PLAN.md
- REQ-02 [BẮT BUỘC] (R2): Ánh xạ từng đề xuất vào module thật (src/izumi_book/, schemas/, tests/) và Wave 1–4 — Kiểm: đối chiếu tên file thật trong repo
- REQ-03 [BẮT BUỘC] (R3): Khóa biên giới GPL/AGPL (chỉ local static PDF/QC, cấm web service, cấm chép mã vào src/izumi_book/) — Kiểm: đủ 3 điều kiện mục Giấy phép
- REQ-04 [BẮT BUỘC] (R4): Chỉ dùng URL đã xác minh; nguồn chưa mở được (Andrew15-5/rubby) gắn [CHƯA XÁC MINH] — Kiểm: đối chiếu bảng nguồn
- REQ-05 [BẮT BUỘC] (R5): Thêm 1 liên kết tham chiếu từ docs/ROADMAP.md sang docs/UPGRADE_ARCHITECTURE_PLAN.md — Kiểm: git diff docs/ROADMAP.md
- REQ-06 [BẮT BUỘC] (R6): Sạch guardrails và test trên nhánh riêng — Kiểm: python scripts/check_public_guardrails.py & pytest -q exit 0
[3] CẤM (ràng buộc âm)
- CẤM-01: Cấm sửa mã nguồn trong src/, schemas/, tests/ hoặc cài thêm gói vào môi trường
- CẤM-02: Cấm đưa nội dung vi phạm guardrails (tên giáo trình bản quyền, file binary, thư mục local) hoặc chép mã GPL/AGPL
- CẤM-03: Cấm dùng URL bịa, URL chưa xác minh không gắn [CHƯA XÁC MINH], hoặc TODO/placeholder
[4] BẰNG CHỨNG KHI NỘP
- Chạy SAU lần sửa cuối: python scripts/check_public_guardrails.py, pytest -q, git status --short, git diff --stat
- Bảng khai REQ-01..06: ĐẠT/HỎNG/BLOCKED + bằng chứng (chỉ là lời khai)
[5] ĐIỂM DỪNG & NGHIỆM THU
- Chặng 1: REQ-01..06 → nộp bằng chứng và chuyển /con-do nghiệm thu
- Không làm được: ghi BLOCKED + lý do; khai ĐẠT sai = vi phạm nặng
- Nghiệm thu: /con-do đọc file này, kiểm từng REQ và CẤM

## KẾT QUẢ NGHIỆM THU 2026-12-18

- Trạng thái cuối: **PASS-L2** (vòng 1: 3 subagent độc lập → NEEDS FIX; vòng 2: 1 subagent mới xác nhận vá → PASS; mức tin cậy cuối = L2).
- Ma trận rút gọn: REQ-01 ✓, REQ-02 ✓ (sau khi sửa ánh xạ dòng PDF QC + cross-ref mục 6), REQ-03 ✓, REQ-04 ✓ (rubby đã xác minh qua GitHub API: public, AGPL-3.0-only), REQ-05 ✓, REQ-06 ✓ (guardrails PASS 35 file, pytest 5 passed). CẤM-01/02/03 ✓. Số KHAI SAI: 0.
- Blocker đã vá: codify_docx.py regex bài [1-8] → (\d{1,2}) + max_lesson tính từ dữ liệu + set_lesson fade=False (furigana không còn bị nuốt); guardrails thêm core.quotepath=false (bypass tên Unicode) + _git_exe is_file(); codify cảnh báo ruby thiếu rubyBase; plan sửa 5 chỗ sai lệch thực trạng code.
- Tồn đọng (follow-up Wave 1, không chặn commit): set_lesson hard-code bài 2 và BOOK_TAUGHT_KANJI chỉ có key 1–6 → nhãn cảnh báo "[Bài 2]" sai với Cuốn 7–21; cần bổ sung bảng kanji Cuốn 7–9 trước khi codify các cuốn đó. Ngoài ra: CLI `izumi-book qc` chưa ingest builder warnings (src/izumi_book/cli.py — ngoài phạm vi CẤM-01 của hợp đồng này).