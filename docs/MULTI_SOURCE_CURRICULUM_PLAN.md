# KẾ HOẠCH 21 CUỐN TỪ NHIỀU NGUỒN THAM KHẢO — MULTI-SOURCE CURRICULUM PLAN

**Ngày lập:** 2026-12-19 · **Đối tượng:** mọi AI agent (Nagi, Izumi, Aoi, Claude) và người biên soạn `IZUMI_BOOK`.
**Chốt của thầy (yêu cầu gốc):** sẽ tham khảo thêm từ nhiều nguồn giáo trình; vừa đập vừa sửa theo kiến trúc nhà cho dễ hiểu; tới giai đoạn tạo mới giáo trình chưa có thì chuyển hẳn sang tham khảo giáo trình mới; mục tiêu **Cuốn 1–6 = N5, Cuốn 7–12 = N4, Cuốn 13–21 = N3**; tích hợp quy trình test của repo vào.
**Liên quan:** [`CONTENT_MODERNIZATION_PLAYBOOK.md`](./CONTENT_MODERNIZATION_PLAYBOOK.md) (8 chặng nâng cấp), [`QC_GUIDE_FOR_AI.md`](./QC_GUIDE_FOR_AI.md) (6 bộ kiểm), [`WORKFLOW_AND_QC.md`](./WORKFLOW_AND_QC.md), [`STYLE_GUIDE.md`](./STYLE_GUIDE.md), [`VERSIONING_AND_ERRATA.md`](./VERSIONING_AND_ERRATA.md), [`ROADMAP.md`](./ROADMAP.md), [`CURRICULUM_21_BOOKS.md`](./CURRICULUM_21_BOOKS.md).

## 0. Tóm tắt điều hành

1. **Ba cấp theo chốt mới:** N5 = Cuốn 1–6 (48 bài), N4 = Cuốn 7–12 (48 bài), N3 = Cuốn 13–21 (72 bài). Tổng vẫn 21 cuốn / 168 bài.
2. **Không lấy thẳng nguồn ngoài vào sách.** Mọi nguồn đi qua 3 lớp trung gian LOCAL: *Source Index* → *Source Digest* → *Crosswalk/Alignment Matrix*, rồi mới vào **Lesson Contract v1** và kiến trúc nhà (`compose`/`layout`/`design`).
3. **Viết mới 100% câu chữ.** Nguồn ngoài chỉ dùng để chọn phạm vi, thứ tự và độ khó; không sao chép văn bản/đáp án (sách bản quyền chỉ để đọc cục bộ, tuân thủ R05).
4. **Bốn chế độ chuyển đổi từng cuốn:** A giữ + sửa (b02–b06), B số hóa từ DOCX (b07–b08, b01), C refactor script cũ (b09–b12), D viết mới từ nguồn mới (b13–b21).
5. **Mỗi cuốn đi qua đủ 6 bộ kiểm + 3 pass QA**; thêm 2 test đề xuất (curriculum map, source map) và 1 test sửa ngay cho `cli status` (đã làm trong đợt này).
6. **Hai điểm phải chốt trước khi sửa nội dung:** (a) tái phân bổ nội dung Cuốn 6–12 do ranh giới N5/N4 đổi; (b) ngân sách giờ học 72h N5 / 72h N4 / 108h N3 so với chuẩn quốc tế (mục §9).

## 1. Đối chiếu hiện trạng repo ↔ mục tiêu mới (kiểm 2026-12-19)

