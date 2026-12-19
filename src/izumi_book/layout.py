"""Document-level layout pass, run once on every DOCX at save time.

Component helpers only know about themselves; whitespace, pagination and OOXML validity are
properties of the *sequence* of components. This pass owns them, so every booklet script
(native, codified or legacy) ends up with the same rhythm:

* every table cell ends with a paragraph and every property element is in schema order;
* exactly one spacer after a table, none before a heading, no stray empty paragraphs;
* headings, header rows, pattern boxes and kanji cards stay with what they introduce;
* no paragraph hangs outside the page margin.
"""
from __future__ import annotations

from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from .design import (
    BLUE_LIGHT,
    GAP_AFTER_TABLE,
    GAP_BEFORE_TABLE,
    GAP_LINKED,
    GREEN_WASH,
    HEADING_STYLES,
    LEGACY_BLUE_LIGHT,
    PLACEHOLDER_FILL,
    ROLE_PASTELS,
    WRITE_ROW_CM,
)

SPACER_STYLE = "GT_Spacer"
KEEP_TOGETHER_MAX_ROWS = 6
LEAD_IN_MAX_CHARS = 120  # a short line right before a table or right after a section title introduces it

_PATTERN_FILLS = frozenset({BLUE_LIGHT, "E8F0FE", LEGACY_BLUE_LIGHT})
_KANJI_FILLS = frozenset({GREEN_WASH, "E6F4EA", BLUE_LIGHT, "E8F0FE", LEGACY_BLUE_LIGHT})

_TCPR = ("cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap", "tcMar",
         "textDirection", "tcFitText", "vAlign", "hideMark")
_TBLPR = ("tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize",
          "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook")
_PPR = ("pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr",
        "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap",
        "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd",
        "snapToGrid", "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc",
        "textDirection", "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr",
        "sectPr", "pPrChange")
_ORDERS = {"tcPr": _TCPR, "tblPr": _TBLPR, "pPr": _PPR}
_CONTENT_TAGS = ("w:drawing", "w:pict", "w:object", "w:br", "w:sectPr", "w:fldChar", "w:fldSimple",
                 "w:ruby", "w:bookmarkStart", "w:commentReference")


def _local(el) -> str:
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


def sort_properties(root) -> None:
    """Put pPr/tcPr/tblPr children in schema order; when a property is duplicated the last one wins."""
    for parent_name, order in _ORDERS.items():
        rank = {n: i for i, n in enumerate(order)}
        for pr in root.iter(qn(f"w:{parent_name}")):
            latest = {}
            for child in list(pr):
                latest[child.tag] = child
                pr.remove(child)
            for child in sorted(latest.values(), key=lambda c: rank.get(_local(c), len(order))):
                pr.append(child)


def ensure_cell_paragraphs(root) -> int:
    """A w:tc must end with a w:p, otherwise Word reports the file as corrupted."""
    fixed = 0
    for tc in root.iter(qn("w:tc")):
        blocks = [c for c in tc if c.tag != qn("w:tcPr")]
        if not blocks or blocks[-1].tag != qn("w:p"):
            tc.append(OxmlElement("w:p"))
            fixed += 1
    return fixed


def _text(el) -> str:
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


def _base_text(el) -> str:
    """Visible text without furigana."""
    skip = {t for rt in el.iter(qn("w:rt")) for t in rt.iter(qn("w:t"))}
    return "".join(t.text or "" for t in el.iter(qn("w:t")) if t not in skip)


def _is_blank(p) -> bool:
    return not _text(p).strip() and not any(next(p.iter(qn(t)), None) is not None for t in _CONTENT_TAGS)


def _ppr_flag(p, name: str) -> None:
    ppr = p.get_or_add_pPr()
    if ppr.find(qn(f"w:{name}")) is None:
        ppr.append(OxmlElement(f"w:{name}"))


def _keep_row(tr) -> None:
    for p in tr.iter(qn("w:p")):
        _ppr_flag(p, "keepNext")


def _rows(tbl):
    return tbl.findall(qn("w:tr"))


def _fills(tr) -> list[str | None]:
    out = []
    for tc in tr.findall(qn("w:tc")):
        shd = tc.find(f"{qn('w:tcPr')}/{qn('w:shd')}")
        out.append(shd.get(qn("w:fill")) if shd is not None else None)
    return out


def has_header_row(tbl) -> bool:
    rows = _rows(tbl)
    if len(rows) < 2:
        return False
    cells = rows[0].findall(qn("w:tc"))
    labelled = [f for f, tc in zip(_fills(rows[0]), cells) if _text(tc).strip()]
    return len(cells) > 1 and bool(labelled) and all(f in ROLE_PASTELS for f in labelled)


def is_kanji_card(tbl) -> bool:
    rows = _rows(tbl)
    if len(rows) != 1:
        return False
    cells = rows[0].findall(qn("w:tc"))
    if len(cells) < 2 or _fills(rows[0])[0] not in _KANJI_FILLS:
        return False
    return len(_base_text(cells[0]).strip()) == 1


