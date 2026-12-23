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

import html
import io
import json
import math
import re
from collections.abc import Iterable
from pathlib import Path

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from docx.text.paragraph import Paragraph

from . import builder as gb
from .design import (
    AMBER_ACCENT,
    AMBER_DARK,
    AMBER_WASH,
    BLUE,
    BLUE_DARK,
    BLUE_WASH,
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


def _render_audio(doc, block, base_dir: Path | None = None):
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
    qr_src = block.get("qr_img") or qr.get("img")
    if not qr_src:
        for blk in _cell_paras(qr):
            if blk.get("img"):
                qr_src = blk["img"]
                break
    qr_path = (base_dir / qr_src) if (qr_src and base_dir is not None) else None
    if qr_path is not None and qr_path.exists():
        gb._clear(b)
        p_qr = gb.para(b, "GT_Placeholder")
        p_qr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_qr.paragraph_format.space_before = Pt(2)
        p_qr.paragraph_format.space_after = Pt(2)
        pic = p_qr.add_run().add_picture(str(qr_path), width=Cm(2.35))
        pic._inline.docPr.set("descr", block.get("qr_alt") or "Mã QR mở thư mục nghe Audio")
        gb.shade(b, "FFFFFF")
    else:
        _fill_cell(b, qr, "GT_Placeholder", style="GT_Placeholder")
        gb.shade(b, PLACEHOLDER_FILL)
    gb.cell_borders(a, top=edge, bottom=edge, left=(18, BLUE))
    gb.cell_borders(b, top=edge, bottom=edge, right=edge)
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


def _render_culture(doc, block, base_dir: Path | None = None):
    body, pic = block["rows"][0]
    t = _new_table(doc, 1, COLUMNS_CULTURE)
    a, b = t.cell(0, 0), t.cell(0, 1)
    written = _fill_cell(a, body, "GT_Note")
    body_paras = _cell_paras(body)
    if written and body_paras and body_paras[0].get("style") == "GT_SubHead":
        gb.icon_run(written[0], "culture", height_mm=4.0, leading_space=True, trailing_space=False)
    pic_src = block.get("pic_img") or pic.get("img")
    pic_path = (base_dir / pic_src) if (pic_src and base_dir is not None) else None
    if pic_path is not None and pic_path.exists():
        gb._clear(b)
        p_img = gb.para(b, "GT_Placeholder")
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(2)
        p_img.paragraph_format.space_after = Pt(2)
        w_cm = min(float(block.get("pic_w_cm") or (COLUMNS_CULTURE[1] - 0.55)), COLUMNS_CULTURE[1] - 0.4)
        im = p_img.add_run().add_picture(str(pic_path), width=Cm(w_cm))
        im._inline.docPr.set("descr", block.get("pic_alt") or "Minh họa văn hóa Nhật Bản")
        gb.shade(b, "FFFFFF")
    else:
        _fill_cell(b, pic, "GT_Placeholder", style="GT_Placeholder")
        gb.shade(b, PLACEHOLDER_FILL)
    gb.shade(a, AMBER_WASH)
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
    grammar_summary = (
        header
        and ncols == 4
        and role == ROLES["grammar"]
        and any(
            k in _strip_ruby(_cell_text(c)).lower()
            for c in rows[0]
            for k in ("cấu trúc", "công thức", "ngữ pháp")
        )
    )
    if grammar_summary:
        # Match Bảng Mẫu câu Hội thoại trọng tâm (Bảng 3) format & amber palette identically
        role = ROLES["dialogue"]
        remap_blue = role["dark"]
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
            pad = 75 if (toc or (header and ri == 0)) else 55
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
                gb.cell_borders(
                    cell,
                    top=(18, role["accent"]),
                    bottom=(8, role["accent"]),
                )
            else:
                fmt = {}
                if toc:
                    fmt = {"color": (BLUE_DARK, None, GREY)[cur], "bold": True if cur == 0 else None}
                elif cur == 0 and (label_col or grammar_summary):
                    fmt = {"bold": True, "color": role["dark"]}
                if remap_blue:
                    fmt["remap_blue_to"] = remap_blue
                ps = _fill_cell(cell, data, "GT_TOC" if toc else "GT_TableText",
                                style="GT_TOC" if toc else None, **fmt)
                explicit_fill = data.get("fill")
                if explicit_fill:
                    gb.shade(cell, explicit_fill)
                elif header and not toc and len(rows) >= 4 and ri % 2 == 0:
                    gb.shade(cell, PLACEHOLDER_FILL)
                gb.cell_borders(cell, bottom=(4, HAIRLINE))
            if cur in marks or (ri and _cell_text(data) in _MARKS):
                for p in ps:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cur += span


def render_table(doc, block: dict, base_dir: Path | None = None) -> str:
    kind = classify_table(block)
    if kind == "banner":
        _render_banner(doc, block)
    elif kind == "audio":
        _render_audio(doc, block, base_dir=base_dir)
    elif kind in ("pattern", "note", "reading", "culture_box"):
        _render_box(doc, block, "culture" if kind == "culture_box" else kind)
    elif kind == "placeholder":
        _render_placeholder(doc, block)
    elif kind == "kanji":
        _render_kanji(doc, block)
    elif kind == "culture":
        _render_culture(doc, block, base_dir=base_dir)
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
    elif style == "GT_Example":
        is_rei = _strip_ruby(text).lstrip().startswith("例")
        if is_rei:
            color = active_role["dark"]
            remap_blue = color
        p = gb.para(doc, style)
        _write_example_para(
            p,
            {**block, "text": text},
            ex_no=block.get("_ex_no"),
            color=color,
            remap_blue_to=remap_blue,
        )
        if block.get("keep"):
            p.paragraph_format.keep_with_next = True
        return p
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


_EXAMPLE_DASH_RE = re.compile(r"\s+(?=[—―])|(?<=[。？！?])\s*(?=[—―])")
_ALREADY_NUM_RE = re.compile(r"^\s*(?:例|\d+[.)．]|[①-⑳]|[A-ZＡ-Ｚ][:：])")


def _split_dialogue_example(text: str) -> list[str]:
    """Split a two-person Q&A example onto separate lines at the em-dash reply marker."""
    parts = [s.strip() for s in _EXAMPLE_DASH_RE.split(text) if s.strip()]
    return parts if len(parts) > 1 else [text]


def _should_number_grammar_example(text: str) -> bool:
    plain = _strip_ruby(text).strip()
    return bool(plain) and not _ALREADY_NUM_RE.match(plain)


def _write_example_para(
    p,
    blk: dict,
    ex_no: int | None = None,
    color: str | None = None,
    remap_blue_to: str | None = None,
):
    text = blk["text"]
    if ex_no is not None:
        gb.add_text(p, f"{ex_no}. ", bold=True, color=BLUE_DARK, check=False, vn_font=FONT_VN_SEMIBOLD)
    parts = _split_dialogue_example(text)
    if len(parts) == 1:
        return write_rich(p, blk, check=True, color=color, remap_blue_to=remap_blue_to)
    for idx, part in enumerate(parts):
        if idx > 0:
            p.add_run().add_break()
            gb.add_text(p, "\u3000", check=False)
        gb.add_text(p, part, color=color, check=True)
    return p


def _add_highlighted_text(p, text: str, highlight: str | None, size: float, check: bool = True) -> None:
    """Render text with native w:ruby, highlighting target grammar substring in bold RED + yellow."""
    if not highlight or highlight not in text:
        gb.add_text(p, text, size=size, check=check)
        return
    idx = text.index(highlight)
    before, mid, after = text[:idx], highlight, text[idx + len(highlight) :]
    if before:
        gb.add_text(p, before, size=size, check=check)
    before_count = len(p._p)
    gb.add_text(p, mid, size=size, bold=True, color=RED, check=check)
    for child in list(p._p)[before_count:]:
        for r in ([child] if child.tag == qn("w:r") else []) + child.findall(f".//{qn('w:r')}"):
            rPr = r.find(qn("w:rPr"))
            if rPr is None:
                rPr = OxmlElement("w:rPr")
                r.insert(0, rPr)
            if rPr.find(qn("w:highlight")) is None:
                hl = OxmlElement("w:highlight")
                hl.set(qn("w:val"), "yellow")
                rPr.append(hl)
    if after:
        gb.add_text(p, after, size=size, check=check)


def _add_overlay_callout(
    host_p,
    doc,
    bubble: dict,
    x_cm: float,
    y_cm: float,
    w_cm: float,
    h_cm: float,
    tail_dir: str,
    fill_hex: str,
    border_hex: str,
    dark_hex: str | None,
) -> None:
    """Anchor a semi-opaque DrawingML wedgeEllipseCallout overlay onto a dialogue scene image."""
    EMU = 360000
    cx = int(round(w_cm * EMU))
    cy = int(round(h_cm * EMU))
    x_emu = int(round(x_cm * EMU))
    y_emu = int(round(y_cm * EMU))
    adj1 = 22000 if tail_dir == "down_right" else -22000
    adj2 = 66000
    _CALLOUT_ID[0] += 1
    sid = _CALLOUT_ID[0]
    speaker = (bubble.get("speaker") or "").strip()
    descr = html.escape(f"Thoại chủ chốt của {speaker}" if speaker else "Thoại chủ chốt", quote=True)

    drawing_xml = (
        '<w:drawing '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        '<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" '
        'relativeHeight="251660288" behindDoc="0" locked="0" layoutInCell="1" allowOverlap="1">'
        '<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="column"><wp:posOffset>{x_emu}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="paragraph"><wp:posOffset>{y_emu}</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        '<wp:effectExtent l="19050" t="19050" r="19050" b="91440"/>'
        '<wp:wrapNone/>'
        f'<wp:docPr id="{sid}" name="DialogueOverlay {sid}" descr="{descr}"/>'
        '<wp:cNvGraphicFramePr/>'
        '<a:graphic>'
        '<a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        '<wps:wsp><wps:cNvSpPr/>'
        '<wps:spPr>'
        f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="wedgeEllipseCallout">'
        '<a:avLst>'
        f'<a:gd name="adj1" fmla="val {adj1}"/>'
        f'<a:gd name="adj2" fmla="val {adj2}"/>'
        '</a:avLst>'
        '</a:prstGeom>'
        f'<a:solidFill><a:srgbClr val="{fill_hex}"><a:alpha val="93000"/></a:srgbClr></a:solidFill>'
        f'<a:ln w="12700"><a:solidFill><a:srgbClr val="{border_hex}"/></a:solidFill></a:ln>'
        '</wps:spPr>'
        '<wps:txbx><w:txbxContent/></wps:txbx>'
        '<wps:bodyPr rot="0" vert="horz" wrap="square" '
        'lIns="36576" tIns="27432" rIns="36576" bIns="27432" anchor="ctr">'
        '<a:spAutoFit/>'
        '</wps:bodyPr>'
        '</wps:wsp>'
        '</a:graphicData>'
        '</a:graphic>'
        '</wp:anchor>'
        '</w:drawing>'
    )
    drawing_el = parse_xml(drawing_xml)
    txbx_content = drawing_el.find(f".//{qn('w:txbxContent')}")
    p_el = OxmlElement("w:p")
    txbx_content.append(p_el)
    p = Paragraph(p_el, host_p._parent)
    p.style = doc.styles["GT_Example"]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.left_indent = Cm(0)
    p.paragraph_format.right_indent = Cm(0)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    _add_highlighted_text(p, bubble["text"], bubble.get("highlight"), size=7.5, check=True)
    host_p.add_run()._r.append(drawing_el)


# Fixed per-character speech-bubble palette: (soft_fill, border_hex, text_hex=None/black)
# Nagi: vàng viền / chữ đen | Fumi: xanh dương viền / chữ đen | Hana: cam viền / chữ đen | Izumi: tím viền / chữ đen
_CHARACTER_BUBBLE_PALETTE: dict[str, tuple[str, str, str | None]] = {
    "なぎ": ("FEFCE8", "EAB308", None),
    "nagi": ("FEFCE8", "EAB308", None),
    "ふみ": ("EEF4FE", "1A73E8", None),
    "fumi": ("EEF4FE", "1A73E8", None),
    "はな": ("FFF4EC", "F26D21", None),
    "hana": ("FFF4EC", "F26D21", None),
    "いずみ": ("F5F0FF", "7E3AF2", None),
    "izumi": ("F5F0FF", "7E3AF2", None),
    "ジョン": ("E6F4EA", "188038", None),
    "john": ("E6F4EA", "188038", None),
}


def _bubble_palette(speaker: str, fallback_tone: str = "grammar") -> tuple[str, str, str | None]:
    key = (speaker or "").strip().lower()
    for token, pal in _CHARACTER_BUBBLE_PALETTE.items():
        if token in key:
            return pal
    fill_hex, accent_hex, _ = _SPOT_TONES.get(fallback_tone, _SPOT_TONES["grammar"])
    return (fill_hex, accent_hex, None)


def render_image(doc, block: dict, base_dir: Path):
    from PIL import Image

    p = gb.para(doc, "GT_Figure")
    src_str = str(block["src"])
    img_path = base_dir / src_str
    raw_w = block.get("w_cm") or 13.5

    # Match KanjiVG stroke-order box size 1:1 with the 1.4 x 1.4 cm writing practice boxes
    if "kanji_stroke_" in src_str and img_path.exists():
        with Image.open(img_path) as im_check:
            iw, _ih = im_check.size
        w_cm = min((iw / 109.0) * KANJI_BOX_CM, CONTENT_W)
    elif gb.current_role_key() == "dialogue" and raw_w >= 11.0:
        w_cm = 9.8
    else:
        w_cm = min(raw_w, CONTENT_W)
    pic = p.add_run().add_picture(str(img_path), width=Cm(w_cm))
    if block.get("alt"):
        pic._inline.docPr.set("descr", block["alt"])

    overlays = block.get("overlay_bubbles") or []
    if overlays:
        img_left = (CONTENT_W - w_cm) / 2.0
        b_w = 4.45
        b_h = 1.75
        for idx, bub in enumerate(overlays[:2]):
            pos = bub.get("pos") or ("left" if idx == 0 else "right")
            fill_hex, border_hex, text_hex = _bubble_palette(bub.get("speaker") or "", bub.get("tone") or "grammar")
            if pos == "right":
                x_cm = min(CONTENT_W - b_w - 0.2, img_left + w_cm - b_w + 1.50)
                tail_dir = "down_left"
            else:
                x_cm = max(0.2, img_left - 1.50)
                tail_dir = "down_right"
            _add_overlay_callout(p, doc, bub, x_cm, 0.10, b_w, b_h, tail_dir, fill_hex, border_hex, text_hex)
    return p


COLUMNS_EXAMPLE_SPOT_SOLO = (8.7, 5.2, 2.8)
COLUMNS_EXAMPLE_SPOT_DUO = (8.7, 4.0, 4.0)
COLUMNS_EXAMPLE_SPOT = COLUMNS_EXAMPLE_SPOT_DUO

_SPOT_TONES = {
    "grammar": (BLUE_WASH, BLUE, BLUE_DARK),
    "dialogue": (AMBER_WASH, AMBER_ACCENT, AMBER_DARK),
    "vocab": (GREEN_WASH, GREEN_ACCENT, GREEN_DARK),
}

_CALLOUT_ID = [6000]


def _set_cell_valign(cell, val: str = "center") -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn("w:vAlign")):
        tcPr.remove(old)
    va = OxmlElement("w:vAlign")
    va.set(qn("w:val"), val)
    tcPr.append(va)