| Hạng mục | Hiện trạng thật | Mục tiêu chốt | Cần làm |
| :--- | :--- | :--- | :--- |
| Ranh giới cấp | `CURRICULUM_21_BOOKS.md`, `ROADMAP.md`, `cli.py` đang 1–5 N5 / 6–12 N4 / 13–21 N3 | **1–6 N5 / 7–12 N4 / 13–21 N3** | Đã cập nhật tài liệu + `cli status` + test; nhưng **nội dung 6–12 phải rà lại** (mục §5) |
| Cuốn 1 | `booklets/b01/build_B1.py` + `syllabus_b01.py` (legacy, chưa qua `compose_booklet`) | N5 | Mode B/legacy: đưa về chuẩn nhà, audit 5 lăng kính, Audio/QBank |
| Cuốn 2–6 | `booklet{N}_data.json` + `build_booklet{N}.py` (sinh bằng `codify_docx.py`), `dist/b01..b06` có DOCX/PDF; Sổ Cái ghi phiên Nagi rebuild 6/6 0 warning QC PASS (cần re-verify khi làm) | N5 | Mode A: audit 5 lăng kính, đối chiếu nguồn, sửa, build lại 0/0 |
| Cuốn 6 | Hiện mang đầu nội dung N4: `BOOK_TAUGHT_KANJI[6]` có 44 chữ (ví dụ 特/別/便/利/映/画/音/楽/写/真/旅/世/界…) | **N5 theo chốt mới** | **Tái phân bổ:** chuyển phần N4 qua 7–12, bổ sung phần N5 còn thiếu cho Cuốn 6 (chờ thầy chốt bảng scope) |
| Cuốn 7–8 | Chỉ có DOCX trong `dist/b07/Giao_trinh_Cuon7.docx`, `dist/b08/800.docx`; `booklets/b07,b08` trống | N4 | Mode B: `codify_docx.py` từ DOCX gốc → JSON + builder → audit/sửa |
| Cuốn 9–12 | Có script cũ (`booklet9_data.py`…`booklet12_data.py`, builder cũ); tồn đọng trong ROADMAP: `cell_margins` float, thiếu 5 thẻ Kanji b11–b12, footer cũ, bảng tự đánh giá 2 cột, `check=False`, `【Tên】`, thuật ngữ cấm | N4 | Mode C: refactor sang `compose_booklet`, giữ nội dung tốt, sửa lỗi gốc |
| Cuốn 13–21 | `booklets/b13..b21` trống, chưa có `n3_builder.py`; `sources/n3/` chỉ có 1 file (`ocr_880_TU_VUNG_MIMIKARA_N3_BAN_DAY_DU_1_36.docx`) | N3 | Mode D: thu thập đủ nguồn → digest → crosswalk → viết mới theo 9 mục N3 |
| Nguồn đang có | `sources/n5_genki_1` (Genki I PDF 137 MB), `sources/n4_genki_2` (Genki II PDF 41 MB), `sources/n3` (Mimikara 880 OCR), `sources/reference_other` (OCR Dokkai 55 N1) | Nhiều nguồn cho cả 3 cấp | Lập Source Index, bổ sung nguồn còn thiếu (local, gitignored) |
| Test/engine | 7 file / 130 ca; 6 bộ kiểm T1–T6; CLI `qc/preflight/bake/publish/relayout/export-contract/status`; `scripts/render_check.py`; CI | Tích hợp vào từng bước | Bảng gate theo bước ở §6 + 2 validator đề xuất |

## 2. Kinh nghiệm quốc tế đã đọc & bài học áp dụng

