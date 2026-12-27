# Kế hoạch Arc 2 — Sóng gió tiệm bánh mùa xuân (`ch06` → `ch10`)

- **Vũ trụ / Series:** `izumi_main` / `izumi_book_stories` (lane `story`, `IZUMI_BOOK`)
- **POV chính:** `hana` (chuyển góc nhìn từ Nagi sang Hana)
- **Hình thức & cấp độ:** Truyện đọc đời sống kịch tính – ấm áp, song ngữ Nhật–Việt từng đoạn, **JLPT N3** (~550–700 chữ Nhật/chương, furigana `漢字(かな)`, kính ngữ tiếp khách thực chiến).

## 1. Xung đột & thông điệp cốt lõi
- Hana bị đẩy vào ca làm thêm đầu tiên sớm 1 tuần đúng đợt cao điểm tháng Tư; tật **vội vàng chộp ngay từ khóa đầu** đẩy cô vào sự cố đơn đặt 30 hộp bánh sự kiện — buộc cả 4 người phải chạy đua thời gian xử lý.
- Thông điệp khép arc: **"Sai sót không đáng sợ bằng giấu lỗi — cứ bình tĩnh nghe cho hết câu và báo cáo thẳng thắn."**

## 2. Dàn nhân vật & bối cảnh (`locations.toml`)
- Địa điểm mới thuần `story`: `station_bakery` (*Tiệm bánh Komorebi gần nhà ga*).
- `ch06`: `hana`, `fumi`, `nagi` — `station_bakery`
- `ch07`: `hana`, `nagi`, `izumi` — `station_bakery`
- `ch08`: `hana`, `fumi`, `izumi` — `cafe_morning`
- `ch09`: `hana`, `fumi`, `nagi`, `izumi` — `station_bakery`
- `ch10`: `hana`, `fumi`, `nagi`, `izumi` — `station_bakery` / `sunny_park`

## 3. Bí mật (`author_truth`) & Manh mối (`callbacks`)
- **Bí mật nội bộ (`author_truth`, khóa ẩn đến `ch09`):** Vị khách khó tính đặt 30 hộp bánh sự kiện ở `ch07` thực chất là đối tác công ty cũ mà **Fumi** từng làm việc cùng — người cực kỳ coi trọng sự trung thực khi báo lỗi hơn là giấu giếm.
- **Callbacks:**
  - `CB-007` *(gieo `ch05` → gỡ `ch06`)*: Buổi đứng tiệm đầu tiên đột xuất của Hana sáng thứ Hai.
  - `CB-008` *(gieo `ch07` → gỡ `ch09`)*: Đơn đặt 30 hộp bánh bị Hana nghe nhầm giờ giao từ 10 giờ sang 14 giờ.
  - `CB-009` *(gieo `ch08` → gỡ `ch10`)*: Danh thiếp / thẻ tích điểm vị khách để quên tại quầy.

## 4. Nhịp 5 chương (có cao trào rõ ràng)
- **Ch06 — Bảy giờ sáng ở quầy tính tiền (`station_bakery`):** Gỡ `CB-007`. Giờ cao điểm khách ùn tới, máy tính tiền kẹt giấy ngay ca đầu của Hana; Fumi và Nagi ghé mua bánh kịp thời giữ nhịp giúp Hana bình tĩnh lại. *(N3: `〜うちに`, `〜ばかりで`)*
- **Ch07 — Cuộc gọi đặt 30 hộp bánh (`station_bakery`):** Hana nghe điện thoại đặt đơn lớn lúc đang vội và nghe nhầm giờ giao (gieo `CB-008`); cuối ca quản lý khen làm tốt khiến cô không ngờ sự cố lớn đang chờ sáng mai. *(N3: `〜つもりだった`, `〜はずだ`)*
- **Ch08 — Sự cố lúc 9 giờ 30 (`cafe_morning`):** Khách gọi hỏi đơn giao 10 giờ trong khi lò mới chuẩn bị cho 14 giờ! Hana hoảng loạn định tự gánh; Izumi giữ bình tĩnh, Fumi chỉ cách báo cáo – xin lỗi chuẩn đi làm (`報連相`), gieo `CB-009`. *(N3: `〜わけではない`, `〜てはいけない`)*
- **Ch09 — Ba mươi phút cứu nguy (`station_bakery`):** Cả nhóm phối hợp quản lý gói bánh cấp tốc và thương lượng giao 2 đợt; Fumi nhận ra đối tác quen (tiết lộ `author_truth`), gỡ `CB-008` sát giờ chót. *(N3: `〜おかげで`, `〜ことにしている`)*
- **Ch10 — Chiếc bánh mì nóng đầu tiên tự tay bán (`station_bakery` → `sunny_park`):** Gỡ `CB-009`. Vị khách quay lại khen thái độ trung thực của Hana; khép Arc 2 và cài mồi sang **Arc 3 (JLPT N2 — dự án công sở của Fumi)**. *(N3: `〜ようにする`, `〜てよかった`)*