def _set_row_cant_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    if trPr.find(qn("w:cantSplit")) is None:
        trPr.append(OxmlElement("w:cantSplit"))


def _place_spot_portrait(cell, img_path: Path, alt: str, max_w_cm: float, max_h_cm: float, valign: str) -> None:
    from PIL import Image

    gb.cell_margins(cell, 10, 10, 10, 10)
    _set_cell_valign(cell, valign)
    p = cell.paragraphs[0]
    p.style = cell.part.styles["GT_Figure"]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    with Image.open(img_path) as im_check:
        iw, ih = im_check.size
    ratio = iw / max(ih, 1)
    w_cm = min(max_w_cm, max_h_cm * ratio)
    pic = p.add_run().add_picture(str(img_path), width=Cm(w_cm))
    if alt:
        pic._inline.docPr.set("descr", alt)


def _add_oval_callout(
    host_p,
    parent_cell,
    doc,
    turn: dict,
    tail_dir: str,
    fill_hex: str,
    border_hex: str,
    dark_hex: str,
    max_w_cm: float = 4.9,
    min_w_cm: float = 3.8,
    font_pt: float = 8.5,
) -> None:
    """Insert a compact inline MS Word DrawingML wedgeEllipseCallout with native w:ruby furigana."""
    EMU = 360000
    speaker = (turn.get("speaker") or "").strip()
    extra_texts = list(turn.get("extra_texts") or [])
    raw_units = _measure(turn["text"])
    for ex in extra_texts:
        raw_units = max(raw_units, _measure(ex))

    # Scale width/height tightly for compact half-page vignette (accepting smaller 7.8-8.5pt font)
    char_cm = 0.168 * (font_pt / 8.5)
    ideal_w = (raw_units * char_cm) / 0.70 + 0.85
    w_cm = max(min_w_cm, min(max_w_cm, ideal_w))
    eff_text_w = w_cm * 0.65
    est_lines = max(1, math.ceil((raw_units * char_cm) / max(eff_text_w, 1.0))) + len(extra_texts)
    if est_lines == 1:
        h_cm = 1.30
    elif est_lines == 2:
        h_cm = 1.80
    else:
        h_cm = 2.30

    cx = int(round(w_cm * EMU))
    cy = int(round(h_cm * EMU))
    eff_l = eff_r = eff_t = eff_b = 19050
    if tail_dir == "left":
        adj1, adj2 = -64000, 4000
        eff_l = int(round(cx * 0.16))
    elif tail_dir == "right":
        adj1, adj2 = 64000, 4000
        eff_r = int(round(cx * 0.16))
    elif tail_dir == "down_right":
        adj1, adj2 = 10000, 68000
        eff_b = int(round(cy * 0.22))
    elif tail_dir == "down_left":
        adj1, adj2 = -10000, 68000
        eff_b = int(round(cy * 0.22))
    else:
        adj1, adj2 = 0, 68000
        eff_b = int(round(cy * 0.22))

    _CALLOUT_ID[0] += 1
    sid = _CALLOUT_ID[0]
    descr = html.escape(f"Bong bóng thoại của {speaker}" if speaker else "Bong bóng thoại", quote=True)

    drawing_xml = (
        '<w:drawing '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        '<wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        f'<wp:effectExtent l="{eff_l}" t="{eff_t}" r="{eff_r}" b="{eff_b}"/>'
        f'<wp:docPr id="{sid}" name="SpeechBubble {sid}" descr="{descr}"/>'
        '<wp:cNvGraphicFramePr/>'
        '<a:graphic>'
        '<a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        '<wps:wsp><wps:cNvSpPr/>'
        '<wps:spPr>'
        f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="wedgeEllipseCallout">'
        '<a:avLst>'
        f'<a:gd name="adj1" fmla="val {adj1}"/>'
        f'<a:gd name="adj2" fmla="val {adj2}"/>'
        '</a:avLst>'
        '</a:prstGeom>'
        f'<a:solidFill><a:srgbClr val="{fill_hex}"/></a:solidFill>'
        f'<a:ln w="12700"><a:solidFill><a:srgbClr val="{border_hex}"/></a:solidFill></a:ln>'
        '</wps:spPr>'
        '<wps:txbx><w:txbxContent/></wps:txbx>'
        '<wps:bodyPr rot="0" vert="horz" wrap="square" '
        'lIns="36576" tIns="27432" rIns="36576" bIns="27432" anchor="ctr">'
        '<a:spAutoFit/>'
        '</wps:bodyPr>'
        '</wps:wsp>'
        '</a:graphicData>'
        '</a:graphic>'
        '</wp:inline>'
        '</w:drawing>'
    )
    drawing_el = parse_xml(drawing_xml)
    txbx_content = drawing_el.find(f".//{qn('w:txbxContent')}")

    def _new_txbx_para(space_before_pt: float = 0.0) -> Paragraph:
        p_el = OxmlElement("w:p")
        txbx_content.append(p_el)
        p = Paragraph(p_el, parent_cell)
        p.style = doc.styles["GT_Example"]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.left_indent = Cm(0)
        p.paragraph_format.right_indent = Cm(0)
        p.paragraph_format.space_before = Pt(space_before_pt)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        return p

    p0 = _new_txbx_para(0.0)
    gb.add_text(p0, turn["text"], size=font_pt, check=True)
    for extra in extra_texts:
        pe = _new_txbx_para(1.5)
        gb.add_text(pe, extra, size=font_pt, check=True)

    host_p.add_run()._r.append(drawing_el)