| Nguồn | Cách họ làm | Áp dụng ở đây |
| :--- | :--- | :--- |
| Charles Sturt University — *Derivatives, adaptations, remixes and collections* | Phân biệt chỉnh sửa nhỏ / adaptation / remix / collection; licence gốc luôn áp lên phần tái sử dụng; bảng tương thích licence; ND không được chia sẻ bản phái sinh; SA phải cùng licence; **ghi chép title, author, source, licence** | Phân loại từng nguồn theo licence; sổ nguồn ghi đủ 4 trường; chỉ dùng nguồn tương thích nếu tái sử dụng CC |
| Wheaton OpenPress — *Remixing or Adopting Chapters*; Fanshawe — *Adaptation Considerations*; Florida Virtual Campus — *Steps to Adapting* | Remix = phối ≥2 tác phẩm; phải tương thích licence (licence chặt nhất quyết định); collection giữ licence gốc từng phần; ghi danh sách chỗ thêm/đổi + nguồn dùng ở đâu; 5 bước: tìm & đánh giá nguồn → kiểm licence → lập kế hoạch/tracking → kiểm định dạng sửa được → chọn licence & phát hành | Quy trình R0–R5 (§4); mỗi cuốn có `SOURCE_MAP` local ghi nguồn ↔ bài; đổi nhỏ không cần ghi, đổi lớn/trích nguồn phải ghi |
| BMC Medical Education — *Dual-review crosswalk* | Ma trận hàng = khung chuẩn, cột = mục tiêu hiện có; **2 người soát độc lập** từng phần, chấm *Well / Partially / Not mapped*; họp consensus chốt lại; chốt luật cho ca lưng chừng; giữ bản chấm độc lập để đo đồng thuận | Crosswalk 2 lớp cho từng cuốn: 2 agent chấm độc lập rồi họp; ghi decision log cho ca lưng chừng; báo % phủ |
| PMC — *Practical Guide to Undergraduate Medical Curriculum Alignment and Mapping* (12 bước) | Lập nhóm & quy trình → chọn mô hình → biến số → công cụ (bảng tính trước) → chuẩn hoá PLO → map CLO theo PLO → map session/objective → map phương pháp dạy → map assessment → lập **assessment blueprint** → map từng item về CLO; phát hiện **gap & trùng lặp**; dashboard; repository | "Spine map" toàn khoá (§4 R3): chuẩn cấp → chuẩn cuốn → mục tiêu bài → hoạt động → bài tập; phát hiện trùng/lỗ hổng giữa các nguồn |
| Discovery Education — *Curriculum Alignment Guide* | **Vertical alignment** (xây từ cấp/bài trước lên cấp sau) và **horizontal alignment** (thống nhất giữa các lớp/bản trong cùng cấp); so cặp cấp liền kề để lộ gap/overlap | Kiểm xuyên cuốn (giữa 1–6, 7–12, 13–21) và ngang (giữa các bài cùng cấp); mỗi chữ Hán đúng 1 lần "dạy", ngữ pháp không dùng trước khi dạy |
| MIT Teaching + Learning Lab — *Backward Design* | 3 giai đoạn: **kết quả mong đợi** → **bằng chứng chấp nhận được** → **hoạt động học**; mục tiêu phải đo được (tránh "hiểu", "nắm"); đánh giá khớp động từ hành vi | Giữ chuẩn 4 Can-do/bài (động từ quan sát được); mỗi Can-do phải có hoạt động luyện + câu hỏi evidence; dùng trong R3–R4 |
| Clemson — *Test Blueprint Guide*; ERIC — *Table of Specifications* | Ma trận hai chiều: mục tiêu × mức nhận thức (Bloom), ghi số câu mỗi ô; **phân bổ theo thời lượng/trọng số**; dùng để tạo đề mới, rà đề cũ và tạo nhiều bản đề tương đương | Blueprint cho bộ bài tập mỗi bài: mỗi Can-do ≥1 câu, nhãn ①/②/③ phân bổ theo mức nhận thức; dùng để rà bộ exercise hiện có |
| codexdungeon — *Minna no Nihongo, Marugoto, Genki: which JLPT level?* | Minna I = N5 (25 bài, ~150h), Minna II = N4 (25 bài, ~150h); Genki I = N5 (12 bài), Genki II = N4 (11 bài); Marugoto (JF Standard/CEFR): Starter ~30–40h Katsudoo + ~40h Rikai, Elementary 1 40–60h, Pre-Intermediate 60–80h, Intermediate 1 80–120h; **JLPT không công bố danh mục grammar/vocab/kanji chính thức** → mọi mức là xấp xỉ; sách giáo trình không phủ hết từ vựng, dạng đề, đọc có giờ | Dùng để kiểm ngân sách giờ & độ phủ của ta; ghi rõ giới hạn "mức JLPT là xấp xỉ"; `preflight` mặc định cảnh báo, `--strict` báo lỗi cho chuẩn 4 mục tiêu/5 chữ Hán |
| McGraw-Hill — *Alignment Guide (My Math)* | Scope & sequence cho thấy từng chuẩn nằm ở bài nào; tách "content standards" và "practices"; dùng UbD trong thiết kế | Lập "Scope & Sequence Matrix" 21 cuốn như Phụ lục local (không commit): mỗi grammar/kanji/vocab/chủ đề → cuốn/bài lần đầu |

