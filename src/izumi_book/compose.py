"""Rebuild a codified booklet (JSON blocks) through the IZUMI BOOK design system.

A codified block list is *content*. This module recognises which component each block is
(banner, audio strip, pattern box, kanji card, data table...) and renders it with the same
helpers a hand-written booklet uses, instead of drawing every table as a generic grid.

Block format v2 (v1 files, without the optional keys, still build):
  {"type": "p", "style", "text", "runs"?: [[text, {"b","i","color"}], ...], "keep"?: stay with next, "page_break_before"?: true}
  {"type": "img", "src", "w_cm", "alt"}
  {"type": "table", "widths_cm"?, "rows": [[{"fill", "span", "paras": [...]}, ...]]}
"""
from __future__ import annotations

import io
import json
import re
from collections.abc import Iterable
from pathlib import Path

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from . import builder as gb
from .design import (
    AMBER_ACCENT,
    AMBER_DARK,
    AMBER_WASH,
    BLUE,
    BLUE_DARK,
    COLUMNS_AUDIO,
    COLUMNS_BANNER,
    COLUMNS_CHARACTERS,
    COLUMNS_CULTURE,
    COLUMNS_KANJI_CARD,
    COLUMNS_TOC,
    CONTENT_W,
    FONT_VN_LIGHT,
    FONT_VN_SEMIBOLD,
    GRADIENT_GEMINI,
    GREEN_ACCENT,
    GREEN_DARK,
    GREEN_WASH,
    GREY,
    HAIRLINE,
    KANJI_BOX_CM,
    KANJI_ROW_CM,
    LEGACY_BLUE,
    LEGACY_PLACEHOLDER_FILL,
    LEGACY_RED,
    PLACEHOLDER_FILL,
    RED,
    ROLE_PASTELS,
    ROLES,
    TABLE_COLUMNS,
)
from .postprocess import save_docx

_BANNER_LEFT = {RED, LEGACY_RED}
_BANNER_RIGHT = {BLUE, BLUE_DARK, LEGACY_BLUE}
_LIGHT_FILLS = ROLE_PASTELS
_PH_FILLS = {PLACEHOLDER_FILL, LEGACY_PLACEHOLDER_FILL}
_VOCAB_TABLE_HEADS = {
    ("Nhóm", "ことば", "Nghĩa", "＊"),
    ("Từ", "Cách đọc", "Nghĩa"),
    ("Từ ghép (JLPT)", "Cách đọc", "Nghĩa tiếng Việt"),
    ("Tôi có thể…", "◎ Tốt", "○ Được", "△ Chưa"),
    ("Tôi có thể…", "◎", "○", "△"),
    ("Mục tiêu Can-do", "Đánh giá"),
}

_LESSON_RE = re.compile(r"第\s*(\d{1,2})\s*課")
_BAI_RE = re.compile(r"B\s*À\s*I", re.IGNORECASE)
_CJK_RE = re.compile(r"[぀-ヿ㐀-鿿]")
_SECTION_RE = re.compile(
    r"^([1-9])[\s　]+(\S*(?:かいわ|ことば|ぶんぽう|ノート|れんしゅう|よみかき|ぶんか|じこひょうか|ひょう|あいさつ)\S*)"
    r"(?:[\s　]+(.*))?$",
    re.DOTALL,
)
_DIALOGUE_RE = re.compile(r"^(\d+)\t([^：\t]+：)\t?(.*)$", re.DOTALL)
_TAIL_RE = re.compile(
    r"\s*(♪\s?\d+-\d+(?:\s*[–-]\s*♪?\s?\d+-\d+)?|[①②③]\s*(?:Cơ bản|Vận dụng|Giao tiếp))\s*$"
)
_CAPTION_RE = re.compile(r"^Hình\s+\d+[.\-]\d+\s*[:：]")
_GREEN_HEADS = ("Từ vựng của bài",)
_DEFAULT_BLUE_COLORS = {BLUE_DARK, BLUE, LEGACY_BLUE}


# --- helpers ----------------------------------------------------------------------------------

def _strip_ruby(text: str) -> str:
    return re.sub(r"\{[^}]*\}", "", text)


def _cell_paras(cell: dict) -> list[dict]:
    return [p for p in cell.get("paras", []) if p.get("text", "").strip()]


def _cell_text(cell: dict) -> str:
    return "\n".join(p["text"] for p in _cell_paras(cell)).strip()