def is_pattern_box(tbl) -> bool:
    rows = _rows(tbl)
    if len(rows) != 1:
        return False
    fl = _fills(rows[0])
    return len(fl) == 1 and fl[0] in _PATTERN_FILLS


def is_placeholder(tbl) -> bool:
    rows = _rows(tbl)
    return len(rows) == 1 and _fills(rows[0]) == [PLACEHOLDER_FILL]


def _next_table(tbl):
    """The table that follows with nothing but a spacer in between."""
    nxt = tbl.getnext()
    while nxt is not None and nxt.tag == qn("w:p") and _is_blank(nxt):
        nxt = nxt.getnext()
    return nxt if nxt is not None and nxt.tag == qn("w:tbl") else None


def _prev_table(tbl):
    prv = tbl.getprevious()
    while prv is not None and prv.tag == qn("w:p") and _is_blank(prv):
        prv = prv.getprevious()
    return prv if prv is not None and prv.tag == qn("w:tbl") else None


def introduces_next(tbl) -> bool:
    """Kanji card -> (stroke picture ->) compounds table, and pattern box -> explanation, are units."""
    if is_pattern_box(tbl):
        return True
    nxt = _next_table(tbl)
    if nxt is None or is_kanji_card(nxt):
        return False
    if is_kanji_card(tbl):
        return True
    prv = _prev_table(tbl)
    return is_placeholder(tbl) and prv is not None and is_kanji_card(prv)


def _paginate_table(tbl) -> None:
    rows = _rows(tbl)
    if has_header_row(tbl):
        tr_pr = rows[0].get_or_add_trPr()
        if tr_pr.find(qn("w:tblHeader")) is None:
            tr_pr.append(OxmlElement("w:tblHeader"))
        _keep_row(rows[0])
    if 1 < len(rows) <= KEEP_TOGETHER_MAX_ROWS:
        for tr in rows[:-1]:
            _keep_row(tr)
    elif len(rows) > KEEP_TOGETHER_MAX_ROWS:
        _keep_row(rows[1])
        _keep_row(rows[-2])
    if introduces_next(tbl):
        _keep_row(rows[0])


LATIN_BASELINE_PT = 4


def _set_space_after(p, pt: float) -> None:
    ppr = p.get_or_add_pPr()
    sp = ppr.find(qn("w:spacing"))
    if sp is None:
        sp = OxmlElement("w:spacing")
        ppr.append(sp)
    sp.set(qn("w:after"), str(int(pt * 20)))


def _base_width_cm(tc) -> float:
    """Estimated single-line width of a cell at 11 pt, furigana excluded."""
    return sum(0.44 if ord(ch) > 0x2E7F else 0.2 for ch in _base_text(tc))


def _has_cjk(el) -> bool:
    return any(ord(ch) > 0x2E7F for ch in _text(el))


def _compose_rows(tbl) -> None:
    """Give blank rows room to write in and put ruby / non-ruby cells on one baseline."""
    if not has_header_row(tbl):
        return
    for tr in _rows(tbl)[1:]:
        cells = tr.findall(qn("w:tc"))
        if not _text(tr).strip() and tr.find(f"{qn('w:trPr')}/{qn('w:trHeight')}") is None:
            h = OxmlElement("w:trHeight")
            h.set(qn("w:val"), str(round(WRITE_ROW_CM * 567)))
            h.set(qn("w:hRule"), "atLeast")
            tr.get_or_add_trPr().append(h)
        if next(tr.iter(qn("w:ruby")), None) is None:
            continue
        widths = [c.find(f"{qn('w:tcPr')}/{qn('w:tcW')}") for c in cells]
        if any(len(c.findall(qn("w:p"))) != 1 or w is None or _base_width_cm(c) > int(w.get(qn("w:w"))) / 567 - 0.4
               for c, w in zip(cells, widths)):
            continue  # wrapped text reads better from the top
        for tc in cells:
            if not _has_cjk(tc):  # the Latin face has a shallower descent than the Japanese one
                _set_space_after(tc.find(qn("w:p")), LATIN_BASELINE_PT)
            tc_pr = tc.get_or_add_tcPr()
            if tc_pr.find(qn("w:vAlign")) is None:
                va = OxmlElement("w:vAlign")
                va.set(qn("w:val"), "bottom")
                tc_pr.append(va)


def _spacer(style_id: str, pt: float, keep: bool):
    p = OxmlElement("w:p")
    ppr = p.get_or_add_pPr()
    st = OxmlElement("w:pStyle")
    st.set(qn("w:val"), style_id)
    ppr.append(st)
    if keep:
        ppr.append(OxmlElement("w:keepNext"))
    sp = OxmlElement("w:spacing")
    for k, v in (("before", "0"), ("after", "0"), ("line", str(int(pt * 20))), ("lineRule", "exact")):
        sp.set(qn(f"w:{k}"), v)
    ppr.append(sp)
    return p


def _ensure_spacer_style(doc) -> str:
    for st in doc.styles:
        if st.name == SPACER_STYLE:
            return st.style_id
    st = doc.styles.add_style(SPACER_STYLE, WD_STYLE_TYPE.PARAGRAPH)
    st.base_style = doc.styles["Normal"]
    st.font.size = Pt(2)
    return st.style_id