## 3. Kiến trúc nhà — mọi nguồn quy về một khuôn

"Nguồn ngoài" **không** đi thẳng vào sách. Đường chảy duy nhất:

```text
sources/<level>/<nguồn>  (local, gitignored, chưa chắc licence)
   → Source Index (local)        — metadata + licence + định dạng
   → Source Digest (local)       — phân rã theo bài: Can-do, grammar, vocab, kanji, đọc/nghe, exercise
   → Crosswalk / Spine Matrix    — đối chiếu nguồn ↔ khung nhà, gap/overlap, 2 người soát
   → Lesson Contract v1          — schemas/lesson_contract.v1.schema.json + bake stable_id
   → compose.py / layout.py / design.py — khuôn trình bày (token SSOT)
   → DOCX/QBank/Studio manifest  — publish theo book_publication.yaml
   → QC: izumi-book qc → preflight --strict → render_check.py → 3 pass QA
   → VERSIONING_AND_ERRATA + Sổ Cái
```

**Quy tắc nhà bất biến** (đã có trong `STYLE_GUIDE.md`, `WORKFLOW_AND_QC.md`): 8 bài/cuốn, 90 phút/bài, 4 Can-do/bài (≥2 `skill_type`), ≤4 ngữ pháp, 5 chữ Hán mới/bài, 14 điểm Format Parity (N5–N4) hoặc 9 mục N3, 4 nhân vật IMEJI, tiếng Nhật có furigana, thuật ngữ ngôn ngữ học cấm, audio AivisSpeech, màu/font/khoảng cách chỉ trong `design.py`, public repo sạch nội dung riêng.

## 4. Quy trình thu thập & hợp nhất nhiều nguồn (R0–R5)

Tất cả sản phẩm của R0–R3 nằm **LOCAL** (trong `sources/`, `booklets/` hoặc scratch; không commit). Repo public chỉ chứa dạng thức/khuôn mẫu.

**R0 — Source Index.** Mỗi nguồn một dòng: `source_id`, tên sách, tác giả/NXB, edition/năm, cấp chuẩn (N5/N4/N3), loại nội dung có (ngữ pháp/từ vựng/kanji/đọc/nghe/hội thoại/đề), định dạng (ưu tiên `.docx`/editable; tránh PDF nếu có lựa chọn), tình trạng licence/quyền (bản quyền nội bộ / CC kèm mã / public domain), đường dẫn local, người lấy, ngày lấy. Không có nguồn nào "không rõ nguồn gốc".

**R1 — Source Digest.** Với mỗi nguồn, phân rã theo từng bài/chương: chủ đề & Can-do; danh mục ngữ pháp (giữ thứ tự gốc); từ vựng (chủ đề, số lượng); kanji (danh mục); bài đọc/hội thoại/nghe (thể loại, độ dài); bài tập (dạng, số lượng). Ghi vào bảng local. Không chép văn bản dài; chỉ danh mục + nhận xét để viết lại.

**R2 — Crosswalk 2 lớp (dual review).** Dựng ma trận: hàng = ô khung nhà từng bài (Can-do/ngữ pháp/kanji/từ vựng/hoạt động), cột = từng nguồn. Chấm *Well mapped / Partially mapped / Not mapped*. Hai agent/người khác nhau chấm độc lập (giữ bản chấm riêng để đo đồng thuận), rồi họp consensus; ca lưng chừng ghi luật vào decision log. Đầu ra: % phủ từng ô, danh sách **gap** (thiếu), **overlap** (nhiều nguồn trùng — chọn 1 chỗ dạy), **lệch thứ tự** (nguồn A dạy trước nguồn B).

