"""Regression tests for Style v2.1 spiral preview markers and 14 Google Gradient pedagogy icons."""
from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest
from docx.oxml.ns import qn
from PIL import Image

from izumi_book import builder as gb
from izumi_book import design
from izumi_book.icons import ICON_META, get_icon_bytes, list_icons, render_contact_sheet

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import validate_curriculum_map as vcm


def test_validate_preview_book_code() -> None:
    for valid in (100, 800, 1800, 2100):
        assert gb.validate_preview_book_code(valid) == valid
    for invalid in (0, -100, 150, 850, 2200, True, "800"):
        with pytest.raises(ValueError):
            gb.validate_preview_book_code(invalid)  # type: ignore[arg-type]


def test_preview_run_dashed_underline_and_superscript_after_ruby() -> None:
    doc = gb.setup_document()
    gb.STATE["lesson"] = 1
    gb.STATE["learned"] = set()
    gb.STATE["allowed"] = {"既知"}
    gb.STATE["fade"] = True
    gb.WARNINGS.clear()

    p = doc.add_paragraph(style="GT_Body")
    gb.preview_run(p, "影響{えいきょう}する", 1800)

    xml_children = list(p._p)
    # Expect: <w:r><w:ruby>...</w:ruby></w:r>, <w:r>する</w:r>, <w:r>1800</w:r>
    ruby_els = p._p.findall(qn("w:r"))
    assert len(ruby_els) >= 3

    ruby_el = ruby_els[0].find(qn("w:ruby"))
    assert ruby_el is not None
    # Dashed orange underline must be on rubyBase ONLY, NOT on rt (furigana).
    rt_u = ruby_el.find(qn("w:rt")).findall(f".//{qn('w:u')}")
    rb_u = ruby_el.find(qn("w:rubyBase")).findall(f".//{qn('w:u')}")
    assert rt_u == []
    assert len(rb_u) == 1
    assert rb_u[0].get(qn("w:val")) == "dash"
    assert rb_u[0].get(qn("w:color")) == design.PREVIEW_ORANGE

    # Plain trailing text also gets dashed orange underline.
    plain_u = ruby_els[1].find(qn("w:rPr")).find(qn("w:u"))
    assert plain_u is not None
    assert plain_u.get(qn("w:val")) == "dash"
    assert plain_u.get(qn("w:color")) == design.PREVIEW_ORANGE

    # Superscript book code sits AFTER <w:ruby> and plain text.
    sup_r = ruby_els[-1]
    assert sup_r.find(qn("w:t")).text == "1800"
    sup_rpr = sup_r.find(qn("w:rPr"))
    assert sup_rpr.find(qn("w:vertAlign")).get(qn("w:val")) == "superscript"
    assert sup_rpr.find(qn("w:color")).get(qn("w:val")) == design.PREVIEW_ORANGE_DARK
    assert len(xml_children) >= 3

    # Out-of-level vocab warning is suppressed when tagged via preview_run.
    assert gb.WARNINGS == []

    # Missing furigana warning still fires for untagged kanji inside preview_run.
    gb.preview_run(p, "影響する", 1800)
    assert any(" thiếu furigana" in w or "thiếu furigana" in w for w in gb.WARNINGS)


def test_pedagogy_icons_all_14_and_inline_run(tmp_path: Path) -> None:
    names = list_icons()
    assert len(names) == 14
    assert set(names) == set(ICON_META.keys())

    for name in names:
        raw = get_icon_bytes(name)
        assert raw.startswith(b"\x89PNG\r\n\x1a\n")
        im = Image.open(io.BytesIO(raw))
        assert im.size == (96, 96)
        assert im.mode == "RGBA"

    with pytest.raises(ValueError):
        get_icon_bytes("nonexistent_icon")

    doc = gb.setup_document()
    p = doc.add_paragraph(style="GT_Body")
    gb.icon_run(p, "listen", height_mm=4.0)
    gb.add_text(p, "Tập nghe")
    assert len(p._p.findall(f".//{qn('w:drawing')}")) == 1

    sheet = render_contact_sheet(tmp_path / "sheet.png")
    assert sheet.exists() and sheet.stat().st_size > 1000


def test_curriculum_validator_preview_book(tmp_path: Path) -> None:
    csv_ok = tmp_path / "ok.csv"
    csv_ok.write_text(
        "book,lesson_no,slot_type,kb_id,role,preview_book\n"
        "2,1,vocab,VOC-00100,preview,800\n"
        "2,1,grammar,GRM-00200,preview,1800\n"
        "2,1,vocab,VOC-00010,primary,\n",
        encoding="utf-8",
    )
    errs, warns = vcm.validate_allocation_csv(csv_ok)
    assert errs == []
    assert warns == []

    csv_bad = tmp_path / "bad.csv"
    csv_bad.write_text(
        "book,lesson_no,slot_type,kb_id,role,preview_book\n"
        "2,1,vocab,VOC-00101,preview,200\n"
        "2,1,vocab,VOC-00102,preview,850\n"
        "2,1,vocab,VOC-00103,preview,2200\n"
        "2,1,vocab,VOC-00104,primary,1000\n",
        encoding="utf-8",
    )
    errs, warns = vcm.validate_allocation_csv(csv_bad)
    assert len(errs) == 3
    assert any("must be greater than current book code" in e for e in errs)
    assert any("multiple of 100" in e for e in errs)
    assert len(warns) == 1
    assert "expected 'preview'" in warns[0]
