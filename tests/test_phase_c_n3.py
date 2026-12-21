"""Regression tests for Pha C (N3 Books 13-21) foundation and invariants.

Local-only KB checks skip gracefully on public CI where gitignored
``sources/_kb/out/kb_v1.json`` is absent.
"""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

import build_kb

from izumi_book.n3_builder import (
    N3_ALLOWED_REGISTERS,
    N3_KANJI_PER_BOOK,
    N3_SECTION_SPECS,
    N3_SECTIONS,
    N3BookData,
    N3ContrastRow,
    N3GrammarPoint,
    N3KanjiCard,
    N3LessonData,
    N3VocabItem,
    build_n3_booklet_docx,
    validate_n3_book,
    validate_n3_lesson,
)
from izumi_book.n3_spec import N3LessonSection

KB_V1_PATH = REPO_ROOT / "sources" / "_kb" / "out" / "kb_v1.json"


def _make_sample_n3_kb() -> tuple[list[dict], list[dict], list[dict]]:
    kanji = [
        {
            "kb_id": "KNJ-0001",
            "key": "日",
            "character": "日",
            "level": "N5",
            "onyomi": ["ニチ"],
            "kunyomi": ["ひ"],
            "grade": 1,
            "strokes": 4,
            "freq": 1,
            "vi_status": "reviewed",
        },
        {
            "kb_id": "KNJ-0100",
            "key": "会",
            "character": "会",
            "level": "N4",
            "onyomi": ["カイ"],
            "kunyomi": ["あう"],
            "grade": 2,
            "strokes": 6,
            "freq": 10,
            "vi_status": "reviewed",
        },
        # Appears in legacy BOOK_TAUGHT_KANJI[12] (敗)
        {
            "kb_id": "KNJ-0300",
            "key": "敗",
            "character": "敗",
            "level": "N3",
            "onyomi": ["ハイ"],
            "kunyomi": ["やぶれる"],
            "grade": 4,
            "strokes": 11,
            "freq": 500,
            "vi_status": "reviewed",
        },
        {
            "kb_id": "KNJ-0301",
            "key": "議",
            "character": "議",
            "level": "N3",
            "onyomi": ["ギ"],
            "kunyomi": [],
            "grade": 4,
            "strokes": 20,
            "freq": 60,
            "vi_status": "reviewed",
        },
    ]
    grammar = [
        {
            "kb_id": f"GRM-{i:04d}",
            "pattern": f"〜Ｎ３文型{i}",
            "romaji": f"bunkei{i}",
            "level": "N3",
        }
        for i in range(1, 102)
    ]
    vocab = [
        {
            "kb_id": "VOC-00001",
            "word": "会議",
            "reading": "かいぎ",
            "level": "N3",
        },
        {
            "kb_id": "VOC-00002",
            "word": "日々",
            "reading": "ひび",
            "level": "N3",
        },
        {
            "kb_id": "VOC-00003",
            "word": "複雑",
            "reading": "ふくざつ",
            "level": "N3",
        },
    ]
    return kanji, vocab, grammar


SAMPLE_LEARNED_KANJI_BEFORE = (
    "来週新始会議準備進私毎日練習次文入選事対象対称意意見何気发言発"
    "王子天行最選大学度私本文"
)


