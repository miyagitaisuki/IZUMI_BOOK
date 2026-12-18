# QUY CHUẨN ĐỊNH DẠNG & SƯ PHẠM — IZUMI BOOK

Tài liệu này là **Single Source of Truth** hợp nhất toàn bộ quy chuẩn trình bày, kỹ thuật Word XML và nguyên tắc sư phạm cho bộ giáo trình **IZUMI BOOK**.

## 1. Nhận diện & Typography
- **Thương hiệu chân trang:** `IZUMI BOOK · Giáo trình Tiếng Nhật Hiện đại` (cấu hình qua `BookConfig`).
- **Font chữ bắt buộc:** Tiếng Nhật `UD Digi Kyokasho NP` (đăng ký đủ `NP`, `NP-R`, `NP-B` trong `word/fontTable.xml`); Tiếng Việt `Times New Roman`.
- **Khổ trang A4 đối xứng (`w:mirrorMargins`):** Lề trong `2.4 cm`, lề ngoài `1.9 cm`, trên/dưới `2.0 cm`, vùng nội dung rộng `16.7 cm`.
- **Real Word Ruby (`<w:ruby>`):** Tỉ lệ `66%` chữ gốc, tối thiểu `8 pt` (`16 hps`), căn giữa.

### Token thiết kế & khoảng cách (Style v2 — Google Gradient 60/30/10)
- Font, màu, cỡ chữ, khoảng cách và độ rộng cột chỉ khai báo trong `src/izumi_book/design.py`. Không hard-code lại trong script từng cuốn.
- **Tỷ lệ 60/30/10:** 60% nền trắng (`#FFFFFF`), 30% nền pastel nhẹ (5–8%) cho khối sư phạm, 10% màu nhấn đậm chuẩn WCAG AAA (≥ 7:1 trên trắng) & gradient Gemini:
  - Xanh dương (cấu trúc / ngữ pháp / hội thoại): `BLUE_DARK = #174EA6`, pastel `BLUE_LIGHT = #E8F0FE`.
  - Đỏ (số mục / audio / cảnh báo): `RED = #A50E0E`, pastel `RED_WASH = #FCEFED`.
  - Vàng hổ phách (ghi chú biểu hiện / mẹo): `AMBER_DARK = #7C4A03`, pastel `AMBER_WASH = #FEF7E0`.
  - Xanh lá (mục tiêu Can-do / chữ Hán / đọc / văn hóa): `GREEN_DARK = #0D5A2A` (đạt chuẩn AAA trên trắng), pastel `GREEN_WASH = #E6F4EA`.
  - **Gradient Gemini (DrawingML `<a:gradFill>` thuần XML):** `GRADIENT_GEMINI = (#4285F4 → #9B72CB → #D96570)` dùng cho dải đầu bài & tai `課 1..8`; `GRADIENT_BLUE_WHITE = (#174EA6 → #4285F4 → #FFFFFF)` dùng cho gạch chân `GT_Section`.
  - **Thẻ Hán tự:** Ô luyện viết khóa vuông 1:1 chính xác `1.4 × 1.4 cm` (`KANJI_BOX_CM = 1.4`, `w:trHeight w:hRule="exact"`, 6 ô/hàng); bảng `compounds` đồng bộ pastel xanh lá.
  - **Tương thích ngược:** `compose.py` và `qc.py` vẫn nhận diện các fill `LEGACY_*` (`#C8102E`, `#1F5FAD`, `#E3EEF9`, `#F4F8FC`).
- Không tạo khoảng cách bằng đoạn rỗng: `layout.apply_layout` (chạy trong `postprocess.save_docx`) xóa đoạn rỗng và tự đặt khoảng đệm quanh bảng. Luôn lưu file qua `save_docx`.
- Đường kẻ của `GT_LessonTitle` và `GT_Section` thuộc về style; không gọi thêm `_p_border` cho tiêu đề.
- Chữ Nhật không in nghiêng; chú thích hình dùng `GT_Caption`.

### Nhấn mạnh theo ngữ nghĩa (`tone`)
Dữ liệu bài học chỉ ghi ý nghĩa, không ghi mã màu hay XML. Renderer chọn cách thể hiện theo token trong `design.py`:

| `tone` | Dùng cho | Thể hiện |
| :--- | :--- | :--- |
| `alert` | Dấu `※`, dạng dễ sai, từ khóa của ghi chú | **Đậm** + token `RED` |
| `muted` | Chú giải phụ, hướng dẫn đọc nhãn | Token `GREY` |
| (không ghi) | Phần còn lại | Theo style của đoạn |

`alert` luôn kèm chữ đậm để vẫn nhận ra khi in đen trắng. Cú pháp: `[{"text": "※ ", "tone": "alert"}, {"text": "phần còn lại"}]`; đoạn không cần nhấn mạnh viết chuỗi thường.