def normalize_flow(doc) -> None:
    """Own all vertical whitespace between body-level blocks."""
    body = doc.element.body
    names = {st.style_id: st.name for st in doc.styles}
    spacer_id = _ensure_spacer_style(doc)

    for p in body.findall(qn("w:p")):
        if _is_blank(p):
            body.remove(p)

    def is_heading(p) -> bool:
        ps = p.find(f"{qn('w:pPr')}/{qn('w:pStyle')}")
        return ps is not None and names.get(ps.get(qn("w:val"))) in HEADING_STYLES

    for tbl in body.findall(qn("w:tbl")):
        prev = tbl.getprevious()
        if prev is not None and prev.tag == qn("w:p") and _text(prev).strip() and not is_heading(prev):
            lead_in = len(_text(prev)) <= LEAD_IN_MAX_CHARS
            if lead_in:
                _ppr_flag(prev, "keepNext")
            tbl.addprevious(_spacer(spacer_id, GAP_BEFORE_TABLE, keep=lead_in))
        nxt = tbl.getnext()
        if nxt is None or nxt.tag not in (qn("w:p"), qn("w:tbl")):
            if nxt is not None:  # table directly before the final sectPr
                tbl.addnext(_spacer(spacer_id, 2, False))
            continue
        if nxt.tag == qn("w:p"):
            if is_heading(nxt):
                continue  # headings bring their own space_before
            if not _text(nxt).strip():
                continue  # section / page break carrier
        linked = introduces_next(tbl)
        pt = GAP_LINKED if linked and not is_pattern_box(tbl) else GAP_AFTER_TABLE
        tbl.addnext(_spacer(spacer_id, pt, keep=linked))


def keep_lead_ins(doc) -> None:
    """A section title plus one short note must not be stranded at the foot of a page."""
    names = {st.style_id: st.name for st in doc.styles}
    for p in doc.element.body.findall(qn("w:p")):
        ps = p.find(f"{qn('w:pPr')}/{qn('w:pStyle')}")
        nxt = p.getnext()
        if (nxt is not None and nxt.tag == qn("w:p") and next(nxt.iter(qn("w:drawing")), None) is not None
                and 0 < len(_text(p)) <= LEAD_IN_MAX_CHARS):
            _ppr_flag(p, "keepNext")  # "look at the picture and..." belongs with the picture
        if (ps is not None and names.get(ps.get(qn("w:val"))) == "GT_Section" and nxt is not None
                and nxt.tag == qn("w:p") and 0 < len(_text(nxt)) <= LEAD_IN_MAX_CHARS):
            _ppr_flag(nxt, "keepNext")


def shrink_break_carriers(doc) -> None:
    """Paragraphs that only carry a section/page break must not take a visible line."""
    for p in doc.element.body.findall(qn("w:p")):
        if _text(p).strip() or p.find(f"{qn('w:pPr')}/{qn('w:sectPr')}") is None:
            continue
        if next(p.iter(qn("w:drawing")), None) is not None:
            continue
        ppr = p.get_or_add_pPr()
        sp = ppr.find(qn("w:spacing"))
        if sp is None:
            sp = OxmlElement("w:spacing")
            ppr.append(sp)
        for k, v in (("before", "0"), ("after", "0"), ("line", "20"), ("lineRule", "exact")):
            sp.set(qn(f"w:{k}"), v)


def clamp_hanging_indents(doc) -> int:
    """Pull back first lines that would start left of the margin."""
    style_ind = {}
    for st in doc.styles:
        if st.type == WD_STYLE_TYPE.PARAGRAPH:
            pf = st.paragraph_format
            style_ind[st.style_id] = (pf.left_indent or 0, pf.first_line_indent or 0)
    fixed = 0
    for p in doc.element.body.iter(qn("w:p")):
        ppr = p.find(qn("w:pPr"))
        ind = ppr.find(qn("w:ind")) if ppr is not None else None
        if ind is None:
            continue
        ps = ppr.find(qn("w:pStyle"))
        base_left, base_first = style_ind.get(ps.get(qn("w:val")) if ps is not None else "", (0, 0))
        left = ind.get(qn("w:left"), ind.get(qn("w:start")))
        left_tw = int(left) if left is not None else int(base_left / 635)
        hanging = ind.get(qn("w:hanging"))
        first = ind.get(qn("w:firstLine"))
        first_tw = -int(hanging) if hanging is not None else int(first) if first is not None else int(base_first / 635)
        if left_tw + first_tw < 0 <= left_tw:
            ind.attrib.pop(qn("w:firstLine"), None)
            ind.set(qn("w:hanging"), str(left_tw))
            fixed += 1
    return fixed


def apply_layout(doc) -> None:
    body = doc.element.body
    ensure_cell_paragraphs(body)
    normalize_flow(doc)
    keep_lead_ins(doc)
    shrink_break_carriers(doc)
    clamp_hanging_indents(doc)
    for tbl in body.findall(qn("w:tbl")):
        _paginate_table(tbl)
        _compose_rows(tbl)
    sort_properties(body)
    sort_properties(doc.styles.element)
