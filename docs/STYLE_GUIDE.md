# QUY CHUẨN ĐỊNH DẠNG & SƯ PHẠM — IZUMI BOOK

Tài liệu này là **Single Source of Truth** hợp nhất toàn bộ quy chuẩn trình bày, kỹ thuật Word XML và nguyên tắc sư phạm cho bộ giáo trình **IZUMI BOOK**.

## 1. Nhận diện & Typography
- **Thương hiệu chân trang:** `IZUMI BOOK · Giáo trình Tiếng Nhật Hiện đại` (cấu hình qua `BookConfig`).
- **Font chữ bắt buộc:** Tiếng Nhật `UD Digi Kyokasho NP` (đăng ký đủ `NP`, `NP-R`, `NP-B` trong `word/fontTable.xml`); Tiếng Việt **Inter v4** (`Inter 18pt` thường/đậm, `Inter 18pt Light` cho phụ đề/tiêu đề tiếng Việt, `Inter 18pt SemiBold` cho số mục/nhãn bậc).
- **Khổ trang A4 đối xứng (`w:mirrorMargins`):** Lề trong `2.4 cm`, lề ngoài `1.9 cm`, trên/dưới `2.0 cm`, vùng nội dung rộng `16.7 cm`.
- **Real Word Ruby (`<w:ruby>`):** Tỉ lệ `66%` chữ gốc, tối thiểu `8 pt` (`16 hps`), căn giữa.

### Token thiết kế & khoảng cách (Style v2 Chốt Chuẩn — Google Gradient Replica + Inter)
- Font, màu, cỡ chữ, khoảng cách và độ rộng cột chỉ khai báo trong `src/izumi_book/design.py`. Không hard-code lại trong script từng cuốn.
- **Tỷ lệ 60/30/10 & 4 vai trò sư phạm WCAG AAA (≥ 7:1 trên `#FFFFFF`):**
  - `grammar` (Xanh dương — `3 ぶんぽう`, hộp mẫu câu, bảng cấu trúc): accent `#1A73E8`, pastel `#EEF4FE`, chữ đậm AAA `#174EA6`.
  - `vocab` (Xanh lá — `2 ことば`, `5 れんしゅう`, `6 漢字`, `7 まとめ`, `9 じこひょうか`, mục tiêu Can-do): accent `#1E8E3E`, pastel `#EBF7EE`, chữ đậm AAA `#0D5A2A`.
  - `dialogue` (Vàng hổ phách — `1 かいわ`, `8 ぶんか`): accent `#F29900`, pastel `#FEF7E6`, chữ đậm AAA `#7A4100`.
  - `alert` (Đỏ san hô — `4 ひょうげんノート`, cảnh báo `※`, audio `♪`): accent `#D93025`, pastel `#FCEEEF`, chữ đậm AAA `#A50E0E`.
  - `muted` (Xám trung tính — chú thích phụ): accent `#5F6368`, pastel `#F3F4F6`, chữ đậm AAA `#3C4043`.
- **Banner đầu bài & Tai lề Gemini Gradient (`GRADIENT_GEMINI = #4285F4 → #9B72CB → #D96570`):**
  - Banner `第n課 | B À I n` dùng nền PNG nhúng phía sau text XML thật với **gradient dọc xanh → tím → hồng ở bên dưới** (đồng bộ tai lề `課 1..8`) kèm dải 4 màu Google (`#4285F4`, `#D93025`, `#F29900`, `#1E8E3E`) ở đáy.
  - Tiêu đề mục `GT_Section`: giữ nguyên là đoạn văn top-level, số mục + chữ Nhật + tiếng Việt đồng nhất một màu AAA theo vai trò, góc chữ L liền mạch không kẽ hở bằng `gradient_bar` tan trắng bên dưới; **không** dùng viền đáy kế thừa trong style (tuyệt đối không còn 2 line đè nhau).