def _is_placeholder(style: str, text: str) -> bool:
    return style == "GT_Placeholder" or text.strip().startswith(("[HÌNH", "[QR", "[NÉT"))


def split_title(text: str) -> tuple[str, str]:
    """'日本語の　だい　Tiêu đề' -> ('日本語の　だい', 'Tiêu đề')."""
    for m in re.finditer(r"[\s　]+", text):
        jp, vn = text[: m.start()], text[m.end():]
        if _CJK_RE.search(jp) and vn and not _CJK_RE.match(vn[0]) and vn[0].isalpha():
            return jp.strip(), vn.strip()
    return text.strip(), ""


def split_tails(text: str) -> tuple[str, list[str]]:
    """Detach trailing level tag / audio code so they can be set as small signposts."""
    tails: list[str] = []
    while (m := _TAIL_RE.search(text)) and m.start() > 0:
        tails.insert(0, m.group(1))
        text = text[: m.start()]
    return text, tails


def write_rich(
    p,
    block: dict,
    check: bool = True,
    bold: bool | None = None,
    color: str | None = None,
    remap_blue_to: str | None = None,
):
    text, tails = split_tails(block["text"])
    runs = block.get("runs")
    if runs and "".join(r[0] for r in runs) == block["text"]:
        left = len(text)
        for chunk, fmt in runs:
            part = chunk[:left]
            left -= len(part)
            if not part:
                break
            italic = True if fmt.get("i") and not _CJK_RE.search(part) else None
            run_color = fmt.get("color")
            if remap_blue_to and run_color in _DEFAULT_BLUE_COLORS:
                run_color = remap_blue_to
            elif block.get("style") == "GT_LessonGoal" and "◆" in part and run_color in (GREEN_ACCENT, GREEN_DARK):
                run_color = BLUE
            gb.add_text(p, part, bold=True if fmt.get("b") else bold, italic=italic,
                        color=run_color or color, check=False)
        if check:
            gb.check_text(text)
    else:
        gb.add_text(p, text, bold=bold, color=color, check=check)
    for tail in tails:
        tail = re.sub(r"\s", "\u00a0", tail)
        gb.add_text(
            p,
            " " + tail,
            size=10,
            bold=True,
            color=RED if tail.startswith("♪") else GREEN_ACCENT,
            check=False,
            vn_font=FONT_VN_SEMIBOLD,
        )
    return p


def _fill_cell(cell, data: dict, default_style: str = "GT_TableText", style: str | None = None, **fmt):
    gb._clear(cell)
    written = []
    for blk in _cell_paras(data):
        st = style or blk.get("style") or default_style
        if st == "GT_Body" and not style:
            st = default_style
        p = gb.para(cell, st)
        write_rich(p, blk, check=not _is_placeholder(st, blk["text"]), **fmt)
        written.append(p)
    if not written:
        gb.para(cell, default_style)
    return written


def _valign(cell, value: str = "center") -> None:
    va = OxmlElement("w:vAlign")
    va.set(qn("w:val"), value)
    cell._tc.get_or_add_tcPr().append(va)


def _min_height(row, cm: float) -> None:
    h = OxmlElement("w:trHeight")
    h.set(qn("w:val"), str(round(cm * 567)))
    h.set(qn("w:hRule"), "atLeast")
    row._tr.get_or_add_trPr().append(h)


# --- component recognition ----------------------------------------------------------------------

_NON_LETTER_RE = re.compile(r"[\s0-9０-９【】「」『』（）()［］\[\]・：:※〜～、。！？!?.,/\-—…＋+＊*＝=]")


def _is_japanese_passage(paras: list[dict]) -> bool:
    raw = _strip_ruby("".join(p["text"] for p in paras))
    text = _NON_LETTER_RE.sub("", raw)
    return len(text) > 25 and len(_CJK_RE.findall(text)) / len(text) > 0.70


def _is_vn_culture_box(paras: list[dict]) -> bool:
    if not paras:
        return False
    first = _strip_ruby(paras[0]["text"]).strip()
    return first.startswith(("【Văn hóa", "Văn hóa "))


