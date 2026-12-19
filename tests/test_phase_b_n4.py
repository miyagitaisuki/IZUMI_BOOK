"""Regression tests for Pha B (N4 Books 7-12) foundation and invariants.

Local-only booklet checks skip gracefully on public CI where gitignored
``booklets/`` files are absent.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import build_kb
import codify_docx

B07_DATA = REPO_ROOT / "booklets" / "b07" / "booklet7_data.json"
B07_BUILDER = REPO_ROOT / "booklets" / "b07" / "build_booklet7.py"
B08_DATA = REPO_ROOT / "booklets" / "b08" / "booklet8_data.json"
B08_BUILDER = REPO_ROOT / "booklets" / "b08" / "build_booklet8.py"
B09_DATA = REPO_ROOT / "booklets" / "b09" / "booklet9_data.json"
B09_BUILDER = REPO_ROOT / "booklets" / "b09" / "build_booklet9.py"
B10_DATA = REPO_ROOT / "booklets" / "b10" / "booklet10_data.json"
B10_BUILDER = REPO_ROOT / "booklets" / "b10" / "build_booklet10.py"
B11_DATA = REPO_ROOT / "booklets" / "b11" / "booklet11_data.json"
B11_BUILDER = REPO_ROOT / "booklets" / "b11" / "build_booklet11.py"
B12_DATA = REPO_ROOT / "booklets" / "b12" / "booklet12_data.json"
B12_BUILDER = REPO_ROOT / "booklets" / "b12" / "build_booklet12.py"


def _make_sample_kb_items() -> tuple[list[dict], list[dict], list[dict]]:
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
            "vi_status": "draft",
        },
        {
            "kb_id": "KNJ-0101",
            "key": "旅",
            "character": "旅",
            "level": "N4",
            "onyomi": ["リョ"],
            "kunyomi": ["たび"],
            "grade": 3,
            "strokes": 10,
            "freq": 200,
            "vi_status": "draft",
        },
    ]
    grammar = [
        {
            "kb_id": f"GRM-{i:04d}",
            "pattern": f"〜パターン{i}",
            "romaji": f"pataan{i}",
            "level": "N4",
        }
        for i in range(1, 50)
    ]
    vocab = [
        {
            "kb_id": "VOC-00001",
            "word": "旅行",
            "reading": "りょこう",
            "level": "N4",
        },
        {
            "kb_id": "VOC-00002",
            "word": "日本",
            "reading": "にほん",
            "level": "N4",
        },
    ]
    return kanji, vocab, grammar


def test_allocate_n4_respects_book_range_and_ceilings() -> None:
    kanji, vocab, grammar = _make_sample_kb_items()
    rows = build_kb.allocate_n4(kanji, vocab, grammar)

    assert rows
    books = {r["book"] for r in rows}
    assert books <= set(range(7, 13))
    assert all(1 <= r["lesson_no"] <= 8 for r in rows)

    k_rows = [r for r in rows if r["slot_type"] == "kanji"]
    assert {r["display"] for r in k_rows} == {"会", "旅"}
    # 会 appears in legacy BOOK_TAUGHT_KANJI[4]
    kai_row = next(r for r in k_rows if r["display"] == "会")
    assert "legacy_b1_b6" in kai_row["note"]

    k_per_lesson = Counter((r["book"], r["lesson_no"]) for r in k_rows)
    assert all(c <= 5 for c in k_per_lesson.values())

    g_rows = [r for r in rows if r["slot_type"] == "grammar"]
    assert len(g_rows) == 49
    g_per_lesson = Counter((r["book"], r["lesson_no"]) for r in g_rows)
    assert all(c <= 4 for c in g_per_lesson.values())

    v_rows = [r for r in rows if r["slot_type"] == "vocab"]
    assert len(v_rows) == 2
    # 日 is N5 prior kanji, 本 is unlearned => needs_furigana:本
    nihon_row = next(r for r in v_rows if r["display"] == "日本")
    assert nihon_row["note"] == "needs_furigana:本"


@pytest.mark.skipif(
    not (B07_DATA.exists() and B07_BUILDER.exists()),
    reason="local booklets/b07 not present on CI",
)
def test_book7_codified_locally_and_labeled_n4() -> None:
    blocks = json.loads(B07_DATA.read_text(encoding="utf-8"))
    assert len(blocks) > 0
    builder_txt = B07_BUILDER.read_text(encoding="utf-8")
    assert "N4" in builder_txt


@pytest.mark.skipif(
    not (B08_DATA.exists() and B08_BUILDER.exists()),
    reason="local booklets/b08 not present on CI",
)
def test_book8_codified_locally_and_labeled_n4() -> None:
    blocks = json.loads(B08_DATA.read_text(encoding="utf-8"))
    assert len(blocks) > 0
    builder_txt = B08_BUILDER.read_text(encoding="utf-8")
    assert "N4" in builder_txt
    assert "compose_booklet" in builder_txt

    # Ensure intro, appendix, and all 8 lesson headers consistently use #111-150
    all_p_text = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "p")
    assert "#111–150" in all_p_text
    for expected in (
        "#111–115",
        "#116–120",
        "#121–125",
        "#126–130",
        "#131–135",
        "#136–140",
        "#141–145",
        "#146–150",
    ):
        assert expected in all_p_text, f"missing {expected} in b08"
    assert "#71–75" not in all_p_text
    assert "#106–110" not in all_p_text

    # Character roster table portrait slots explicitly marked (canonical 4 IMEJI main characters)
    raw = json.dumps(blocks, ensure_ascii=False)
    for i in range(1, 5):
        assert f"[HÌNH NV-{i:02d}]" in raw
    for legacy in ("ゆい", "高山", "マキ", "さくら大学"):
        assert legacy not in raw, f"legacy cast {legacy} still in b08"
    # 民/眠 on-yomi "ミン" is legitimate; no other ミン (legacy cast name) may remain
    assert raw.count("ミン") == raw.count("Âm On: ミン")


@pytest.mark.skipif(
    not (B09_DATA.exists() and B09_BUILDER.exists()),
    reason="local booklets/b09 not present on CI",
)
def test_book9_refactored_to_compose_booklet_and_clean_branding() -> None:
    blocks = json.loads(B09_DATA.read_text(encoding="utf-8"))
    assert len(blocks) > 0
    builder_txt = B09_BUILDER.read_text(encoding="utf-8")
    assert "compose_booklet" in builder_txt
    assert "N4" in builder_txt
    assert "(N5)" not in builder_txt
    raw = json.dumps(blocks, ensure_ascii=False)
    assert "言当計画" not in raw
    assert "gentoukeikaku" not in raw.lower()
    assert "#151–190" in raw

    # Character roster table portrait slots explicitly marked (canonical 4 IMEJI main characters)
    for i in range(1, 5):
        assert f"[HÌNH NV-{i:02d}]" in raw
    for legacy in ("ミン", "ゆい", "高山", "マキ", "さくら大学"):
        assert legacy not in raw, f"legacy cast {legacy} still in b09"


@pytest.mark.skipif(
    not (B10_DATA.exists() and B10_BUILDER.exists()),
    reason="local booklets/b10 not present on CI",
)
def test_book10_refactored_to_compose_booklet_and_clean_branding() -> None:
    blocks = json.loads(B10_DATA.read_text(encoding="utf-8"))
    assert len(blocks) > 0
    builder_txt = B10_BUILDER.read_text(encoding="utf-8")
    assert "compose_booklet" in builder_txt
    assert "N4" in builder_txt
    raw = json.dumps(blocks, ensure_ascii=False)
    assert "言当計画" not in raw
    assert "gentoukeikaku" not in raw.lower()
    assert "#191–200" in raw

    # Character roster table portrait slots explicitly marked
    for i in range(1, 5):
        assert f"[HÌNH NV-{i:02d}]" in raw


def test_book_taught_kanji_7_to_12_populated_and_deduped() -> None:
    expected_counts = {7: 40, 8: 40, 9: 40, 10: 10, 11: 0, 12: 40}
    for book_num, count in expected_counts.items():
        chars = codify_docx.BOOK_TAUGHT_KANJI[book_num]
        assert len(chars) == count, f"B{book_num:02d} count mismatch"
        assert len(set(chars)) == count, f"B{book_num:02d} contains duplicate kanji"
    # Cumulative learned_kanji string grows monotonically and stays unique
    prev = 0
    for book_num in range(1, 13):
        learned = codify_docx._learned_kanji_for_book(book_num)
        assert len(learned) == len(set(learned))
        assert len(learned) >= prev
        prev = len(learned)
    assert prev >= 380


@pytest.mark.skipif(
    not (B11_DATA.exists() and B11_BUILDER.exists()),
    reason="local booklets/b11 not present on CI",
)
def test_book11_refactored_to_compose_booklet_and_clean_branding() -> None:
    blocks = json.loads(B11_DATA.read_text(encoding="utf-8"))
    assert len(blocks) > 0
    builder_txt = B11_BUILDER.read_text(encoding="utf-8")
    assert "compose_booklet" in builder_txt
    assert "N4" in builder_txt
    raw = json.dumps(blocks, ensure_ascii=False)
    assert "言当計画" not in raw
    assert "gentoukeikaku" not in raw.lower()


@pytest.mark.skipif(
    not (B12_DATA.exists() and B12_BUILDER.exists()),
    reason="local booklets/b12 not present on CI",
)
def test_book12_refactored_to_compose_booklet_and_clean_branding() -> None:
    blocks = json.loads(B12_DATA.read_text(encoding="utf-8"))
    assert len(blocks) > 0
    builder_txt = B12_BUILDER.read_text(encoding="utf-8")
    assert "compose_booklet" in builder_txt
    assert "N4" in builder_txt
    raw = json.dumps(blocks, ensure_ascii=False)
    assert "言当計画" not in raw
    assert "gentoukeikaku" not in raw.lower()

    # Character roster table portrait slots explicitly marked (canonical 4 IMEJI main characters)
    for i in range(1, 5):
        assert f"[HÌNH NV-{i:02d}]" in raw
    for legacy in ("ゆい", "高山", "マキ", "さくら大学"):
        assert legacy not in raw, f"legacy cast {legacy} still in b12"
    # 眠 on-yomi "ミン" is legitimate; no other ミン (legacy cast name) may remain
    assert raw.count("ミン") == raw.count("Âm On: ミン")
