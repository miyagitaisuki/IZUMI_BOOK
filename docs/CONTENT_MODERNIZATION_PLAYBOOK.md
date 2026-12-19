# QUY TRÌNH NÂNG CẤP GIÁO TRÌNH CŨ → MỚI — MODERNIZATION & RE-QC PLAYBOOK

Sổ tay áp dụng cho việc chuyển nội dung giáo trình cũ (DOCX/script cũ, bản nháp) sang giáo trình mới **chất lượng cao hơn, giao diện đẹp hơn**, và để QC lại sau nâng cấp.
Tài liệu này bổ trợ, không thay thế: [`STYLE_GUIDE.md`](./STYLE_GUIDE.md) (trình bày), [`WORKFLOW_AND_QC.md`](./WORKFLOW_AND_QC.md) (5 checkpoint + 3 pass QA), [`QC_GUIDE_FOR_AI.md`](./QC_GUIDE_FOR_AI.md) (6 bộ kiểm + bảng tra lỗi), [`VERSIONING_AND_ERRATA.md`](./VERSIONING_AND_ERRATA.md) (phiên bản + đính chính), [`PUBLISHING_ARCHITECTURE.md`](./PUBLISHING_ARCHITECTURE.md) (pipeline dàn trang), [`MULTI_SOURCE_CURRICULUM_PLAN.md`](./MULTI_SOURCE_CURRICULUM_PLAN.md) (nguồn nhiều sách & phân bổ cấp 1–6/7–12/13–21).

## 1. Nguồn tham khảo đã đọc & bài học rút ra

Đọc ngày 2026-12-19. Chỉ học quy trình/tổ chức, không chép nội dung có bản quyền.

| Nguồn | Mô hình của họ | Áp dụng vào IZUMI_BOOK |
| :--- | :--- | :--- |
| MacEwan Open Books — *Open Textbook Production Workflow* (2024; từ OER Workflow v1.1 của B. Meinke, CC BY 4.0) | 5 chặng: Getting Started → Pre-production → Design → Development → Publishing; peer review trước copy edit; copy edit sau cùng; kiểm accessibility, citation, copyright; duy trì *Versioning History* | Chuỗi 8 chặng §3; peer review + copy edit thành 3 pass QA độc lập; versioning + changelog |
| MacEwan Open Books — *Adapting an Existing Open Textbook*; Ryerson — *Three Steps Before You Begin* | Trước khi sửa: kiểm giấy phép/quyền, kiểm định dạng sửa được (ưu tiên `.docx`, tránh PDF), lập style sheet, ghi danh sách chỗ đã sửa, giữ hệ đánh số gốc | Chặng 0 (khóa nguồn, chỉ nhận bản sửa được); luật không sửa tay DOCX đã xuất; changelog ghi lý do từng sửa |
| B. Zá Franks — *WS8 Curriculum Editorial Operations & QA* (case study mô phỏng) | Severity Critical/Major/Minor + calibration trước khi chấm; 7 stage có Entry criteria → Checks → Exit criteria; cross-check mẫu 20% của người thứ hai, miss rate <15%; issue tracker; query templates; change request + decision log; quality scorecard; print proofing checklist; retrospective | Mô hình stage §3, severity §4, sổ issue/query/CR/decision §5, scorecard §6, checklist soát bản in §3 Chặng 5 |
| eduKate Singapore — *Textbook Development, Piloting & Revision* | Đặc tả trước khi viết; bản đồ outcome + phụ thuộc; tách 5 lăng kính review; tự giải kiểm đáp án độc lập; prototype 1 chương khó nhất trước; pilot; issue ledger có ID/nguồn/severity/owner/decision/version; trigger + chu kỳ revision; 10 failure mode | 5 lăng kính audit Chặng 1; luật prototype Chặng 4; 10 failure mode §7; kiểm đáp án độc lập Chặng 3 |
| Aeneas Press — *How We Modernize a Classic Book* | 7 bước: xác minh văn bản gốc → nghiên cứu kỹ nguyên tác → audit & phân loại vấn đề → pass hiện đại hóa → pass giọng văn & nhất quán → đối chiếu song song bản gốc → proofreading & production; ghi lại lý do cho quyết định lớn | Chặng 1–2: phân loại vấn đề rồi mới sửa; đối chiếu gốc từng đoạn (fingerprint + side-by-side); ghi rationale |
| Academic Influence — *How to Update and Revise an Academic Book* | 4 trigger revision; 3 mức: micro fix / content refresh / structural new edition; revision inventory; 5 bước workflow; digital-first + errata + version log | Phân loại L1/L2/L3 §2; ERRATA + `Edition.Revision.Patch` của `VERSIONING_AND_ERRATA.md` |
| CAUL — *OER Collective Publishing Workflow: Check Against Accessibility Standards* | Vòng đời Initiate → Plan → Draft → Design → Review → Publish → Evaluate; rubric trợ năng (heading tuần tự, alt text, bảng có header/caption, không merge cell, body ≥12 pt, công thức, multimedia); công cụ WAVE/PAC | Lăng kính trợ năng Chặng 1; luật thiết kế Chặng 4; vòng Evaluate Chặng 7 |
| Saltcake — *EBS 2011 Basic Textbook Design* | Design system theo môn; ưu tiên đọc nhanh, giảm mệt thị giác; study aid dạng infographic; màu/bố cục theo loại nội dung | Nguyên tắc nâng cấp giao diện Chặng 4: token SSOT, vai trò màu, giảm rối, before/after |
| Screenery — *Visual regression testing in CI*; Playwright snapshots | Baseline ảnh đã duyệt cố định; pixel diff làm fail gate, fail thì không publish gì; chỉ cập nhật baseline khi thay đổi có chủ đích | Golden contact sheet trước/sau mỗi đợt nâng giao diện (lưu LOCAL vì ảnh chứa nội dung sách); cập nhật baseline khi thầy duyệt |
| Studiolo Secondari — *Reimagining EDP Workflow at Johns Hopkins University Press* | Khảo sát dữ liệu → phỏng vấn → khuyến nghị; shared lexicon; Workflow Process Diagram minh bạch cho mọi vai | Tài liệu này là workflow diagram + từ điển chung; rà lại workflow mỗi đợt nâng cấp lớn |