def classify_table(block: dict) -> str:
    rows = block["rows"]
    first = rows[0]
    fills = [c.get("fill") for c in first]
    if len(rows) == 1:
        if len(fills) == 2 and (
            (fills[0] in _BANNER_LEFT and fills[1] in _BANNER_RIGHT)
            or (_LESSON_RE.search(_cell_text(first[0])) and _BAI_RE.search(_cell_text(first[1])))
        ):
            return "banner"
        if len(first) == 1:
            if fills[0] in _PH_FILLS:
                return "placeholder"
            paras = _cell_paras(first[0])
            styles = {p.get("style") for p in paras}
            first_style = paras[0].get("style") if paras else None
            if fills[0] == ROLES["alert"]["pastel"] and first_style in ("GT_Body", "GT_TableText", None):
                # Alert-wash callout written as plain body text (e.g. "◆ ..." warning/explanation):
                # keep its semantic note box (red alert) instead of the blue grammar pattern box.
                return "note"
            if fills[0] in _LIGHT_FILLS:
                return "pattern"
            if len(paras) == 1 and styles == {"GT_SubHead"}:
                return "heading"
            if _is_vn_culture_box(paras) and not _is_japanese_passage(paras):
                return "culture_box"
            if "GT_Reading" in styles or _is_japanese_passage(paras):
                return "reading"
            return "note"
        if fills[0] in _LIGHT_FILLS and len(_strip_ruby(_cell_text(first[0]))) == 1:
            return "kanji"
        if len(first) == 2 and fills[0] in (None, AMBER_WASH) and fills[1] in _PH_FILLS:
            return "audio" if "[QR" in _cell_text(first[1]) else "culture"
    return "data"


# --- renderers ----------------------------------------------------------------------------------

def _new_table(doc, rows: int, widths):
    t = doc.add_table(rows=rows, cols=len(widths))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    gb.table_no_borders(t)
    gb.set_col_widths(t, list(widths))
    return t


def _render_banner(doc, block):
    gb.set_active_role("grammar")
    left, right = block["rows"][0]
    t = _new_table(doc, 1, COLUMNS_BANNER)
    m = _LESSON_RE.search(_cell_text(left))
    lesson_no = m.group(1) if m else "0"
    gb._style_banner_table(t, lesson_no)

    for idx, (cell, data) in enumerate(((t.cell(0, 0), left), (t.cell(0, 1), right))):
        gb._clear(cell)
        gb.cell_margins(cell, 0, 80, 120, 140)
        _valign(cell, "top")
        p = gb.para(cell, "GT_Body")
        p.paragraph_format.space_before = Pt(7 if idx == 0 else 11)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.keep_with_next = True
        text = " ".join(x["text"].strip() for x in _cell_paras(data))
        if idx == 0:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            gb._add_behind_picture(p, gb._make_banner_bg_png(), CONTENT_W, 1.6, f"BannerBg {lesson_no}")
            for part in re.split(r"(\d+)", text):
                if part:
                    gb.add_text(
                        p,
                        part,
                        size=24 if part.isdigit() else 14,
                        bold=True,
                        color="FFFFFF",
                        check=False,
                        vn_font=FONT_VN_SEMIBOLD if part.isdigit() else None,
                    )
        else:
            gb.add_text(p, text, size=18, bold=True, color="FFFFFF", check=False, vn_font=FONT_VN_SEMIBOLD)


def _render_audio(doc, block):
    info, qr = block["rows"][0]
    t = _new_table(doc, 1, COLUMNS_AUDIO)
    a, b = t.cell(0, 0), t.cell(0, 1)
    edge = (4, HAIRLINE)
    gb._clear(a)
    for i, blk in enumerate(_cell_paras(info)):
        p = gb.para(
            a,
            "GT_Note",
            blk["text"],
            bold=i == 0,
            color=BLUE_DARK if i == 0 else GREY,
            check=False,
            vn_font=None if i == 0 else FONT_VN_LIGHT,
        )
        if i == 0:
            gb.icon_run(p, "listen", height_mm=3.8, leading_space=True, trailing_space=False)
    _fill_cell(b, qr, "GT_Placeholder", style="GT_Placeholder")
    gb.cell_borders(a, top=edge, bottom=edge, left=(18, BLUE))
    gb.cell_borders(b, top=edge, bottom=edge, right=edge)
    gb.shade(b, PLACEHOLDER_FILL)
    for c in (a, b):
        gb.cell_margins(c, 60, 60, 120, 120)
        _valign(c)
    _min_height(t.rows[0], 2.6)