- **Thẻ Hán tự không crop & Lưới `十字リーダー` 1:1:** Hàng thẻ cao tối thiểu `1.78 cm` (`KANJI_ROW_CM = 1.78`), chữ mẫu `34 pt` căn giữa không cắt chân nét; lưới luyện viết 6 ô vuông `1.4 × 1.4 cm` (`8.4 × 1.4 cm`) có nét đứt chữ thập `十字リーダー` nhúng PNG thuần stdlib; bảng `compounds` đồng bộ pastel xanh lá.
- **Tương thích ngược:** `compose.py`, `layout.py` và `qc.py` vẫn nhận diện các fill `LEGACY_*` (`#C8102E`, `#1F5FAD`, `#E3EEF9`, `#F4F8FC`) và các pastel v2.0.
- Không tạo khoảng cách bằng đoạn rỗng: `layout.apply_layout` (chạy trong `postprocess.save_docx`) xóa đoạn rỗng và tự đặt khoảng đệm quanh bảng. Luôn lưu file qua `save_docx`.
- Chữ Nhật không in nghiêng; chú thích hình dùng `GT_Caption`.

### Nhấn mạnh theo ngữ nghĩa (`tone`)
Dữ liệu bài học chỉ ghi ý nghĩa, không ghi mã màu hay XML. Renderer chọn cách thể hiện theo token trong `design.py`:

| `tone` | Dùng cho | Thể hiện |
| :--- | :--- | :--- |
| `alert` | Dấu `※`, dạng dễ sai, từ khóa của ghi chú | **Đậm** + token `RED` |
| `muted` | Chú giải phụ, hướng dẫn đọc nhãn | Token `GREY` |
| (không ghi) | Phần còn lại | Theo style của đoạn |

`alert` luôn kèm chữ đậm để vẫn nhận ra khi in đen trắng. Cú pháp: `[{"text": "※ ", "tone": "alert"}, {"text": "phần còn lại"}]`; đoạn không cần nhấn mạnh viết chuỗi thường.

### Đánh dấu từ vựng / ngữ pháp vượt cấp (`preview_book` — học xoắn ốc)
- **Cho phép giới thiệu trước** các từ vựng/ngữ pháp ở cấp/cuốn sau để học viên làm quen tự nhiên; không cấm cứng, nhưng phải gắn dấu trực quan.
- **Mã cuốn:** `Cuốn k` ↔ `k × 100` (từ `100` đến `2100`, ví dụ Cuốn 8 → `800`, Cuốn 18 → `1800`, Cuốn 21 → `2100`).
- **Thể hiện (hàm `builder.preview_run`):**
  - Gạch chân **nét đứt màu cam** (`PREVIEW_ORANGE = #E67700`, `<w:u w:val="dash" w:color="E67700"/>`) **chỉ dưới chữ gốc** (không gạch dưới furigana `<w:rt>`).
  - **Số mũ nhỏ trên đầu** (`PREVIEW_ORANGE_DARK = #B45309`, đậm, `superscript`, cỡ `max(6.0, round(size * 0.56, 1)) pt`) đặt **sau** cụm `<w:ruby>` để không đè furigana.
- **Kiểm định:** vẫn kiểm tra thiếu furigana; các dòng `role="preview"` có `preview_book` hợp lệ (`100..2100` và `> cuốn hiện tại × 100`) hợp lệ trong `validate_curriculum_map.py`.

