# IZUMI BOOK

**IZUMI BOOK** là hệ thống biên soạn, chuẩn hóa định dạng và kiểm định chất lượng (QC) tự động cho bộ giáo trình tiếng Nhật **21 cuốn (JLPT N5 → N4 → N3)** thuộc **Hệ sinh thái Izumi**.

> **Lưu ý về Public Repo:** Repo GitHub `miyagitaisuki/IZUMI_BOOK` chỉ lưu mã nguồn engine (`src/izumi_book/`), JSON Schema (`schemas/`), tài liệu quy chuẩn & lộ trình (`docs/`), bài mẫu minh họa (`examples/sample_lesson/`), bộ test (`tests/`) và CI. Toàn bộ nội dung chi tiết 21 cuốn (`booklets/`), sách nguồn bản quyền (`sources/`), thành phẩm xuất bản (`dist/`), kho ảnh (`assets/`) và bản lưu trữ (`archive/`) được giữ cục bộ ngoài cây Git qua `.gitignore`.

## Kiến trúc thư mục

- `src/izumi_book/` — Package Python hợp nhất (`design`, `compose`, `layout`, `builder`, `kanji`, `postprocess`, `syllabus`, `qc`, `contracts`, `cli`, `config`).
- `schemas/lesson_contract.v1.schema.json` — Hợp đồng dữ liệu chuẩn (Canonical Lesson Contract v1) kết nối `IZUMI_STUDIO_RUST`/`textts` và `demix`/`QBank`.
- `docs/` — Bộ tài liệu Single Source of Truth:
  - [ROADMAP.md](docs/ROADMAP.md) — Lộ trình dài hạn cuốn chiếu N5 → N4 → N3 (21 cuốn, 168 bài, 640 Kanji theo OpenJLPT).
  - [STYLE_GUIDE.md](docs/STYLE_GUIDE.md) — Quy chuẩn 14 điểm Format Parity (N5–N4) & kiến trúc 9 mục N3.
  - [PUBLISHING_ARCHITECTURE.md](docs/PUBLISHING_ARCHITECTURE.md) — Pipeline dựng sách, nguồn của từng quyết định trình bày & báo cáo chẩn đoán.
  - [CURRICULUM_21_BOOKS.md](docs/CURRICULUM_21_BOOKS.md) — Tổng quan phân bổ 21 cuốn & ma trận trạng thái.
  - [WORKFLOW_AND_QC.md](docs/WORKFLOW_AND_QC.md) — Quy trình biên soạn 5 checkpoint & kiểm định tự động.
  - [QC_GUIDE_FOR_AI.md](docs/QC_GUIDE_FOR_AI.md) — Sổ tay QC cho AI: 6 bộ kiểm, lệnh thật, bảng tra lỗi & điều kiện PASS.
  - [CONTENT_MODERNIZATION_PLAYBOOK.md](docs/CONTENT_MODERNIZATION_PLAYBOOK.md) — Quy trình nâng cấp giáo trình cũ → mới: 3 mức L1–L3, 8 chặng, thang severity, scorecard & nguồn tham khảo.
  - [MULTI_SOURCE_CURRICULUM_PLAN.md](docs/MULTI_SOURCE_CURRICULUM_PLAN.md) — Kế hoạch 21 cuốn từ nhiều nguồn: chốt 1–6 N5 / 7–12 N4 / 13–21 N3, quy trình R0–R5, 4 mode chuyển đổi & tích hợp test.
  - [ECOSYSTEM_INTEGRATION.md](docs/ECOSYSTEM_INTEGRATION.md) — Tích hợp `IZUMI_STUDIO_RUST`, `textts` (AivisSpeech) và `demix`/`QBank`.
- `examples/sample_lesson/` — Bài mẫu Public sạch (0 cảnh báo, không chứa nội dung bản quyền).
- `tests/` & `scripts/check_public_guardrails.py` — Bộ kiểm thử tự động & rào chắn chống rò rỉ file nặng/bản quyền.

## Khởi chạy nhanh

```powershell
# Cài đặt môi trường phát triển
pip install -e ".[dev]"

# Dựng bài mẫu Public + xuất 3 JSON contracts
python examples/sample_lesson/build_sample_lesson.py --out "$env:TEMP\izumi_sample.docx" --contracts-dir "$env:TEMP\izumi_contracts"

# Kiểm định 14 điểm Format Parity & Word XML
python -m izumi_book qc "$env:TEMP\izumi_sample.docx" --require-brand "IZUMI BOOK"

# Kiểm tra rào chắn Public & chạy toàn bộ pytest
python scripts/check_public_guardrails.py
pytest -q
```