def _render_box(doc, block, kind: str):
    data = block["rows"][0][0]
    paras = _cell_paras(data)
    if kind == "reading":
        t = _new_table(doc, 1, [CONTENT_W])
        cell = t.cell(0, 0)
        gb._clear(cell)
        gb.shade(cell, "FFFFFF")
        gb.cell_borders(
            cell,
            top=(8, GREY),
            bottom=(8, GREY),
            left=(8, GREY),
            right=(8, GREY),
        )
        gb.cell_margins(cell, 130, 130, 180, 180)
        for i, blk in enumerate(paras):
            plain = _strip_ruby(blk["text"]).strip()
            is_title = i == 0 and (
                blk.get("style") == "GT_SubHead"
                or (plain.startswith("【") and "】" in plain and len(plain) <= 60 and "。" not in plain)
            )
            if is_title:
                p = gb.para(cell, "GT_Reading")
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(6)
                p.paragraph_format.keep_with_next = True
                write_rich(p, blk, bold=True)
            elif i == 0 and plain.startswith("【") and "】" in plain:
                # Merged title + passage in one paragraph (e.g. b09, b12): split out 【...】 as centered bold title
                m_lead = re.match(r"^(\s*【[^】]+】)\s*(.+)$", blk["text"], re.DOTALL)
                if m_lead and len(_strip_ruby(m_lead.group(1)).strip()) <= 60:
                    p_t = gb.para(cell, "GT_Reading")
                    p_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p_t.paragraph_format.space_before = Pt(2)
                    p_t.paragraph_format.space_after = Pt(6)
                    p_t.paragraph_format.keep_with_next = True
                    gb.add_text(p_t, m_lead.group(1).strip(), bold=True, check=False)
                    p_b = gb.para(cell, "GT_Reading")
                    gb.add_text(p_b, m_lead.group(2).strip(), check=False)
                else:
                    st = blk.get("style", "GT_Reading")
                    if st in ("GT_TableText", "GT_Body", "GT_Note"):
                        st = "GT_Reading"
                    p = gb.para(cell, st)
                    write_rich(p, blk)
            else:
                st = blk.get("style", "GT_Reading")
                if st in ("GT_TableText", "GT_Body", "GT_Note"):
                    st = "GT_Reading"
                p = gb.para(cell, st)
                write_rich(p, blk)
        if not paras:
            gb.para(cell, "GT_Reading")
        return

    cell = gb.box(doc, {"pattern": "pattern", "note": "note"}.get(kind, "culture"))
    for blk in paras:
        st = blk.get("style", "GT_Note")
        if st in ("GT_TableText", "GT_Body"):
            is_formula = kind == "pattern" and len(_strip_ruby(blk["text"])) <= 60
            st = "GT_Pattern" if is_formula else "GT_Note"
        write_rich(gb.para(cell, st), blk)
    if not paras:
        gb.para(cell, "GT_Note")


def _render_placeholder(doc, block):
    data = block["rows"][0][0]
    width = min((block.get("widths_cm") or [CONTENT_W])[0], CONTENT_W)
    if width < CONTENT_W * 0.9 or "nét bút" in _cell_text(data):
        width, height = 8.0, 2.6
    else:
        height = 4.0
    t = _new_table(doc, 1, [width])
    cell = t.cell(0, 0)
    for p in _fill_cell(cell, data, "GT_Placeholder", style="GT_Placeholder"):
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    gb.shade(cell, PLACEHOLDER_FILL)
    role = gb.current_role()
    gb.cell_borders(cell, top=(12, role["accent"]), bottom=(4, HAIRLINE), left=(4, HAIRLINE), right=(4, HAIRLINE))
    gb.cell_margins(cell, 60, 60, 160, 160)
    _valign(cell)
    _min_height(t.rows[0], height)


