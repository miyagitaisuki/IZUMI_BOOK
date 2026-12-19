"""Unit tests for the canonical 4 IMEJI University main characters & illustration standard."""
from __future__ import annotations

import sys
from pathlib import Path

import docx
import pytest

from izumi_book import (
    ALLOW_CHIBI_ILLUSTRATIONS,
    ILLUSTRATION_STYLE,
    IMEJI_UNIVERSITY_NAME,
    MAIN_CHARACTERS,
    STUDIO_HOSTS,
    BookConfig,
    get_main_character,
    is_main_character,
)
from izumi_book.postprocess import save_docx
from izumi_book.qc import audit_docx

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "examples" / "sample_lesson"
if str(SAMPLE_DIR) not in sys.path:
    sys.path.insert(0, str(SAMPLE_DIR))

from build_sample_lesson import build_sample
from sample_lesson_data import LESSON_CONTRACT


def test_canonical_four_imeji_university_characters():
    assert len(MAIN_CHARACTERS) == 4
    assert [c.display_name_vn for c in MAIN_CHARACTERS] == ["Izumi", "Hana", "Fumi", "Nagi"]
    assert list(STUDIO_HOSTS) == ["Izumi", "Hana", "Fumi", "Nagi"]

    by_key = {c.key: c for c in MAIN_CHARACTERS}
    assert all(c.institution == IMEJI_UNIVERSITY_NAME for c in MAIN_CHARACTERS)
    assert all(c.has_lora and c.in_front_matter for c in MAIN_CHARACTERS)

    assert by_key["izumi"].aivis_voice == "まい"
    assert "ngữ pháp" in by_key["izumi"].specialty_vn.casefold()
    assert by_key["hana"].aivis_voice == "花音"
    assert "năm 1" in by_key["hana"].role_vn.casefold()
    assert by_key["fumi"].aivis_voice == "fumifumi"
    assert "trầm tính" in by_key["fumi"].personality_vn.casefold()
    assert "trầm cảm" not in by_key["fumi"].personality_vn.casefold()
    assert by_key["nagi"].aivis_voice == "Nagi"
    assert "giao tiếp" in by_key["nagi"].specialty_vn.casefold()


def test_character_lookup_and_supporting_characters():
    assert get_main_character("Izumi") == get_main_character("いずみ先生")
    assert get_main_character("はな") == get_main_character("花音")
    assert get_main_character("fumifumi") == get_main_character("NV-03")
    assert get_main_character("なぎ") == get_main_character("Nagi")

    assert is_main_character("Izumi") is True
    assert is_main_character("Nagi") is True
    # Supporting characters are allowed in lessons but are NOT main characters
    assert get_main_character("ミン") is None
    assert is_main_character("ゆい") is False
    assert is_main_character("たなか") is False
    assert is_main_character("") is False


def test_book_config_defaults_and_realistic_non_chibi_guard():
    cfg = BookConfig()
    assert cfg.font_vn == "Inter 18pt"
    assert cfg.font_jp == "UD Digi Kyokasho NP"
    assert cfg.illustration_style == ILLUSTRATION_STYLE == "realistic"
    assert cfg.allow_chibi_illustrations is ALLOW_CHIBI_ILLUSTRATIONS is False

    with pytest.raises(ValueError, match="realistic"):
        BookConfig(illustration_style="chibi")
    with pytest.raises(ValueError, match="realistic"):
        BookConfig(allow_chibi_illustrations=True)


def test_qc_flags_bracket_antipattern_for_imeji_cast(tmp_path):
    doc = docx.Document()
    doc.add_paragraph("【いずみ】はじめまして。")
    doc.add_paragraph("【はな】よろしくおねがいします。")
    doc.add_paragraph("【ふみ】こんにちは。")
    doc.add_paragraph("【なぎ】がんばりましょう。")
    out = tmp_path / "bad_brackets.docx"
    save_docx(doc, out)

    report = audit_docx(out, require_brand=None)
    assert not report.passed
    assert any("【いずみ】" in w for w in report.warnings)
    assert any("【はな】" in w for w in report.warnings)
    assert any("【ふみ】" in w for w in report.warnings)
    assert any("【なぎ】" in w for w in report.warnings)


def test_sample_lesson_uses_imeji_cast_and_front_matter(tmp_path):
    assert [c["studio_host_bridge"] for c in LESSON_CONTRACT["characters"]] == [
        "Izumi", "Hana", "Fumi", "Nagi",
    ]
    out = tmp_path / "imeji_sample.docx"
    _, warnings = build_sample(out)
    assert warnings == []
    report = audit_docx(out, builder_warnings=warnings, require_brand="IZUMI BOOK")
    assert report.passed, f"Errors: {report.errors} | Warnings: {report.warnings}"

    d = docx.Document(str(out))
    full_text = "\n".join(p.text for p in d.paragraphs) + "\n" + "\n".join(
        cell.text for tbl in d.tables for row in tbl.rows for cell in row.cells
    )
    for name in ("Izumi", "Hana", "Fumi", "Nagi", "Đại học IMEJI"):
        assert name in full_text
    assert "người thật" in full_text