## 2. Ba mức nâng cấp & khi nào dùng

| Mức | Là gì | Ví dụ IZUMI_BOOK | Việc phải làm | Phiên bản |
| :--- | :--- | :--- | :--- | :--- |
| **L1 — Sửa vi mô** | Lỗi nhỏ, không đổi điều người học tiếp thu | chính tả, dấu câu, furigana lệch chỗ, khoảng cách, caption, số trang | Sửa nguồn rồi build lại; file cũ hỏng kỹ thuật thì `python -m izumi_book relayout <cũ> --out <mới>` | `Patch` (1.0.x) — bản số theo đợt giảng dạy |
| **L2 — Làm mới nội dung** | Viết lại/chuẩn hóa một phần nhưng giữ khung bài | sửa đáp án, viết lại giải thích, thêm `alt_text`, đổi thuật ngữ cấm, chuẩn hóa 4 nhân vật IMEJI, bổ sung furigana | Sửa dữ liệu nguồn; `bake` giữ `stable_id` khi sửa mục cũ, `--accept-new-ids` khi thay hẳn mục khác; chạy lại từ Pass 1 nếu đổi đáp án/kiến thức | `Patch` hoặc `Revision` nếu gộp nhiều thay đổi |
| **L3 — Tái cấu trúc** | Đổi trục bài học, trình bày, hệ hình ảnh | chuyển cấu trúc 14 điểm N5–N4 sang 9 mục N3; đổi hệ bài tập; thay bộ minh họa; đổi chương trình | Chạy đủ 8 chặng §3, prototype 1 bài khó nhất trước, thầy duyệt trước khi nhân ra cả cuốn | `Revision` (đợt in mới) hoặc `Edition` (2.0.0) |

**Trigger phải rà soát nâng cấp:** errata/feedback lặp lại; đáp án hoặc kiến thức bị bắt lỗi; chuẩn mực thầy chốt thay đổi (văn phong, thiết kế, nhân vật, chuẩn trình bày); nguồn/curriculum cập nhật; warning/QC fail lặp lại; hết chu kỳ rà định kỳ. Quy tắc xếp mức lỗi theo [`VERSIONING_AND_ERRATA.md`](./VERSIONING_AND_ERRATA.md) §3.

## 3. Tám chặng nâng cấp (Stage 0–7)

Mỗi chặng có Entry → Checks → Exit. Không sang chặng sau khi Exit của chặng trước chưa đạt. Sửa nội dung sau Pass 3 thì chạy lại chặng 5; sửa đáp án/kiến thức thì chạy lại từ chặng 1.