def _fill_example_zone(cell, doc, examples: list, start_no: int | None = None) -> int:
    """Populate the left half-page example column (numbered GT_Example, breaking 2-person — replies)."""
    gb.cell_margins(cell, 30, 30, 15, 130)
    _set_cell_valign(cell, "center")
    cur_no = start_no or 0
    if not examples:
        p = cell.paragraphs[0]
        p.style = doc.styles["GT_Example"]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        return cur_no
    for idx, ex in enumerate(examples):
        p = cell.paragraphs[0] if idx == 0 else cell.add_paragraph()
        p.style = doc.styles["GT_Example"]
        p.paragraph_format.left_indent = Cm(0.50)
        p.paragraph_format.first_line_indent = Cm(-0.42)
        p.paragraph_format.space_before = Pt(0 if idx == 0 else 3)
        p.paragraph_format.space_after = Pt(0)
        blk = ex if isinstance(ex, dict) else {"style": "GT_Example", "text": str(ex)}
        ex_no = None
        if start_no is not None and _should_number_grammar_example(blk["text"]):
            cur_no += 1
            ex_no = cur_no
        _write_example_para(p, blk, ex_no=ex_no)
    return cur_no


def render_example_spot(doc, block: dict, base_dir: Path, examples: list | None = None, start_no: int | None = None):
    """Side-by-side 2-half textbook layout: Left (8.7cm) GT_Example list + Right (8.0cm) oval bubbles & image."""
    turns = block.get("turns") or []
    if not turns:
        return None
    body = doc.element.body
    if len(body) > 0 and body[-1].tag == qn("w:tbl"):
        doc.add_paragraph(style="GT_Spacer")

    ex_list = list(examples) if examples is not None else list(block.get("examples") or [])

    if len(turns) == 1:
        turn = turns[0]
        fill_hex, accent_hex, text_hex = _bubble_palette(turn.get("speaker") or "", turn.get("tone") or "grammar")
        t = _new_table(doc, 1, COLUMNS_EXAMPLE_SPOT_SOLO)
        _set_row_cant_split(t.rows[0])

        _fill_example_zone(t.cell(0, 0), doc, ex_list, start_no=start_no)

        c_bub = t.cell(0, 1)
        gb.cell_margins(c_bub, 10, 10, 10, 10)
        _set_cell_valign(c_bub, "center")
        p_bub = c_bub.paragraphs[0]
        p_bub.style = doc.styles["GT_Figure"]
        p_bub.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_bub.paragraph_format.space_before = Pt(0)
        p_bub.paragraph_format.space_after = Pt(0)
        _add_oval_callout(
            p_bub, c_bub, doc, turn, "right", fill_hex, accent_hex, text_hex,
            max_w_cm=4.5, min_w_cm=3.8, font_pt=8.0,
        )

        _place_spot_portrait(t.cell(0, 2), base_dir / turn["img"], turn.get("alt") or "", 2.6, 2.5, "center")
        return t

    # Duo: Left column (8.7cm, merged vertically) = examples; Right half (4.0 + 4.0 = 8.0cm) = bubbles + 1 unified white-bg scene
    left_turn, right_turn = turns[0], turns[1]
    t = _new_table(doc, 2, COLUMNS_EXAMPLE_SPOT_DUO)
    _set_row_cant_split(t.rows[0])
    _set_row_cant_split(t.rows[1])

    left_zone = t.cell(0, 0).merge(t.cell(1, 0))
    _fill_example_zone(left_zone, doc, ex_list, start_no=start_no)

    # Row 0 right half: 2 compact oval speech bubbles side-by-side pointing down to each speaker
    lfill, laccent, ltext = _bubble_palette(left_turn.get("speaker") or "", left_turn.get("tone") or "grammar")
    c_l = t.cell(0, 1)
    gb.cell_margins(c_l, 10, 0, 10, 10)
    _set_cell_valign(c_l, "bottom")
    p_l = c_l.paragraphs[0]
    p_l.style = doc.styles["GT_Figure"]
    p_l.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_l.paragraph_format.space_before = Pt(0)
    p_l.paragraph_format.space_after = Pt(0)
    p_l.paragraph_format.keep_with_next = True
    _add_oval_callout(
        p_l, c_l, doc, left_turn, "down_right", lfill, laccent, ltext,
        max_w_cm=3.85, min_w_cm=3.45, font_pt=7.8,
    )

    rfill, raccent, rtext = _bubble_palette(right_turn.get("speaker") or "", right_turn.get("tone") or "dialogue")
    c_r = t.cell(0, 2)
    gb.cell_margins(c_r, 10, 0, 10, 10)
    _set_cell_valign(c_r, "bottom")
    p_r = c_r.paragraphs[0]
    p_r.style = doc.styles["GT_Figure"]
    p_r.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_r.paragraph_format.space_before = Pt(0)
    p_r.paragraph_format.space_after = Pt(0)
    p_r.paragraph_format.keep_with_next = True
    _add_oval_callout(
        p_r, c_r, doc, right_turn, "down_left", rfill, raccent, rtext,
        max_w_cm=3.85, min_w_cm=3.45, font_pt=7.8,
    )

    # Row 1 right half: Unified 2-character pure-white-bg illustration scaled cleanly to fit right half
    scene_img = block.get("scene_img")
    if scene_img:
        merged_img = t.cell(1, 1).merge(t.cell(1, 2))
        _place_spot_portrait(
            merged_img, base_dir / scene_img, block.get("scene_alt") or "Minh họa hai nhân vật trò chuyện",
            max_w_cm=6.4, max_h_cm=4.2, valign="top",
        )
    else:
        _place_spot_portrait(t.cell(1, 1), base_dir / left_turn["img"], left_turn.get("alt") or "", 3.2, 2.8, "top")
        _place_spot_portrait(t.cell(1, 2), base_dir / right_turn["img"], right_turn.get("alt") or "", 3.2, 2.8, "top")
    return t