def _make_sample_lesson(book_no: int = 13, lesson_no: int = 1) -> N3LessonData:
    return N3LessonData(
        book_no=book_no,
        lesson_no=lesson_no,
        title_jp="プロジェクトを始{はじ}めよう",
        title_vn="Bắt đầu dự án",
        goals=[
            "Hiểu nội dung thông báo dự án ngắn",
            "Dùng đúng collocation công sở cơ bản",
            "Phân biệt văn nói và văn viết lịch sự",
            "Tóm tắt ý chính của đoạn văn ngắn",
        ],
        context_text=[
            "来週{らいしゅう}から新{あたら}しいプロジェクトが始{はじ}まります。",
            "みんなで会議{かいぎ}の準備{じゅんび}を進{すす}めましょう。",
        ],
        dialogue_lines=[
            ("いずみ先生", "みなさん、来週{らいしゅう}の会議{かいぎ}の準備{じゅんび}はいいですか。"),
        ],
        audio_code="13-01",
        vocab_items=[
            N3VocabItem("Danh từ", "会議{かいぎ}", "Cuộc họp", "会議{かいぎ}を開{ひら}く"),
        ],
        onomatopoeia=[("ぎりぎり", "Sát nút, vừa kịp lúc")],
        grammar_points=[
            N3GrammarPoint(
                "〜ことにする",
                "Quyết định làm gì",
                N3_ALLOWED_REGISTERS[2],
                [("毎日{まいにち}練習{れんしゅう}することにしました。", "Tôi quyết định luyện tập mỗi ngày.")],
            ),
        ],
        contrast_rows=[
            N3ContrastRow(
                "ことにする / ことになる",
                "行{い}くことにした",
                "天気{てんき}が行{い}くことにした",
                "Chủ ý cá nhân vs quyết định khách quan",
            ),
        ],
        star_drills=["私{わたし}は　＿　＿　★　＿　ことにしました。\n　　① 毎日{まいにち}　② 練習{れんしゅう}　③ する　④ ことを"],
        passage_drills=[
            (
                "次{つぎ}の文{ぶん}の（ 1 ）〜（ 2 ）に入{はい}る最{もっと}もよいものを選{えら}びなさい。\n"
                "毎日{まいにち}練習{れんしゅう}する（ 1 ）、会議{かいぎ}で発表{はっぴょう}する（ 2 ）。\n"
                "（ 1 ）1. ことにして　2. まで　3. ので　4. より\n"
                "（ 2 ）1. まで　2. ことにした　3. ため　4. ようだ"
            ),
        ],
        kanji_cards=[
            N3KanjiCard("議", ["ギ"], [], "Thảo luận, nghị luận", [("会議{かいぎ}", "かいぎ", "Cuộc họp")]),
        ],
        homophones=[
            ("会議{かいぎ}", "かいぎ", "Cuộc họp"),
            ("懐疑{かいぎ}", "かいぎ", "Sự hoài nghi"),
            ("対象{たいしょう}", "たいしょう", "Đối tượng"),
            ("対称{たいしょう}", "たいしょう", "Sự đối xứng"),
        ],
        reading_strategy=["Xác định câu chủ đề ở đầu hoặc cuối đoạn văn."],
        info_search_prompt="Đọc lịch họp và tìm giờ bắt đầu.",
        discussion_prompts=["会議{かいぎ}で意見{いけん}を言{い}うとき、何{なに}に気{き}をつけますか。"],
        culture_title="Văn hóa họp ở Nhật",
        culture_paragraphs=["Chuẩn bị tài liệu trước cuộc họp giúp tiết kiệm thời gian."],
        culture_pic_code="H-13.1",
        culture_pic_desc="Minh họa phòng họp đại học IMEJI",
        star_answers=[("③", "私{わたし}は毎日{まいにち}練習{れんしゅう}することにしました。")],
        passage_answers=[["ことにして", "ことにした"]],
        passage_answer_positions=[[1, 2]],
    )


def test_allocate_n3_respects_book_range_prior_kanji_and_ceilings() -> None:
    kanji, vocab, grammar = _make_sample_n3_kb()
    rows = build_kb.allocate_n3(kanji, vocab, grammar)

    assert rows
    books = {r["book"] for r in rows}
    assert books <= set(range(13, 22))
    assert all(1 <= r["lesson_no"] <= 8 for r in rows)

    k_rows = [r for r in rows if r["slot_type"] == "kanji"]
    assert {r["display"] for r in k_rows} == {"敗", "議"}
    # 敗 appears in legacy BOOK_TAUGHT_KANJI[12]
    hai_row = next(r for r in k_rows if r["display"] == "敗")
    assert "legacy_b1_b12" in hai_row["note"]

    g_rows = [r for r in rows if r["slot_type"] == "grammar"]
    assert len(g_rows) == 101
    g_per_lesson = Counter((r["book"], r["lesson_no"]) for r in g_rows)
    assert all(c <= 4 for c in g_per_lesson.values())

    v_rows = [r for r in rows if r["slot_type"] == "vocab"]
    # 日 (N5) and 会 (N4) are prior kanji; 日々 needs no furigana.
    hibi_row = next(r for r in v_rows if r["display"] == "日々")
    assert hibi_row["note"] == ""
    # 複 and 雑 are unlearned => needs_furigana:複雑
    fukuzatsu_row = next(r for r in v_rows if r["display"] == "複雑")
    assert fukuzatsu_row["note"] == "needs_furigana:複雑"


def test_allocate_n3_balanced_387_and_overflow_guard() -> None:
    # Synthetic 387 N3 kanji across 72 lessons => 43 per book (3x6 + 5x5)
    kanji = [
        {
            "kb_id": f"KNJ-{1000 + i:04d}",
            "key": chr(0x4E00 + i),
            "character": chr(0x4E00 + i),
            "level": "N3",
            "onyomi": ["コウ"],
            "kunyomi": [],
            "grade": 4,
            "strokes": 8,
            "freq": i + 1,
            "vi_status": "reviewed",
        }
        for i in range(387)
    ]
    rows = build_kb.allocate_n3(kanji, [], [])
    k_rows = [r for r in rows if r["slot_type"] == "kanji"]
    assert len(k_rows) == 387
    per_book = Counter(r["book"] for r in k_rows)
    assert dict(per_book) == {b: N3_KANJI_PER_BOOK for b in range(13, 22)}
    per_lesson = Counter((r["book"], r["lesson_no"]) for r in k_rows)
    assert max(per_lesson.values()) == 6
    assert min(per_lesson.values()) == 5

    # Fail-closed when forced to ceiling=5 (capacity=360 < 387)
    with pytest.raises(ValueError, match="overflow"):
        build_kb.allocate_n3(kanji, [], [], kanji_ceiling=5)