| Chặng | Việc chính | Entry criteria | Checks (lệnh/công cụ repo) | Exit criteria |
| :--- | :--- | :--- | :--- | :--- |
| **0 — Khóa nguồn & phạm vi** | Xác nhận nguồn gốc, quyền, định dạng sửa được; khóa phạm vi cuốn/bài; xếp mức L1/L2/L3; mở sổ vấn đề (local) | Yêu cầu của thầy; nguồn nằm trong `booklets/` hoặc `sources/` (local) | Chỉ dùng bản sửa được (`.docx` gốc; tránh PDF; đã có `booklet{N}_data.json` thì dùng tiếp); `python scripts/codify_docx.py <docx gốc> --book N --level N5` nếu cần số hóa; ghi `content_fingerprint` baseline; `python scripts/check_public_guardrails.py` | Có scope sheet (cuốn, bài, mức), baseline fingerprint, sổ issue khởi tạo |
| **1 — Audit 5 lăng kính** | Soi bản cũ, ghi MỌI vấn đề vào sổ trước khi sửa | Chặng 0 đạt | 5 lăng kính: (1) chính xác & nguồn (đối chiếu nguồn, đáp án); (2) sư phạm (Can-do ↔ hoạt động, ≤4 ngữ pháp, 5 kanji, 90 phút); (3) ngôn ngữ (表記ゆれ, furigana, thuật ngữ cấm, câu tiếng Việt); (4) hình & bố cục (chú thích, nhãn bậc, cấu trúc); (5) trợ năng & bản quyền (`alt_text`, contrast, màu, nguồn ảnh). Chạy thêm `python -m izumi_book qc <docx> --json` để lấy lỗi máy; tự giải lại mọi bài tập | Mọi issue có `category`, `severity`, `owner`, vị trí; không còn mục mơ hồ |
| **2 — Modernization pass** | Sửa ở nguồn theo bảng phân loại, không vá DOCX | Chặng 1 đạt, sổ issue chốt | Sửa JSON/contract/template/engine. Nhóm lỗi cũ thường gặp: thuật ngữ cấm (`主語`, `目的語`, `修飾語`, `品詞`, `活用形`, `機能語`, `受け手`, `話し手`); furigana thiếu/sai; hội thoại `【Tên】`; nhân vật đời cũ → 4 nhân vật IMEJI; footer chưa `IZUMI BOOK`; audio phải `aivis`. Build: `python booklets/bNN/build_booklet{N}.py`; QC: `python -m izumi_book qc dist/bNN/<file>.docx --require-brand "IZUMI BOOK"`; `python -m pytest -q`; đối chiếu `content_fingerprint` mới với baseline + giải trình từng đoạn đổi | QC `PASS` 0 lỗi/0 cảnh báo; 0 builder warnings; diff nội dung khớp sổ issue |
| **3 — Cross-check độc lập** | Người/agent khác người sửa soát mẫu, tự giải lại đáp án | Chặng 2 đạt | Lấy mẫu ≥20% bài (tối thiểu 1 bài; bài chạm nhiều chỗ lấy 30%); đối chiếu sổ issue; tự giải lại mọi bài tập rồi so đáp án; tính `miss rate` = số issue mới/tổng issue. Miss rate >15% → calibration lại + mở rộng mẫu | Miss rate ghi vào scorecard; mọi Critical/Major đã đóng |
| **4 — Nâng cấp giao diện (prototype)** | Làm đẹp theo design token, thử 1 bài khó nhất trước | Chặng 2–3 đạt (nội dung đã đóng băng) | Chỉnh token trong `src/izumi_book/design.py` (khoá màu/font/khoảng cách/cột); vai trò màu AAA ≥7:1; Inter v4 + `UD Digi Kyokasho NP`; tỉ lệ 60/30/10; banner/tab Gemini gradient; thẻ Kanji không crop, lưới 1:1. Dựng **before** (contact sheet bản cũ) và **after** (bản mới) làm golden local. Kiểm: `python -m pytest -q tests/test_style_v2.py tests/test_layout_and_compose.py tests/test_characters.py`; `python scripts/render_check.py <docx> --out <thư mục ngoài repo> --sheet` | Prototype `PASS` và được **thầy duyệt bằng mắt**; sau đó mới nhân ra cả cuốn; baseline golden chỉ cập nhật khi thay đổi có chủ đích |
| **5 — Production & proof** | Dựng bản phát hành, chạy đủ 3 pass QA độc lập + soát bản in | Chặng 4 đạt | `bake` → `publish` → `preflight --strict` → `render_check --sheet` (xem checklist soát bản in bên dưới); 3 pass QA theo [`WORKFLOW_AND_QC.md`](./WORKFLOW_AND_QC.md) §2 | 0 lỗi/0 cảnh báo; `render_check` 0 dòng `ERROR`; đã xem contact sheet; 0 Critical/Major mở |
| **6 — Phát hành & quản trị phiên bản** | Tăng phiên bản, ghi changelog/errata, ghi Sổ Cái | Chặng 5 đạt | Sửa `edition` trong `book_publication.yaml` (SemVer 3 số theo `VERSIONING_AND_ERRATA.md`); bản `student` không lộ đáp án; lưu `id_registry.json` + `ERRATA` local; `python scripts/check_public_guardrails.py`; `python -m ruff check .`; `git status --short` | Phiên bản mới ghi một nơi duy nhất; changelog kèm lý do; Sổ Cái có sự kiện; working tree sạch |
| **7 — Sau phát hành** | Thu feedback, theo dõi errata, chốt vòng sau | Đã phát hành | Ghi feedback (giảng viên/học viên/QA); theo dõi `escape rate` 60 ngày; tổng kết retrospective: bổ sung lỗi hay lặp vào checklist | Có danh sách thay đổi cho vòng kế tiếp + cập nhật checklist/playbook nếu cần |

