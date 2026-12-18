"""Kanji card and vocabulary box helpers for IZUMI BOOK."""
from __future__ import annotations

import re

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from .builder import (
    GREY,
    HAIRLINE,
    WARNINGS,
    _clear,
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
    GREEN_DARK,
    GREEN_WASH,
    KANJI_BOX_CM,
)

KANJI_PER_LESSON = 5
WRITE_BOXES = 6
WRITE_BOX_H = KANJI_BOX_CM
KANJI_CELL_PT = 44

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
    a = t.cell(0, 0)
    _clear(a)
    shade(a, GREEN_WASH)
    cell_borders(a, top=(8, GREEN_DARK), bottom=(8, GREEN_DARK), left=(18, GREEN_DARK), right=(4, HAIRLINE))
    cell_margins(a, 40, 40, 60, 60)
    pk = para(a, "GT_TableText", kanji, size=KANJI_CELL_PT, color=GREEN_DARK, check=False)
    pk.alignment = WD_ALIGN_PARAGRAPH.CENTER
    b = t.cell(0, 1)
    _clear(b)
    cell_borders(b, top=(8, GREEN_DARK), bottom=(8, GREEN_DARK), right=(4, HAIRLINE))
    cell_margins(b, 40, 40, 100, 60)
    para(b, "GT_TableHead", meaning, color=GREEN_DARK, check=False)
    if on:
        para(b, "GT_TableText", f"Âm On: {on}", check=False)
    if kun:
        para(b, "GT_TableText", f"Âm Kun: {kun}", check=False)
    for i in range(WRITE_BOXES):
        c = t.cell(0, 2 + i)
        _clear(c)
        cell_borders(c, top=(6, GREEN_DARK), bottom=(6, GREEN_DARK), left=(4, HAIRLINE), right=(4, HAIRLINE))
        cell_margins(c, 0, 0, 0, 0)
        para(c, "GT_TableText")  # an empty <w:tc> makes Word reject the whole file
        tc_pr = c._tc.get_or_add_tcPr()
        va = OxmlElement("w:vAlign")
        va.set(qn("w:val"), "center")
        tc_pr.append(va)
    tr_pr = t.rows[0]._tr.get_or_add_trPr()
    h = OxmlElement("w:trHeight")
    h.set(qn("w:val"), str(round(WRITE_BOX_H * 567)))
    h.set(qn("w:hRule"), "exact")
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
            [list(c) for c in compounds],
            COLUMNS_KANJI_WORDS,
            header_fill=GREEN_WASH,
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
        header_fill=GREEN_WASH,
    )
