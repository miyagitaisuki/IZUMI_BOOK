"""Adapter: N3 booklet data (`N3BookData` / `N3LessonData`) -> lesson_contract v1.

ISS-B13-006: every b13 lesson can be exported as a schema-valid
`lesson_contract.v1` (N3 extension + `kb_refs`) so the Rust core can run
``izumi-book-rs bake -> compile-ir -> publish -> qc`` on real booklet data.

The adapter is the single Python-side bridge; it never mutates the source
lesson and validates every contract with :func:`izumi_book.contracts.validate_lesson_contract`.
"""

from __future__ import annotations

import re
from typing import Any

from .contracts import validate_lesson_contract
from .n3_builder import N3BookData, N3LessonData

RUBY_STRIP_RE = re.compile(r"\{[^}]*\}")

# Fixed cast used across the N3 booklets (IDs match the canonical N3 sample contract).
CHARACTER_CAST: dict[str, dict[str, str]] = {
    "いずみ先生": {
        "id": "NV-01",
        "voice_profile": "Nữ, điềm đạm, chậm rãi (AivisSpeech)",
        "studio_host_bridge": "Izumi",
    },
    "はな": {
        "id": "NV-02",
        "voice_profile": "Nữ trẻ, hiền hậu, dễ thương (AivisSpeech)",
        "studio_host_bridge": "Hana",
    },
    "ふみ": {
        "id": "NV-03",
        "voice_profile": "Nam, trầm tính, chu đáo (AivisSpeech)",
        "studio_host_bridge": "Fumi",
    },
    "なぎ先生": {
        "id": "NV-04",
        "voice_profile": "Nữ, lạc quan, yêu đời (AivisSpeech)",
        "studio_host_bridge": "Nagi",
    },
}


def strip_ruby(text: str) -> str:
    """Remove `base{ruby}` markup, keeping the printed base text."""
    return RUBY_STRIP_RE.sub("", text)


def _characters(lesson: N3LessonData) -> list[dict[str, str]]:
    seen: list[str] = []
    for speaker, _text in lesson.dialogue_lines:
        if speaker not in seen:
            seen.append(speaker)
    if not seen:
        raise ValueError(
            f"lesson {lesson.book_no}.{lesson.lesson_no}: dialogue_lines is required to derive characters"
        )
    out: list[dict[str, str]] = []
    for speaker in seen:
        profile = CHARACTER_CAST.get(speaker)
        if profile is None:
            raise ValueError(
                f"lesson {lesson.book_no}.{lesson.lesson_no}: unknown speaker {speaker!r} "
                f"(known cast: {', '.join(CHARACTER_CAST)})"
            )
        out.append({"id": profile["id"], "name": speaker, **{k: v for k, v in profile.items() if k != "id"}})
    return out


def _scene_id(book: N3BookData, lesson: N3LessonData) -> str:
    return lesson.audio_code.strip() or f"{book.book_no:02d}-{lesson.lesson_no:02d}"


def _exercises(lesson: N3LessonData) -> list[dict[str, Any]]:
    exercises: list[dict[str, Any]] = []
    if lesson.star_drills:
        items: list[dict[str, Any]] = []
        for index, drill in enumerate(lesson.star_drills):
            item: dict[str, Any] = {"question": drill}
            if index < len(lesson.star_answers):
                label, sentence = lesson.star_answers[index]
                item["answer"] = f"{label} {sentence}"
                item["answer_lines"] = 1
            items.append(item)
        exercises.append(
            {
                "section": 5,
                "code": "A",
                "group": "★ Star drill",
                "level": 1,
                "prompt": "Chọn thứ tự đúng cho các ô trống.",
                "items": items,
            }
        )
    if lesson.passage_drills:
        items = []
        for index, drill in enumerate(lesson.passage_drills):
            item = {"question": drill}
            if index < len(lesson.passage_answers):
                answers = lesson.passage_answers[index]
                rendered = "　".join(f"（{i}）{text}" for i, text in enumerate(answers, start=1))
                item["answer"] = rendered
                item["answer_lines"] = 1
            items.append(item)
        exercises.append(
            {
                "section": 5,
                "code": "B",
                "group": "Ngữ pháp đoạn văn",
                "level": 2,
                "prompt": "Chọn đáp án đúng để điền vào chỗ trống.",
                "items": items,
            }
        )
    if not exercises:
        exercises.append(
            {
                "section": 5,
                "level": 1,
                "prompt": "Luyện tập theo nội dung bài.",
                "open_answer": True,
            }
        )
    return exercises


def _n3_payload(lesson: N3LessonData) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if lesson.context_text:
        payload["context_text"] = list(lesson.context_text)
    if lesson.onomatopoeia:
        payload["onomatopoeia"] = [[word, meaning] for word, meaning in lesson.onomatopoeia]
    if lesson.contrast_rows:
        payload["contrast_rows"] = [
            {
                "pattern_pair": row.pattern_pair,
                "correct_example": row.correct_example,
                "wrong_example": row.wrong_example,
                "explanation": row.explanation_vi,
            }
            for row in lesson.contrast_rows
        ]
    if lesson.star_drills:
        payload["star_drills"] = list(lesson.star_drills)
    if lesson.passage_drills:
        payload["passage_drills"] = list(lesson.passage_drills)
    if lesson.homophones:
        payload["homophones"] = [[word, reading, meaning] for word, reading, meaning in lesson.homophones]
    if lesson.reading_strategy:
        payload["reading_strategy"] = list(lesson.reading_strategy)
    if lesson.info_search_prompt:
        payload["info_search_prompt"] = lesson.info_search_prompt
    if lesson.discussion_prompts:
        payload["discussion_prompts"] = list(lesson.discussion_prompts)
    return payload