def _render_kanji(doc, block):
    cells = block["rows"][0]
    ch = _cell_text(cells[0])
    t = _new_table(doc, 1, COLUMNS_KANJI_CARD)
    a, b, c = t.cell(0, 0), t.cell(0, 1), t.cell(0, 2)
    for cell in (a, b, c):
        gb._clear(cell)
        _valign(cell)

    gb.shade(a, GREEN_WASH)
    gb.cell_borders(a, top=(6, HAIRLINE), bottom=(6, HAIRLINE), left=(24, GREEN_ACCENT))
    gb.cell_margins(a, 20, 20, 40, 40)
    pk = gb.para(a, "GT_TableText", ch, size=34, bold=True, color=GREEN_DARK, check=False)
    pk.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pk.paragraph_format.space_before = Pt(0)
    pk.paragraph_format.space_after = Pt(0)
    pk.paragraph_format.line_spacing = 1.0

    gb.cell_borders(b, top=(6, HAIRLINE), bottom=(6, HAIRLINE))
    gb.cell_margins(b, 30, 30, 110, 60)
    for i, blk in enumerate(_cell_paras(cells[1])):
        p = gb.para(
            b,
            "GT_TableHead" if i == 0 else "GT_TableText",
            blk["text"],
            size=None if i == 0 else 9.5,
            color=GREEN_DARK if i == 0 else GREY,
            check=False,
        )
        if i == 0:
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(2)

    gb.cell_borders(c, top=(6, HAIRLINE), bottom=(6, HAIRLINE), right=(6, HAIRLINE))
    gb.cell_margins(c, 40, 40, 40, 40)
    pg = gb.para(c, "GT_TableText")
    pg.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pg.paragraph_format.space_before = Pt(0)
    pg.paragraph_format.space_after = Pt(0)
    pg.paragraph_format.line_spacing = 1.0
    pic = pg.add_run().add_picture(
        io.BytesIO(gb._make_kanji_trace_png(GREEN_ACCENT, n=6)),
        width=Cm(6 * KANJI_BOX_CM),
        height=Cm(KANJI_BOX_CM),
    )
    pic._inline.docPr.set("name", f"KanjiTrace {ch}")
    _min_height(t.rows[0], KANJI_ROW_CM)


def _render_culture(doc, block):
    body, pic = block["rows"][0]
    t = _new_table(doc, 1, COLUMNS_CULTURE)
    a, b = t.cell(0, 0), t.cell(0, 1)
    written = _fill_cell(a, body, "GT_Note")
    body_paras = _cell_paras(body)
    if written and body_paras and body_paras[0].get("style") == "GT_SubHead":
        gb.icon_run(written[0], "culture", height_mm=4.0, leading_space=True, trailing_space=False)
    _fill_cell(b, pic, "GT_Placeholder", style="GT_Placeholder")
    gb.shade(a, AMBER_WASH)
    gb.shade(b, PLACEHOLDER_FILL)
    gb.cell_borders(a, left=(24, AMBER_ACCENT), top=(4, HAIRLINE), bottom=(4, HAIRLINE))
    gb.cell_borders(b, top=(4, HAIRLINE), bottom=(4, HAIRLINE), right=(4, HAIRLINE))
    gb.cell_margins(a, 100, 100, 150, 140)
    gb.cell_margins(b, 100, 100, 120, 120)
    _valign(b)


def _measure(text: str) -> float:
    """Approximate set width of the longest line, in half-width characters."""
    return max((sum(2 if ord(ch) > 0x2E7F else 1 for ch in ln) for ln in _strip_ruby(text).split("\n")), default=0)


def _fit_headers(widths: list[float], header: list[dict]) -> list[float]:
    """No column may be narrower than the longest Vietnamese word of its header."""
    if len(header) != len(widths):
        return widths
    need = [max((len(w) for w in _cell_text(c).split() if not _CJK_RE.search(w)), default=0) * 0.25 + 0.4
            for c in header]
    out = [max(w, n) for w, n in zip(widths, need)]
    widest = out.index(max(out))
    out[widest] -= sum(out) - sum(widths)
    return out


def column_widths(block: dict, ncols: int) -> list[float]:
    rows = block["rows"]
    if ncols == len(rows[0]):
        hdr = tuple(_strip_ruby(_cell_text(c)) for c in rows[0])
        preset = TABLE_COLUMNS.get(hdr)
        if preset:
            return list(preset)
        if (
            ncols == 4
            and "Hình" in hdr[0]
            and "Nhân vật" in hdr[1]
            and "Hồ sơ" in hdr[2]
            and "Giọng" in hdr[3]
        ):
            return list(COLUMNS_CHARACTERS)
    src = block.get("widths_cm")
    if src and len(src) == ncols and min(src) > 0:
        return _fit_headers([w * CONTENT_W / sum(src) for w in src], rows[0])
    need = [4.0] * ncols
    for row in rows:
        cur = 0
        for c in row:
            span = c.get("span", 1)
            if span == 1 and cur < ncols:
                need[cur] = max(need[cur], min(_measure(_cell_text(c)), 60))
            cur += span
    need = [n ** 0.7 for n in need]
    widths = [max(CONTENT_W * n / sum(need), 1.2) for n in need]
    return _fit_headers([w * CONTENT_W / sum(widths) for w in widths], rows[0])