### Checklist soát bản in (chặng 5, học từ WS8)

- [ ] Chữ trên trang khớp bản thảo đã duyệt, dò từng dòng (đối chiếu fingerprint/bản in).
- [ ] Số trang, số thứ tự bài (`課 n`), số câu, nhãn bậc ①②③ đúng và liên tục.
- [ ] Không có tiêu đề mồ côi/cuối trang, không đoạn bị cắt giữa đôi trang (dùng contact sheet).
- [ ] Mọi hình có chú thích đúng; `alt_text` đủ.
- [ ] Chân trang, tai lề, số bài khớp thứ tự; footer đúng thương hiệu `IZUMI BOOK`.
- [ ] Đáp án trong phụ lục/bản teacher khớp đề đã dàn trang (kể cả thứ tự lựa chọn).
- [ ] Mọi chỉnh sửa từ pass trước đã vào và không phát sinh thay đổi lạc.

## 4. Thang mức độ lỗi & calibration

| Mức | Định nghĩa | Ví dụ giáo trình |
| :--- | :--- | :--- |
| **Critical** | Người học/giáo viên sẽ học sai, chấm sai, hoặc vi phạm bản quyền/rò rỉ dữ liệu | sai đáp án; sai kiến thức ngữ pháp/nghĩa từ/cách đọc; furigana sai làm đọc sai; audio đọc khác bài; lộ đáp án ở bản học viên; dùng ảnh/sách bản quyền không phép |
| **Major** | Làm yếu việc học/chấm hoặc gây rối, nhưng không dạy điều sai | bài tập không khớp Can-do; dùng ngữ pháp/kanji trước khi dạy; thiếu furigana ở chữ chưa học (builder warning); thuật ngữ cấm; thiếu `alt_text`; contrast dưới AAA ở chữ học viên; sai tiêu đề/banner/section; sai nhân vật trong câu chuyện |
| **Minor** | Nên sửa cho gọn/mượt nhưng không đổi điều học | chính tả, 表記ゆれ, khoảng cách, số trang lệch, chú thích chưa đều |

- **Nghi ngờ thì xếp mức nặng hơn** (nguyên tắc fail-closed).
- **Calibration trước khi review:** mọi agent/người soát cùng chấm 10 mẫu issue; lệch quá 1 mức thì thảo luận tới khi thống nhất, chốt thành luật ghi vào decision log. Nhờ vậy điểm của các đợt review so sánh được với nhau.
- Đối chiếu mức với bảng *Khẩn / Thường / Trình bày* trong [`VERSIONING_AND_ERRATA.md`](./VERSIONING_AND_ERRATA.md) khi quyết định đính chính ngay hay chờ đợt in.

## 5. Sổ theo dõi, query, change request & decision log

