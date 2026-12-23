HỢP ĐỒNG GIAO VIỆC HD-20261219-n3-preflight-foundation — Vá nền N3 (b13-b21)
[1] MỤC TIÊU & PHẠM VI
- Mục tiêu: Vá dứt điểm schema/renderer/validator & nguồn chân lý KB N3 trước khi viết b14-b21.
- Được sửa: schemas/, src/izumi_book/{contracts,renderer}, crates/, scripts/validate_*, tests/, sources/_kb/ | Cấm đụng: dist/booklet13_n3.docx, booklets/b01-b13, contracts/HD-*pr*.md
[2] REQ ĐẠT/HỎNG (rớt 1 [BẮT BUỘC] = FAIL)
- REQ-01 [BẮT BUỘC]: Mở rộng lesson_contract (optional N3: kb_refs, register, 9 mục N3, giữ tương thích b01-b12) — Kiểm: pytest -q tests/test_contracts.py exit 0
- REQ-02 [BẮT BUỘC]: Nâng render_ir.py (+ layout_ir.rs nếu cần) xuất đủ 9 mục N3 + 3 nhãn register — Kiểm: izumi-book-rs publish + qc --kanji-ceiling 6 trên mẫu N3 PASS 0/0
- REQ-03 [BẮT BUỘC]: Sửa validate_curriculum_map.py: trần Kanji theo cấp (5/6), chặn review trước primary & prerequisite, đối chiếu kb_refs↔n3_allocation.csv — Kiểm: validate_curriculum_map.py --strict exit 0
- REQ-04 [BẮT BUỘC]: Đóng băng b13 + backfill read-only kb_id (consumed_by=b13); nạp ngữ pháp N3 từ Mimi+Shin Kanzen (không Soumatome) bằng khóa dedupe (pattern,slot,meaning), giữ 280 ID cũ bất biến — Kiểm: 0 dup primary, 160-210 GRM N3
- REQ-05 [BẮT BUỘC]: Phân loại 886 needs_furigana (forward_ref vs external_n2_n1 → ruby_required=true); giữ source_refs local-only (kb_v1.json); tách pha Workbook N3 sau Textbook — Kiểm: check_public_guardrails.py PASS 0 vi phạm
- REQ-06 [BẮT BUỘC]: Toàn bộ cổng repo xanh sau sửa — Kiểm: pytest -q, cargo fmt --check, clippy G9+all-targets, cargo test --workspace --locked đều exit 0
[3] CẤM (ràng buộc âm)
- CẤM-01: Không commit sources/, booklets/, dist/ hay trích câu ví dụ/đáp án bản quyền vào repo public (R05); không thêm Soumatome.
- CẤM-02: Không sửa/xóa/skip test hoặc hạ ngưỡng QC/validator để xanh; không đụng dist/booklet13_n3.docx và 4 file contracts/*pr*.md.
- CẤM-03: Không TODO/placeholder/bịa kết quả; không gộp PR quá lớn hay bỏ qua bằng chứng chạy thật.
[4] BẰNG CHỨNG KHI NỘP
- Chạy SAU lần sửa cuối: lệnh + output/exit code thật (guardrails, validate_*, pytest, cargo test/clippy/fmt, qc mẫu N3), bảng đếm GRM/dup/furigana.
- Bảng khai REQ-01..06: ĐẠT/HỎNG/BLOCKED + đường dẫn/lệnh bằng chứng (chỉ là lời khai).
[5] ĐIỂM DỪNG & NGHIỆM THU
- Chặng 1 (REQ-03..05: KB + validator + backfill b13) → DỪNG CỨNG chờ duyệt. Chặng 2 (REQ-01..02, REQ-06: contract + render_ir + full gate) → DỪNG CỨNG.
- Không làm được: ghi BLOCKED + lý do; khai ĐẠT sai = vi phạm nặng.
- Nghiệm thu: /con-do đọc file này, kiểm độc lập từng REQ và CẤM.