_MARKS = {"＊", "□", "◎", "○", "△", "×", "✓"}


def _mark_columns(rows: list[list[dict]]) -> set[int]:
    """Columns holding nothing but marks (○ △ ×) or tick boxes: header and cells are centred together."""
    if any(c.get("span", 1) != 1 for r in rows for c in r) or len({len(r) for r in rows}) != 1:
        return set()
    out = set()
    for k in range(1, len(rows[0])):
        head, *body = [_cell_text(r[k]) for r in rows]
        if all(t in _MARKS or not t for t in body) and (any(body) or head[:1] in _MARKS):
            out.add(k)
    return out


def _data_role(rows: list[list[dict]], fills: list[str | None]) -> dict[str, str]:
    sig = tuple(_strip_ruby(_cell_text(c)) for c in rows[0])
    if sig in _VOCAB_TABLE_HEADS or any(f in (GREEN_WASH, "E6F4EA") for f in fills):
        return ROLES["vocab"]
    if any(f in (AMBER_WASH, "FEF7E0") for f in fills):
        return ROLES["dialogue"]
    if any(f == ROLES["alert"]["pastel"] for f in fills):
        return ROLES["alert"]
    return gb.current_role()


def _render_data(doc, block):
    rows = block["rows"]
    ncols = max(sum(c.get("span", 1) for c in r) for r in rows)
    fills = [c.get("fill") for c in rows[0] if _cell_text(c)]
    header = len(rows) > 1 and ncols > 1 and bool(fills) and all(f in _LIGHT_FILLS for f in fills)
    toc = not header and ncols == 3 and bool(_LESSON_RE.search(_strip_ruby(_cell_text(rows[0][0]))))
    role = ROLES["grammar"] if toc else (_data_role(rows, fills) if header else gb.current_role())
    remap_blue = role["dark"] if not toc and role != ROLES["grammar"] else None
    t = _new_table(doc, len(rows), COLUMNS_TOC if toc else column_widths(block, ncols))
    labels = [_measure(_cell_text(r[0])) for r in rows[1 if header else 0:] if _cell_text(r[0])]
    label_col = ncols >= 3 and bool(labels) and sorted(labels)[len(labels) // 2] <= 24
    marks = _mark_columns(rows) if header else set()
    for ri, row in enumerate(rows):
        cur = 0
        for data in row:
            if cur >= ncols:
                break
            span = min(data.get("span", 1), ncols - cur)
            cell = t.cell(ri, cur)
            if span > 1:
                cell = cell.merge(t.cell(ri, cur + span - 1))
                for extra in cell.paragraphs[1:]:
                    extra._p.getparent().remove(extra._p)
            pad = 75 if toc else 55
            gb.cell_margins(cell, pad, pad, 100, 100)
            if header and ri == 0:
                ps = _fill_cell(
                    cell,
                    data,
                    "GT_TableHead",
                    style="GT_TableHead",
                    color=role["dark"],
                    remap_blue_to=remap_blue,
                )
                gb.shade(cell, role["pastel"])
                gb.cell_borders(cell, top=(18, role["accent"]), bottom=(8, role["accent"]))
            else:
                fmt = {}
                if toc:
                    fmt = {"color": (BLUE_DARK, None, GREY)[cur], "bold": True if cur == 0 else None}
                elif cur == 0 and label_col:
                    fmt = {"bold": True, "color": role["dark"]}
                if remap_blue:
                    fmt["remap_blue_to"] = remap_blue
                ps = _fill_cell(cell, data, "GT_TOC" if toc else "GT_TableText",
                                style="GT_TOC" if toc else None, **fmt)
                if data.get("fill"):
                    gb.shade(cell, data["fill"])
                gb.cell_borders(cell, bottom=(4, HAIRLINE))
            if cur in marks or (ri and _cell_text(data) in _MARKS):
                for p in ps:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cur += span


def render_table(doc, block: dict) -> str:
    kind = classify_table(block)
    if kind == "banner":
        _render_banner(doc, block)
    elif kind == "audio":
        _render_audio(doc, block)
    elif kind in ("pattern", "note", "reading", "culture_box"):
        _render_box(doc, block, "culture" if kind == "culture_box" else kind)
    elif kind == "placeholder":
        _render_placeholder(doc, block)
    elif kind == "kanji":
        _render_kanji(doc, block)
    elif kind == "culture":
        _render_culture(doc, block)
    elif kind == "heading":
        for blk in _cell_paras(block["rows"][0][0]):
            render_paragraph(doc, blk)
    else:
        _render_data(doc, block)
    return kind


def render_paragraph(doc, block: dict, lesson_title: bool = False):
    text, style = block["text"].strip("\n"), block["style"]
    if not text.strip():
        return None
    if style == "GT_LessonTitle":
        jp, vn = split_title(text)
        if lesson_title:
            return gb.lesson_title(doc, jp, vn)
        gb.set_active_role("grammar")
        p = gb.para(doc, style, jp)
        if vn:
            gb.add_text(p, "　" + vn, size=14.5, bold=False, color=BLUE_DARK, vn_font=FONT_VN_LIGHT)
        gb.gradient_bar(doc, CONTENT_W, height_pt=2.0, fade_accent=GRADIENT_GEMINI[0], space_after_pt=6.0)
        return p
    m = _SECTION_RE.match(text)
    if m and (style == "GT_Section" or (style in ("GT_SubHead", "GT_Body") and len(text) < 80)):
        rest, tails = split_tails(m.group(3) or "")
        p = gb.section(doc, m.group(1), m.group(2), rest)
        for tail in tails:
            gb.add_text(p, " " + tail, size=10, bold=True, color=RED, check=False, vn_font=FONT_VN_SEMIBOLD)
        return p
    if style == "GT_Dialogue" and (m := _DIALOGUE_RE.match(text)):
        p = gb.para(doc, style)
        gb.add_text(p, f"{m.group(1)}\t", size=10, bold=True, color=AMBER_ACCENT, check=False, vn_font=FONT_VN_SEMIBOLD)
        gb.add_text(p, f"{m.group(2)}\t", bold=True, color=AMBER_DARK, check=False)
        gb.add_text(p, m.group(3))
        return p
    if _CAPTION_RE.match(text):
        return gb.para(doc, "GT_Caption", text)
    active_role = gb.current_role()
    color = None
    remap_blue = active_role["dark"] if gb.current_role_key() != "grammar" and style not in ("GT_TOC", "GT_Caption") else None
    if style == "GT_SubHead":
        color = GREEN_DARK if text.startswith(_GREEN_HEADS) else active_role["dark"]
        remap_blue = color
    elif style == "GT_Example" and _strip_ruby(text).lstrip().startswith("例"):
        color = active_role["dark"]
        remap_blue = color
    p = write_rich(
        gb.para(doc, style),
        {**block, "text": text},
        check=not _is_placeholder(style, text),
        color=color,
        remap_blue_to=remap_blue,
    )
    if style == "GT_SubHead":
        plain = _strip_ruby(text).strip()
        icon_name = None
        if plain.startswith("Mục tiêu bài học"):
            icon_name = "goal"
        elif plain.startswith(("Ⅰ", "I ")) and "漢字" in plain:
            icon_name = "kanji"
        elif plain.startswith(("Ⅱ", "II ")) and ("読みもの" in plain or "Bài đọc" in plain):
            icon_name = "read"
        elif plain.startswith(("Ⅲ", "III ")) and ("書く" in plain or "Luyện viết" in plain):
            icon_name = "write"
        elif "本文" in plain:
            icon_name = "read"
        elif "かいわ" in plain and not plain.startswith(("1", "2", "3", "4", "5", "6", "7", "8", "9")):
            icon_name = "dialogue"
        elif "オノマトペ" in plain:
            icon_name = "important"
        elif "読解のポイント" in plain:
            icon_name = "tip"
        if icon_name:
            gb.icon_run(p, icon_name, height_mm=4.0, leading_space=True, trailing_space=False)
    if block.get("keep"):
        p.paragraph_format.keep_with_next = True
    return p


def render_image(doc, block: dict, base_dir: Path):
    p = gb.para(doc, "GT_Figure")
    width = Cm(min(block.get("w_cm") or 13.5, CONTENT_W))
    pic = p.add_run().add_picture(str(base_dir / block["src"]), width=width)
    if block.get("alt"):
        pic._inline.docPr.set("descr", block["alt"])
    return p


# --- book ---------------------------------------------------------------------------------------

def _iter_texts(blocks: Iterable[dict]):
    for blk in blocks:
        if blk["type"] == "p":
            yield blk["text"]
        elif blk["type"] == "table":
            for row in blk["rows"]:
                for cell in row:
                    for p in cell.get("paras", []):
                        yield p.get("text", "")


def content_fingerprint(blocks: Iterable[dict]) -> str:
    """All authored text in reading order, whitespace-insensitive: equal fingerprints = nothing lost."""
    return re.sub(r"\s+", "", "".join(_iter_texts(blocks)))


def _next_title(blocks: list[dict], i: int) -> str:
    for blk in blocks[i + 1: i + 5]:
        if blk["type"] == "p" and blk["style"] == "GT_LessonTitle":
            return _strip_ruby(split_title(blk["text"])[0])
    return ""


def compose_booklet(
    data_path: str | Path,
    out_path: str | Path,
    *,
    book_title: str,
    learned_kanji: str = "",
    odd_page: bool = False,
) -> Path:
    data_path = Path(data_path)
    return compose_blocks(json.loads(data_path.read_text(encoding="utf-8")), out_path, base_dir=data_path.parent,
                          book_title=book_title, learned_kanji=learned_kanji, odd_page=odd_page)


def compose_blocks(
    blocks: list[dict],
    out_path: str | Path,
    *,
    book_title: str,
    base_dir: str | Path = ".",
    learned_kanji: str = "",
    learned_by_lesson: dict[int, str] | None = None,
    fade: bool = False,
    odd_page: bool = False,
    version: str = "",
) -> Path:
    """`learned_by_lesson`: kanji taught before each lesson; inside that lesson they may stand without
    furigana, and with `fade` their furigana is dropped. Outside the lessons `learned_kanji` applies."""
    out_path, base_dir = Path(out_path), Path(base_dir)
    gb.reset_state()
    gb.set_book_title(book_title)
    doc = gb.setup_document()
    if version:
        doc.core_properties.version = version
    ruby_words = sorted({m.group(1) for t in _iter_texts(blocks) for m in gb.RUBY_RE.finditer(t)})
    gb.set_lesson(2, {1: {"kanji": learned_kanji, "vocab": [], "extra": []},
                      2: {"kanji": "", "vocab": [], "extra": ruby_words}}, fade=False)

    def open_section(footer: str, lesson_no: int | None = None) -> None:
        if learned_by_lesson is not None:
            gb.STATE["learned"] = set(learned_by_lesson.get(lesson_no, learned_kanji))
            gb.STATE["fade"] = fade and lesson_no is not None
        gb.start_section(doc, footer, lesson_no=lesson_no, first=not started, odd_page=odd_page)

    started = in_lesson = after_banner = False
    for i, blk in enumerate(blocks):
        is_banner = blk["type"] == "table" and classify_table(blk) == "banner"
        if not started and not is_banner and (blk["type"] != "p" or blk["text"].strip()):
            open_section("Mục lục · Nhân vật")
        if blk["type"] == "img":
            render_image(doc, blk, base_dir)
        elif blk["type"] == "table":
            if is_banner:
                m = _LESSON_RE.search(_cell_text(blk["rows"][0][0]))
                title = _next_title(blocks, i)
                open_section(f"第{m.group(1)}課　{title}" if m else title, int(m.group(1)) if m else None)
                in_lesson = after_banner = True
            render_table(doc, blk)
        elif blk["text"].strip():
            is_title = blk["style"] == "GT_LessonTitle"
            new_page = False
            if is_title and not after_banner:
                if in_lesson:
                    open_section("付録　Phụ lục")
                    in_lesson = False
                else:
                    new_page = started
            p = render_paragraph(doc, blk, lesson_title=is_title and after_banner)
            if new_page or blk.get("page_break_before"):
                p.paragraph_format.page_break_before = True
            if is_title:
                after_banner = False
        else:
            continue
        started = True

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out = save_docx(doc, out_path)
    (out.parent / "build_warnings.json").write_text(
        json.dumps(gb.WARNINGS, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Đã lưu {out} (builder warnings: {len(gb.WARNINGS)})")
    return out