**R3 — Chốt scope & spine toàn khoá.** Thứ tự ưu tiên khi nguồn xung đột: (1) Can-do/JF & mục tiêu cấp của thầy; (2) phụ thuộc trước–sau (cái được dùng phải dạy trước; hạn chế chữ Hán ngoài danh sách đã học); (3) chuẩn nhà (4 Can-do, ≤4 ngữ pháp, 5 chữ Hán, 90 phút); (4) `STYLE_GUIDE.md`. Xuất "Spine map": mỗi ngữ pháp / chữ Hán / chủ đề từ vựng có đúng một "bài dạy đầu tiên", danh sách bài ôn và bài kiểm; crossover giữa các cuốn được kiểm (ví dụ N5→N4, N4→N3).

**R4 — Viết mới có trách nhiệm.** Viết lại toàn bộ bằng câu chữ mới: hội thoại và nhân vật IMEJI tự sáng tác; ví dụ tự đặt; bài tập tự viết; không sao chép cấu trúc câu đặc trưng của sách gốc. Với nguồn CC-BY phải có attribution + giữ licence; với sách bản quyền chỉ dùng làm scope tham chiếu. Ghi "reference tracker": mỗi mục sách nhà ↔ `source_id`(s) đã tham khảo + ghi chú "viết mới". 

**R5 — Test/QC & chốt.** Chạy đủ cổng ở §6, 3 pass QA, versioning, Sổ Cái.

## 5. Tái phân bổ cấp độ & 4 chế độ chuyển đổi cuốn

### 5.1. Phân bổ mục tiêu (theo chốt của thầy)

| Giai đoạn | Cấp | Cuốn | Số bài | Giờ lớp (90′/bài) | Kanji tích luỹ (biểu đồ hiện hành) | Tình trạng |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| 1 | N5 | 1–6 | 48 | 72h | 180 tại C6 (chốt lại: N5 chuẩn ~110 → xem §5.3) | b01–b06 có code; b06 cần tái phân bổ |
| 2 | N4 | 7–12 | 48 | 72h | +240 → **420** tại C12 | b07–b08 DOCX; b09–b12 script cũ |
| 3 | N3 | 13–21 | 72 | 108h | +360 → **780** tại C21 | mới 1/6 nguồn, chưa có code |

### 5.2. Bốn chế độ cho từng cuốn

| Mode | Dùng cho | Cách làm (vừa đập vừa sửa) | Cửa kiểm bắt buộc |
| :--- | :--- | :--- | :--- |
| **A — Giữ + sửa** | b02–b06 (đã có JSON + builder) | Audit 5 lăng kính; đối chiếu nguồn (R1–R3); sửa dữ liệu JSON/contract rồi build lại; giữ `stable_id` bằng `bake` | `izumi-book qc` 0/0; `pytest`; fingerprint đối chiếu; 3 pass QA |
| **B — Số hóa từ DOCX** | b07–b08; b01 (legacy) | `codify_docx.py <docx> --book N` → JSON + `build_booklet{N}.py`; sửa lỗi cấu trúc; đối chiếu nguồn; build lại | codify warnings 0; `qc` 0/0; fingerprint; `tests` |
| **C — Refactor script cũ** | b09–b12 | Chuyển dữ liệu từ `bookletN_data.py` sang khối JSON/contract; bỏ vẽ tay; gọi `compose_booklet`; sửa tồn đọng (cell_margins int, thiếu 5 thẻ Kanji, bảng tự đánh giá 4 cột, footer IZUMI BOOK, bỏ `check=False`, `【Tên】`, thuật ngữ cấm) | `qc` 0/0; `pytest -q tests/test_contracts.py tests/test_layout_and_compose.py`; `preflight --strict` |
| **D — Viết mới từ nguồn mới** | b13–b21 (và bài chưa có) | R0–R5 đầy đủ; 1 bài prototype khó nhất trước; `n3_builder` theo 9 mục N3; thầy duyệt prototype rồi nhân ra | Tất cả cổng §6 + `preflight --strict` + thầy duyệt prototype |