# --- book ---------------------------------------------------------------------------------------

def _iter_texts(blocks: Iterable[dict]):
    for blk in blocks:
        if blk["type"] == "p":
            yield blk["text"]
        elif blk["type"] == "img":
            for b in blk.get("overlay_bubbles") or []:
                yield b.get("text", "")
        elif blk["type"] == "example_spot":
            for turn in blk.get("turns", []):
                yield turn.get("text", "")
                for extra in turn.get("extra_texts") or []:
                    yield extra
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
    skip_until = -1
    grammar_ex_no = 0
    for i, blk in enumerate(blocks):
        if i < skip_until:
            continue
        is_banner = blk["type"] == "table" and classify_table(blk) == "banner"
        if not started and not is_banner and (blk["type"] != "p" or blk["text"].strip()):
            open_section("Mục lục · Nhân vật")
        if blk["type"] == "img":
            render_image(doc, blk, base_dir)
        elif blk["type"] == "example_spot":
            ex_blocks = list(blk.get("examples") or [])
            if not ex_blocks:
                j = i + 1
                while (
                    j < len(blocks)
                    and blocks[j]["type"] == "p"
                    and blocks[j].get("style") == "GT_Example"
                    and len(ex_blocks) < 4
                ):
                    ex_blocks.append(blocks[j])
                    j += 1
                skip_until = j
            start_no = grammar_ex_no if gb.current_role_key() == "grammar" else None
            render_example_spot(doc, blk, base_dir, examples=ex_blocks, start_no=start_no)
            if start_no is not None:
                grammar_ex_no += sum(
                    1
                    for ex in ex_blocks
                    if _should_number_grammar_example(ex["text"] if isinstance(ex, dict) else str(ex))
                )
        elif blk["type"] == "table":
            if len(doc.element.body) > 0 and doc.element.body[-1].tag == qn("w:tbl") and not is_banner:
                doc.add_paragraph(style="GT_Spacer")
            if is_banner:
                m = _LESSON_RE.search(_cell_text(blk["rows"][0][0]))
                title = _next_title(blocks, i)
                open_section(f"第{m.group(1)}課　{title}" if m else title, int(m.group(1)) if m else None)
                in_lesson = after_banner = True
                grammar_ex_no = 0
            render_table(doc, blk, base_dir=base_dir)
        elif blk["text"].strip():
            is_title = blk["style"] == "GT_LessonTitle"
            if blk["style"] == "GT_Section":
                grammar_ex_no = 0
            new_page = False
            if is_title and not after_banner:
                if in_lesson:
                    open_section("付録　Phụ lục")
                    in_lesson = False
                else:
                    new_page = started
            render_blk = blk
            if (
                blk["style"] == "GT_Example"
                and gb.current_role_key() == "grammar"
                and _should_number_grammar_example(blk["text"])
            ):
                grammar_ex_no += 1
                render_blk = {**blk, "_ex_no": grammar_ex_no}
            p = render_paragraph(doc, render_blk, lesson_title=is_title and after_banner)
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