Sổ chứa vị trí/nội dung/đáp án của sách nên **lưu LOCAL** (cùng dữ liệu riêng của cuốn, không commit, không trích vào file public). Tài liệu công khai chỉ mô tả định dạng.

### Sổ vấn đề (issue ledger)

| Trường | Nội dung |
| :--- | :--- |
| `issue_id` | `ISS-B06-L03-014` (cuốn-bài-số thứ tự) |
| `book_id` / `lesson_no` / `stable_id` | `IZUMI_N4_B06` / `3` / `B06_L03_EX02_Q01` (nếu đã bake) |
| `location` | trang/mục/câu, hoặc vị trí dữ liệu nguồn |
| `evidence` | trích dẫn ngắn hoặc lệnh/tool phát hiện |
| `category` | accuracy / pedagogy / language / sequence / visual / accessibility / production |
| `severity` | Critical / Major / Minor (theo §4) |
| `source` | self-review / second-reader / QC tool / peer / feedback |
| `owner` | người/agent chịu trách nhiệm sửa |
| `decision` | đã sửa / giữ lại kèm lý do / không sửa |
| `resolved_version` | `1.0.1`, `1.1.0`… |

### Mẫu câu hỏi (query) & escalation

- **Author query:** `AQ-<cuốn>-<bài>-<số>` — vị trí, vấn đề, câu hỏi, hạn trả lời, severity.
- **Typesetter/layout query:** `TQ-<cuốn>-<bài>-<số>` — trang, vấn đề, yêu cầu sửa, hạn trả, severity.
- **Permission/art query:** `PQ-<cuốn>-<số>` — hình/mục, vấn đề (thiếu nguồn, thiếu quyền, sai chú thích), yêu cầu, severity.
- Query quá hạn trả lời → báo thầy kèm ảnh hưởng ngày phát hành; hai lần quá hạn từ cùng nguồn → chuyển cấp thay vì nhắc lại.

### Change request & decision log

- **Change request** ghi: `CR-id`, người yêu cầu, ảnh hưởng (bài/bài tập/`stable_id` nào, công sức, ngày), phương án thay thế, khuyến nghị, quyết định (`D-id`).
- **Decision log** ghi: `D-id`, ngày, quyết định, lý do, người chốt. Dùng cho cả quyết định nội dung (giữ hay sửa câu) lẫn quyết định quy trình (tăng mẫu cross-check, đổi luật severity).

## 6. Bảng điểm chất lượng (quality scorecard)

Đo theo từng đợt nâng cấp; ghi kết quả thật, không tự đánh dấu đạt.

| Chỉ số | Định nghĩa | Mục tiêu |
| :--- | :--- | :--- |
| Tỉ lệ lỗi bắt được trước khi dàn trang | issue phát hiện ở chặng 1–3 / tổng issue | ≥ 85% |
| Escape rate | Critical/Major phát hiện sau phát hành trên 100 trang | 0 (theo dõi 60 ngày) |
| Miss rate của người soát chéo | issue mới / tổng issue trên mẫu cross-check | < 15% |
| First-pass yield | thành phần đạt kiểm lần 2 không sinh lỗi mới | ≥ 90% |
| Query turnaround | thời gian trung vị trả lời query | < 24 giờ |
| On-time release | bàn giao đúng hạn đã chốt | Có (trễ thì ghi lý do) |
| Cổng repo | builder warnings = 0; `izumi-book qc` 0 lỗi/0 cảnh báo; `preflight --strict` PASS; `render_check` 0 `ERROR` | 100% đạt |
| Regressions | test (`python -m pytest -q`) + ruff + guardrails | PASS 100% |

Họp retrospective ngắn sau mỗi đợt: lỗi nào lặp lại thì thêm vào checklist (writer checklist/QC guide/playbook) — không chỉ sửa lẻ.

## 7. Mười failure mode & rào chắn trong repo

