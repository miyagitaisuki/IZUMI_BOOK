# QUY TRÌNH BIÊN SOẠN & KIỂM ĐỊNH CHẤT LƯỢNG (WORKFLOW & QC)

## 1. Quy trình 5 Checkpoint cho mỗi bài học
1. **Checkpoint 0 — Source Digest:** Đọc tài liệu nguồn trong `sources/` (local), xác định mục tiêu Can-do, từ vựng, ngữ pháp (≤ 4 điểm) và 5 chữ Hán mới.
2. **Checkpoint 1 — Lesson Plan & Contract:** Khai báo dữ liệu chuẩn theo `schemas/lesson_contract.v1.schema.json`.
3. **Checkpoint 2 — Draft & Ruby Check:** Viết nội dung tiếng Nhật gắn đầy đủ `{よみ}`, không dùng `check=False` để che giấu lỗi. Làm **Pass 1** (mục 2) trên bản nháp này.
4. **Checkpoint 3 — Build & Automated QC:** Chạy build ra `.docx` và kiểm định bằng `python -m izumi_book qc <file.docx> --require-brand "IZUMI BOOK"` (bắt buộc `0` errors, `0` warnings).
   - **Soát bản in (bắt buộc trước khi phát hành, cần Microsoft Word):** `python scripts/render_check.py <file.docx> --out <thư mục tạm> --sheet`, sửa hết dòng `ERROR` rồi xem bằng mắt các contact sheet PNG. QC PASS chưa đủ để kết luận sách in được.
   - **File cũ không mở được hoặc lệch khoảng cách:** `python -m izumi_book relayout <cũ.docx> --out <mới.docx>` (không sửa file gốc).
5. **Checkpoint 4 — Ecosystem Export:** Xuất `studio_manifest.json` (cho `IZUMI_STUDIO_RUST`/`textts`) và `qbank_chapter_scope.json` (cho `demix`/`QBank`).

## 2. Ba pass QA độc lập

Mỗi pass làm riêng, theo thứ tự, do người hoặc agent **không viết bài đó** thực hiện. Pass sau phát hiện lỗi thuộc pass trước thì trả về pass đó, không sửa gộp.

| Pass | Câu hỏi phải trả lời | Kiểm | Đạt khi |
| :--- | :--- | :--- | :--- |
| **1. Sư phạm** | Học xong bài này, người học làm được gì? | Mục tiêu Can-do (mục 3); ≤ 4 điểm ngữ pháp, 5 chữ Hán, 90 phút; không có thuật ngữ cấm trong [`STYLE_GUIDE.md`](./STYLE_GUIDE.md); **tự giải lại mọi bài tập rồi mới đối chiếu đáp án** | Mỗi mục tiêu có hoạt động luyện tương ứng; không đáp án nào sai |
| **2. Biên tập** | Cả bài có viết theo một cách không? | Cách viết từ tiếng Nhật thống nhất (表記ゆれ), tiêu đề, nhãn bậc ①②③, thuật ngữ tiếng Việt, đủ 14 điểm Format Parity (N5–N4) hoặc 9 mục (N3) | Không còn chỗ viết hai kiểu |
| **3. Soát bản in & trợ năng** | Thành phẩm có lỗi không? | `izumi-book qc`; `render_check.py` và xem contact sheet; mỗi hình có `alt_text`; không chỉ dùng màu để truyền ý nghĩa; furigana đúng cách đọc | 0 lỗi, 0 cảnh báo, không có dòng `ERROR` |

Sửa nội dung sau Pass 3 thì chạy lại Pass 3. Sửa đáp án hoặc kiến thức thì chạy lại từ Pass 1. Lỗi phát hiện sau khi phát hành xử lý theo [`VERSIONING_AND_ERRATA.md`](./VERSIONING_AND_ERRATA.md).

## 3. Mục tiêu Can-do theo JF Standard

`can_do_goals` là câu in trong sách. `can_do_structured` (không bắt buộc) phân tích chính các câu đó, **cùng thứ tự**, để kiểm được độ phủ:

| Trường | Ý nghĩa | Ví dụ |
| :--- | :--- | :--- |
| `skill_type` | `reception` (nghe, đọc), `production` (nói, viết một chiều), `interaction` (trao đổi qua lại) | `interaction` |
| `condition` | Điều kiện, sự hỗ trợ | khi đối phương nói chậm |
| `topic_setting` | Chủ đề, hoàn cảnh | buổi đầu ở trường đại học |
| `object` | Nghe, đọc, nói, viết cái gì | câu hỏi về tên và quốc tịch |
| `action` | Việc làm được | hỏi và trả lời |

