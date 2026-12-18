# KIẾN TRÚC XUẤT BẢN & BÁO CÁO CHẨN ĐOÁN

Vì sao sách từng lệch layout, đã sửa ở đâu, và mỗi quyết định trình bày nằm ở module nào.

## 1. Pipeline

| Bước | Module / hàm | Quyết định gì |
|---|---|---|
| Nguồn | `booklets/bNN/*.json` (local) hoặc script dùng `builder` | Nội dung, thứ tự các mục |
| Trích DOCX có sẵn | `scripts/codify_docx.py` → `extract_docx_blocks` | DOCX → khối JSON (tên style, run đậm/nghiêng/màu, ảnh, độ rộng cột) |
| Lesson contract | `src/izumi_book/contracts.py`, `schemas/` | Dữ liệu cho Studio / QBank; không liên quan trình bày, **không đổi** |
| Dựng thành phần | `src/izumi_book/compose.py` → `classify_table`, `render_table`, `compose_booklet` | Nhận diện banner, audio, hộp mẫu câu, thẻ chữ Hán, bảng… rồi vẽ bằng đúng một renderer |
| Token thiết kế | `src/izumi_book/design.py` | **Nguồn duy nhất** của font, màu, khoảng cách, style, độ rộng cột |
| Sinh DOCX | `src/izumi_book/builder.py`, `kanji.py` | Section, footer, tab bài, ruby, bảng |
| Layout pass | `src/izumi_book/layout.py` → `apply_layout` (gọi từ `postprocess.save_docx`) | **Nơi duy nhất** quyết định khoảng trắng dọc và ngắt trang quanh bảng |
| QC cấu trúc | `src/izumi_book/qc.py` → `audit_structure` | File mở được, có phân cấp, không có đoạn rỗng |
| QC bản in | `scripts/render_check.py` (local, cần Word) | Render thật: chữ tràn lề, trang trống, tiêu đề mồ côi, contact sheet |

## 2. Nguyên nhân gốc

| # | File · hàm | Nguyên nhân | Bằng chứng | Ảnh hưởng | Cách sửa |
|---|---|---|---|---|---|
| 1 | `kanji.py` · `kanji_entry` | Xóa sạch ô luyện viết mà không thêm lại đoạn văn; `w:tc` phải kết thúc bằng `w:p` | Bài mẫu 30 ô hỏng, B9 240, B10 60, B12 240 | Word báo file hỏng, trong khi QC và CI vẫn PASS | Ô luôn có đoạn văn; `ensure_cell_paragraphs`; QC báo lỗi |
| 2 | `codify_docx.py` · `_get_p_style` | So style **ID** (`GTSection`, do Word đổi) với **tên** (`GT_Section`) | B3 453/453 và B4 486/486 đoạn rơi về `GT_Body` | Mất toàn bộ phân cấp tiêu đề | Tra ID → tên qua `styles.xml` |
| 3 | `codify_docx.py` · `BUILDER_TEMPLATE` | Mọi bảng được vẽ lại thành một lưới chung, độ rộng đoán; khoảng 190 dòng bị chép vào từng sách | 56–120 cặp bảng dính nhau mỗi cuốn; B4 mất 10 ảnh | Hộp, banner, thẻ chữ Hán biến mất; sách không đồng bộ | `compose.py` dùng chung; script mỗi cuốn chỉ còn một lời gọi |
| 4 | `codify_docx.py` · `_detect_lesson_section` | Đếm cả banner lẫn tiêu đề là đầu bài | B5: banner đứng một mình, bài 1 mang tab "2" | Sai số bài, trang gần trống | Chỉ banner là ranh giới bài |
| 5 | Các script sách · `gap()` | Khoảng cách làm bằng đoạn rỗng, không module nào chịu trách nhiệm | B1 138, B12 233 đoạn rỗng | Nhịp dọc không đều, hàng tiêu đề bảng mồ côi | `normalize_flow`, `_paginate_table` |
| 6 | `builder.py` · `setup_document` | Không khai báo `compatibilityMode` nên Word chạy kiểu 2007; tab bài tính sai gốc | Cột hội thoại lệch; tab hụt mép giấy 1 cm | Hội thoại lệch, tab đè chữ | Chế độ 15; `posOffset` tuyệt đối |
| 7 | `builder.py` · `cell_margins`; script B10–B12 | `0.15` (cm) bị cắt thành 0 dxa; thụt treo 3 cm trên lề 0,6 cm | Hội thoại B11 chạy ra ngoài lề trái | Chữ dính viền, tràn lề | Đổi cm sang dxa kèm cảnh báo; `clamp_hanging_indents` |
| 8 | `qc.py` | Chỉ kiểm tra XML có mặt, không kiểm tra cấu trúc hay bản in | Lỗi 1–5 đều qua QC | "PASS" không có nghĩa là in được | `audit_structure` + `render_check.py` |

## 3. Trả lời các câu hỏi kiểm tra

- **Cấu trúc bài học:** nội dung JSON hoặc script; `compose_booklet` chỉ chia section theo banner.
- **Phân cấp thị giác:** `design.STYLE_SPECS` (kèm outline level và đường kẻ). Trước đây có ít nhất 3 nguồn định dạng: style, helper của `builder`, script từng cuốn.
- **Hard-code còn lại:** script B1 và các script N4 cũ gọi trực tiếp `builder`; layout pass chuẩn hóa khoảng cách của chúng nhưng không vẽ lại thành phần.
- **Postprocess có ghi đè style không:** không. Nó chỉ thêm thuộc tính dàn trang, đoạn đệm `GT_Spacer`, và kéo lại thụt treo vượt lề.
- **Nhất quán giữa các bài:** cùng loại thành phần luôn đi qua cùng một renderer.

## 4. Tương thích

- Lesson Contract v1 và schema không đổi.
- JSON khối cũ (không có `runs`, `widths_cm`, `img`) vẫn dựng được; các trường mới là tùy chọn.
- `from izumi_book.builder import *` vẫn có đủ các tên cũ.

## 5. Giới hạn đã biết

- B7–B12 chưa được codify: `relayout` sửa được khoảng cách và file hỏng, nhưng giữ thiết kế cũ (tab bài hụt mép, thẻ chữ Hán hẹp hơn lề).
- QC nội dung của B7–B12 còn lỗi: footer thiếu thương hiệu; B7, B10, B11 thiếu tab bài; B10, B11 dùng `【Tên】` trong hội thoại; B11 có thuật ngữ bị cấm.
- Khung `[HÌNH …]`, `[QR …]` chưa có ảnh thật; tranh B4 có chữ tiếng Anh.
- B2–B6 bắt đầu bài ở trang kế tiếp (`odd_page=False`), khác mục 1 của checklist trong `STYLE_GUIDE.md`.
