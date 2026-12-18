# Bài mẫu: từ lesson contract đến các bản phát hành

Hai bài học tự viết (không trích từ sách), đủ để chạy hết quy trình. Chạy ở thư mục gốc của repo, đổi `tmp/` thành nơi lưu riêng khi làm sách thật.

```powershell
# 1. Cấp stable_id và gom Kanji, phụ lục. --new-registry chỉ dùng ở lần đầu của mỗi cuốn.
python -m izumi_book bake examples/sample_publication/lesson_01.json examples/sample_publication/lesson_02.json --registry tmp/id_registry.json --new-registry --out-dir tmp/baked

# 2. Dựng mọi bản khai báo trong book_publication.yaml, mỗi bản một thư mục.
python -m izumi_book publish examples/sample_publication/book_publication.yaml --baked-book tmp/baked/baked_book.json --out-dir tmp/out

# 3. Cổng kiểm trước khi phát hành. --strict: thiếu 4 mục tiêu / 5 chữ Hán là lỗi, không chỉ cảnh báo.
python -m izumi_book preflight tmp/baked/baked_book.json --publication examples/sample_publication/book_publication.yaml --docx tmp/out/docx_student/IZUMI_N5_B01_1.0.0_docx_student.docx --strict
```

## Sổ ID

- **Giữ `id_registry.json` cùng dữ liệu riêng của cuốn và sao lưu nó.** Mất sổ là mất liên kết với QBank và audio. Sổ và dữ liệu bake chứa nội dung, đáp án của sách: không commit lên repo public.
- Chèn, xóa, đổi thứ tự hay sửa đáp án không làm ID của mục khác thay đổi. ID của mục đã xóa không được cấp lại.
- Nếu không phân biệt được một mục vừa **sửa chữ** hay bị **thay bằng mục khác**, `bake` dừng và không ghi gì. Cùng một mục: ghi `stable_id` cũ vào file bài học. Mục khác: chạy lại với `--accept-new-ids`.
- Các câu hoặc bài tập cùng đề (ví dụ "Điền trợ từ"), chỉ khác đáp án, ví dụ hay hình, cũng thuộc loại này: sửa một mục thì phải ghi `stable_id` của nó.
- Đổi số bài: giữ `stable_id` cũ ở đầu file bài học, mọi ID trong bài sẽ giữ theo.
- Luôn bake đủ các mục của một bài. Bake riêng một bài không ảnh hưởng ID của bài khác; muốn chuyển mục giữa hai bài thì bake cả hai.
- `bake` không bao giờ chờ nhập từ bàn phím. Mã thoát: `0` xong, `1` lỗi, `2` sai tham số, `3` cần tác giả quyết định và chưa ghi gì. Hai lượt bake cùng một sổ: lượt sau báo lỗi ngay.

## Bản phát hành

- Thư mục bản học viên chỉ được chứa bản học viên. Còn file của lần dựng khác (ví dụ edition cũ), `publish` dừng và liệt kê; chuyển chúng đi rồi chạy lại.
- `qbank_questions.json` là file trung gian: gom câu hỏi kèm ngữ liệu theo `stable_id`, có đáp án. `demix` **chưa nhập trực tiếp được**: nó nhận bảng trắc nghiệm A–D (`.xlsx`, `.csv`, `.docx`) và viết furigana là `{漢字|かんじ}`, nên cần một bộ chuyển đổi.

## Giới hạn

- Phụ lục C chỉ liệt kê động từ (nhóm từ vựng bắt đầu bằng "Động từ"); contract chưa có trường cho các dạng chia.
- Bản học viên không có phụ lục F và không chứa trường `answer`, `explanation`. Đáp án viết lẫn vào trường khác (`prompt`, `example`, `table`, `passage`, `description` của hình, lời thoại, ghi chú) thì công cụ không nhận ra.
- `print_spec.yaml` được kiểm nhưng không áp vào file: Word không có bleed, dấu xén hay CMYK.
