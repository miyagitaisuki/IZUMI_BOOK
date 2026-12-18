# PHIÊN BẢN & ĐÍNH CHÍNH — IZUMI BOOK

Áp dụng cho từng cuốn sách. Bản số được vá thường xuyên, bản in chỉ đổi theo đợt, lỗi làm người học học sai thì đính chính ngay cho cả hai.

## 1. Số phiên bản `Edition.Revision.Patch`

| Phần | Tăng khi | Ví dụ | Ảnh hưởng |
| :--- | :--- | :--- | :--- |
| `Edition` | Đổi cấu trúc chương trình hoặc hệ thống bài | `1.4.2` → `2.0.0` | Sách mới, không dùng lẫn với bản cũ trong cùng lớp |
| `Revision` | Ra đợt in mới, gộp mọi bản vá từ đợt trước | `1.0.3` → `1.1.0` | Số trang có thể đổi |
| `Patch` | Sửa lỗi trên bản số | `1.0.0` → `1.0.1` | Không thêm, bớt hay đổi thứ tự bài |

- Tăng một phần thì các phần bên phải về `0`.
- Số phiên bản khai báo ở một nơi duy nhất: trường `edition` của `book_publication.yaml` (mẫu ở [`WORKFLOW_AND_QC.md`](./WORKFLOW_AND_QC.md)).
- `schema_version` của lesson contract là phiên bản của **định dạng dữ liệu**, không liên quan đến phiên bản sách.

## 2. Hai nhịp phát hành

| | Bản số | Bản in |
| :--- | :--- | :--- |
| Gồm | File DOCX/PDF phát trực tuyến, QBank, Moodle, audio | DOCX/PDF gửi nhà in |
| Nhịp | Gộp bản vá theo đợt giảng dạy | Theo đợt cố định: cuối học kỳ hoặc cuối năm học |
| Tăng | `Patch` | `Revision` |
| Trước khi phát hành | `izumi-book qc` đạt 0 lỗi, 0 cảnh báo | Như bản số, thêm `scripts/render_check.py` và đủ 3 pass QA |

Giữa hai đợt in, không xuất lại bản in chỉ để sửa lỗi nhỏ: số trang có thể nhảy và lệch với sách đang dùng trên lớp.

## 3. Phân loại lỗi và thời hạn

| Mức | Lỗi | Bản số | Bản in |
| :--- | :--- | :--- | :--- |
| **Khẩn** | Sai đáp án; sai kiến thức ngữ pháp, nghĩa từ, chữ Hán; sai cách đọc; audio đọc khác bài | Vá ngay | **Phát phiếu đính chính ngay, không chờ đợt in**; sửa trong sách ở đợt kế tiếp |
| **Thường** | Lỗi chính tả, dấu câu, furigana đặt lệch, thiếu giải thích đáp án | Gộp vào bản vá gần nhất | Sửa ở đợt kế tiếp |
| **Trình bày** | Ngắt trang xấu, khoảng cách, chất lượng hình | Gộp vào bản vá gần nhất | Sửa ở đợt kế tiếp |

Không chắc mức nào thì xử lý như **Khẩn**.

## 4. Quy trình đính chính

1. **Ghi nhận:** thêm một dòng vào sổ `ERRATA` của cuốn, ghi `stable_id` của mục bị lỗi.
2. **Xác nhận:** một người khác người báo lỗi đối chiếu với nguồn và chốt mức lỗi.
3. **Sửa ở nguồn:** sửa dữ liệu bài học rồi dựng lại. Không sửa tay trên file DOCX đã xuất.
4. **Rà lan truyền:** tìm cùng lỗi ở phần đáp án, phụ lục, QBank, audio và các bài dùng lại mục đó.
5. **Phát hành:** tăng phiên bản, chạy lại kiểm định. Lỗi khẩn thì phát thêm phiếu đính chính cho người đang dùng bản in.
6. **Đóng:** ghi phiên bản đã sửa vào sổ. Không xóa dòng cũ.

### Mẫu sổ `ERRATA`

| Mã | Ngày | `stable_id` | Trang (bản in) | Mức | In sai | Sửa thành | Sửa ở bản số | Sửa ở bản in |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| E-001 | 2026-12-18 | `B01_L01_EX01_Q02` | 9 | Khẩn | Đáp án: は | Đáp án: の | `1.0.1` | `1.1.0` |

Dòng trên là ví dụ tự đặt. Số trang chỉ đúng với đúng một đợt in, nên luôn ghi kèm `stable_id`.

**Nơi lưu:** sổ `ERRATA` thật chứa nội dung và đáp án của sách, nên để cùng dữ liệu riêng của cuốn. Không commit lên repo public.

## 5. Đính chính và `stable_id`

| Thay đổi | `stable_id` |
| :--- | :--- |
| Sửa chữ, đáp án hoặc giải thích của cùng một mục | Giữ nguyên, để QBank và audio cập nhật đúng mục cũ |
| Chèn, xóa hoặc đổi thứ tự mục khác | Giữ nguyên |
| Thay bằng một câu hỏi hoặc mục khác hẳn | Cấp ID mới, ngừng dùng ID cũ |
| Xóa mục | Ngừng dùng ID đó vĩnh viễn, không cấp lại |

Số trong ID là số cấp phát, không phải số thứ tự in trên trang.