### 5.3. Hai điểm lệch phải chốt (không tự quyết)

1. **Cuốn 6 chuyển từ N4 sang N5.** Cuốn 6 hiện chứa 44 chữ Hán kiểu N4 (`BOOK_TAUGHT_KANJI[6]`), phù hợp kế hoạch cũ (N4 bắt đầu từ Cuốn 6). Khi Cuốn 6 thuộc N5, cần: (a) rà phần chữ Hán/ngữ pháp N4 trong b06 và chuyển sang 7–12; (b) bù phần N5 còn thiếu cho b06 để tròn 48 bài N5; (c) chốt mốc chữ Hán N5 (chuẩn JLPT N5 thường nêu ~110 chữ Hán; biểu đồ cũ đạt 180 ở C6). Đề xuất của em: **N5 giữ ≤110 chữ Hán N5, phần 44 chữ N4 dời sang N4; ghi biên bản tái phân bổ để thầy duyệt.**
2. **Ngân sách giờ học.** Hiện 8 bài × 90′ = 12h/cuốn → N5 72h, N4 72h, N3 108h (giờ lớp, chưa kể tự học). Đối chiếu tham khảo: Marugoto Starter (A1) ~30–40h Katsudoo + ~40h Rikai; Elementary 1 (A2) 40–60h; Pre-Intermediate (A2/B1) 60–80h; Intermediate 1 (B1) 80–120h; Minna I N5 ~150h, Minna II N4 ~150h (gồm tự học). Như vậy N5 sát khung A1; **N4 và N3 đang mỏng hơn chuẩn quốc tế** nếu chỉ tính giờ lớp. Đề xuất: giữ 8 bài/90′ nhưng ghi rõ "1 buổi lớp + 1 phần tự học/homework bắt buộc", hoặc tăng số bài cho N4/N3 — thầy chốt.

## 6. Tích hợp quy trình test của chúng ta vào từng bước

| Bước | Gate / lệnh kiểm | Đạt khi |
| :--- | :--- | :--- |
| R0 Source Index | `python scripts/check_public_guardrails.py` (đảm bảo không lộ file/nguồn vào cây public) + tự kiểm licence | PASS 0 vi phạm; không có file lạ trong `git ls-files` |
| R1–R2 Digest/Crosswalk | Checklist 5 lăng kính (playbook §3); crosswalk 2 người chấm độc lập; lưu tỉ lệ đồng thuận | Mọi ô có Well/Partial/Not + 2 bản chấm + biên bản consensus |
| R3 Spine map | (Đề xuất) validator `curriculum_map`: mỗi lesson có 4 Can-do, ≤4 ngữ pháp, 5 kanji; mỗi chữ Hán dạy đúng 1 lần; không dùng kanji chưa học; mỗi Can-do có ≥1 item; mỗi source_id tồn tại trong Source Index | 0 lỗi cấu trúc map (khi thầy duyệt làm validator) |
| R4 Viết dữ liệu | `python -m pytest -q tests/test_contracts.py`; `python -m izumi_book export-contract <bài> --out-dir <dir>`; `python -m pytest -q tests/test_characters.py` | Schema pass; xuất đủ 3 JSON; `tone` hợp lệ; `audio_engine = aivis`; 4 nhân vật IMEJI |
| R4–R5 Build & QC DOCX | `python booklets/bNN/build_booklet{N}.py`; `python -m izumi_book qc <docx> --require-brand "IZUMI BOOK"` | 0 builder warnings + `qc` 0 lỗi / 0 cảnh báo (đọc cả `build_warnings.json`) |
| R5 Ổn định ID | `python -m izumi_book bake ... --registry <local> --new-registry --out-dir <dir>` (lần đầu) rồi bake lại lần 2 | Lần 2 byte-identical / không đổi `stable_id` |
| R5 Phát hành | `python -m izumi_book publish <yaml> --baked-book <json> --out-dir <dir>`; `python -m izumi_book preflight <baked_book.json> --publication <yaml> --docx <docx> --strict` | `PASS`, 0 lỗi / 0 cảnh báo; bản học viên không lộ đáp án |
| R5 Bản in | `python scripts/render_check.py <docx> --out <thư mục ngoài repo> --sheet` | 0 dòng `ERROR` + đã xem contact sheet bằng mắt |
| Mọi bước chốt | `python scripts/check_public_guardrails.py`; `python -m pytest -q`; `python -m ruff check .`; `git status --short`; `git diff --stat` | 0 fail; working tree sạch |
| QA nội dung | 3 pass QA độc lập (`WORKFLOW_AND_QC.md` §2); blueprint bài tập (mỗi Can-do ≥1 item, phân bổ ①/②/③) | 0 Critical/Major mở; mọi Can-do có hoạt động + evidence |
| Phát hành/phiên bản | Tăng `edition` theo `VERSIONING_AND_ERRATA.md`; Sổ Cái `IZUMI_BOOK`; changelog lý do | Ghi đủ; người không viết bài duyệt |