def lesson_to_contract(book: N3BookData, lesson: N3LessonData) -> dict[str, Any]:
    """Convert one N3 lesson into a validated `lesson_contract.v1` dict."""
    if lesson.book_no != book.book_no:
        raise ValueError(
            f"lesson book_no {lesson.book_no} does not match book.book_no {book.book_no}"
        )
    scene_id = _scene_id(book, lesson)
    illustration_code = lesson.culture_pic_code.strip() or scene_id
    illustration_desc = (
        lesson.culture_pic_desc.strip()
        or lesson.culture_title.strip()
        or strip_ruby(lesson.title_jp)
    )
    illustration_cues = [
        {
            "code": illustration_code,
            "description": illustration_desc,
            "placement": "culture",
            "language": "ja",
        }
    ]

    contract: dict[str, Any] = {
        "schema_version": "1.0.0",
        "brand": "IZUMI BOOK",
        "booklet_no": book.book_no,
        "lesson_no": lesson.lesson_no,
        "jlpt_level": "N3",
        "title_jp": lesson.title_jp,
        "title_vn": lesson.title_vn,
        "can_do_goals": list(lesson.goals),
        "characters": _characters(lesson),
        "dialogues": [
            {
                "scene_id": scene_id,
                "title": f"Bài {lesson.lesson_no}: {lesson.title_vn}",
                "audio_track": scene_id,
                "lines": [
                    {"speaker": speaker, "text_ruby": text}
                    for speaker, text in lesson.dialogue_lines
                ],
            }
        ],
        "vocabulary": [
            {
                "group": item.group,
                "word_ruby": item.word,
                "meaning": item.meaning_vi,
                "note": item.collocation,
            }
            for item in lesson.vocab_items
        ],
        "grammar_points": [
            {
                "title": f"{index}.　{point.pattern}",
                "pattern": point.pattern,
                "register": point.register,
                "explanation": point.meaning_vi,
                "examples": [jp for jp, _vi in point.examples],
                **({"notes": [point.note]} if point.note else {}),
            }
            for index, point in enumerate(lesson.grammar_points, start=1)
        ],
        "kanji": [
            {
                "char": card.char,
                "meaning": card.meaning_vi,
                "on": "・".join(card.onyomi),
                "kun": "、".join(card.kunyomi),
                "compounds": [[word, reading, vi] for word, reading, vi in card.words],
            }
            for card in lesson.kanji_cards
        ],
        "reading": {
            "title": "読解{どっかい}・" + lesson.title_vn,
            "passage_ruby": "\n".join(lesson.passage_drills)
            if lesson.passage_drills
            else "\n".join(lesson.context_text) or lesson.title_jp,
            "questions": list(lesson.reading_strategy)
            or ([lesson.info_search_prompt] if lesson.info_search_prompt else [lesson.title_vn]),
        },
        "exercises": _exercises(lesson),
        "audio_manifest": {
            "engine": book.audio_engine,
            "tracks": [{"track_id": scene_id, "title": f"Bài {lesson.lesson_no}"}],
        },
        "illustration_cues": illustration_cues,
        "qbank_scope": {
            "vocab_items": [strip_ruby(item.word) for item in lesson.vocab_items],
            "grammar_points": [point.pattern for point in lesson.grammar_points],
            "kanji_list": [card.char for card in lesson.kanji_cards],
        },
        "n3": _n3_payload(lesson),
    }

    contrast_notes = [
        f"{row.pattern_pair}: ◯ {row.correct_example} × {row.wrong_example} — {row.explanation_vi}"
        for row in lesson.contrast_rows
    ]
    if contrast_notes:
        contract["expression_notes"] = contrast_notes

    culture_paragraphs = [p for p in lesson.culture_paragraphs if p.strip()]
    if lesson.culture_title.strip() or culture_paragraphs:
        blocks: list[dict[str, Any]] = [{"type": "paragraph", "text": p} for p in culture_paragraphs]
        blocks.append({"type": "illustration", "code": illustration_code})
        contract["culture_note"] = {
            "title": lesson.culture_title.strip() or strip_ruby(lesson.title_jp),
            "blocks": blocks,
        }

    if lesson.kb_refs:
        contract["kb_refs"] = [
            {"slot_type": ref["slot_type"], "kb_id": ref["kb_id"]} for ref in lesson.kb_refs
        ]

    validate_lesson_contract(contract)
    return contract


def book_to_contracts(book: N3BookData) -> list[dict[str, Any]]:
    """Export every lesson of an N3 book as a validated `lesson_contract.v1` dict."""
    return [lesson_to_contract(book, lesson) for lesson in book.lessons]


# Backwards-friendly alias used in docs/contracts.
def adapt_book(book: N3BookData) -> list[dict[str, Any]]:
    """Alias of :func:`book_to_contracts`."""
    return book_to_contracts(book)


__all__ = [
    "CHARACTER_CAST",
    "RUBY_STRIP_RE",
    "adapt_book",
    "book_to_contracts",
    "lesson_to_contract",
    "strip_ruby",
]