| Failure mode (từ eduKate) | Rào chắn trong IZUMI_BOOK |
| :--- | :--- |
| 1. Viết trước khi có đặc tả | Chốt scope + mức L1/L2/L3 + schema/contract trước khi sửa |
| 2. Chỉ review nội dung chuyên môn | 5 lăng kính chặng 1 + 3 pass QA độc lập |
| 3. Pilot bằng bài dễ | Prototype 1 bài khó nhất/nhiều thành phần nhất trước khi nhân ra cả cuốn |
| 4. Bỏ sót tài liệu hỗ trợ giáo viên | Nếu cuốn có teacher edition: co-design cùng lúc với bản học sinh (`book_publication.yaml` đã có target teacher) |
| 5. In trước khi kiểm chứng | Chỉ đóng băng sau chặng 5, thầy duyệt prototype |
| 6. Mất dấu phiên bản | `Edition.Revision.Patch`, changelog, `ERRATA`, Sổ Cái, `stable_id` |
| 7. Sửa chữ xong không soi lại thuật ngữ | Chặng 2–3 đối chiếu fingerprint + soát 表記ゆれ/ngữ pháp/kanji sau mỗi lần sửa |
| 8. Làm trợ năng sau khi đã dàn trang | `alt_text` trong schema, token trong `design.py`, contrast test, QC chặn |
| 9. Cập nhật bản số âm thầm | Tăng phiên bản + changelog + ERRATA cho thay đổi ý nghĩa |
| 10. Nhầm "phủ đủ chủ đề" với chất lượng | Pass 1 tự giải lại bài tập + Can-do phải có hoạt động luyện |

## 8. Điều kiện đủ khi nộp một đợt nâng cấp

- [ ] Scope sheet + baseline fingerprint + số issue theo category/severity trong sổ local.
- [ ] `python -m pytest -q` xanh; `python -m ruff check .` xanh.
- [ ] `python scripts/check_public_guardrails.py` PASS, 0 vi phạm.
- [ ] Build 0 builder warnings; `python -m izumi_book qc <docx> --require-brand "IZUMI BOOK"` PASS 0/0.
- [ ] (Khi phát hành) `preflight --strict` PASS; `render_check.py` 0 `ERROR` + ảnh contact sheet trước/sau đã xem bằng mắt.
- [ ] 3 pass QA độc lập xong (người/agent khác người sửa); Critical/Major = 0 mở.
- [ ] Phiên bản đã tăng đúng nhịp; changelog + decision log có lý do; Sổ Cái `IZUMI_BOOK` đã ghi.
- [ ] Không có nội dung/đáp án/sổ ID lọt file public.

## 9. Nguồn tham khảo (đọc 2026-12-19)

1. MacEwan Open Books — *Open Textbook Production Workflow*: https://openbooks.macewan.ca/authorsguide/wp-content/uploads/sites/29/2016/10/Open-Textbook-Production-Workflow-Aug2024.pdf (PDF workflow, 2024; CC BY 4.0)
2. MacEwan Open Books — *Adapting an Existing Open Textbook*: https://openbooks.macewan.ca/authorsguide/chapter/adapting-an-existing-open-textbook
3. MacEwan Open Books — *Peer Review*: https://openbooks.macewan.ca/authorsguide/chapter/open-textbook-review-criteria
4. Ryerson Open Textbook Authoring Guide — *Adapt an Open Textbook: Three Steps Before You Begin*: https://pressbooks.library.torontomu.ca/authorsguide/chapter/three-steps-before-you-begin
5. Barbara Zá Franks, Ed.D. — *WS8 · Curriculum Editorial Operations and Quality Assurance Management*: https://bzafranks.github.io/curriculum-portfolio/ws8-editorial-operations.html
6. eduKate Singapore — *How Education Works: Textbook Development, Piloting & Revision*: https://edukatesg.com/how-education-works/how-education-works-textbook-development-piloting-revision
7. Aeneas Press — *How We Modernize a Classic Book: Our Editorial Process*: https://aeneas-press.com/articles/how-we-modernize-a-classic-book
8. Academic Influence — *How to Update and Revise an Academic Book*: https://academicinfluence.com/update-revise-academic-book
9. CAUL — *OER Collective Publishing Workflow: Check Against Accessibility Standards*: https://caul.libguides.com/oer-collective-publishing-workflow/review/check-accessibility
10. Texas State University Libraries — *Pressbooks Companion Guide: Editing and Peer-Review*: https://guides.library.txstate.edu/pressbooks_companion_guide/editing_peer-review
11. Saltcake — *EBS 2011 Basic Textbook Design*: https://saltcake.com/en/work/an-intuitive-editorial-and-subject-specific-visual-system-ebs-2011-basic-textbook-design
12. Screenery — *Visual regression testing in CI*: https://screenery.dev/docs/visual-testing
13. Studiolo Secondari — *Reimagining the Editorial, Design, and Production Workflow at Johns Hopkins University Press*: https://www.studiolosecondari.com/case-studies/jhup-case-study