Đã thêm test cố định cho bảng cấp: `test_cli_status_uses_curriculum_ranges` (kiểm `B06 (N5)`, `B07 (N4)`, `B13 (N3)`).

## 7. Lộ trình triển khai (4 pha)

**Pha 0 — Khóa khung (tuần 1).**
- Cập nhật bản đồ cấp trong `CURRICULUM_21_BOOKS.md`, `ROADMAP.md`, `cli.py` + test (đợt này).
- Lập Source Index (bổ sung nguồn cho N5/N4/N3) + Source Digest cho nguồn hiện có (Genki I, Genki II, Mimikara N3 OCR).
- Lập Crosswalk/Spine map cho Cuốn 1–12 (tái phân bổ Cuốn 6–12) → **DỪNG CỨNG chờ thầy duyệt**. Chốt ngân sách giờ + mốc Kanji từng cấp.
- Đề xuất validator curriculum_map/source_map (làm sau khi thầy duyệt).

**Pha A — N5: Cuốn 1–6 (Mode B/A).**
- b01 đưa về `compose_booklet`; b02–b05 audit 5 lăng kính + đối chiếu nguồn N5; b06 tái phân bổ N4→N4 & bù N5.
- Mỗi cuốn: playbook 8 chặng → QC 0/0 → bake → preflight → QA 3 pass → versioning.
- Exit: 6/6 cuốn N5 PASS, 0 Critical/Major, thầy duyệt, ghi Sổ Cái.

**Pha B — N4: Cuốn 7–12 (Mode B + C).**
- b07–b08 codify từ DOCX; b09–b12 refactor legacy sang compose; nhận phần N4 dời từ b06; đối chiếu Genki II + nguồn N4 bổ sung.
- Làm theo lô 7–8 → 9–10 → 11–12; mỗi lô qua đủ cổng §6.
- Exit: 12/12 cuốn N5–N4 PASS; tích lũy N4 (chốt lại theo biên bản Pha 0).

**Pha C — N3: Cuốn 13–21 (Mode D).**
- Chốt đủ nguồn N3 (hiện 1/6) + R0–R3; viết `n3_builder` theo 9 mục; prototype Cuốn 13 Bài 1–2 thầy duyệt; sản xuất lô 13–15 → 16–18 → 19–21.
- Mỗi cuốn/lô: contract → compose → qc → preflight → QA → bake → publish → audio/tranh/QBank.
- Exit: 21/21 cuốn hoàn chỉnh, tổng Kanji theo biên bản đã chốt, QC 0 warnings.

