"""N3 (Books 13-21) 9-section textbook builder and validator.

Implements the Wave 3 N3 architecture from ``docs/STYLE_GUIDE.md`` §3 on top of
``N3LessonSection`` (``n3_spec.py``) and the shared IZUMI BOOK design/layout
engine (``builder.py``, ``postprocess.py``, ``qc.py``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import builder as gb
from .n3_spec import N3LessonSection
from .postprocess import save_docx
from .qc import BANNED_LINGUISTIC_TERMS

N3_BOOK_RANGE = range(13, 22)
N3_LESSONS_PER_BOOK = 8
N3_TOTAL_BOOKS = 9
N3_TOTAL_LESSONS = N3_TOTAL_BOOKS * N3_LESSONS_PER_BOOK  # 72
N3_TOTAL_KANJI = 387
N3_KANJI_PER_BOOK = 43  # 3 lessons x 6 + 5 lessons x 5 = 43 (9 x 43 = 387)
N3_DEFAULT_KANJI_CEILING = 6
N3_GRAMMAR_CEILING = 4
N3_GOALS_PER_LESSON = 4

N3_ALLOWED_REGISTERS: tuple[str, ...] = (
    "【硬い表現】",
    "【話し言葉】",
    "【書き・話し両方】",
)

N3_SECTIONS: tuple[N3LessonSection, ...] = (
    N3LessonSection.CONTEXT_AND_DIALOGUE,
    N3LessonSection.VOCAB_AND_COLLOCATIONS,
    N3LessonSection.GRAMMAR_AND_REGISTER,
    N3LessonSection.CONTRAST_NOTES,
    N3LessonSection.PRACTICAL_DRILLS,
    N3LessonSection.KANJI_AND_READING_STRATEGY,
    N3LessonSection.INFO_SEARCH_AND_DISCUSSION,
    N3LessonSection.SOCIETY_AND_CULTURE,
    N3LessonSection.SELF_EVALUATION,
)


@dataclass(frozen=True)
class N3SectionSpec:
    """Declarative metadata for one of the 9 N3 lesson sections."""

    number: int
    section: N3LessonSection
    label_jp: str
    label_vn: str
    required_components: tuple[str, ...]


N3_SECTION_SPECS: tuple[N3SectionSpec, ...] = (
    N3SectionSpec(
        1,
        N3LessonSection.CONTEXT_AND_DIALOGUE,
        "本文・かいわ",
        "Văn bản ngữ cảnh & hội thoại",
        ("context_text", "dialogue"),
    ),
    N3SectionSpec(
        2,
        N3LessonSection.VOCAB_AND_COLLOCATIONS,
        "語彙・連語",
        "Từ vựng, collocation & từ tượng thanh/tượng hình",
        ("vocab_table_4col", "onomatopoeia_box"),
    ),
    N3SectionSpec(
        3,
        N3LessonSection.GRAMMAR_AND_REGISTER,
        "文法・使い分け",
        "Ngữ pháp & nhãn văn phong",
        ("grammar_points", "register_tag"),
    ),
    N3SectionSpec(
        4,
        N3LessonSection.CONTRAST_NOTES,
        "使い分け・表現ノート",
        "Bảng đối chiếu cấu trúc dễ nhầm",
        ("contrast_table",),
    ),
    N3SectionSpec(
        5,
        N3LessonSection.PRACTICAL_DRILLS,
        "実践れんしゅう",
        "Bài tập thực hành (★ & ngữ pháp đoạn văn)",
        ("star_order", "passage_grammar"),
    ),
    N3SectionSpec(
        6,
        N3LessonSection.KANJI_AND_READING_STRATEGY,
        "よみかき",
        "Kanji, từ đồng âm & chiến thuật đọc hiểu",
        ("kanji_cards", "homophones", "reading_strategy"),
    ),
    N3SectionSpec(
        7,
        N3LessonSection.INFO_SEARCH_AND_DISCUSSION,
        "まとめのれんしゅう",
        "Quét thông tin & thảo luận",
        ("info_search", "discussion"),
    ),
    N3SectionSpec(
        8,
        N3LessonSection.SOCIETY_AND_CULTURE,
        "ぶんか",
        "Văn hóa công sở & xã hội hiện đại",
        ("culture_box",),
    ),
    N3SectionSpec(
        9,
        N3LessonSection.SELF_EVALUATION,
        "じこひょうか",
        "Tự đánh giá 4 cột khớp Can-do",
        ("self_eval_table",),
    ),
)


@dataclass
class N3VocabItem:
    group: str
    word: str
    meaning_vi: str
    collocation: str = ""


@dataclass
class N3GrammarPoint:
    pattern: str
    meaning_vi: str
    register: str
    examples: list[tuple[str, str]] = field(default_factory=list)
    note: str = ""


@dataclass
class N3ContrastRow:
    pattern_pair: str
    correct_example: str  # marked ◯
    wrong_example: str  # marked ×
    explanation_vi: str


@dataclass
class N3KanjiCard:
    char: str
    onyomi: list[str]
    kunyomi: list[str]
    meaning_vi: str
    words: list[tuple[str, str, str]] = field(default_factory=list)  # (word_ruby, reading, vi)


@dataclass
class N3LessonData:
    book_no: int
    lesson_no: int
    title_jp: str
    title_vn: str
    goals: list[str]
    # Section 1
    context_text: list[str] = field(default_factory=list)
    dialogue_lines: list[tuple[str, str]] = field(default_factory=list)
    audio_code: str = ""
    # Section 2
    vocab_items: list[N3VocabItem] = field(default_factory=list)
    onomatopoeia: list[tuple[str, str]] = field(default_factory=list)
    # Section 3
    grammar_points: list[N3GrammarPoint] = field(default_factory=list)
    # Section 4
    contrast_rows: list[N3ContrastRow] = field(default_factory=list)
    # Section 5
    star_drills: list[str] = field(default_factory=list)
    passage_drills: list[str] = field(default_factory=list)
    # Section 6
    kanji_cards: list[N3KanjiCard] = field(default_factory=list)
    homophones: list[tuple[str, str, str]] = field(default_factory=list)  # (word, reading, vi)
    reading_strategy: list[str] = field(default_factory=list)
    # Section 7
    info_search_prompt: str = ""
    discussion_prompts: list[str] = field(default_factory=list)
    # Section 8
    culture_title: str = ""
    culture_paragraphs: list[str] = field(default_factory=list)
    culture_pic_code: str = ""
    culture_pic_desc: str = ""


@dataclass
class N3BookData:
    book_no: int
    title: str
    lessons: list[N3LessonData] = field(default_factory=list)
    audio_engine: str = "aivis"


def _iter_lesson_texts(lesson: N3LessonData) -> list[str]:
    texts = [lesson.title_jp, lesson.title_vn, *lesson.goals, *lesson.context_text]
    for spk, line in lesson.dialogue_lines:
        texts.extend([spk, line])
    for v in lesson.vocab_items:
        texts.extend([v.group, v.word, v.meaning_vi, v.collocation])
    for ono, vi in lesson.onomatopoeia:
        texts.extend([ono, vi])
    for g in lesson.grammar_points:
        texts.extend([g.pattern, g.meaning_vi, g.note])
        for jp, vi in g.examples:
            texts.extend([jp, vi])
    for c in lesson.contrast_rows:
        texts.extend([c.pattern_pair, c.correct_example, c.wrong_example, c.explanation_vi])
    texts.extend(lesson.star_drills)
    texts.extend(lesson.passage_drills)
    for k in lesson.kanji_cards:
        texts.append(k.meaning_vi)
        for w, r, vi in k.words:
            texts.extend([w, r, vi])
    for w, r, vi in lesson.homophones:
        texts.extend([w, r, vi])
    texts.extend(lesson.reading_strategy)
    texts.append(lesson.info_search_prompt)
    texts.extend(lesson.discussion_prompts)
    texts.append(lesson.culture_title)
    texts.extend(lesson.culture_paragraphs)
    return texts


def validate_n3_lesson(
    lesson: N3LessonData,
    *,
    kanji_ceiling: int = N3_DEFAULT_KANJI_CEILING,
    grammar_ceiling: int = N3_GRAMMAR_CEILING,
) -> list[str]:
    """Validate an N3 lesson against STYLE_GUIDE.md §3 and pedagogy invariants.

    Returns a list of error strings (empty list means valid).
    """
    errors: list[str] = []

    if lesson.book_no not in N3_BOOK_RANGE:
        errors.append(f"book_no {lesson.book_no} outside N3 range 13-21")
    if not (1 <= lesson.lesson_no <= N3_LESSONS_PER_BOOK):
        errors.append(f"lesson_no {lesson.lesson_no} outside 1-{N3_LESSONS_PER_BOOK}")
    if len(lesson.goals) != N3_GOALS_PER_LESSON:
        errors.append(
            f"lesson {lesson.book_no}.{lesson.lesson_no}: expected {N3_GOALS_PER_LESSON} "
            f"Can-do goals, got {len(lesson.goals)}"
        )
    if len(lesson.grammar_points) > grammar_ceiling:
        errors.append(
            f"lesson {lesson.book_no}.{lesson.lesson_no}: grammar count "
            f"{len(lesson.grammar_points)} exceeds ceiling {grammar_ceiling}"
        )
    if len(lesson.kanji_cards) > kanji_ceiling:
        errors.append(
            f"lesson {lesson.book_no}.{lesson.lesson_no}: kanji count "
            f"{len(lesson.kanji_cards)} exceeds ceiling {kanji_ceiling}"
        )

    for g in lesson.grammar_points:
        if g.register not in N3_ALLOWED_REGISTERS:
            errors.append(
                f"lesson {lesson.book_no}.{lesson.lesson_no}: invalid register "
                f"{g.register!r} for pattern {g.pattern!r}"
            )

    for k in lesson.kanji_cards:
        if len(k.char) != 1:
            errors.append(
                f"lesson {lesson.book_no}.{lesson.lesson_no}: kanji card char "
                f"must be single character, got {k.char!r}"
            )

    # Reject banned academic linguistics terms
    joined = "\n".join(_iter_lesson_texts(lesson))
    for term in BANNED_LINGUISTIC_TERMS:
        if term in joined:
            errors.append(
                f"lesson {lesson.book_no}.{lesson.lesson_no}: contains banned term {term!r}"
            )

    return errors


def validate_n3_book(
    book: N3BookData,
    *,
    kanji_ceiling: int = N3_DEFAULT_KANJI_CEILING,
    grammar_ceiling: int = N3_GRAMMAR_CEILING,
) -> list[str]:
    """Validate an N3 book container and all contained lessons."""
    errors: list[str] = []
    if book.book_no not in N3_BOOK_RANGE:
        errors.append(f"book_no {book.book_no} outside N3 range 13-21")
    if book.audio_engine != "aivis":
        errors.append(f"audio_engine must be 'aivis', got {book.audio_engine!r}")
    seen_kanji: set[str] = set()
    for lesson in book.lessons:
        errors.extend(
            validate_n3_lesson(
                lesson, kanji_ceiling=kanji_ceiling, grammar_ceiling=grammar_ceiling
            )
        )
        for card in lesson.kanji_cards:
            if card.char in seen_kanji:
                errors.append(f"duplicate kanji {card.char!r} within book {book.book_no}")
            seen_kanji.add(card.char)
    return errors


def render_n3_lesson(doc: Any, lesson: N3LessonData) -> None:
    """Render one N3 lesson using the 9 specialized N3 sections."""
    gb.lesson_banner(doc, lesson.lesson_no, lesson.title_jp, lesson.title_vn, lesson.goals)

    # 1 本文・かいわ
    s1 = N3_SECTION_SPECS[0]
    gb.section(doc, s1.number, s1.label_jp, s1.label_vn)
    if lesson.audio_code:
        p = gb.para(doc, "GT_Body", "")
        gb.audio(p, lesson.audio_code)
    for line in lesson.context_text:
        gb.para(doc, "GT_Body", line)
    if lesson.dialogue_lines:
        gb.dialogue(doc, [(spk, txt) for spk, txt in lesson.dialogue_lines])

    # 2 語彙・連語
    s2 = N3_SECTION_SPECS[1]
    gb.section(doc, s2.number, s2.label_jp, s2.label_vn)
    if lesson.vocab_items:
        rows = [[v.group, v.word, v.meaning_vi, v.collocation] for v in lesson.vocab_items]
        gb.grid_table(
            doc,
            ["Nhóm", "ことば", "Nghĩa", "連語・類義語"],
            rows,
            [2.4, 4.5, 4.8, 5.0],
            role_key="vocab",
        )
    if lesson.onomatopoeia:
        cell = gb.box(doc, "pattern")
        gb.para(cell, "GT_SubHead", "オノマトペ")
        for ono, vi in lesson.onomatopoeia:
            gb.para(cell, "GT_Body", f"・{ono}：{vi}")

    # 3 文法・使い分け
    s3 = N3_SECTION_SPECS[2]
    gb.section(doc, s3.number, s3.label_jp, s3.label_vn)
    for idx, g in enumerate(lesson.grammar_points, 1):
        cell = gb.box(doc, "pattern")
        gb.para(cell, "GT_SubHead", f"{idx}. {g.pattern}  {g.register}")
        gb.para(cell, "GT_Body", g.meaning_vi)
        for jp, vi in g.examples:
            gb.para(cell, "GT_Body", f"・{jp}")
            if vi:
                gb.para(cell, "GT_Note", vi)
        if g.note:
            gb.para(cell, "GT_Note", g.note)

    # 4 使い分け・表現ノート
    s4 = N3_SECTION_SPECS[3]
    gb.section(doc, s4.number, s4.label_jp, s4.label_vn)
    if lesson.contrast_rows:
        rows = [
            [c.pattern_pair, f"◯ {c.correct_example}", f"× {c.wrong_example}", c.explanation_vi]
            for c in lesson.contrast_rows
        ]
        gb.grid_table(
            doc,
            ["Cặp cấu trúc", "◯ Dùng đúng", "× Dùng sai", "Giải thích"],
            rows,
            [3.2, 4.5, 4.5, 4.5],
            role_key="note",
        )

    # 5 実践れんしゅう
    s5 = N3_SECTION_SPECS[4]
    gb.section(doc, s5.number, s5.label_jp, s5.label_vn)
    if lesson.star_drills:
        gb.subhead(doc, "A. Bài tập dấu sao (★)")
        for item in lesson.star_drills:
            gb.para(doc, "GT_Body", item)
    if lesson.passage_drills:
        gb.subhead(doc, "B. Ngữ pháp đoạn văn (文章の文法)")
        for item in lesson.passage_drills:
            gb.para(doc, "GT_Body", item)

    # 6 よみかき
    s6 = N3_SECTION_SPECS[5]
    gb.section(doc, s6.number, s6.label_jp, s6.label_vn)
    if lesson.kanji_cards:
        gb.subhead(doc, "Ⅰ 漢字")
        rows = [
            [
                k.char,
                " / ".join(k.onyomi) or "—",
                " / ".join(k.kunyomi) or "—",
                k.meaning_vi,
            ]
            for k in lesson.kanji_cards
        ]
        gb.grid_table(
            doc,
            ["漢字", "音読み", "訓読み", "Nghĩa"],
            rows,
            [2.0, 4.0, 4.7, 6.0],
            role_key="kanji",
        )
    if lesson.homophones:
        gb.subhead(doc, "Ⅱ 同音異義語")
        rows = [[w, r, vi] for w, r, vi in lesson.homophones]
        gb.grid_table(
            doc,
            ["Từ", "Cách đọc", "Nghĩa"],
            rows,
            [5.0, 5.0, 6.7],
            role_key="kanji",
        )
    if lesson.reading_strategy:
        cell = gb.box(doc, "note")
        gb.para(cell, "GT_SubHead", "読解のポイント")
        for tip in lesson.reading_strategy:
            gb.para(cell, "GT_Body", f"・{tip}")

    # 7 まとめのれんしゅう
    s7 = N3_SECTION_SPECS[6]
    gb.section(doc, s7.number, s7.label_jp, s7.label_vn)
    if lesson.info_search_prompt:
        gb.subhead(doc, "A. 情報検索")
        gb.para(doc, "GT_Body", lesson.info_search_prompt)
    if lesson.discussion_prompts:
        gb.subhead(doc, "B. Thảo luận quan điểm")
        for prompt in lesson.discussion_prompts:
            gb.para(doc, "GT_Body", f"・{prompt}")

    # 8 ぶんか
    s8 = N3_SECTION_SPECS[7]
    gb.section(doc, s8.number, s8.label_jp, s8.label_vn)
    gb.culture_box(
        doc,
        lesson.culture_title or "Văn hóa công sở & xã hội Nhật Bản",
        lesson.culture_paragraphs or ["Nội dung văn hóa sẽ được biên soạn theo chủ đề bài."],
        lesson.culture_pic_code or f"H-{lesson.book_no}.{lesson.lesson_no}",
        lesson.culture_pic_desc or "Minh họa văn hóa xã hội hiện đại Nhật Bản",
    )

    # 9 じこひょうか
    s9 = N3_SECTION_SPECS[8]
    gb.section(doc, s9.number, s9.label_jp, s9.label_vn)
    gb.self_eval_table(doc, lesson.goals)


def build_n3_booklet_docx(
    book: N3BookData,
    out_path: Path,
    *,
    kanji_ceiling: int = N3_DEFAULT_KANJI_CEILING,
) -> Path:
    """Validate and build an N3 booklet DOCX through the IZUMI BOOK house engine."""
    errors = validate_n3_book(book, kanji_ceiling=kanji_ceiling)
    if errors:
        raise ValueError("N3 book validation failed:\n- " + "\n- ".join(errors))

    gb.reset_state()
    gb.set_book_title(book.title)
    doc = gb.setup_document()
    for idx, lesson in enumerate(book.lessons):
        if idx > 0:
            gb.page_break(doc)
        render_n3_lesson(doc, lesson)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    save_docx(doc, out_path)
    return out_path
