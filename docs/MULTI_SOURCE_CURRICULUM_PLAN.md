# KẾ HOẠCH 21 CUỐN TỪ NHIỀU NGUỒN THAM KHẢO — MULTI-SOURCE CURRICULUM PLAN

**Ngày lập:** 2026-12-19 · **Cập nhật:** 2026-12-19 (đồng bộ sau Pha 0 MVP — PR #15) · **Đối tượng:** mọi AI agent (Nagi, Izumi, Aoi, Claude) và người biên soạn `IZUMI_BOOK`.
**Yêu cầu gốc:** tham khảo nhiều nguồn giáo trình; vừa đập vừa sửa theo kiến trúc nhà cho dễ hiểu; tới giai đoạn tạo mới giáo trình chưa có thì chuyển hẳn sang tham khảo giáo trình mới; **Cuốn 1–6 = N5, Cuốn 7–12 = N4, Cuốn 13–21 = N3**; tích hợp quy trình test của repo.
**Chốt bổ sung (2026-12-19):** (1) **XÁC NHẬN** tách phần N4/N3/ngoài khung của Cuốn 6 khỏi N5 (đối chiếu `BOOK_TAUGHT_KANJI[6]` thực tế có **42 chữ lẫn**: 31 N4 · 7 N3 · 3 ngoài N5–N3 `林, 森, 池` · 1 N5 `人` — thay ước lượng cũ 44); (2) N4 72h là giờ lớp (N3 108h) — phần tự học/bài tập làm thêm bù vào, và thêm bài tập luyện thi thực chiến trong **workbook**; (3) chốt nguồn mở CC §9, **OpenJLPT** làm chuẩn mốc chữ Hán (**84 / 253 / 640**, `≤ 5 chữ/bài` là **mức trần**), dựng **KB v1 MVP** (PR #15); (4) chọn **Validator Phương án A** (`source_map` + `curriculum_map`, advisory trước, `--strict` ở Pha A); (5) mỗi cuốn có 3 sản phẩm: **textbook · teacher edition · workbook** (§8).
**Liên quan:** [`CONTENT_MODERNIZATION_PLAYBOOK.md`](./CONTENT_MODERNIZATION_PLAYBOOK.md), [`QC_GUIDE_FOR_AI.md`](./QC_GUIDE_FOR_AI.md), [`WORKFLOW_AND_QC.md`](./WORKFLOW_AND_QC.md), [`STYLE_GUIDE.md`](./STYLE_GUIDE.md), [`VERSIONING_AND_ERRATA.md`](./VERSIONING_AND_ERRATA.md), [`ROADMAP.md`](./ROADMAP.md), [`CURRICULUM_21_BOOKS.md`](./CURRICULUM_21_BOOKS.md).

## 0. Tóm tắt điều hành

1. **Ba cấp:** N5 = Cuốn 1–6 (48 bài), N4 = Cuốn 7–12 (48 bài), N3 = Cuốn 13–21 (72 bài). Tổng 21 cuốn / 168 bài.
2. **Không lấy thẳng nguồn ngoài vào sách.** Mọi nguồn đi qua 3 lớp LOCAL: *Source Index* → *Source Digest* → *Crosswalk/Spine*, rồi qua **Kho tri thức KB** (§10) mới vào **Lesson Contract v1** và kiến trúc nhà (`compose`/`layout`/`design`).
3. **Viết mới 100% câu chữ.** Nguồn ngoài chỉ dùng để chọn phạm vi, thứ tự, độ khó; nguồn CC giữ attribution/licence; sách bản quyền chỉ đọc cục bộ (R05).
4. **Bốn chế độ chuyển đổi:** A giữ + sửa (b02–b06), B số hóa từ DOCX (b07–b08, b01), C refactor script cũ (b09–b12), D viết mới từ nguồn mới (b13–b21).
5. **Mỗi cuốn qua 6 bộ kiểm + 3 pass QA**; đã thêm 2 validator **Phương án A** (`source_map` + `curriculum_map`, §11 — xong MVP ở PR #15); test `cli status` cho bảng cấp đã thêm.
6. **Đã chốt (đồng bộ sau PR #15):** tách **42 chữ lẫn** của Cuốn 6 (31 N4, 7 N3, 3 ngoài khung, giữ 1 N5); mốc kanji **OpenJLPT** (`N5=84 · N4=+169 · N3=+387 → 640`, trần `≤ 5 chữ/bài`); danh mục nguồn mở CC §9; validator Phương án A (§11); N4/N3 giữ 72h/108h lớp + tự học/workbook; teacher edition & workbook là sản phẩm chính thức.
7. **Pha 0 MVP đã xong (PR #15):** KB v1 cục bộ `640 kanji / 2.963 vocab / 280 grammar / 618 duplicates / 1 conflict`; chuẩn bị bước vào **Pha A (N5 Cuốn 1–6)**; các mở rộng (`KANJIDIC2+JMdict`, `Kanji alive`, fuzzy dedupe, `EXP/CD/TOP/EXF`, `workbook_contract.v1`) hoãn sang **Pha B (N4)**.

## 1. Đối chiếu hiện trạng repo ↔ mục tiêu mới (kiểm 2026-12-19)

| Hạng mục | Hiện trạng thật | Mục tiêu chốt | Cần làm |
| :--- | :--- | :--- | :--- |
| Ranh giới cấp | Tài liệu + `cli.py` đã cập nhật | **1–6 N5 / 7–12 N4 / 13–21 N3** | Nội dung Cuốn 6–12 phải rà lại (§5) |
| Cuốn 1 | `build_B1.py` + `syllabus_b01.py` (legacy) | N5 | Mode B/legacy: đưa về chuẩn nhà, audit 5 lăng kính, Audio/QBank |
| Cuốn 2–6 | `booklet{N}_data.json` + `build_booklet{N}.py`; `dist/b01..b06` có DOCX/PDF; Sổ Cái ghi phiên Nagi rebuild 6/6 0 warning QC PASS (re-verify khi làm) | N5 | Mode A: audit 5 lăng kính, đối chiếu nguồn, sửa, build lại 0/0 |
| Cuốn 6 | Đang mang nội dung lẫn cấp: `BOOK_TAUGHT_KANJI[6]` thực tế có **42 chữ** (31 N4 · 7 N3 · 3 ngoài N5–N3 `林, 森, 池` · 1 N5 `人`) | **N5 — đã chốt tái phân bổ** | **Tách 42 chữ lẫn** (N4→7–12, N3→13–21, ngoài khung ra phụ lục), bù N5 theo KB (§10) |
| Cuốn 7–8 | Chỉ có DOCX trong `dist/b07/Giao_trinh_Cuon7.docx`, `dist/b08/800.docx`; `booklets/b07,b08` trống | N4 | Mode B: `codify_docx.py` từ DOCX → JSON + builder → audit/sửa; nhận phần N4 từ b06 |
| Cuốn 9–12 | Có script cũ (`booklet9_data.py`…`booklet12_data.py`, builder cũ); tồn đọng: `cell_margins` float, thiếu 5 thẻ Kanji b11–b12, footer cũ, bảng tự đánh giá 2 cột, `check=False`, `【Tên】`, thuật ngữ cấm | N4 | Mode C: refactor sang `compose_booklet`, giữ nội dung tốt, sửa lỗi gốc |
| Cuốn 13–21 | `booklets/b13..b21` trống, chưa có `n3_builder.py`; `sources/n3/` chỉ có 1 file (`ocr_880_TU_VUNG_MIMIKARA_N3_BAN_DAY_DU_1_36.docx`) | N3 | Mode D: bổ sung nguồn → KB → crosswalk → viết mới 9 mục N3 |
| Nguồn đang có | `sources/n5_genki_1` (Genki I PDF 137 MB), `sources/n4_genki_2` (Genki II PDF 41 MB), `sources/n3` (Mimikara 880 OCR), `sources/reference_other` (OCR Dokkai 55 N1) | Nhiều nguồn cho cả 3 cấp | Lập Source Index theo §10; tải nguồn mở/CC + xin nguồn đóng (local, gitignored) |
| Số liệu chữ Hán | Biểu đồ cũ: 180 tại C6 / 420 tại C12 / 780; `BOOK_TAUGHT_KANJI` cộng dồn tới C6 thực tế 18+81+162+40+42 = **343**; danh mục JLPT cộng đồng N5 ≈ 80–84, N4 +166–169, N3 +372–387 | Phải chốt lại | Pha 0: đối chiếu bằng KB crosswalk, trình thầy chốt (mục §5.3) |
| Test/engine | 7 file / 131 ca; 6 bộ kiểm T1–T6; CLI `qc/preflight/bake/publish/relayout/export-contract/status`; `scripts/render_check.py`; CI | Tích hợp từng bước | Bảng gate §6; validator đề xuất §11; workbook/teacher bổ sung test khi làm |

## 2. Kinh nghiệm quốc tế đã đọc & bài học áp dụng

| Nguồn | Cách họ làm | Áp dụng ở đây |
| :--- | :--- | :--- |
| Charles Sturt University — *Derivatives, adaptations, remixes and collections* | Phân biệt chỉnh sửa nhỏ / adaptation / remix / collection; licence gốc luôn áp lên phần tái sử dụng; bảng tương thích licence; ND không được chia sẻ bản phái sinh; SA phải cùng licence; ghi chép title, author, source, licence | Phân loại từng nguồn theo licence; sổ nguồn ghi đủ 4 trường; chỉ tái sử dụng khi tương thích |
| Wheaton OpenPress; Fanshawe; Florida Virtual Campus — *Steps to Adapting* | Remix = phối ≥2 tác phẩm; licence chặt nhất quyết định; collection giữ licence gốc từng phần; ghi danh sách chỗ thêm/đổi + nguồn dùng ở đâu; 5 bước: tìm & đánh giá nguồn → kiểm licence → lập kế hoạch/tracking → kiểm định dạng sửa được → chọn licence & phát hành | Quy trình R0–R5 (§4); mỗi cuốn có `SOURCE_MAP` local ghi nguồn ↔ bài |
| BMC Medical Education — *Dual-review crosswalk* | Ma trận hàng = khung chuẩn, cột = mục tiêu hiện có; 2 người soát độc lập, chấm *Well / Partially / Not mapped*; họp consensus; chốt luật cho ca lưng chừng; giữ bản chấm độc lập để đo đồng thuận | Crosswalk 2 lớp: 2 agent chấm độc lập rồi họp; ghi decision log; báo % phủ |
| PMC — *Practical Guide to ... Curriculum Alignment and Mapping* (12 bước) | Lập nhóm & quy trình → chọn mô hình → biến số → công cụ → chuẩn hoá PLO → map CLO → map session → map phương pháp dạy → map assessment → lập assessment blueprint → map từng item về CLO; phát hiện gap & trùng lặp | "Spine map" toàn khoá (§4 R3): cấp → cuốn → mục tiêu bài → hoạt động → bài tập; phát hiện trùng/lỗ hổng |
| Discovery Education — *Curriculum Alignment Guide* | Vertical alignment (xây từ cấp/bài trước lên cấp sau) và horizontal alignment (thống nhất cùng cấp); so cặp cấp liền kề để lộ gap/overlap | Kiểm xuyên cuốn (1–6, 7–12, 13–21) và ngang (các bài cùng cấp); mỗi chữ Hán đúng 1 lần "dạy" |
| MIT Teaching + Learning Lab — *Backward Design* | 3 giai đoạn: kết quả mong đợi → bằng chứng chấp nhận được → hoạt động học; mục tiêu phải đo được | Giữ chuẩn 4 Can-do/bài; mỗi Can-do có hoạt động luyện + câu hỏi evidence |
| Clemson — *Test Blueprint Guide*; ERIC — *Table of Specifications* | Ma trận hai chiều: mục tiêu × mức nhận thức (Bloom), ghi số câu mỗi ô; phân bổ theo thời lượng/trọng số; tạo đề mới, rà đề cũ, tạo nhiều bản tương đương | Blueprint bài tập mỗi bài + blueprint **workbook luyện thi** (§9); mỗi Can-do ≥1 câu |
| codexdungeon — *Minna no Nihongo, Marugoto, Genki: which JLPT level?* | Minna I = N5 (~150h), Minna II = N4 (~150h); Genki I = N5 (12 bài), Genki II = N4 (11 bài); Marugoto: Starter ~30–40h Katsudoo + ~40h Rikai, Elementary 1 40–60h, Pre-Intermediate 60–80h, Intermediate 1 80–120h; JLPT không công bố danh mục chính thức → mọi mức là xấp xỉ; sách không phủ hết từ vựng/dạng đề | Kiểm ngân sách giờ (N5 72h lớp sát A1; N4/N3 bù bằng tự học + workbook); ghi rõ giới hạn mức JLPT |
| McGraw-Hill — *Alignment Guide* | Scope & sequence cho thấy từng chuẩn ở bài nào; tách content standards và practices; dùng UbD | Lập Scope & Sequence Matrix 21 cuốn (local): mỗi grammar/kanji/vocab/chủ đề → cuốn/bài lần đầu |

## 3. Kiến trúc nhà — mọi nguồn quy về một khuôn

```text
sources/<level>/<nguồn>  (local, gitignored)
   → Source Index (local)          — metadata + licence + định dạng
   → Source Digest (local)         — phân rã theo bài: Can-do, grammar, vocab, kanji, đọc/nghe, exercise
   → Kho tri thức KB (§10)         — đánh số, so trùng, hợp nhất, phân bổ vào bài
   → Crosswalk / Spine Matrix      — 2 người chấm, gap/overlap, consensus
   → Lesson Contract v1            — schemas/lesson_contract.v1.schema.json + bake stable_id
   → compose.py / layout.py / design.py — khuôn trình bày (token SSOT)
   → Textbook · Teacher edition · Workbook — publish theo book_publication.yaml
   → QC: izumi-book qc → preflight --strict → render_check.py → 3 pass QA
   → VERSIONING_AND_ERRATA + Sổ Cái
```

**Quy tắc nhà bất biến** (`STYLE_GUIDE.md`, `WORKFLOW_AND_QC.md`): 8 bài/cuốn, 90 phút/bài, 4 Can-do/bài (≥2 `skill_type`), ≤4 ngữ pháp, 5 chữ Hán mới/bài, 14 điểm Format Parity (N5–N4) hoặc 9 mục N3, 4 nhân vật IMEJI, tiếng Nhật có furigana, thuật ngữ ngôn ngữ học cấm, audio AivisSpeech, màu/font/khoảng cách chỉ trong `design.py`, public repo sạch nội dung riêng.

## 4. Quy trình thu thập & hợp nhất nhiều nguồn (R0–R5)

Tất cả sản phẩm R0–R3 nằm **LOCAL** (`sources/`, `booklets/`, scratch; không commit).

**R0 — Source Index.** Mỗi nguồn một dòng: `source_id`, tên sách, tác giả/NXB, edition/năm, cấp (N5/N4/N3), loại nội dung có (ngữ pháp/từ vựng/kanji/đọc/nghe/hội thoại/đề), định dạng (ưu tiên `.docx`/editable/JSON), licence/quyền, đường dẫn local, người lấy, ngày lấy. Không có nguồn "không rõ nguồn gốc".

**R1 — Source Digest.** Với mỗi nguồn, phân rã theo bài/chương: chủ đề & Can-do; danh mục ngữ pháp (giữ thứ tự gốc); từ vựng (chủ đề, số lượng); kanji; bài đọc/hội thoại/nghe; bài tập (dạng, số lượng). Chỉ danh mục + nhận xét, không chép văn bản dài.

**R2 — Crosswalk 2 lớp.** Ma trận: hàng = ô khung nhà từng bài, cột = từng nguồn; chấm *Well / Partial / Not mapped*; 2 agent/người chấm độc lập rồi họp consensus; ca lưng chừng ghi decision log. Đầu ra: % phủ, **gap**, **overlap**, **lệch thứ tự**.

**R3 — Chốt scope & spine toàn khoá.** Ưu tiên khi xung đột: (1) Can-do/JF & mục tiêu cấp; (2) phụ thuộc trước–sau; (3) chuẩn nhà; (4) `STYLE_GUIDE.md`. Spine map: mỗi ngữ pháp/chữ Hán/chủ đề có đúng một "bài dạy đầu tiên", bài ôn, bài kiểm; crossover giữa các cấp.

**R4 — Viết mới có trách nhiệm.** Viết lại toàn bộ bằng câu chữ mới (hội thoại IMEJI tự sáng tác, ví dụ/bài tập tự viết). Nguồn CC: ghi attribution + giữ licence; sách bản quyền: chỉ tham khảo scope. Mỗi mục gắn KB id (§10) + `source_refs`; không có nguồn gốc thì không vào contract.

**R5 — Test/QC & chốt.** Chạy đủ cổng §6, 3 pass QA, versioning, Sổ Cái.

## 5. Tái phân bổ cấp độ & 4 chế độ chuyển đổi cuốn

### 5.1. Phân bổ mục tiêu (đã chốt)

| Giai đoạn | Cấp | Cuốn | Số bài | Giờ lớp | Bù ngoài lớp | Kanji |
| :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| 1 | N5 | 1–6 | 48 | 72h | tự học + bài tập về nhà | chỉ N5; 44 chữ N4 của b06 chuyển sang 7–12 |
| 2 | N4 | 7–12 | 48 | 72h | tự học + bài tập làm thêm + **workbook luyện thi thực chiến** | nhận 44 chữ N4 từ b06; cộng dồn tới C12 theo KB chốt |
| 3 | N3 | 13–21 | 72 | 108h | tự học + **workbook luyện thi thực chiến** (nặng hơn) | theo danh mục N3 (KB) |

### 5.2. Bốn chế độ cho từng cuốn

| Mode | Dùng cho | Cách làm (vừa đập vừa sửa) | Cửa kiểm bắt buộc |
| :--- | :--- | :--- | :--- |
| **A — Giữ + sửa** | b02–b06 (đã có JSON + builder) | Audit 5 lăng kính; đối chiếu nguồn (R1–R3); sửa JSON/contract rồi build lại; giữ `stable_id` bằng `bake` | `izumi-book qc` 0/0; `pytest`; fingerprint; 3 pass QA |
| **B — Số hóa từ DOCX** | b07–b08; b01 (legacy) | `codify_docx.py <docx> --book N` → JSON + builder; sửa lỗi cấu trúc; đối chiếu nguồn; build lại | codify warnings 0; `qc` 0/0; fingerprint; `tests` |
| **C — Refactor script cũ** | b09–b12 | Chuyển dữ liệu từ `bookletN_data.py` sang khối JSON/contract; bỏ vẽ tay; gọi `compose_booklet`; sửa tồn đọng (cell_margins int, thiếu 5 thẻ Kanji, bảng tự đánh giá 4 cột, footer IZUMI BOOK, bỏ `check=False`, `【Tên】`, thuật ngữ cấm) | `qc` 0/0; `pytest tests/test_contracts.py tests/test_layout_and_compose.py`; `preflight --strict` |
| **D — Viết mới từ nguồn mới** | b13–b21 (và bài chưa có) | R0–R5 đầy đủ; KB §10; 1 bài prototype khó nhất trước; `n3_builder` 9 mục N3; thầy duyệt prototype rồi nhân ra | Tất cả cổng §6 + `preflight --strict` + thầy duyệt prototype |

### 5.3. Đã chốt & điều còn phải xử lý

1. **ĐÃ CHỐT — Cuốn 6:** đối chiếu `BOOK_TAUGHT_KANJI[6]` trong `scripts/codify_docx.py:230` thực tế có **42 chữ lẫn**: **31 N4 · 7 N3 · 3 ngoài N5–N3 (`林, 森, 池`) · 1 N5 (`人`)** (thay ước lượng cũ 44). Khi làm Pha A: chuyển N4 sang 7–12, N3 sang 13–21, tách 3 chữ ngoài khung, giữ 1 chữ N5 và bù phần N5 còn thiếu cho b06 theo KB. (Tổng raw `BOOK_TAUGHT_KANJI` cũ `{1:0, 2:18, 3:81, 4:162, 5:40, 6:42}` = 343 raw / 290 unique do 53 chữ trùng xuyên cuốn.)
2. **ĐÃ CHỐT — Ngân sách giờ:** giữ 8 bài × 90′ (N5 72h, N4 72h, N3 108h giờ lớp). Phần chênh so với chuẩn quốc tế được bù bằng **tự học + bài tập làm thêm + workbook luyện thi thực chiến** (N4/N3 nặng hơn). Không dồn giờ lớp.
3. **ĐÃ CHỐT (2026-12-19) — Mốc chữ Hán & quy tắc `≤ 5`:**
   - **Mốc chuẩn:** **OpenJLPT** (`N5 = 84 · N4 = +169 · N3 = +387 → 640 chữ`), đồng bộ vào `KANJI_TARGET = 640` trong `src/izumi_book/bake.py`, `CURRICULUM_21_BOOKS.md`, `ROADMAP.md` và `README.md`.
   - **Trần mỗi bài:** `≤ 5 chữ Hán mới/bài` là **mức trần** (cho phép bài ôn/kana ít hơn 5); đồng bộ vào `lesson_count_issues` (`src/izumi_book/qc.py`) và `scripts/validate_curriculum_map.py`.
   - **Xung đột cấp duy nhất trong KB v1:** `無` (`KNJ-0386`) — `openjlpt = N5` vs `orme-jp-jlpt-kanji = N3` → giữ theo **OpenJLPT (`N5`)** và ghi nhận trong `conflicts.csv` để rà lại ở Pha A.

## 6. Tích hợp quy trình test của chúng ta vào từng bước

| Bước | Gate / lệnh kiểm | Đạt khi |
| :--- | :--- | :--- |
| R0 Source Index | `python scripts/check_public_guardrails.py` + tự kiểm licence | PASS 0 vi phạm; không có file lạ trong `git ls-files` |
| R1–R2 Digest/Crosswalk | Checklist 5 lăng kính; crosswalk 2 người chấm độc lập; lưu tỉ lệ đồng thuận | Mọi ô Well/Partial/Not + 2 bản chấm + biên bản consensus |
| R3 Spine map / KB | Validator `source_map` + `curriculum_map` (Phương án A — §11, xong MVP PR #15) + duyệt tay | 0 lỗi cấu trúc map; 100% item có nguồn; không trùng/không dùng trước khi dạy |
| R4 Viết dữ liệu | `python -m pytest -q tests/test_contracts.py`; `python -m izumi_book export-contract <bài> --out-dir <dir>`; `python -m pytest -q tests/test_characters.py` | Schema pass; đủ 3 JSON; `tone` hợp lệ; `audio_engine = aivis`; 4 nhân vật IMEJI |
| R4–R5 Build & QC DOCX | `python booklets/bNN/build_booklet{N}.py`; `python -m izumi_book qc <docx> --require-brand "IZUMI BOOK"` | 0 builder warnings + `qc` 0 lỗi / 0 cảnh báo (gồm `build_warnings.json`) |
| R5 Ổn định ID | `python -m izumi_book bake ... --registry <local> --new-registry --out-dir <dir>` rồi bake lại lần 2 | Lần 2 byte-identical / không đổi `stable_id` |
| R5 Phát hành | `python -m izumi_book publish <yaml> --baked-book <json> --out-dir <dir>`; `python -m izumi_book preflight <baked_book.json> --publication <yaml> --docx <docx> --strict` | `PASS` 0 lỗi / 0 cảnh báo; bản học viên không lộ đáp án |
| R5 Bản in | `python scripts/render_check.py <docx> --out <thư mục ngoài repo> --sheet` | 0 dòng `ERROR` + đã xem contact sheet bằng mắt |
| Teacher & Workbook (khi làm) | Teacher: `docx_teacher` (đáp án + notes + furigana full). Workbook: mỗi item trỏ `stable_id` của textbook; answer key ở bản teacher; blueprint ToS mỗi Can-do ≥1 câu; test chéo textbook↔workbook↔teacher | 3 bản khớp nhau; student không lộ đáp án |
| Mọi bước chốt | `python scripts/check_public_guardrails.py`; `python -m pytest -q`; `python -m ruff check .`; `git status --short`; `git diff --stat` | 0 fail; working tree sạch |
| QA nội dung | 3 pass QA độc lập (`WORKFLOW_AND_QC.md` §2); blueprint bài tập (①/②/③) | 0 Critical/Major mở; mọi Can-do có hoạt động + evidence |
| Phát hành/phiên bản | Tăng `edition` theo `VERSIONING_AND_ERRATA.md`; Sổ Cái `IZUMI_BOOK`; changelog lý do | Ghi đủ; người không viết bài duyệt |

## 7. Lộ trình triển khai (4 pha)

**Pha 0 — Khóa khung & dựng KB v1.**
- (Xong) Bản đồ cấp 1–6/7–12/13–21 trong `CURRICULUM_21_BOOKS.md`, `ROADMAP.md`, `cli.py` + test.
- Lập Source Index theo §9: tải nguồn mở CC (OpenJLPT, KANJIDIC2/JMdict, orme-jp/jlpt-kanji, Kanji alive); xin thầy nguồn đóng cho N4/N3 (Marugoto/Irodori/JLPT sample để tham khảo; Kanzen/Try/Soumatome/Speed Master/Mimikara còn thiếu).
- Dựng **KB v1** (§10) từ nguồn mở: rút tri thức → đánh số → so trùng → báo cáo trùng lặp & xung đột cấp → phân bổ demo cho N5.
- Lập Crosswalk/Spine map cho Cuốn 1–12 (tái phân bổ Cuốn 6–12) + chốt số liệu chữ Hán (§5.3) → **DỪNG CỨNG chờ thầy duyệt**.
- Chốt phương án validator §11.

**Pha A — N5: Cuốn 1–6 (Mode B/A).**
- b01 đưa về `compose_booklet`; b02–b05 audit 5 lăng kính + đối chiếu nguồn N5; b06: chuyển 44 chữ N4 sang 7–12 + bù N5.
- Mỗi cuốn: playbook 8 chặng → QC 0/0 → bake → preflight → QA 3 pass → versioning. Kèm teacher edition (`docx_teacher`) và bản nháp workbook bài tập về nhà.
- Exit: 6/6 cuốn N5 PASS, 0 Critical/Major, thầy duyệt, Sổ Cái.

**Pha B — N4: Cuốn 7–12 (Mode B + C).**
- b07–b08 codify từ DOCX; b09–b12 refactor legacy sang compose; nhận phần N4 dời từ b06; đối chiếu Genki II + nguồn N4 (KB).
- Làm theo lô 7–8 → 9–10 → 11–12; mỗi lô qua đủ cổng §6.
- **Workbook N4:** bài tập làm thêm theo bài + luyện thi thực chiến (dạng đề JLPT, blueprint ToS) cho phần tự học bù 72h lớp.
- Exit: 12/12 cuốn N5–N4 PASS; workbook N4 + teacher edition đủ.

**Pha C — N3: Cuốn 13–21 (Mode D).**
- Chốt đủ nguồn N3 + KB → spine map; viết `n3_builder` theo 9 mục; prototype Cuốn 13 Bài 1–2 thầy duyệt; sản xuất lô 13–15 → 16–18 → 19–21.
- Mỗi cuốn/lô: contract → compose → qc → preflight → QA → bake → publish → audio/tranh/QBank; workbook N3 luyện thi thực chiến nặng hơn N4.
- Exit: 21/21 cuốn hoàn chỉnh, tổng Kanji theo biên bản đã chốt, QC 0 warnings.

## 8. Sản phẩm & phân vai

### 8.1. Ba sản phẩm mỗi cuốn

| Sản phẩm | Nội dung | Khuôn / target | Trạng thái |
| :--- | :--- | :--- | :--- |
| **Textbook (sách học viên)** | 8 bài × 90′; 4 Can-do; ≤4 ngữ pháp; 5 chữ Hán; 14 điểm Format Parity (N5–N4) hoặc 9 mục N3; không đáp án | `docx_student` + `student` trong `book_publication.yaml` (`furigana_mode: progressive`) | Đã có khuôn, đang áp cho b01–b12 |
| **Teacher edition (sách giáo viên)** | Cùng Lesson Contract của textbook + đáp án + teacher notes + furigana full; co-design cùng lúc với textbook; không lệch thiết kế | `docx_teacher` (`audience: teacher`, `show_answers: true`, `show_teacher_notes: true`, `furigana_mode: full`) | Khuôn sẵn trong `book_publication.yaml`; bổ sung test chéo với workbook |
| **Workbook (sách bài tập)** | Bài tập làm thêm theo bài + **bài luyện thi thực chiến** (dạng đề JLPT N5/N4/N3); câu hỏi gắn `stable_id` của textbook; blueprint ToS (mỗi Can-do ≥1 câu, phân bổ ①/②/③); bản teacher có đáp án | Đề xuất: `workbook_contract.v1` + target `workbook_student` / `workbook_teacher` (chưa code — chờ thầy duyệt) | Kế hoạch; dùng cho phần tự học bù 72h N4/N3 |

### 8.2. Phân vai

- **Thầy:** chốt ranh giới/scope, duyệt prototype, duyệt phát hành, duyệt nguồn & licence.
- **Nagi (builder):** mã hoá/viết dữ liệu, build, sửa nội dung theo ledger.
- **Aoi (QC/test):** chạy 6 bộ kiểm, cross-check, ghi Sổ Cái, giữ CI xanh, tự vá trong phạm vi.
- **Izumi (điều phối):** theo dõi 1-in-flight/repo, chốt task, ghi biên bản quyết định.
- **Claude (biên tập/đối chiếu):** digest/crosswalk nguồn, copy edit, phản biện.
- Người sửa và người soát chéo **không được là cùng một agent** ở bước QC nội dung.

## 9. Danh mục nguồn tham khảo đề xuất (đã kiểm licence 2026-12-19)

### 9.1. Nguồn mở được phép dùng dữ liệu (ưu tiên làm KB)

| Nguồn | Nội dung / số lượng | Licence | Đề xuất dùng |
| :--- | :--- | :--- | :--- |
| **OpenJLPT** (github.com/evanclan/OpenJLPT) | 7,811 từ · 2,383 kanji · 526 ngữ pháp N5–N1; riêng N5: 674 từ / 84 kanji / 81 ngữ pháp; N4: 630 / 169 / 98; N3: 1,659 / 387 / 101; JSON/CSV/SQLite; stable ID; đối chiếu JMdict; ví dụ Tatoeba có furigana (93% từ) | **CC BY-SA 4.0** | **Xương sống danh mục + khoá so trùng** cho N5–N3; ghi attribution; nếu trích giải thích phải theo BY-SA |
| **KANJIDIC2 + JMdict** (EDRDG) | Cách đọc, nghĩa, POS, từ điển gốc; ~214k mục JMdict | **EDRDG licence (CC BY-SA 4.0)** | Chuẩn hoá reading/gloss & mã nguồn cho mọi mục |
| **orme-jp/jlpt-kanji** (GitHub) | 2,383 kanji; N5 80 / N4 166 / N3 372; on/kun, từ ví dụ, nghĩa 44 ngôn ngữ (có `vi`); theo KANJIDIC2/JMdict + tanos | **CC BY-SA 4.0** | Đối chiếu danh mục kanji + nghĩa Việt nháp (bản `vi` do LLM dịch chưa được review — phải duyệt lại) |
| **Kanji alive** (kanjialive/kanji-data-media) | Dữ liệu kanji, bộ thủ, media/hình chữ, video nét | **CC BY 4.0** | Đối chiếu bộ thủ & media; kiểm tra licence từng file trước khi dùng |
| Jonathan Waller JLPT lists (tanos.co.uk) | Danh mục từ/kanji N5–N1 cộng đồng (nguồn gốc của OpenJLPT/orme) | **CC BY** | Tham chiếu lịch sử; không cần nếu đã dùng OpenJLPT |

Lưu ý: OpenJLPT ghi rõ JLPT **không công bố** danh mục chính thức từ 2010 — mọi cấp là xấp xỉ cộng đồng. Khi trích dữ liệu CC BY-SA vào bất kỳ file phát hành nào phải kèm attribution + chọn licence tương thích (nhắc lại ở §2).

### 9.2. Nguồn tham khảo (bản quyền / Terms của JF — chỉ đọc cục bộ)

| Nguồn | Nội dung | Điều kiện | Đề xuất dùng |
| :--- | :--- | :--- | :--- |
| **Marugoto Word Book / Kanji Word List** (Japan Foundation) | Danh mục từ vựng, kanji theo cấp A1–B1 | Tải free sau khi đồng ý Terms of Use; © Japan Foundation | Đối chiếu phạm vi từ vựng/kanji theo cấp; KHÔNG chép/tái bản |
| **Irodori: Japanese for Life in Japan** (JF) | Giáo trình tình huống đời sống A1–A2 (gần N5–N4) | Tải free; © Japan Foundation | Tham khảo chủ đề, Can-do, tình huống; viết lại theo IMEJI |
| **JF Standard / JF Can-do for Life in Japan** | Khung Can-do & mức CEFR | © Japan Foundation | Chuẩn hoá câu Can-do; viết lại tiếng Việt theo ngữ cảnh IMEJI |
| **JLPT official sample questions** (jlpt.jp) | Đề mẫu chính thức N5–N3 | © JLPT | Tham khảo dạng đề, độ dài cho **workbook luyện thi**; tự viết câu mới |
| **Genki I (N5), Genki II (N4)** | Sách gốc (đã có local trong `sources/`) | Bản quyền | Tham khảo scope/bài học; local only |
| **Mimikara 880 N3 (OCR)** | Từ vựng N3 (đã có trong `sources/n3/`) | Bản quyền | Tham khảo; cần nguồn N3 bổ sung |
| Nguồn đóng cần thầy bổ sung | Kanzen Master N3 (ngữ pháp/từ vựng/kanji/đọc/nghe), Try! N3, Soumatome N3, Speed Master N3; Minna no Nihongo I/II, Nihongo Challenge N4 (tham khảo thêm) | Bản quyền — dùng nội bộ | Đọc cục bộ để đối chiếu scope; không trích vào repo public |

## 10. Kho tri thức KB — rút tri thức, đánh số, so trùng, ghép & phân bổ

Trả lời câu hỏi của thầy: **Có, làm được** — các nguồn mở ở §9.1 có dữ liệu máy đọc được (JSON/CSV) nên rút được toàn bộ danh mục; nguồn giấy/PDF thì rút danh mục rồi nhập tay. Toàn bộ KB nằm LOCAL (chứa nội dung học thuật, không commit).

### 10.1. Loại đối tượng & mã định danh bất biến

| Loại | Mã | Khoá chuẩn hoá | Ví dụ |
| :--- | :--- | :--- | :--- |
| Kanji | `KNJ-0001` | ký tự kanji | `KNJ-0042` = 日 |
| Từ vựng | `VOC-00001` | kana + kanji (NFC, bỏ khoảng trắng) | `VOC-00077` = 食べる (たべる) |
| Ngữ pháp | `GRM-0001` | mẫu câu chuẩn hoá kana/ASCII | `GRM-0012` = 〜ている |
| Biểu đạt / quán ngữ | `EXP-0001` | cụm chức năng chuẩn hoá | `EXP-0003` = 〜てください |
| Can-do / chủ đề | `CD-0001` / `TOP-0001` | mã cấp + kỹ năng / slug chủ đề | `CD-N5-R01` / `TOP-KAZOKU` |
| Dạng đề luyện thi | `EXF-0001` | cấp + kỹ năng + dạng | `N5-VOC-KANJI` |

Quy tắc: cấp một lần, lưu sổ `kb_registry.json` local, **không tái sử dụng**, không đổi khi xáo bài (giống cơ chế `bake` của repo).
**Phân biệt tên trường (chống va chạm prefix `KNJ`/`VOC`/`GRM`):**
- `kb_id` — mã **toàn kho** do `scripts/build_kb.py` cấp (`kb_registry.json`, vd `KNJ-0042`, `VOC-00077`, `GRM-0012`).
- `stable_id` — mã **theo từng cuốn** do `src/izumi_book/bake.py` cấp (vd `B01_L01_VOC05`, `KANJI_U65E5`). Khi gắn KB vào `lesson_contract`, luôn giữ 2 trường tách biệt.

### 10.2. Các bước K0–K6

1. **K0 — Nạp nguồn:** tải nguồn mở (OpenJLPT JSON/CSV, KANJIDIC2/JMdict, orme-jp/jlpt-kanji, Kanji alive) vào `sources/_kb/<source_id>/`; ghi licence + ngày tải.
2. **K1 — Trích danh mục thô:** mỗi nguồn → bảng `raw_<type>`: `source_id`, `raw_key`, `level`, `reading`, `gloss`, `pos`, `source_location`. Giữ nguyên số lượng gốc (ví dụ OpenJLPT N5–N3: 2,963 từ / 640 kanji / 280 ngữ pháp).
3. **K2 — So trùng & hợp nhất:** chuẩn hoá khoá → khớp chính xác → khớp gần (chuẩn hoá khoảng trắng/dấu, biến thể kana, tỉ lệ giống ≥ ngưỡng cần duyệt tay) → gộp về 1 bản ghi chuẩn, giữ tất cả `source_refs` + level của từng nguồn. Xuất `duplicates.csv` (cặp trùng, nguồn nào, level khác nhau không).
4. **K3 — Xử lý xung đột:** khác level giữa các nguồn; khác reading; khác gloss → ghi `conflicts.csv` kèm quyết định (ưu tiên OpenJLPT/JMdict; ca lưng chừng vào decision log).
5. **K4 — Làm giàu tiếng Việt:** gloss tiếng Việt do mình viết/duyệt (có thể tham khảo nháp từ orme-jp vi); mỗi mục `meaning_vi` + `status: draft/approved`; không copy câu ví dụ nước ngoài — câu ví dụ do mình viết cho IMEJI.
6. **K5 — Phân bổ vào bài (allocation):** đầu vào = KB + ràng buộc nhà: cấp theo cuốn (1–6 N5, 7–12 N4, 13–21 N3); 8 bài/cuốn; mỗi bài 4 Can-do, ≤4 ngữ pháp, 5 chữ Hán mới (mức trần — chốt ở §5.3), ngân sách từ vựng (~12–16/bài, chốt khi duyệt), chủ đề & thứ tự phụ thuộc (dạy trước–dùng sau; chữ Hán trong văn bản phải đã học hoặc có furigana). Xuất bảng `allocation.csv` (book, lesson_no, slot_type, kb_id, vai trò primary/secondary/review) + `coverage_report.md` (% mục được dạy, mục để cho workbook/glossary, mục lệch cấp) + danh sách gap.
7. **K6 — Nạp vào contract & test:** `allocation.csv` → dữ liệu bài học (JSON/contract) → chạy cổng §6; kiểm chest: `preflight --strict` (4 mục tiêu, 5 chữ Hán), `izumi-book qc` 0/0, test contract; đối chiếu allocation với sách build ra (mục nào chưa dùng, trùng).

**Ước lượng lần chạy đầu (Pha 0):** nguồn OpenJLPT N5–N3 ~3,883 mục thô → sau khử trùng còn ~3,000–3,400 mục (con số thật báo sau khi chạy); đối chiếu thêm Marugoto/Genki/Mimikara để tìm mục thiếu (gap) và mục lệch cấp.

## 11. Validator (ĐÃ CHỌN PHƯƠNG ÁN A — xong MVP ở PR #15)

| Phương án | Nội dung | Chi phí | Trạng thái |
| :--- | :--- | :--- | :--- |
| **A — Làm cả 2 (ĐÃ CHỐT)** | `source_map` (`scripts/validate_source_map.py`) + `curriculum_map` (`scripts/validate_curriculum_map.py`, kiểm trần `≤ 5` kanji, dạy 1 lần, không dùng trước khi dạy, tùy chọn chéo workbook/teacher) | ~1–2 ngày | **Xong MVP (PR #15)**; advisory Pha 0, `--strict` ở Pha A |
| B — Chỉ `curriculum_map` | Kiểm cấu trúc & trùng/thứ tự trước; source_map làm bằng checklist tay | ~0.5–1 ngày | Không chọn |
| C — Chưa làm | Dùng bảng tính + mắt người soát, viết validator sau | 0 | Không chọn |

## 12. Điểm mở còn lại

1. **Đã chốt:** nguồn mở CC (§9.1 — Pha 0 MVP chạy `openjlpt` + `orme-jp/jlpt-kanji`; `KANJIDIC2+JMdict` và `Kanji alive` hoãn sang Pha B). **Còn thiếu:** thầy cung cấp thêm nguồn đóng N3 (Kanzen/Try/Soumatome/Speed Master).
2. **Đã chốt:** Validator Phương án A (§11, xong MVP ở PR #15).
3. **Đã chốt:** mốc chữ Hán OpenJLPT **84 / 253 / 640** và `≤ 5 chữ Hán/bài` là mức trần (§5.3).
4. **Hoãn sang Pha B (N4):** duyệt cấu trúc `workbook_contract.v1` (1 workbook/cuốn + workbook teacher riêng).

## 13. Nguồn đã đọc (2026-12-19)

**Quy trình:** (1) Charles Sturt University — *Derivatives, adaptations, remixes and collections*: https://opentext.csu.edu.au/oalicences/chapter/derivatives-adaptations-remixes-and-collections/ · (2) Wheaton College OpenPress — *Remixing or Adopting Chapters*: https://openpress.wheatoncollege.edu/openpressguide/chapter/remixing-or-adopting-chapters-by-other-authors/ · (3) Fanshawe — *Adaptation Considerations*: https://ecampusontario.pressbooks.pub/oerdevelopmentguide/chapter/adaptation-considerations/ · (4) Florida Virtual Campus — *Steps to Adapting*: https://openfl.pressbooks.pub/adapt/chapter/steps-to-adapting/ · (5) BMC Medical Education — *Dual-review crosswalk*: https://link.springer.com/article/10.1186/s12909-026-10261-3 · (6) *Practical Guide to Undergraduate Medical Curriculum Alignment and Mapping*: https://pmc.ncbi.nlm.nih.gov/articles/PMC10516198/ · (7) Discovery Education — *Curriculum Alignment Guide*: https://www.discoveryeducation.com/blog/educational-leadership/curriculum-alignment/ · (8) MIT TLL — *Backward Design*: https://tll.mit.edu/teaching-resources/course-design/backward-design · (9) Clemson — *Test Blueprint Guide*: https://media.clemson.edu/otei/documents/teaching_review_resources/test_blueprint_guide_final.pdf · (10) ERIC — *Table of Specifications*: https://files.eric.ed.gov/fulltext/EJ1005136.pdf · (11) codexdungeon — *which JLPT level?*: https://codexdungeon.com/guides/textbook-to-jlpt-map · (12) McGraw-Hill — *My Math Alignment Guide*: https://www.mheducation.com/unitas/school/explore/sites/mymath/ccss-alignment-guide.pdf

**Nguồn dữ liệu / giáo trình (kiểm licence):** (13) OpenJLPT — https://github.com/evanclan/OpenJLPT (README + `data/json/meta.json` xác nhận counts; CC BY-SA 4.0) · (14) orme-jp/jlpt-kanji — https://github.com/orme-jp/jlpt-kanji (CC BY-SA 4.0) · (15) Kanji alive data & media — https://github.com/kanjialive/kanji-data-media (CC BY 4.0) · (16) JMdict/EDRDG — https://www.edrdg.org/wiki/index.php/JMdict-EDICT_Dictionary_Project · (17) Marugoto Download Materials — https://marugoto.jpf.go.jp/en/download/ · (18) Irodori — https://www.irodori.jpf.go.jp/en/index.html · (19) JF Can-do for Life in Japan — https://jpf.go.jp/e/urawa/e_rsorcs/seikatsu.html · (20) JLPT official sample questions — https://www.jlpt.jp/e/samples/forlearners.html