## 8. Vai trò & sở hữu

- **Thầy:** chốt ranh giới/scope, duyệt prototype, duyệt phát hành.
- **Nagi (builder):** mã hoá/viết dữ liệu, build, sửa nội dung theo ledger.
- **Aoi (QC/test):** chạy 6 bộ kiểm, cross-check, ghi Sổ Cái, giữ CI xanh, tự vá trong phạm vi.
- **Izumi (điều phối):** theo dõi 1-in-flight/repo, chốt task, ghi biên bản quyết định.
- **Claude (biên tập/đối chiếu):** digest/crosswalk nguồn, copy edit, phản biện.
- Người sửa và người soát chéo **không được là cùng một agent** ở bước QC nội dung.

## 9. Điểm mở cần thầy chốt

1. Xác nhận tái phân bổ Cuốn 6: chuyển 44 chữ N4 hiện có sang 7–12 + bù phần N5 còn thiếu cho b06? Mốc chữ Hán N5 là ~110 (chuẩn JLPT) hay giữ 180 theo biểu đồ cũ?
2. Ngân sách giờ: giữ 8 bài × 90′ và bù bằng tự học/homework, hay điều chỉnh số bài/giờ cho N4/N3?
3. Danh mục nguồn tham khảo bổ sung cho N5, N4, N3 (tên sách/edition; xác nhận dùng nội bộ) — hiện N3 mới có 1/6 nguồn.
4. Cho phép thêm 2 validator (curriculum_map, source_map) vào Pha 0 không?
5. Có cần teacher edition/answer key cho từng cuốn trong Pha A–C (target `docx_teacher`) không?

## 10. Nguồn đã đọc (2026-12-19)

1. Charles Sturt University — *Derivatives, adaptations, remixes and collections*: https://opentext.csu.edu.au/oalicences/chapter/derivatives-adaptations-remixes-and-collections/
2. Wheaton College OpenPress — *Remixing or Adopting Chapters by other Authors*: https://openpress.wheatoncollege.edu/openpressguide/chapter/remixing-or-adopting-chapters-by-other-authors/
3. Fanshawe OER Development Guide — *Adaptation Considerations*: https://ecampusontario.pressbooks.pub/oerdevelopmentguide/chapter/adaptation-considerations/
4. Florida Virtual Campus — *Adapting Open Educational Resources: Steps to Adapting*: https://openfl.pressbooks.pub/adapt/chapter/steps-to-adapting/
5. BMC Medical Education — *Enhancing curricular alignment: a dual-review crosswalk…*: https://link.springer.com/article/10.1186/s12909-026-10261-3
6. *Practical Guide to Undergraduate Medical Curriculum Alignment and Mapping* (PMC10516198): https://pmc.ncbi.nlm.nih.gov/articles/PMC10516198/
7. Discovery Education — *Curriculum Alignment Guide*: https://www.discoveryeducation.com/blog/educational-leadership/curriculum-alignment/
8. MIT Teaching + Learning Lab — *Where to Start: Backward Design*: https://tll.mit.edu/teaching-resources/course-design/backward-design
9. Clemson University — *Test Blueprint Guide*: https://media.clemson.edu/otei/documents/teaching_review_resources/test_blueprint_guide_final.pdf
10. Fives & DiDonato-Barnes — *Classroom Test Construction: The Power of a Table of Specifications* (ERIC EJ1005136): https://files.eric.ed.gov/fulltext/EJ1005136.pdf
11. codexdungeon — *Minna no Nihongo, Marugoto, Genki: which JLPT level?*: https://codexdungeon.com/guides/textbook-to-jlpt-map
12. McGraw-Hill — *My Math Alignment Guide*: https://www.mheducation.com/unitas/school/explore/sites/mymath/ccss-alignment-guide.pdf
