# -*- coding: utf-8 -*-
import json
import sys
import zipfile
from pathlib import Path

import pytest
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Cm

from izumi_book import builder as gb
from izumi_book import kanji as gk
from izumi_book.compose import classify_table, compose_booklet, content_fingerprint, split_tails, split_title
from izumi_book.postprocess import save_docx
from izumi_book.qc import audit_docx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import codify_docx  # noqa: E402

RED, BLUE, LIGHT, PH = "C8102E", "1F5FAD", "E3EEF9", "F4F8FC"


def p(text, style="GT_TableText"):
    return {"style": style, "text": text}


def cell(*paras, fill=None):
    return {"fill": fill, "span": 1, "paras": [x if isinstance(x, dict) else p(x) for x in paras]}


def table(*rows):
    return {"type": "table", "rows": [list(r) for r in rows]}


def block(text, style):
    return {"type": "p", "style": style, "text": text, "sect_break": False}


def lesson(n):
    return [
        table([cell(f"第{n}課", fill=RED), cell(f"B À I   {n}", fill=BLUE)]),
        block(f"あたらしい　ともだち　Bạn mới {n}", "GT_LessonTitle"),
        block("1 かいわ　Hội thoại", "GT_Section"),
        block("1\tミン：\tはじめまして。", "GT_Dialogue"),
        block("2 ことば　Từ vựng", "GT_Section"),
        table([cell("Nhóm", fill=LIGHT), cell("ことば", fill=LIGHT), cell("Nghĩa", fill=LIGHT), cell("＊", fill=LIGHT)],
              [cell("Danh từ"), cell("学生{がくせい}"), cell("sinh viên"), cell("＊")]),
        table([cell("N は N です。", fill=LIGHT)]),
        table([cell("本", fill=LIGHT), cell("BẢN (sách)", "Âm On: ホン"), *[cell("") for _ in range(6)]]),
        table([cell("Từ", fill=LIGHT), cell("Cách đọc", fill=LIGHT), cell("Nghĩa", fill=LIGHT)],
              [cell("本{ほん}"), cell("ほん"), cell("sách")]),
    ]


BLOCKS = [
    block("目次{もくじ}　Mục lục", "GT_LessonTitle"),
    table([cell("第1課"), cell("あたらしい　ともだち"), cell("Bạn mới")],
          [cell("第2課"), cell("あたらしい　ともだち"), cell("Bạn mới")]),
    *lesson(1), *lesson(2),
    block("付録{ふろく}　Phụ lục", "GT_LessonTitle"),
]


@pytest.fixture
def booklet(tmp_path):
    data = tmp_path / "data.json"
    data.write_text(json.dumps(BLOCKS, ensure_ascii=False), encoding="utf-8")
    return compose_booklet(data, tmp_path / "out" / "b.docx", book_title="IZUMI BOOK　Cuốn 0", learned_kanji="第課付録目次本")


def test_every_kanji_card_cell_has_a_paragraph(tmp_path):
    gb.reset_state()
    doc = gb.setup_document()
    gk.kanji_entry(doc, "日", "NHẬT", "ニチ", "ひ", [])
    for tc in doc.element.body.iter(qn("w:tc")):
        assert tc[-1].tag == qn("w:p")


def test_compose_passes_structure_qc_and_keeps_every_word(booklet):
    report = audit_docx(booklet)
    assert report.passed, (report.errors, report.warnings)
    assert report.stats["section_headings"] == 4
    assert report.stats["lesson_banners"] == 2
    assert report.stats["touching_tables"] == report.stats["stray_empty_paragraphs"] == 0
    assert content_fingerprint(codify_docx.extract_docx_blocks(booklet)) == content_fingerprint(BLOCKS)


def test_lesson_tabs_follow_the_banner_not_the_titles(booklet):
    doc = Document(str(booklet))
    tabs = []
    for sec in doc.sections:
        names = [e.get("name") for e in sec.header._element.iter() if e.tag.endswith("}docPr")]
        tabs.append(names[0] if names else None)
    assert tabs == [None, "ThumbTab 1", "ThumbTab 2", None]


