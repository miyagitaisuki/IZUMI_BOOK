# CHƯƠNG TRÌNH 21 CUỐN — IZUMI BOOK (N5 → N4 → N3)

Bộ giáo trình **IZUMI BOOK** gồm **21 cuốn** (168 bài học, 780 chữ Hán độc lập), chia thành 3 giai đoạn nối tiếp:

```mermaid
xychart-beta
    title "TIẾN TRÌNH TÍCH LŨY CHỮ HÁN TOÀN KHÓA 21 CUỐN (780 CHỮ HÁN ĐỘC LẬP)"
    x-axis ["C1","C2","C3","C4","C5","C6","C7","C8","C9","C10","C11","C12","C13","C14","C15","C16","C17","C18","C19","C20","C21"]
    y-axis "Tổng Kanji tích lũy" 0 --> 800
    bar [0, 20, 60, 100, 140, 180, 220, 260, 300, 340, 380, 420, 460, 500, 540, 580, 620, 660, 700, 740, 780]
```

## Phân bổ 3 Giai đoạn

| Giai đoạn | Cấp độ | Quy mô | Kanji mới | Tích lũy |
| :--- | :---: | :--- | :---: | :---: |
| **Giai đoạn 1** | **JLPT N5** | Cuốn 1 – Cuốn 5 (40 bài) | 110 N5 + 30 N4 | **140** |
| **Giai đoạn 2** | **JLPT N4** | Cuốn 6 – Cuốn 12 (56 bài) | +280 N4 | **420** |
| **Giai đoạn 3** | **JLPT N3** | Cuốn 13 – Cuốn 21 (72 bài) | +360 N3 | **780** |

## Ma trận Trạng thái Hiện tại (Local Workspace)

| Nhóm cuốn | Trạng thái Mã nguồn (`.py`) | Trạng thái Xuất bản (`dist/`) | Trạng thái Audio / Tranh / QBank | Kế hoạch hành động |
| :--- | :--- | :--- | :--- | :--- |
| **Cuốn 1 (N5)** | Có `build_B1.py` (cần đồng bộ `syllabus`) | Có PDF hoàn chỉnh | Có 118 ảnh tại `D:\AI\izumi-textbook\IMEJI100_v1` | Wave 1: Đồng bộ code + Audio AivisSpeech + QBank |
| **Cuốn 2–5 (N5)** | Thiếu `.py` (mới có DOCX/PDF) | Có DOCX/PDF | Có 1 phần ảnh B02–B04 + 1 MP3 mẫu B03 | Wave 1: Số hóa `.py` + QC 0 warning + Audio + QBank |
| **Cuốn 6–8 (N4)** | Thiếu `.py` (mới có DOCX) | Có DOCX | Chưa có | Wave 2: Số hóa `.py` + QC + Audio + Tranh + QBank |
| **Cuốn 9–12 (N4)** | Có `.py` (B09–B12) | Có DOCX | Chưa có | Wave 2: Sửa lỗi format parity & `IZUMI BOOK` rebrand |
| **Cuốn 13–21 (N3)** | Chưa có (`n3_builder.py` ở Wave 3) | Chưa có | Chưa có (mới có 1/6 nguồn N3) | Wave 3: Bổ sung nguồn + `n3_builder.py` + biên soạn |