### Bộ 14 icon sư phạm Google Gradient (`src/izumi_book/icons.py`)
- Sinh thuần Python (Pillow, anti-aliased 4× → PNG RGBA `96×96` trong suốt), **không dùng asset bản quyền ngoài**, đồng bộ bảng `ICON_GRADIENTS` trong `design.py`.
- Nhúng inline qua `builder.icon_run(p, name, height_mm=4.0)` (khuyến nghị `3.8–4.2 mm` cạnh nhãn/tiêu đề mục):
  - **Kỹ năng (4):** `listen` (Tập nghe), `speak` (Tập nói), `read` (Tập đọc), `write` (Tập viết).
  - **Loại mục (5):** `dialogue` (Hội thoại), `vocab` (Từ vựng), `grammar` (Ngữ pháp), `kanji` (Kanji), `culture` (Văn hóa).
  - **Nhấn mạnh & luyện tập (5):** `alert` (Chú ý), `important` (Quan trọng), `tip` (Mẹo / Ghi chú), `practice` (Luyện tập), `goal` (Mục tiêu).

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
6. `6 よみかき`: 5–6 thẻ Kanji 48pt (3 bài × 6 + 5 bài × 5 = 43 Kanji/cuốn theo `n3_allocation.csv`) + Từ đồng âm `同音異義語` + Hộp chiến thuật đọc hiểu `読解のポイント`.
7. `7 まとめのれんしゅう`: Quét thông tin (`情報検索`) & Thảo luận quan điểm.
8. `8 ぶんか`: Văn hóa công sở & xã hội Nhật Bản hiện đại.
9. `9 じこひょうか`: Bảng 4 cột khớp 4 mục tiêu Can-do.

## 4. Nguyên tắc Sư phạm, Hệ thống Nhân vật & Minh họa
- Thời lượng thiết kế: **90 phút/bài**, trần cứng **4 điểm ngữ pháp/bài** (lý tưởng 2–3).
- Cấm dùng thuật ngữ ngôn ngữ học hàn lâm (`主語`, `目的語`, `修飾語`, `品詞`, `活用形`, `機能語`, `受け手`, `話し手`).
- Audio: Bắt buộc dùng **AivisSpeech** (`engine: "aivis"`), không dùng VOICEVOX.

### Hệ thống 4 Nhân vật Chính — Đại học IMEJI (SSOT)
Chỉ **4 nhân vật chính** dưới đây được giới thiệu trên trang mở đầu **Nhân vật**, có LoRA riêng và dùng để sinh toàn bộ tranh minh họa nhân vật của bộ giáo trình:

| Mã | Tên sách (JP) | Tên gọi | Vai trò tại Đại học IMEJI | Chuyên môn / Vị trí | Tính cách | Giọng AivisSpeech |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `NV-01` | `いずみ先生` | **Izumi** | Giáo viên Đại học IMEJI | Chuyên dạy ngữ pháp | Điềm đạm, kỹ lưỡng, chu đáo | `まい` |
| `NV-02` | `はな` | **Hana** | Sinh viên năm 1 (mới vào trường) | Sinh viên năm nhất | Hiền hậu, dễ thương, hay tò mò | `花音` |
| `NV-03` | `ふみ` | **Fumi** | Sinh viên năm 3 (đàn anh của Hana) | Sinh viên năm ba | Trầm tính, chu đáo, ấm áp | `fumifumi` |
| `NV-04` | `なぎ先生` | **Nagi** | Giảng viên thực tập Đại học IMEJI | Chuyên dạy giao tiếp tiếng Nhật | Lạc quan, yêu đời | `Nagi` |

- **Quy tắc Nhân vật Phụ:** Các nhân vật phụ (bạn cùng lớp, nhân viên cửa hàng, người hỏi đường, bác sĩ, đồng nghiệp...) **không có ảnh chân dung, không có LoRA và không đưa vào trang mở đầu Nhân vật**, nhưng vẫn xuất hiện linh hoạt trong hội thoại, bài đọc và bài tập để tránh lặp nhân vật.
- **Phong cách Minh họa Giáo trình:** Bắt buộc dùng **phong cách anime 2D tỉ lệ người trưởng thành (non-chibi)** cho cả 4 nhân vật chính (sinh bằng `NetaYume_v4_all_in_one.safetensors` + 4 LoRA v4 tương ứng) — **tuyệt đối không dùng phong cách chibi** của `IZUMI_STUDIO_RUST`. Bong bóng thoại trong tranh **100% tiếng Nhật có furigana** trên nền trắng sạch, tuyệt đối không có tiếng Anh.