def test_codify_resolves_style_ids_rewritten_by_word(booklet, tmp_path):
    """Word saves GT_Section as w:styleId="GTSection"; the hierarchy must survive that."""
    word_like = tmp_path / "word.docx"
    with zipfile.ZipFile(booklet) as zin, zipfile.ZipFile(word_like, "w") as zout:
        for item in zin.namelist():
            data = zin.read(item)
            if item in ("word/document.xml", "word/styles.xml"):
                xml = data.decode("utf-8")
                for name in gb.STYLE_SPECS:
                    for attr in ("w:styleId", "w:pStyle w:val"):
                        xml = xml.replace(f'{attr}="{name}"', f'{attr}="{name.replace("_", "")}"')
                data = xml.encode("utf-8")
            zout.writestr(item, data)
    styles = [b["style"] for b in codify_docx.extract_docx_blocks(word_like) if b["type"] == "p"]
    assert styles.count("GT_Section") == 4
    assert styles.count("GT_LessonTitle") == 4


def test_layout_pass_normalizes_spacing_and_indents(tmp_path):
    gb.reset_state()
    doc = gb.setup_document()
    gb.start_section(doc, "IZUMI BOOK", lesson_no=1, first=True)
    gb.grid_table(doc, ["A", "B"], [["a", "b"]] * 8, [8, 8.7])
    doc.add_paragraph(style="GT_Body")
    doc.add_paragraph(style="GT_Body")
    doc.add_table(rows=1, cols=1).cell(0, 0).text = "x"
    off_page = gb.para(doc, "GT_Dialogue", "ミン")
    off_page.paragraph_format.left_indent = Cm(0.6)  # style hangs 3 cm: starts 2.4 cm left of the margin
    out = save_docx(doc, tmp_path / "x.docx")

    body = Document(str(out)).element.body
    tags = [el.tag for el in body]
    assert not any(a == b == qn("w:tbl") for a, b in zip(tags, tags[1:]))
    first = body.find(qn("w:tbl"))
    assert first.find(qn("w:tr")).find(f"{qn('w:trPr')}/{qn('w:tblHeader')}") is not None
    ind = [p_ for p_ in body.findall(qn("w:p")) if "ミン" in "".join(t.text for t in p_.iter(qn("w:t")))][0] \
        .find(f"{qn('w:pPr')}/{qn('w:ind')}")
    assert int(ind.get(qn("w:hanging"))) <= int(ind.get(qn("w:left")))


def test_qc_rejects_unopenable_and_flat_documents(tmp_path):
    gb.reset_state()
    doc = gb.setup_document()
    gb.start_section(doc, "IZUMI BOOK", lesson_no=1, first=True)
    gb.lesson_banner(doc, 1, "はじめまして", "Xin chào", [])
    doc.add_table(rows=1, cols=1)
    gb._clear(doc.tables[-1].cell(0, 0))
    raw = tmp_path / "raw.docx"
    doc.save(str(raw))  # bypasses the layout pass on purpose
    errors = " ".join(audit_docx(raw).errors)
    assert "corrupted" in errors
    assert "Flat hierarchy" in errors


def test_component_recognition_and_text_helpers():
    assert classify_table(table([cell("♪ Audio"), cell("[QR 1]", fill=PH)])) == "audio"
    assert classify_table(table([cell("Onsen"), cell("[HÌNH 1-03]", fill=PH)])) == "culture"
    assert classify_table(table([cell("Ghi chú về cách nói")])) == "note"
    assert split_title("こんどの　しゅうまつ　Cuối tuần　này") == ("こんどの　しゅうまつ", "Cuối tuần　này")
    assert split_tails("A. Nghe. ① Cơ bản ♪ 1-04") == ("A. Nghe.", ["① Cơ bản", "♪ 1-04"])
