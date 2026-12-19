# CHƯƠNG TRÌNH 21 CUỐN — IZUMI BOOK (N5 → N4 → N3)

Bộ giáo trình **IZUMI BOOK** gồm **21 cuốn** (168 bài học, **640 chữ Hán độc lập** theo chuẩn OpenJLPT N5–N3), chia thành 3 giai đoạn nối tiếp:

**Chốt của thầy (2026-12-19):** ranh giới cấp độ là **Cuốn 1–6 = N5, Cuốn 7–12 = N4, Cuốn 13–21 = N3** (thay bản cũ 1–5 / 6–12); **đã chốt đưa phần N4/N3/ngoài khung của Cuốn 6 ra khỏi N5** (kiểm đếm `BOOK_TAUGHT_KANJI[6]` thực tế có **42 chữ lẫn**: 31 N4, 7 N3, 3 ngoài N5–N3 là `林, 森, 池`, 1 N5 là `人` — thay cho ước lượng cũ 44); mốc chữ Hán theo **OpenJLPT** (`N5 = 84 · N4 = +169 · N3 = +387 → 640`), và `≤ 5 chữ Hán/bài` là **mức trần**; ngân sách N4/N3 giữ 72h lớp (N3 108h) và bù bằng tự học + workbook luyện thi thực chiến. Kế hoạch tái phân bổ, nguồn tham khảo, KB & 3 sản phẩm (textbook · teacher edition · workbook): [`MULTI_SOURCE_CURRICULUM_PLAN.md`](./MULTI_SOURCE_CURRICULUM_PLAN.md).

```mermaid
xychart-beta
    title "MỐC TÍCH LŨY CHỮ HÁN THEO CẤP (640 CHỮ HÁN ĐỘC LẬP — OPENJLPT N5–N3)"
    x-axis ["C1","C2","C3","C4","C5","C6","C7","C8","C9","C10","C11","C12","C13","C14","C15","C16","C17","C18","C19","C20","C21"]
    y-axis "Tổng Kanji tích lũy" 0 --> 700
    bar [0, 17, 34, 51, 68, 84, 112, 140, 168, 196, 224, 253, 296, 339, 382, 425, 468, 511, 554, 597, 640]
```

> Mốc cuối mỗi cấp là **84 (C6) / 253 (C12) / 640 (C21)** theo KB v1 (`OpenJLPT`, `≤ 5 chữ Hán/bài`); phân bổ chi tiết từng cuốn trong mỗi cấp sẽ chốt khi đi vào Pha A/B/C ([`MULTI_SOURCE_CURRICULUM_PLAN.md`](./MULTI_SOURCE_CURRICULUM_PLAN.md) §5.3).

## Phân bổ 3 Giai đoạn

| Giai đoạn | Cấp độ | Quy mô | Kanji mới | Tích lũy |
| :--- | :---: | :--- | :---: | :---: |
| **Giai đoạn 1** | **JLPT N5** | Cuốn 1 – Cuốn 6 (48 bài) | **+84** (chuyển 42 chữ lẫn của C6 khỏi N5) | **84** |
| **Giai đoạn 2** | **JLPT N4** | Cuốn 7 – Cuốn 12 (48 bài) | **+169** (nhận 31 chữ N4 từ C6) | **253** |
| **Giai đoạn 3** | **JLPT N3** | Cuốn 13 – Cuốn 21 (72 bài) | **+387** (nhận 7 chữ N3 từ C6) | **640** |

## Ma trận Trạng thái Hiện tại (Local Workspace)

| Nhóm cuốn | Trạng thái Mã nguồn (`.py`) | Trạng thái Xuất bản (`dist/`) | Trạng thái Audio / Tranh / QBank | Kế hoạch hành động |
| :--- | :--- | :--- | :--- | :--- |
| **Cuốn 1 (N5)** | `build_B1.py` + `syllabus_b01.py` (legacy) | Có DOCX/PDF | Có 118 ảnh `IMEJI100_v1` (local) | Pha A: đưa về chuẩn compose + audit 5 lăng kính + Audio/QBank |
| **Cuốn 2–5 (N5)** | Có `bookletN_data.json` + `build_bookletN.py` (codify) | Có DOCX/PDF | Có 1 phần ảnh B02–B04 + 1 MP3 mẫu B03 | Pha A (Mode A): audit 5 lăng kính + đối chiếu nguồn N5 + QC 0/0 + Audio/QBank |
| **Cuốn 6 (N5 — chốt 2026-12-19)** | Có `booklet6_data.json` + `build_booklet6.py` (codify) | Có DOCX/PDF | Chưa có | Pha A: tách 42 chữ lẫn (31 N4 → 7–12, 7 N3 → 13–21, 3 ngoài khung, giữ 1 N5), bù N5 theo KB, QC 0/0 |
| **Cuốn 7–8 (N4)** | Thiếu `.py` (chỉ có DOCX trong `dist/`) | Có DOCX | Chưa có | Pha B (Mode B): codify từ DOCX + đối chiếu nguồn N4 |
| **Cuốn 9–12 (N4)** | Có script cũ (B09–B12) | Có DOCX | Chưa có | Pha B (Mode C): refactor sang `compose_booklet` + sửa tồn đọng |
| **Cuốn 13–21 (N3)** | Chưa có (`n3_builder` ở Pha C) | Chưa có | Chưa có (mới 1/6 nguồn N3) | Pha C (Mode D): bổ sung nguồn + crosswalk + viết mới 9 mục N3 |