- `action` phải là việc quan sát được. "Hiểu", "nắm được" chưa đủ.
- Từ vựng, ngữ pháp và chữ Hán là **năng lực nền**, không phải mục tiêu. "Dùng được mẫu N は N です" cần viết lại thành việc người học làm được nhờ mẫu đó.
- Bốn mục tiêu của một bài nên có ít nhất hai loại `skill_type`.
- Chuẩn vẫn là **4 mục tiêu và 5 chữ Hán mỗi bài**. Schema không còn chặn số lượng để nhận được sách hiện có; `izumi-book preflight` đếm thay: mặc định cảnh báo, `--strict` báo lỗi.

## 4. Cấu hình phát hành

Lệnh `izumi-book publish` đọc hai file dưới đây. Ví dụ chạy được và các lệnh: `examples/sample_publication/README.md`.

### `book_publication.yaml` — dựng bản nào

```yaml
book_id: IZUMI_N5_B01
edition: "1.0.0"
print_spec: print_spec.yaml
targets:
  docx_student:
    format: docx
    audience: student
    medium: print
    show_answers: false
    show_teacher_notes: false
    furigana_mode: progressive
  docx_teacher:
    format: docx
    audience: teacher
    medium: screen
    show_answers: true
    show_teacher_notes: true
    furigana_mode: full
  qbank:
    format: qbank_json
    include_explanations: true
  audio:
    format: studio_manifest
```

`furigana_mode: progressive` bỏ furigana của chữ Hán đã học ở bài trước; `full` giữ toàn bộ. Bản `student` không được chứa đáp án ở bất kỳ đâu, kể cả phụ lục.

### `print_spec.yaml` — yêu cầu của nhà in

```yaml
bleed_mm: 3
crop_marks: true
binding: perfect
color_mode: cmyk
page_count_multiple: 4
```

File này **chỉ** chứa thông số engine chưa có. Không khai báo lại:

| Thông số | Nơi khai báo duy nhất |
| :--- | :--- |
| Khổ giấy, lề, lề đối xứng | `setup_document` trong `src/izumi_book/builder.py` |
| Font, màu, cỡ chữ, khoảng cách, độ rộng cột | `src/izumi_book/design.py` |
| Số trang, chân trang, bài mới ở trang lẻ | `start_section` trong `src/izumi_book/builder.py` |
| Engine audio | `ALLOWED_AUDIO_ENGINE` trong `src/izumi_book/config.py` |

**Giới hạn của Word:** DOCX không có vùng bleed, dấu xén hay màu CMYK. Tab đỏ số bài chạy sát mép giấy, nên cắt lệch một chút là lộ viền trắng. Khi gửi in, báo nhà in rằng PDF đúng khổ thành phẩm, chưa có bleed, và duyệt bản in thử trước khi in hàng loạt.

## 5. Lệnh kiểm định bắt buộc trước khi Commit / Push

```powershell
# 1. Kiểm tra rào chắn Public (chặn file nặng >5MB, sách bản quyền, nội dung 21 cuốn)
python scripts/check_public_guardrails.py

# 2. Chạy toàn bộ bộ test tự động
pytest -q

# 3. Kiểm tra trạng thái Git sạch sẽ (Cấm tuyệt đối git clean -fdx)
git status --short
```

Sổ tay thao tác cho AI (6 bộ kiểm, lệnh thật, bảng tra lỗi QC, điều kiện PASS đủ): [`QC_GUIDE_FOR_AI.md`](./QC_GUIDE_FOR_AI.md).
Quy trình nâng cấp giáo trình cũ → mới (3 mức L1–L3, 8 chặng có entry/exit, thang severity, sổ issue local, scorecard, 10 failure mode, nguồn tham khảo): [`CONTENT_MODERNIZATION_PLAYBOOK.md`](./CONTENT_MODERNIZATION_PLAYBOOK.md).
Kế hoạch 21 cuốn từ nhiều nguồn tham khảo (R0–R5, crosswalk 2 người, 4 mode chuyển đổi, gate từng bước): [`MULTI_SOURCE_CURRICULUM_PLAN.md`](./MULTI_SOURCE_CURRICULUM_PLAN.md).
