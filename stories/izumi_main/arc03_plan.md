# Kế hoạch Arc 3 — Bản đề xuất vượt ngoài chữ “Thường thì” (`ch11` → `ch15`)

- **Vũ trụ / Series:** `izumi_main` / `izumi_book_stories` (lane `story`, `IZUMI_BOOK`)
- **POV chính:** `fumi` (bộ phận kế hoạch & kinh doanh `企画営業部`)
- **Hình thức & cấp độ:** Truyện đọc công sở – đời thường có kịch tính và chiều sâu thực tế, song ngữ Nhật–Việt từng đoạn, **JLPT N2** (~650–850 chữ Nhật/chương, furigana `漢字(かな)`).
- **Sản phẩm trung tâm:** Chiến dịch ra mắt kênh konbini cho dòng **trà thảo mộc đóng chai buổi tối (`夜のハーブティー`)** của đối tác **Công ty Thương mại Aoba (`青葉商事`)** — hợp đồng lớn nhất quý mà đàn anh Saeki đã theo suốt 3 tháng.

## 1. Xung đột & thông điệp cốt lõi
- Đàn anh Saeki sốt cao nhập viện, dặn cứng *"Trưởng phòng đã duyệt rồi, tuyệt đối đừng sửa bố cục"*. Thế nhưng trên bản in trang 4, Fumi lại tìm thấy tờ giấy nhớ màu vàng do chính Saeki viết vội *「ここ、本当にこのままでいいか？」* gạch ngang biểu đồ so sánh giá.
- Điểm mù `普通は` (*thường thì*) khiến Fumi ban đầu muốn đi đường an toàn. Nhưng qua buổi hỏi cảm nhận ẩn danh (giữ kín NDA) với nhóm bạn, email lạnh lùng từ Aoba, và khoảnh khắc tự mình đứng quan sát khách hàng kiệt sức trước tủ đồ uống konbini, Fumi buộc phải đánh cược: sửa trang 4 sát giờ G và tự chịu trách nhiệm trước cả trưởng phòng lẫn đối tác.
- Thông điệp khép arc: **“Kinh nghiệm là điểm tựa, không phải khuôn đúc — và muốn phá khuôn thì phải đủ bản lĩnh giữ số liệu sau lưng để chịu trách nhiệm.”**

## 2. Dàn nhân vật & bối cảnh (`locations.toml`)
- `ch11`: `fumi`, `izumi` — `fumi_office` → `night_lounge`
- `ch12`: `fumi`, `izumi`, `nagi`, `hana` — `cafe_morning`
- `ch13`: `fumi` (nhắn tin ngắn với `izumi`) — `fumi_office` (kèm cảnh thực địa tại cửa hàng tiện lợi tối thứ Tư)
- `ch14`: `fumi`, `izumi`, `hana`, `nagi` — `client_meeting_room` → `cafe_morning`
- `ch15`: `fumi`, `izumi`, `nagi`, `hana` — `night_lounge`

## 3. Bí mật (`author_truth`) & Manh mối (`callbacks`)
- **Bí mật nội bộ (`author_truth`, khóa ẩn đến `ch14`):** Xem trực tiếp mã `FACT-019` trong `worlds/izumi_main/continuity.toml` (repo private `izumi-studio-rust`); không chép nội dung sang repo public.
- **Callbacks:**
  - `CB-010` *(gieo `ch10` → gỡ `ch11`)*: Buổi thuyết trình đề xuất đối tác tuần sau mà Fumi phải thay đàn anh ốm đột xuất.
  - `CB-011` *(gieo `ch11` → gỡ `ch13`/`ch14`)*: Tờ giấy nhớ màu vàng kẹp lệch ở trang 4 trái ngược với lời dặn "đừng sửa bố cục" của Saeki.
  - `CB-012` *(gieo `ch12` → gỡ `ch14`)*: Email thực dụng từ trưởng bộ phận Công ty Aoba hỏi lý do khách hàng chọn chai trà thảo mộc thay vì trà xanh quen thuộc trước kệ konbini.
  - `CB-013` *(gieo `ch15` → mở Arc 4)*: Mồi dẫn sang Arc 4 (POV Izumi).

## 4. Nhịp 5 chương (JLPT N2)
- **Ch11 — Bộ tài liệu bàn giao lúc chín giờ tối (`fumi_office` → `night_lounge`):** Gỡ `CB-010`. Hợp đồng kênh konbini quý này cho dòng trà thảo mộc buổi tối của Aoba; Saeki dặn đừng sửa vì trưởng phòng đã duyệt, nhưng trang 4 lại có tờ giấy nhớ vàng tự phản bác (`CB-011`). Fumi hẹn Izumi ở lounge, đùa tỉnh bơ và hẹn sáng mai hỏi góc nhìn người tiêu dùng (ẩn danh). *(N2: `〜ざるを得ない`, `〜ものの`)*
- **Ch12 — Cuộc thử nghiệm ẩn danh ở quán cà phê sáng (`cafe_morning`):** Fumi giữ nguyên tắc bảo mật (không mở slide mật, không nêu tên Aoba), chỉ hỏi cảm nhận về ý tưởng một chai trà buổi tối. Nagi kể thật chuyện tối qua "lỡ tay" mua chai trà đắt hơn 30 yên vì dòng chữ ấm áp trên nhãn; Hana góp kinh nghiệm 3 giây của khách tan tầm; Fumi đối chiếu với email Aoba gửi từ tối hôm trước (`CB-012`). *(N2: `〜とは限らない`, `〜わけにはいかない`)*
- **Ch13 — Tủ đồ uống lúc bảy rưỡi tối và trang giấy thứ tư (`fumi_office`):** Show trực tiếp cảnh Fumi đứng quan sát khách tan tầm trước tủ lạnh konbini → viết lại trang 4 (thẻ cổ chai & khu trưng bày tối) đồng thời giữ biểu đồ giá ở phụ lục số 19 để phòng bị phản biện chi phí. Gửi mail báo trước cho trưởng phòng và bước vào đêm trước giờ G với sức ép rủi ro thật. *(N2: `〜に際して`, `〜を踏まえて`)*
- **Ch14 — Phòng họp tầng 12 (`client_meeting_room` → `cafe_morning`):** Đối tác hỏi xoáy thẳng chi phí in ấn & tồn kho cho ý tưởng mới; Fumi bình tĩnh lật phụ lục 19 chứng minh biên lợi nhuận và chốt bằng góc nhìn người mua thật. Tiết lộ `author_truth`, gỡ trọn `CB-012`. *(N2: `〜にもかかわらず`, `〜次第だ`)*
- **Ch15 — Ly trà đêm muộn và lời hẹn mùa hè (`night_lounge`):** Cả bốn người mừng dự án bước vào giai đoạn thử nghiệm; Saeki bình phục gửi lời cảm ơn; khép Arc 3 và gieo `CB-013` sang **Arc 4 (POV Izumi)**. *(N2: `〜甲斐がある`, `〜をきっかけに`)*