@pytest.mark.skipif(not KB_V1_PATH.exists(), reason="local sources/_kb/out/kb_v1.json absent on CI")
def test_allocate_n3_real_kb_all_387_reviewed() -> None:
    kb = json.loads(KB_V1_PATH.read_text(encoding="utf-8"))
    n3_kanji = [k for k in kb["kanji"] if k["level"] == "N3"]
    assert len(n3_kanji) == 387
    assert all(k["vi_status"] == "reviewed" for k in n3_kanji)

    rows = build_kb.allocate_n3(kb["kanji"], kb["vocab"], kb["grammar"])
    k_rows = [r for r in rows if r["slot_type"] == "kanji"]
    assert len(k_rows) == 387
    assert len({r["display"] for r in k_rows}) == 387
    per_book = Counter(r["book"] for r in k_rows)
    assert dict(per_book) == {b: 43 for b in range(13, 22)}


def test_n3_spec_and_sections_match_style_guide() -> None:
    assert len(N3_SECTIONS) == 9
    assert len(N3_SECTION_SPECS) == 9
    assert N3_SECTIONS == tuple(N3LessonSection)
    assert [s.number for s in N3_SECTION_SPECS] == list(range(1, 10))
    assert N3_SECTION_SPECS[0].label_jp == "本文・かいわ"
    assert N3_SECTION_SPECS[1].label_jp == "語彙・連語"
    assert N3_SECTION_SPECS[2].label_jp == "文法・使い分け"
    assert N3_SECTION_SPECS[3].label_jp == "使い分け・表現ノート"
    assert N3_SECTION_SPECS[4].label_jp == "実践れんしゅう"
    assert N3_SECTION_SPECS[5].label_jp == "よみかき"
    assert N3_SECTION_SPECS[6].label_jp == "まとめのれんしゅう"
    assert N3_SECTION_SPECS[7].label_jp == "ぶんか"
    assert N3_SECTION_SPECS[8].label_jp == "じこひょうか"


def test_validate_n3_lesson_and_book_catch_violations() -> None:
    good = _make_sample_lesson()
    assert validate_n3_lesson(good) == []

    bad = _make_sample_lesson(book_no=12, lesson_no=9)
    bad.goals = ["only one"]
    bad.grammar_points = [
        N3GrammarPoint(f"p{i}", "vi", "【sai】") for i in range(5)
    ]
    bad.kanji_cards = [N3KanjiCard("会議", ["ギ"], [], "Sai")]
    bad.context_text = ["この文の主語を探します。"]
    errs = validate_n3_lesson(bad)
    assert any("book_no" in e for e in errs)
    assert any("lesson_no" in e for e in errs)
    assert any("Can-do" in e for e in errs)
    assert any("exceeds ceiling" in e for e in errs)
    assert any("invalid register" in e for e in errs)
    assert any("single character" in e for e in errs)
    assert any("banned term" in e for e in errs)

    book = N3BookData(
        book_no=13,
        title="IZUMI BOOK 13",
        audio_engine="voicevox",
        learned_kanji_before=SAMPLE_LEARNED_KANJI_BEFORE,
        lessons=[_make_sample_lesson(13, 1), _make_sample_lesson(13, 2)],
    )
    b_errs = validate_n3_book(book)
    assert any("aivis" in e for e in b_errs)
    assert any("duplicate kanji" in e for e in b_errs)


def test_build_n3_booklet_docx_creates_valid_cantsplit_docx(tmp_path: Path) -> None:
    book = N3BookData(
        book_no=13,
        title="IZUMI BOOK 13 (N3)",
        learned_kanji_before=SAMPLE_LEARNED_KANJI_BEFORE,
        lessons=[_make_sample_lesson(13, 1)],
    )
    out = build_n3_booklet_docx(book, tmp_path / "b13_sample.docx")
    assert out.exists() and out.stat().st_size > 0

    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(out) as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
    # Extract visible base text (excluding <w:rt> furigana runs)
    rt_texts = {
        t for rt in root.iter(f"{w_ns}rt") for t in rt.iter(f"{w_ns}t")
    }
    full_text = "".join(
        t.text or "" for t in root.iter(f"{w_ns}t") if t not in rt_texts
    )
    for spec in N3_SECTION_SPECS:
        assert spec.label_jp in full_text

    # Every table row must have <w:cantSplit/>
    for tr in root.iter(f"{w_ns}tr"):
        assert tr.find(f"{w_ns}trPr/{w_ns}cantSplit") is not None