## 2. Checklist 14 Điểm Format Parity (N5–N4)
1. **Ngắt Section trang lẻ (`start_section(..., lesson_no=1..8)`):** Tự động vẽ Tab đỏ mép trang (`課 1`..`課 8`) và chân trang chẵn/lẻ đối xứng. Cấm dùng `add_page_break()` thay cho `start_section()`.
2. **Đầu sách (`Mục lục · Nhân vật`):** Bảng Mục lục 3 cột ẩn viền + Bảng Nhân vật 4 cột có ảnh chân dung `.png` và hộp `"Phong cách vẽ chung"`.
3. **Đầu bài học:** Theo đúng thứ tự `lesson_banner()` → `audio_qr()` → `placeholder()` / tranh mở bài.
4. **Mục `1 かいわ`:** Dùng `dialogue(doc, lines)` đánh số câu tự động. Cấm dùng ngoặc vuông `【Tên】` hoặc chèn dịch tiếng Việt dưới hội thoại.
5. **Mục `2 ことば`:** Bảng 4 cột `["Nhóm", "ことば", "Nghĩa", "＊"]` (`[3.2, 5.0, 7.3, 1.2] cm`). **Cảnh báo API:** `cell_margins()` nhận đơn vị **`dxa` số nguyên** (`1 pt = 20 dxa`), tuyệt đối không truyền số thực `cm` như `0.15`.
6. **Mục `3 ぶんぽう`:** Tiêu đề → Hộp `box(doc, "pattern")` chỉ chứa 1 dòng công thức → Giải thích tiếng Việt bên ngoài hộp → `3–4` ví dụ tiếng Nhật (không kèm dịch tiếng Việt trong ngoặc) → Ghi chú `※`.
7. **Mục `4 ひょうげんノート`:** Hộp `box(doc, "note")` viền đỏ nền hồng nhạt.
8. **Mục `5 れんしゅう`:** Nhãn bậc `① Cơ bản` / `② Vận dụng` / `③ Giao tiếp`, có dòng ví dụ màu xanh `例{れい}）`, câu bài tập bỏ trống đáp án.
9. **Mục `6 よみかき`:** Đủ 3 tiểu mục `Ⅰ 漢字` (5 thẻ Kanji 48pt + tuple 3 phần tử `(từ_có_ruby, cách_đọc_hiragana, nghĩa_VN)`), `Ⅱ 読みもの` (bài đọc riêng + câu hỏi bỏ trống), `Ⅲ 書くれんしゅう`.
10. **Mục `7 まとめのれんしゅう`:** Đủ cả 8 bài (`A. ② Vận dụng` + `B. ③ Giao tiếp`).
11. **Mục `8 ぶんか`:** Bảng 2 cột `[10.4, 6.3] cm` (`culture_box`).
12. **Mục `9 じこひょうか`:** Bảng 4 cột `["Tôi có thể…", "◎ Tốt", "○ Được", "△ Chưa"]` khớp 1:1 với 4 mục tiêu đầu bài.
13. **Phụ lục `A`–`F`:** Đủ 6 mục (`ことばリスト`, `ぶんぽうリスト`, `どうしのかつよう`, `漢字リスト`, `スクリプト`, `こたえ`).
14. **Không lạm dụng `check=False` & `w:cantSplit`:** Mọi câu tiếng Nhật phải qua kiểm tra của builder để đạt `0` warnings; 100% hàng bảng phải có `<w:cantSplit/>`.

## 3. Kiến trúc 9 Mục Chuyên biệt N3 (Cuốn 13–21)
Triển khai trong Wave 3 (`n3_builder.py`), giữ nguyên 14 tiêu chí kỹ thuật nhưng nâng cấp nội dung 9 mục:
1. `1 本文・かいわ`: Văn bản ngữ cảnh chuẩn thể loại + Hội thoại ứng dụng.
2. `2 語彙・連語`: Bảng 4 cột kèm `連語・類義語` + Hộp `オノマトペ`.
3. `3 文法・使い分け`: Ngữ pháp gắn nhãn văn phong (`【硬い表現】`, `【話し言葉】`, `【書き・話し両方】`).
4. `4 使い分け・表現ノート`: Bảng đối chiếu cấu trúc dễ nhầm (`◯` / `×`).
5. `5 実践れんしゅう`: Bổ sung bài tập dấu sao `★` và ngữ pháp đoạn văn (`文章の文法`).
6. `6 よみかき`: 5 thẻ Kanji 48pt + Từ đồng âm `同音異義語` + Hộp chiến thuật đọc hiểu `読解のポイント`.
7. `7 まとめのれんしゅう`: Quét thông tin (`情報検索`) & Thảo luận quan điểm.
8. `8 ぶんか`: Văn hóa công sở & xã hội Nhật Bản hiện đại.
9. `9 じこひょうか`: Bảng 4 cột khớp 4 mục tiêu Can-do.

## 4. Nguyên tắc Sư phạm & Minh họa
- Thời lượng thiết kế: **90 phút/bài**, trần cứng **4 điểm ngữ pháp/bài** (lý tưởng 2–3).
- Cấm dùng thuật ngữ ngôn ngữ học hàn lâm (`主語`, `目的語`, `修飾語`, `品詞`, `活用形`, `機能語`, `受け手`, `話し手`).
- Tranh minh họa: bong bóng thoại **100% tiếng Nhật có furigana**, tuyệt đối không có tiếng Anh; giữ dàn nhân vật sách hiện có, đồng bộ cầu nối Lemo-Opuscar khi đưa sang Video Studio.
- Audio: Bắt buộc dùng **AivisSpeech** (`engine: "aivis"`), không dùng VOICEVOX.
