"""Kanji card and vocabulary box helpers for IZUMI BOOK (Style v2 zero-crop 1:1 grid)."""
from __future__ import annotations

import io
import re

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from .builder import (
    GREY,
    HAIRLINE,
    WARNINGS,
    _clear,
    _make_kanji_trace_png,
    cell_borders,
    cell_margins,
    gap,
    grid_table,
    para,
    placeholder,
    set_col_widths,
    shade,
    table_no_borders,
)
from .design import (
    COLUMNS_KANJI_CARD,
    COLUMNS_KANJI_WORDS,
    GREEN_ACCENT,
    GREEN_DARK,
    GREEN_WASH,
    KANJI_BOX_CM,
    KANJI_ROW_CM,
)

KANJI_PER_LESSON = 5
WRITE_BOXES = 6
WRITE_BOX_H = KANJI_BOX_CM
KANJI_CELL_PT = 34

_VN_OR_SPACE_RE = re.compile(r"[a-zA-ZÀ-ỹ\s]")


def _validate_kanji_tuples(rows, context: str) -> None:
    for item in rows:
        if not isinstance(item, (tuple, list)) or len(item) != 3:
            WARNINGS.append(f"{context}: mỗi mục phải là tuple 3 phần tử (từ, cách đọc, nghĩa), nhận: {item!r}")
            continue
        word, reading, _meaning = item
        if _VN_OR_SPACE_RE.search(str(reading)):
            WARNINGS.append(
                f"{context}: phần tử thứ 2 (cách đọc) chứa ký tự Latin/khoảng trắng (có thể nhầm nghĩa tiếng Việt): {reading!r} cho từ {word!r}"
            )


def kanji_intro(doc):
    para(
        doc,
        "GT_Note",
        "Mỗi chữ Hán gồm chữ mẫu, nghĩa Hán-Việt/tiếng Việt, âm On (Katakana), âm Kun (Hiragana), ô luyện viết và bảng từ ghép tiêu biểu.",
        color=GREY,
    )


def _valign_center(cell) -> None:
    va = OxmlElement("w:vAlign")
    va.set(qn("w:val"), "center")
    cell._tc.get_or_add_tcPr().append(va)


def kanji_entry(doc, kanji, meaning, on, kun, compounds, pic_code=None, pic_desc=None):
    if len(kanji) != 1:
        raise ValueError(f"kanji_entry cần đúng 1 chữ, nhận: {kanji!r}")
    if compounds:
        _validate_kanji_tuples(compounds, f"kanji_entry({kanji})")
    widths = list(COLUMNS_KANJI_CARD)
    t = doc.add_table(rows=1, cols=len(widths))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, widths)

    a, b, c = t.cell(0, 0), t.cell(0, 1), t.cell(0, 2)
    for cell in (a, b, c):
        _clear(cell)
        _valign_center(cell)

    # Col 0: Sample Kanji (34pt inside 1.78cm row -> zero cropping)
    shade(a, GREEN_WASH)
    cell_borders(a, top=(6, HAIRLINE), bottom=(6, HAIRLINE), left=(24, GREEN_ACCENT))
    cell_margins(a, 20, 20, 40, 40)
    pk = para(a, "GT_TableText", kanji, size=KANJI_CELL_PT, bold=True, color=GREEN_DARK, check=False)
    pk.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pk.paragraph_format.space_before = Pt(0)
    pk.paragraph_format.space_after = Pt(0)
    pk.paragraph_format.line_spacing = 1.0

    # Col 1: Meaning + On/Kun readings
    cell_borders(b, top=(6, HAIRLINE), bottom=(6, HAIRLINE))
    cell_margins(b, 30, 30, 110, 60)
    pm = para(b, "GT_TableHead", meaning, color=GREEN_DARK, check=False)
    pm.paragraph_format.space_before = Pt(0)
    pm.paragraph_format.space_after = Pt(2)
    if on:
        para(b, "GT_TableText", f"Âm On: {on}", size=9.5, color=GREY, check=False)
    if kun:
        para(b, "GT_TableText", f"Âm Kun: {kun}", size=9.5, color=GREY, check=False)

    # Col 2: Exact 6 x (1.4 x 1.4 cm) = 8.4 x 1.4 cm 十字リーダー tracing grid PNG
    cell_borders(c, top=(6, HAIRLINE), bottom=(6, HAIRLINE), right=(6, HAIRLINE))
    cell_margins(c, 40, 40, 40, 40)
    pg = para(c, "GT_TableText")
    pg.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pg.paragraph_format.space_before = Pt(0)
    pg.paragraph_format.space_after = Pt(0)
    pg.paragraph_format.line_spacing = 1.0
    pic = pg.add_run().add_picture(
        io.BytesIO(_make_kanji_trace_png(GREEN_ACCENT, n=WRITE_BOXES)),
        width=Cm(WRITE_BOXES * KANJI_BOX_CM),
        height=Cm(KANJI_BOX_CM),
    )
    pic._inline.docPr.set("name", f"KanjiTrace {kanji}")

    tr_pr = t.rows[0]._tr.get_or_add_trPr()
    h = OxmlElement("w:trHeight")
    h.set(qn("w:val"), str(round(KANJI_ROW_CM * 567)))
    h.set(qn("w:hRule"), "atLeast")
    tr_pr.append(h)

    gap(doc, 4)
    if pic_code:
        placeholder(
            doc,
            pic_code,
            pic_desc or f"Minh họa cho chữ {kanji}; phong cách theo trang Nhân vật.",
            height_cm=2.6,
            width=8.0,
        )
    if compounds:
        grid_table(
            doc,
            ["Từ", "Cách đọc", "Nghĩa"],
            [list(x) for x in compounds],
            COLUMNS_KANJI_WORDS,
            role_key="vocab",
        )
    return t


def kanji_vocab_box(doc, rows):
    _validate_kanji_tuples(rows, "kanji_vocab_box")
    para(doc, "GT_SubHead", "Từ vựng của bài", color=GREEN_DARK)
    return grid_table(
        doc,
        ["Từ", "Cách đọc", "Nghĩa"],
        [list(r) for r in rows],
        COLUMNS_KANJI_WORDS,
        role_key="vocab",
    )
