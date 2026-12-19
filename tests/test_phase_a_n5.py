"""Regression tests for Pha A (N5 Books 1-6) invariants.

Local-only booklet checks skip gracefully on public CI where gitignored
``booklets/`` files are absent.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import codify_docx

B02_DATA = REPO_ROOT / "booklets" / "b02" / "booklet2_data.json"
B06_DATA = REPO_ROOT / "booklets" / "b06" / "booklet6_data.json"
B06_BUILDER = REPO_ROOT / "booklets" / "b06" / "build_booklet6.py"


def test_book6_taught_kanji_contains_only_missing_n5_backfill() -> None:
    """Book 6 was cleaned from 42 mixed N4/N3/OUTSIDE kanji to the 4 missing OpenJLPT N5 kanji."""
    k6 = codify_docx.BOOK_TAUGHT_KANJI[6]
    assert k6 == "丈無誰貼"
    assert len(k6) <= 5


@pytest.mark.skipif(not B02_DATA.exists(), reason="local booklets/b02 not present on CI")
def test_book2_teaches_ru_form_before_masu_form() -> None:
    """Book 2 must teach dictionary form (る/辞書形) before ない and before ます."""
    blocks = json.loads(B02_DATA.read_text(encoding="utf-8"))
    texts = [str(b.get("text", "")) for b in blocks if b.get("type") == "p"]

    ru_idx = next(
        (i for i, t in enumerate(texts) if "Thể る（辞書形" in t),
        None,
    )
    nai_idx = next(
        (i for i, t in enumerate(texts) if "Thể ない\u3000Phủ định ngắn" in t),
        None,
    )
    masu_idx = next(
        (i for i, t in enumerate(texts) if "Thể ます và ません" in t),
        None,
    )

    assert ru_idx is not None, "Book 2 is missing dictionary form (る/辞書形) section"
    assert nai_idx is not None, "Book 2 is missing ない form section"
    assert masu_idx is not None, "Book 2 is missing ます form section"
    assert ru_idx < nai_idx < masu_idx, (
        f"Expected ru ({ru_idx}) < nai ({nai_idx}) < masu ({masu_idx})"
    )

    assert not any("Thể ます là dạng lịch sự của thể ない" in t for t in texts), (
        "Misleading note comparing ます directly to ない must be fixed"
    )


@pytest.mark.skipif(
    not (B06_DATA.exists() and B06_BUILDER.exists()),
    reason="local booklets/b06 not present on CI",
)
def test_book6_is_labeled_n5_and_teaches_no_old_n4_kanji_line() -> None:
    builder_txt = B06_BUILDER.read_text(encoding="utf-8")
    assert "Cuốn 6 (N5)" in builder_txt
    assert "Cuốn 6 (N4)" not in builder_txt

    blocks = json.loads(B06_DATA.read_text(encoding="utf-8"))
    intro_lines = [
        str(b.get("text", ""))
        for b in blocks
        if b.get("type") == "p" and "Bài này dạy" in str(b.get("text", ""))
    ]
    assert len(intro_lines) == 1
    for ch in "特別有便利":
        assert ch in intro_lines[0]
