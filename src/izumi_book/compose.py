"""Rebuild a codified booklet (JSON blocks) through the IZUMI BOOK design system.

A codified block list is *content*. This module recognises which component each block is
(banner, audio strip, pattern box, kanji card, data table...) and renders it with the same
helpers a hand-written booklet uses, instead of drawing every table as a generic grid.

Block format v2 (v1 files, without the optional keys, still build):
  {"type": "p", "style", "text", "runs"?: [[text, {"b","i","color"}], ...], "keep"?: stay with next}
  {"type": "img", "src", "w_cm", "alt"}
  {"type": "table", "widths_cm"?, "rows": [[{"fill", "span", "paras": [...]}, ...]]}
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm

from . import builder as gb
from .design import (
    BLUE,
    BLUE_DARK,
    BLUE_LIGHT,
    COLUMNS_AUDIO,
    COLUMNS_BANNER,
    COLUMNS_CULTURE,
    COLUMNS_KANJI_CARD,
    COLUMNS_TOC,
    CONTENT_W,
    GRADIENT_GEMINI,
    GREEN_DARK,
    GREEN_WASH,
    GREY,
    HAIRLINE,
    KANJI_BOX_CM,
    LEGACY_BLUE,
    LEGACY_BLUE_LIGHT,
    LEGACY_PLACEHOLDER_FILL,
    LEGACY_RED,
    PLACEHOLDER_FILL,
    RED,
    TABLE_COLUMNS,
)

_BANNER_LEFT = {RED, LEGACY_RED}
_BANNER_RIGHT = {BLUE, BLUE_DARK, LEGACY_BLUE}
_LIGHT_FILLS = {BLUE_LIGHT, LEGACY_BLUE_LIGHT, GREEN_WASH}
_PH_FILLS = {PLACEHOLDER_FILL, LEGACY_PLACEHOLDER_FILL}
from .postprocess import save_docx

_LESSON_RE = re.compile(r"第\s*(\d{1,2})\s*課")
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
_RED_HEADS = ("Mục tiêu bài học", "Từ vựng của bài")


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


def write_rich(p, block: dict, check: bool = True, bold: bool | None = None, color: str | None = None):
    text, tails = split_tails(block["text"])
    runs = block.get("runs")
    if runs and "".join(r[0] for r in runs) == block["text"]:
        left = len(text)
        for chunk, fmt in runs:
            part = chunk[:left]
            left -= len(part)
            if not part:
                break
            # Slanted kana/kanji are illegible in a textbook face: italics are for Vietnamese only.
            italic = True if fmt.get("i") and not _CJK_RE.search(part) else None
            gb.add_text(p, part, bold=True if fmt.get("b") else bold, italic=italic,
                        color=fmt.get("color") or color, check=False)
        if check:
            gb.check_text(text)
    else:
        gb.add_text(p, text, bold=bold, color=color, check=check)
    for tail in tails:
        tail = re.sub(r"\s", "\u00a0", tail)  # a signpost never breaks across lines
        gb.add_text(p, " " + tail, size=10.5, bold=True, color=RED if tail.startswith("♪") else BLUE, check=False)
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

def _is_japanese_passage(paras: list[dict]) -> bool:
    text = re.sub(r"\s", "", _strip_ruby("".join(p["text"] for p in paras)))
    return len(text) > 40 and len(_CJK_RE.findall(text)) / len(text) > 0.75


def classify_table(block: dict) -> str:
    rows = block["rows"]
    first = rows[0]
    fills = [c.get("fill") for c in first]
    if len(rows) == 1:
        if len(fills) == 2 and fills[0] in _BANNER_LEFT and fills[1] in _BANNER_RIGHT:
            return "banner"
        if len(first) == 1:
            if fills[0] in _PH_FILLS:
                return "placeholder"
            if fills[0] in _LIGHT_FILLS:
                return "pattern"
            paras = _cell_paras(first[0])
            styles = {p.get("style") for p in paras}
            if len(paras) == 1 and styles == {"GT_SubHead"}:
                return "heading"
            if "GT_Reading" in styles or "GT_SubHead" in styles or _is_japanese_passage(paras):
                return "reading"
            return "note"
        if fills[0] in _LIGHT_FILLS and len(_strip_ruby(_cell_text(first[0]))) == 1:
            return "kanji"
        if len(first) == 2 and fills[0] is None and fills[1] in _PH_FILLS:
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
    gb.gradient_bar(doc, CONTENT_W, height_pt=4.5, colors=GRADIENT_GEMINI)
    left, right = block["rows"][0]
    t = _new_table(doc, 1, COLUMNS_BANNER)
    for cell, data, fill in ((t.cell(0, 0), left, RED), (t.cell(0, 1), right, BLUE_DARK)):
        gb._clear(cell)
        gb.cell_margins(cell, 80, 80, 160, 160)
        _valign(cell)
        gb.shade(cell, fill)
        p = gb.para(cell, "GT_Body")
        p.paragraph_format.space_after = 0
        p.paragraph_format.keep_with_next = True
        text = " ".join(x["text"].strip() for x in _cell_paras(data))
        if fill == RED:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for part in re.split(r"(\d+)", text):
                if part:
                    gb.add_text(p, part, size=26 if part.isdigit() else 14, bold=True, color="FFFFFF", check=False)
        else:
            gb.add_text(p, text, size=18, bold=True, color="FFFFFF", check=False)


def _render_audio(doc, block):
    info, qr = block["rows"][0]
    t = _new_table(doc, 1, COLUMNS_AUDIO)
    a, b = t.cell(0, 0), t.cell(0, 1)
    edge = (6, BLUE)
    gb._clear(a)
    for i, blk in enumerate(_cell_paras(info)):
        gb.para(a, "GT_Note", blk["text"], bold=i == 0, color=BLUE_DARK if i == 0 else GREY, check=False)
    _fill_cell(b, qr, "GT_Placeholder", style="GT_Placeholder")
    gb.cell_borders(a, top=edge, bottom=edge, left=edge)
    gb.cell_borders(b, top=edge, bottom=edge, right=edge)
    gb.shade(b, PLACEHOLDER_FILL)
    for c in (a, b):
        gb.cell_margins(c, 60, 60, 120, 120)
        _valign(c)
    _min_height(t.rows[0], 2.6)


def _render_box(doc, block, kind: str):
    data = block["rows"][0][0]
    cell = gb.box(doc, {"pattern": "pattern", "note": "note"}.get(kind, "culture"))
    for blk in _cell_paras(data):
        st = blk.get("style", "GT_Note")
        if st in ("GT_TableText", "GT_Body"):
            # A formula is centred and large; prose that shares the box with it is not.
            is_formula = kind == "pattern" and len(_strip_ruby(blk["text"])) <= 60
            st = "GT_Pattern" if is_formula else "GT_Note"
        if kind == "reading" and st == "GT_Note" and _is_japanese_passage([blk]):
            st = "GT_Reading"
        write_rich(gb.para(cell, st), blk)
    if not _cell_paras(data):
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
    edge = (6, BLUE)
    gb.shade(cell, PLACEHOLDER_FILL)
    gb.cell_borders(cell, top=edge, bottom=edge, left=edge, right=edge)
    gb.cell_margins(cell, 60, 60, 160, 160)
    _valign(cell)
    _min_height(t.rows[0], height)


def _render_kanji(doc, block):
    cells = block["rows"][0]
    n_boxes = len(cells) - 2
    if n_boxes == 6:
        widths = COLUMNS_KANJI_CARD
    else:
        head = COLUMNS_KANJI_CARD[0]
        widths = (head,) + ((CONTENT_W - head) / (len(cells) - 1),) * (len(cells) - 1)
    t = _new_table(doc, 1, widths)
    heavy, light = (8, GREEN_DARK), (4, HAIRLINE)
    a = t.cell(0, 0)
    gb._clear(a)
    p = gb.para(a, "GT_TableText", _cell_text(cells[0]), size=44, color=GREEN_DARK, check=False)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    gb.shade(a, GREEN_WASH)
    gb.cell_borders(a, top=heavy, bottom=heavy, left=(18, GREEN_DARK), right=light)
    gb.cell_margins(a, 40, 40, 60, 60)
    b = t.cell(0, 1)
    gb._clear(b)
    for i, blk in enumerate(_cell_paras(cells[1])):
        gb.para(b, "GT_TableHead" if i == 0 else "GT_TableText", blk["text"], color=GREEN_DARK if i == 0 else None, check=False)
    gb.cell_borders(b, top=heavy, bottom=heavy, right=light if n_boxes else heavy)
    gb.cell_margins(b, 40, 40, 100, 60)
    if not n_boxes:
        _valign(b)
    for i in range(n_boxes):
        c = t.cell(0, 2 + i)
        _fill_cell(c, cells[2 + i])
        gb.cell_borders(c, top=heavy, bottom=heavy, left=light, right=heavy if i == n_boxes - 1 else light)
        gb.cell_margins(c, 0, 0, 0, 0)
    h = OxmlElement("w:trHeight")
    h.set(qn("w:val"), str(round(KANJI_BOX_CM * 567)))
    h.set(qn("w:hRule"), "exact")
    t.rows[0]._tr.get_or_add_trPr().append(h)


def _render_culture(doc, block):
    body, pic = block["rows"][0]
    t = _new_table(doc, 1, COLUMNS_CULTURE)
    a, b = t.cell(0, 0), t.cell(0, 1)
    _fill_cell(a, body, "GT_Note")
    _fill_cell(b, pic, "GT_Placeholder", style="GT_Placeholder")
    edge = (6, "BFD4EC")
    for c in (a, b):
        gb.cell_borders(c, top=edge, bottom=edge, left=edge, right=edge)
        gb.cell_margins(c, 100, 100, 140, 140)
    gb.shade(b, PLACEHOLDER_FILL)
    _valign(b)


def _measure(text: str) -> float:
    """Approximate set width of the longest line, in half-width characters."""
    return max((sum(2 if ord(ch) > 0x2E7F else 1 for ch in ln) for ln in _strip_ruby(text).split("\n")), default=0)


def _fit_headers(widths: list[float], header: list[dict]) -> list[float]:
    """No column may be narrower than the longest Vietnamese word of its header ("Nhóm" must not split)."""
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
        preset = TABLE_COLUMNS.get(tuple(_strip_ruby(_cell_text(c)) for c in rows[0]))
        if preset:
            return list(preset)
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
    need = [n ** 0.7 for n in need]  # damped, so one long cell cannot starve its neighbours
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


def _render_data(doc, block):
    rows = block["rows"]
    ncols = max(sum(c.get("span", 1) for c in r) for r in rows)
    fills = [c.get("fill") for c in rows[0] if _cell_text(c)]
    header = len(rows) > 1 and ncols > 1 and bool(fills) and all(f in _LIGHT_FILLS for f in fills)
    toc = not header and ncols == 3 and bool(_LESSON_RE.search(_strip_ruby(_cell_text(rows[0][0]))))
    t = _new_table(doc, len(rows), COLUMNS_TOC if toc else column_widths(block, ncols))
    # First column reads as a row label only when it is short; full sentences stay regular.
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
            pad = 80 if toc else 60
            gb.cell_margins(cell, pad, pad, 100, 100)
            if header and ri == 0:
                ps = _fill_cell(cell, data, "GT_TableHead", style="GT_TableHead")
                gb.shade(cell, BLUE_LIGHT)
                gb.cell_borders(cell, top=(8, BLUE), bottom=(8, BLUE))
            else:
                fmt = {}
                if toc:
                    fmt = {"color": (RED, None, BLUE)[cur], "bold": True if cur == 0 else None}
                elif cur == 0 and label_col:
                    fmt = {"bold": True, "color": BLUE_DARK}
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
    elif kind in ("pattern", "note", "reading"):
        _render_box(doc, block, kind)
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
        p = gb.para(doc, style, jp)
        if vn:
            gb.add_text(p, "　" + vn, size=16, bold=False, color=BLUE)
        return p
    m = _SECTION_RE.match(text)
    if m and (style == "GT_Section" or (style in ("GT_SubHead", "GT_Body") and len(text) < 80)):
        rest, tails = split_tails(m.group(3) or "")
        p = gb.section(doc, m.group(1), m.group(2), rest)
        for tail in tails:
            gb.add_text(p, " " + tail, size=10.5, bold=True, color=RED, check=False)
        return p
    if style == "GT_Dialogue" and (m := _DIALOGUE_RE.match(text)):
        p = gb.para(doc, style)
        gb.add_text(p, f"{m.group(1)}\t", size=10.5, color=BLUE, check=False)
        gb.add_text(p, f"{m.group(2)}\t", bold=True, check=False)
        gb.add_text(p, m.group(3))
        return p
    if _CAPTION_RE.match(text):
        return gb.para(doc, "GT_Caption", text)
    color = None
    if style == "GT_SubHead" and text.startswith(_RED_HEADS):
        color = RED
    elif style == "GT_Example" and _strip_ruby(text).lstrip().startswith("例"):
        color = BLUE
    p = write_rich(gb.para(doc, style), {**block, "text": text},
                   check=not _is_placeholder(style, text), color=color)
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
    # fade=False: every furigana present in the source is redrawn; unannotated kanji still warn.
    gb.set_lesson(2, {1: {"kanji": learned_kanji, "vocab": [], "extra": []},
                      2: {"kanji": "", "vocab": [], "extra": ruby_words}}, fade=False)

    def open_section(footer: str, lesson_no: int | None = None) -> None:
        if learned_by_lesson is not None:
            gb.STATE["learned"] = set(learned_by_lesson.get(lesson_no, learned_kanji))
            gb.STATE["fade"] = fade and lesson_no is not None
        # A book without front matter starts straight in its first lesson, not after a blank page.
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
                # The banner is the only reliable lesson boundary; titles and TOC rows also say 第n課.
                m = _LESSON_RE.search(_cell_text(blk["rows"][0][0]))
                title = _next_title(blocks, i)
                open_section(f"第{m.group(1)}課　{title}" if m else title, int(m.group(1)) if m else None)
                in_lesson = after_banner = True
            render_table(doc, blk)
        elif blk["text"].strip():
            is_title = blk["style"] == "GT_LessonTitle"
            new_page = False
            if is_title and not after_banner:
                if in_lesson:  # a title without banner after the lessons is the appendix
                    open_section("付録　Phụ lục")
                    in_lesson = False
                else:
                    new_page = started
            p = render_paragraph(doc, blk, lesson_title=is_title and after_banner)
            if new_page:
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