def test_build_n3_booklet_docx_multi_lesson_passes_audit_and_zero_warnings(
    tmp_path: Path,
) -> None:
    from docx import Document

    from izumi_book.qc import audit_docx

    lesson1 = _make_sample_lesson(13, 1)
    lesson2 = _make_sample_lesson(13, 2)
    lesson2.kanji_cards = [
        N3KanjiCard("王", ["オウ"], [], "Vua", [("王子{おうじ}", "おうじ", "Hoàng tử")]),
    ]
    lesson2.context_text = [
        "王子{おうじ}は来週{らいしゅう}から新{あたら}しいプロジェクトを始{はじ}めます。",
        "みんなで会議{かいぎ}の準備{じゅんび}を進{すす}めましょう。",
    ]
    lesson2.dialogue_lines = [
        ("いずみ先生", "みなさん、来週{らいしゅう}の会議{かいぎ}の準備{じゅんび}はいいですか。"),
    ]
    book = N3BookData(
        book_no=13,
        title="日本語 N3 — Cuốn 13",
        learned_kanji_before=SAMPLE_LEARNED_KANJI_BEFORE,
        lessons=[lesson1, lesson2],
    )
    out = build_n3_booklet_docx(book, tmp_path / "b13_multi.docx")
    warnings_file = tmp_path / "build_warnings.json"
    assert warnings_file.exists()
    assert json.loads(warnings_file.read_text(encoding="utf-8")) == []

    doc = Document(str(out))
    assert len(doc.sections) == 4  # front matter + 2 lessons + answer-key appendix (付録)

    report = audit_docx(
        out,
        builder_warnings=json.loads(warnings_file.read_text(encoding="utf-8")),
        require_brand="IZUMI BOOK",
        expect_thumb_tabs=True,
    )
    assert report.passed, report.errors
    assert report.stats["thumb_tab_headers"] == 4


def test_n3_icons_after_headings_reading_box_and_kanji_trace(tmp_path: Path) -> None:
    from izumi_book import builder as gb

    book = N3BookData(
        book_no=13,
        title="IZUMI BOOK 13",
        learned_kanji_before=SAMPLE_LEARNED_KANJI_BEFORE,
        lessons=[_make_sample_lesson(13, 1)],
    )
    book.lessons[0].context_text = ["【お知{し}らせ】テスト", "本文{ほんぶん}です。"]
    book.lessons[0].passage_drills = [
        "選{えら}びなさい。\n【大学{だいがく}】\nこれはテストだ。\n（ 1 ）1. は　2. が\n（ 2 ）1. を　2. に"
    ]
    book.lessons[0].passage_answers = [["は", "を"]]
    book.lessons[0].passage_answer_positions = [[1, 1]]
    out = build_n3_booklet_docx(book, tmp_path / "b13_icons.docx")

    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(out) as zf:
        doc_xml = zf.read("word/document.xml")
        root = ET.fromstring(doc_xml)

    # 1) Every icon drawing in GT_Section / GT_SubHead must come AFTER the heading text run.
    checked_headings = 0
    for p in root.iter(f"{w_ns}p"):
        pstyle = p.find(f"{w_ns}pPr/{w_ns}pStyle")
        if pstyle is None or pstyle.get(f"{w_ns}val") not in ("GT_Section", "GT_SubHead"):
            continue
        runs = p.findall(f"{w_ns}r")
        first_text_idx = next((i for i, r in enumerate(runs) if any((t.text or "").strip() for t in r.iter(f"{w_ns}t"))), None)
        drawing_idxs = [i for i, r in enumerate(runs) if r.find(f"{w_ns}drawing") is not None]
        if drawing_idxs:
            assert first_text_idx is not None
            assert all(di > first_text_idx for di in drawing_idxs), "Icon appeared before heading text"
            checked_headings += 1
    assert checked_headings >= 10

    # 2) Kanji tracing grid PNG must be embedded in N3 Kanji cards.
    assert b"KanjiTrace " in doc_xml

    # 3) reading_box returns None on empty input and creates 4-sided framed box with centered bold title.
    gb.reset_state()
    d2 = gb.setup_document()
    assert gb.reading_box(d2, []) is None
    tbl = gb.reading_box(d2, ["【題{だい}】", "本文{ほんぶん}です。"])
    assert tbl is not None
    borders = tbl.cell(0, 0)._tc.find(f"{w_ns}tcPr/{w_ns}tcBorders")
    for side in ("top", "bottom", "left", "right"):
        assert borders.find(f"{w_ns}{side}").get(f"{w_ns}val") == "single"
    title_p = tbl.cell(0, 0).paragraphs[0]
    assert title_p.alignment == 1  # WD_ALIGN_PARAGRAPH.CENTER

