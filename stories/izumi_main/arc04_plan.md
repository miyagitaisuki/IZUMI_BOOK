# Kế hoạch Arc 4 — Thử thách của người luôn bình tĩnh (`ch16` → `ch20`)

- **Vũ trụ / Series:** `izumi_main` / `izumi_book_stories` (lane `story`, `IZUMI_BOOK`)
- **POV chính:** `izumi` (giáo viên tiếng Nhật cho người đi làm tại một trung tâm ở Tokyo)
- **Hình thức & cấp độ:** Truyện đọc công sở – đời thường có kịch tính và chiều sâu thực tế, song ngữ Nhật – Việt từng đoạn, **JLPT N2** (đạt sàn ≥ 3.000 ký tự Nhật / ≥ 1.500 từ Việt mỗi chương, furigana `漢字(かな)`).
- **Trọng tâm công việc:** Lớp tiếng Nhật thực hành buổi tối 6 buổi (`夜の実践日本語クラス`, thứ Ba & thứ Năm, 19:30–21:00) dành cho người đi làm theo ca (điều dưỡng, bếp, kho vận, khách sạn). Quy định trung tâm: sĩ số giảm xuống dưới một nửa (≤ 4/8 học viên) sẽ bị dừng lớp giữa chừng.

## 1. Xung đột & thông điệp cốt lõi
- Izumi luôn là chỗ dựa điềm tĩnh của cả nhóm, quen đặt câu hỏi mở cho người khác nhưng chưa bao giờ nói chuyện khó khăn của chính mình. Khi đứng lớp tối cho những học viên vừa tan ca kiệt sức, điểm mù của cô lộ rõ: mải bám theo giáo án kính ngữ chuẩn và suy luận sư phạm mà bỏ qua câu hỏi thật sự người học đang mang trong lòng.
- Học viên Linh (thực tập sinh điều dưỡng, 23 tuổi) không cần một bài giảng dài về cấu trúc tôn kính ngữ; em cần biết phải nói gì trong 10 giây đầu khi ông cụ ở viện vừa bị ngã và người nhà đang hoảng loạn.
- Thông điệp khép arc: **“Người luôn bình tĩnh không phải là người có sẵn mọi câu trả lời — mà là người dám đặt viên phấn xuống, nói ‘cô không biết’, và nghe lại từ đầu.”**

## 2. Dàn nhân vật & bối cảnh (`locations.toml`)
- `ch16`: `izumi` (cùng học viên Linh, lớp học tối) — `school_classroom` → phòng riêng của Izumi
- `ch17`: `izumi` (cùng Asahina, Linh, lớp học tối) — `jinbocho_old_bookshop` → `school_classroom`
- `ch18`: `izumi`, `nagi`, `hana`, `fumi` — `cafe_morning` → `station_bakery` → `school_classroom`
- `ch19`: `izumi` (cùng Linh, lớp học tối) — `school_classroom` → đường ra ga tối mưa
- `ch20`: `izumi`, `nagi`, `hana`, `fumi` (cùng Asahina) — `sunny_park` → `jinbocho_old_bookshop`

## 3. Manh mối & Callbacks
- `CB-013` *(gieo `ch15` → gỡ `ch16`)*: Lớp tối 6 buổi cho người làm ca mà Izumi còn do dự nhận lời; quy định học viên bỏ quá nửa sẽ bị cắt lớp.
- Tờ giấy gấp tư trong cuốn sổ giáo án của Izumi *(gieo `ch16` → lộ một phần ở `ch19`)*.
- Cuốn sách cũ về công việc điều dưỡng do Asahina lặng lẽ để dành sau quầy *(nhịp đời thường – tình cảm nhẹ ở `ch17` → trả lễ ở `ch20`)*.
- `CB-015` *(gieo `ch20` → mở Arc 5)*: Tấm áp phích Hội chợ sách phố cổ Jinbocho cuối tháng, còn một gian nhỏ lệ phí 40.000 yên.

## 4. Nhịp 5 chương (JLPT N2)
- **Ch16 — Tờ giấy gấp tư trong sổ giáo án (`school_classroom` → phòng Izumi):** Gỡ `CB-013`. Khai giảng lớp tối 6 buổi (8 học viên làm ca); tờ giấy gấp tư rơi khỏi mép sổ. Izumi giảng bài bản nhưng lớp kiệt sức, Linh ngập ngừng hỏi chuyện sự cố ở viện. Về phòng một mình ăn cơm nắm tiện lợi, nhắn nhóm mọi thứ vẫn ổn. *(N2: `〜ものの`, `〜に応じて`)*
- **Ch17 — Cuốn sách sau quầy (`jinbocho_old_bookshop` → `school_classroom`):** Ghé hiệu sách Jinbocho tìm tài liệu; Asahina lặng lẽ đưa cuốn sách ghi chép điều dưỡng anh đã để dành sẵn. Buổi 2 chỉ còn 6/8 học viên; Linh hỏi thẳng về tình huống ông cụ bị ngã, Izumi lại giảng dài về kính ngữ chuẩn. Sĩ số tiếp tục rớt xuống 5/8. *(N2: `〜にかかわらず`, `〜つつある`)*
- **Ch18 — Ly cà phê nguội giữa buổi sáng (`cafe_morning` → `station_bakery` → `school_classroom`):** Họp mặt sáng thứ Bảy, Izumi cười lảng mọi câu hỏi về lớp; chỉ Fumi thoáng nhận ra ly cà phê cô chưa uống hết. Ghé tiệm bánh thấy Hana đọc nhắc lại đơn hàng rất vững, Izumi tự thấy mình đang trốn tránh. Buổi 3 chỉ còn 4/8 người; quản lý trung tâm để lại giấy nhắc: thứ Năm là hạn cuối trước khi cắt lớp. *(N2: `〜どころではない`, `〜ざるを得ない`)*
- **Ch19 — Câu trả lời không có trong giáo án (`school_classroom` → đường ra ga):** Chiều mưa tháng Năm, Izumi mở hẳn tờ giấy gấp tư của học viên cũ. Buổi 4 có 5 người đến; Linh kể chuyện thật ở viện khi nói hết kính ngữ mà người nhà vẫn khóc. Izumi dừng giảng giữa chừng, đặt phấn xuống và nói: *“Cô không biết. Em hỏi lại cho cô nghe được không?”* Cả lớp ngồi ngang hàng, tự dựng 4 câu ngắn gọn dùng ngay trong 10 giây đầu. *(N2: `〜ことなく`, `〜上で`)*
- **Ch20 — Bốn ly trà đá và tấm áp phích đầu hè (`sunny_park` → `jinbocho_old_bookshop`):** Lớp trụ lại trọn 6 buổi. Dưới tán anh đào đã xanh lá, Izumi lần đầu kể thật với Nagi, Hana, Fumi chuyện mình từng nói “không biết” trước lớp. Trên đường về ghé quầy vé hỏi thoáng chuyện tàu đi xa, rồi sang hiệu sách cảm ơn Asahina và nhìn thấy tấm áp phích Hội chợ sách Jinbocho (`CB-015`), mở cửa sang **Arc 5**. *(N2: `〜つつ`, `〜を問わず`)*
