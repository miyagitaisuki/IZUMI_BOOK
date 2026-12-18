# -*- coding: utf-8 -*-
import re, os, zipfile, shutil, tempfile
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn
from docx.oxml import OxmlElement, parse_xml

FONT_JP = "UD Digi Kyokasho NP"
FONT_VN = "Times New Roman"
BLUE = "1F5FAD"
BLUE_DARK = "143F73"
BLUE_LIGHT = "E3EEF9"
RED = "C8102E"
GREY = "595959"
CONTENT_W = 16.7
RUBY_RATIO = 0.66
RUBY_MIN_PT = 8
BOOK_TITLE = "IZUMI BOOK · Giáo trình Tiếng Nhật Hiện đại"

KANJI = r"一-龯々〆ヶ"
RUBY_RE = re.compile(r"([" + KANJI + r"]+)\{([^}]+)\}")
BARE_KANJI_RE = re.compile(r"[" + KANJI + r"]")

def _hex(c):
    return RGBColor.from_string(c)

def _set_fonts(rpr_owner_font, ascii_font=FONT_VN, ea_font=FONT_JP):
    rpr = rpr_owner_font.element.get_or_add_rPr() if hasattr(rpr_owner_font, "element") else rpr_owner_font
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)
    rfonts.set(qn("w:cs"), ascii_font)
    rfonts.set(qn("w:eastAsia"), ea_font)

STYLE_SPECS = {
    "GT_Body": (12, False, None, None, 0, 4, {}),
    "GT_LessonTitle": (26, True, BLUE_DARK, None, 6, 2, {}),
    "GT_LessonGoal": (12, False, None, None, 0, 2, {"left": 0.4}),
    "GT_Section": (18, True, BLUE, None, 14, 6, {"keep": True}),
    "GT_SubHead": (14, True, BLUE_DARK, None, 8, 3, {"keep": True}),
    "GT_Instruction": (12, True, None, None, 6, 3, {"keep": True}),
    "GT_Dialogue": (14, False, None, None, 0, 3, {"left": 3.0, "hanging": 3.0}),
    "GT_Scene": (12, False, GREY, None, 4, 4, {"italic": True}),
    "GT_Example": (12, False, None, None, 0, 2, {"left": 1.0}),
    "GT_Exercise": (12, False, None, None, 0, 3, {"left": 1.0, "hanging": 0.6}),
    "GT_Pattern": (16, True, BLUE_DARK, "center", 2, 2, {}),
    "GT_Note": (11, False, None, None, 0, 3, {}),
    "GT_TableText": (11, False, None, None, 1, 1, {}),
    "GT_TableHead": (11, True, BLUE_DARK, None, 1, 1, {}),
    "GT_Placeholder": (10.5, False, BLUE, "center", 2, 2, {"italic": True}),
    "GT_Reading": (14, False, None, None, 0, 4, {"first": 0.7}),
    "GT_TOC": (13, False, None, None, 2, 2, {}),
    "GT_Guide": (11, False, None, None, 0, 3, {}),
    "GT_GuideHead": (14, True, RED, None, 10, 4, {"keep": True}),
}

def setup_document():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin, sec.right_margin = Cm(2.4), Cm(1.9)
    sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(2.0)
    sec.header_distance = sec.footer_distance = Cm(1.0)
    st_el = doc.settings.element
    st_el.insert(0, OxmlElement("w:mirrorMargins"))
    doc.settings.odd_and_even_pages_header_footer = True
    normal = doc.styles["Normal"]
    normal.font.size = Pt(12)
    _set_fonts(normal)
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = Pt(0)
    rpr = normal.element.get_or_add_rPr()
    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), "vi-VN")
    lang.set(qn("w:eastAsia"), "ja-JP")
    rpr.append(lang)
    for name, (size, bold, color, align, sb, sa, ex) in STYLE_SPECS.items():
        st = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        st.base_style = normal
        st.quick_style = True
        st.font.size = Pt(size)
        st.font.bold = bold
        if ex.get("italic"):
            st.font.italic = True
        if color:
            st.font.color.rgb = _hex(color)
        _set_fonts(st)
        pf = st.paragraph_format
        pf.space_before, pf.space_after = Pt(sb), Pt(sa)
        if align == "center":
            pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if "left" in ex:
            pf.left_indent = Cm(ex["left"])
        if "hanging" in ex:
            pf.first_line_indent = Cm(-ex["hanging"])
        if "first" in ex:
            pf.first_line_indent = Cm(ex["first"])
        if ex.get("keep"):
            pf.keep_with_next = True
    dl = doc.styles["GT_Dialogue"].paragraph_format.tab_stops
    dl.add_tab_stop(Cm(0.7))
    dl.add_tab_stop(Cm(3.0))
    ex = doc.styles["GT_Exercise"].paragraph_format.tab_stops
    ex.add_tab_stop(Cm(1.0))
    return doc

def _rpr(size=None, bold=None, color=None, italic=None):
    rpr = OxmlElement("w:rPr")
    rf = OxmlElement("w:rFonts")
    for k, v in (("w:ascii", FONT_VN), ("w:hAnsi", FONT_VN), ("w:cs", FONT_VN), ("w:eastAsia", FONT_JP)):
        rf.set(qn(k), v)
    rpr.append(rf)
    if bold:
        rpr.append(OxmlElement("w:b"))
    if italic:
        rpr.append(OxmlElement("w:i"))
    if color:
        c = OxmlElement("w:color")
        c.set(qn("w:val"), color)
        rpr.append(c)
    if size:
        for tag in ("w:sz", "w:szCs"):
            s = OxmlElement(tag)
            s.set(qn("w:val"), str(int(round(size * 2))))
            rpr.append(s)
    return rpr

def _plain_run(p, text, size, bold, color, italic):
    r = p.add_run(text)
    if size:
        r.font.size = Pt(size)
    if bold is not None:
        r.font.bold = bold
    if italic is not None:
        r.font.italic = italic
    if color:
        r.font.color.rgb = _hex(color)
    return r

def _ruby_run(p, base, reading, size, bold, color):
    base_hps = int(round(size * 2))
    rt_hps = max(int(round(base_hps * RUBY_RATIO)), int(RUBY_MIN_PT * 2))
    raise_hps = int(round(0.85 * base_hps + 0.3 * rt_hps))
    r = OxmlElement("w:r")
    ruby = OxmlElement("w:ruby")
    pr = OxmlElement("w:rubyPr")
    for tag, val in (("w:rubyAlign", "center"), ("w:hps", rt_hps), ("w:hpsRaise", raise_hps),
                     ("w:hpsBaseText", base_hps), ("w:lid", "ja-JP")):
        e = OxmlElement(tag)
        e.set(qn("w:val"), str(val))
        pr.append(e)
    ruby.append(pr)
    rt = OxmlElement("w:rt")
    rr = OxmlElement("w:r")
    rr.append(_rpr(rt_hps / 2, None, color))
    t = OxmlElement("w:t")
    t.text = reading
    rr.append(t)
    rt.append(rr)
    ruby.append(rt)
    rb = OxmlElement("w:rubyBase")
    br = OxmlElement("w:r")
    br.append(_rpr(size, bold, color))
    t2 = OxmlElement("w:t")
    t2.text = base
    br.append(t2)
    rb.append(br)
    ruby.append(rb)
    r.append(ruby)
    p._p.append(r)

STATE = {"lesson": 0, "learned": set(), "allowed": set(), "fade": True}
WARNINGS = []

def set_lesson(n, syllabus, fade=True):
    STATE["lesson"] = n
    STATE["fade"] = fade
    STATE["learned"] = set("".join(syllabus[k].get("kanji", "") for k in syllabus if k < n))
    STATE["allowed"] = set()
    for k in syllabus:
        if k <= n:
            STATE["allowed"] |= set(syllabus[k].get("vocab", [])) | set(syllabus[k].get("extra", []))

def add_text(p, text, size=None, bold=None, color=None, italic=None, check=True):
    if size is None:
        size = p.style.font.size.pt if p.style.font.size else 12
        eff_size = None
    else:
        eff_size = size
    if bold is None and p.style.font.bold:
        rb_bold = True
    else:
        rb_bold = bold
    rb_color = color or (str(p.style.font.color.rgb) if p.style.font.color and p.style.font.color.rgb else None)
    pos = 0
    for m in RUBY_RE.finditer(text):
        if m.start() > pos:
            _plain_run(p, text[pos:m.start()], eff_size, bold, color, italic)
        base, reading = m.group(1), m.group(2)
        if check and STATE["allowed"] and base not in STATE["allowed"]:
            WARNINGS.append(f"[Bài {STATE['lesson']}] Từ ngoài danh sách kiểm soát: {base}{{{reading}}}")
        if STATE["fade"] and all(ch in STATE["learned"] for ch in base):
            _plain_run(p, base, eff_size, bold, color, italic)
        else:
            _ruby_run(p, base, reading, size, rb_bold, rb_color)
        pos = m.end()
    if pos < len(text):
        _plain_run(p, text[pos:], eff_size, bold, color, italic)
    leftover = [ch for ch in BARE_KANJI_RE.findall(RUBY_RE.sub("", text)) if ch not in STATE["learned"]]
    if leftover and check:
        WARNINGS.append(f"[Bài {STATE['lesson']}] Chữ Hán thiếu furigana: {''.join(leftover)} trong: {text}")
    return p

def para(container, style, text="", **kw):
    p = container.add_paragraph(style=style)
    if text:
        add_text(p, text, **kw)
    return p

def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)

def cell_borders(cell, **edges):
    tcPr = cell._tc.get_or_add_tcPr()
    b = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        e = OxmlElement(f"w:{edge}")
        spec = edges.get(edge)
        if spec:
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), str(spec[0]))
            e.set(qn("w:color"), spec[1])
        else:
            e.set(qn("w:val"), "nil")
        b.append(e)
    tcPr.append(b)

def cell_margins(cell, top=60, bottom=60, left=120, right=120):
    for name, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        if isinstance(val, float) and 0 < val < 5.0:
            WARNINGS.append(f"cell_margins({name}={val}) nhận float < 5.0 (có thể nhầm cm thay vì dxa)")
    tcPr = cell._tc.get_or_add_tcPr()
    m = OxmlElement("w:tcMar")
    for k, v in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        e = OxmlElement(f"w:{k}")
        e.set(qn("w:w"), str(int(v)))
        e.set(qn("w:type"), "dxa")
        m.append(e)
    tcPr.append(m)

def table_no_borders(table):
    tblPr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "nil")
        b.append(e)
    tblPr.append(b)

def set_col_widths(table, widths_cm):
    tot = sum(widths_cm)
    if tot > CONTENT_W:
        widths_cm = [w * CONTENT_W / tot for w in widths_cm]
    table.autofit = False
    tblPr = table._tbl.tblPr
    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    tblPr.append(lay)
    grid = table._tbl.tblGrid
    for i, gc in enumerate(grid.findall(qn("w:gridCol"))):
        gc.set(qn("w:w"), str(int(widths_cm[i] * 567)))
    for row in table.rows:
        trPr = row._tr.get_or_add_trPr()
        if trPr.find(qn("w:cantSplit")) is None:
            trPr.append(OxmlElement("w:cantSplit"))
        for i, c in enumerate(row.cells):
            c.width = Cm(widths_cm[i])

def _clear(cell):
    cell.paragraphs[0]._p.getparent().remove(cell.paragraphs[0]._p)

def box(doc, kind="pattern", width=CONTENT_W):
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, [width])
    c = t.cell(0, 0)
    _clear(c)
    cell_margins(c, 100, 100, 180, 180)
    if kind == "pattern":
        shade(c, BLUE_LIGHT)
        cell_borders(c, top=(8, BLUE), bottom=(8, BLUE), left=(8, BLUE), right=(8, BLUE))
    elif kind == "note":
        shade(c, "FFF5F6")
        cell_borders(c, top=(12, RED), bottom=(12, RED), left=(12, RED), right=(12, RED))
    else:
        shade(c, "F8FBFF")
        cell_borders(c, top=(12, BLUE), bottom=(12, BLUE), left=(12, BLUE), right=(12, BLUE))
    return c

def placeholder(doc, code, desc, height_cm=4.0, width=CONTENT_W, ratio=None):
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, [width])
    c = t.cell(0, 0)
    _clear(c)
    shade(c, "F4F8FC")
    d = (6, BLUE)
    cell_borders(c, top=d, bottom=d, left=d, right=d)
    trPr = t.rows[0]._tr.get_or_add_trPr()
    h = OxmlElement("w:trHeight")
    h.set(qn("w:val"), str(int(height_cm * 567)))
    h.set(qn("w:hRule"), "exact")
    trPr.append(h)
    tcPr = c._tc.get_or_add_tcPr()
    va = OxmlElement("w:vAlign")
    va.set(qn("w:val"), "center")
    tcPr.append(va)
    if ratio is None:
        ratio = f"{round(width / height_cm, 1):g}:1 (ngang)" if width >= height_cm else f"1:{round(height_cm / width, 1):g} (dọc)"
    spec = f"Tỉ lệ khung: {ratio}. Nền trắng. Chỉ dùng chữ tiếng Nhật, không ghi chữ của ngôn ngữ khác."
    para(c, "GT_Placeholder", f"[HÌNH {code}] {desc} | {spec}", check=False)
    gap(doc)
    return c

def gap(doc, pt=4):
    p = doc.add_paragraph(style="GT_Body")
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = Pt(pt)
    return p

def lesson_banner(doc, no, title_jp, title_vn, goals):
    t = doc.add_table(rows=1, cols=2)
    table_no_borders(t)
    set_col_widths(t, [3.2, CONTENT_W - 3.2])
    a, b = t.cell(0, 0), t.cell(0, 1)
    for c in (a, b):
        _clear(c)
        cell_margins(c, 80, 80, 160, 160)
        tcPr = c._tc.get_or_add_tcPr()
        va = OxmlElement("w:vAlign")
        va.set(qn("w:val"), "center")
        tcPr.append(va)
    shade(a, RED)
    shade(b, BLUE)
    pa = para(a, "GT_Body")
    pa.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_text(pa, "第", size=14, bold=True, color="FFFFFF", check=False)
    add_text(pa, str(no), size=26, bold=True, color="FFFFFF", check=False)
    add_text(pa, "課", size=14, bold=True, color="FFFFFF", check=False)
    pb = para(b, "GT_Body")
    add_text(pb, f"B À I  {no}", size=18, bold=True, color="FFFFFF", check=False)
    p = para(doc, "GT_LessonTitle")
    add_text(p, title_jp)
    add_text(p, "　" + title_vn, size=20, bold=False, color=BLUE)
    _p_border(p, bottom=(18, BLUE))
    if goals:
        para(doc, "GT_SubHead", "Mục tiêu bài học", color=RED)
        for g in goals:
            para(doc, "GT_LessonGoal", "◆ " + g)

def _p_border(p, **edges):
    pPr = p._p.get_or_add_pPr()
    b = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right"):
        if edge in edges:
            sz, col = edges[edge]
            e = OxmlElement(f"w:{edge}")
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), str(sz))
            e.set(qn("w:space"), "4")
            e.set(qn("w:color"), col)
            b.append(e)
    pPr.append(b)

def section(doc, num, jp, vn):
    p = para(doc, "GT_Section")
    add_text(p, f"{num} ", color=RED, check=False)
    add_text(p, jp)
    add_text(p, "　" + vn, size=16, bold=False, color=BLUE_DARK, check=False)
    _p_border(p, bottom=(12, BLUE), left=(36, RED))
    return p

def subhead(doc, text, color=BLUE_DARK):
    return para(doc, "GT_SubHead", text, color=color)

def audio(p, code):
    add_text(p, f" ♪ {code}", size=10.5, bold=True, color=RED, check=False)

def dialogue(doc, lines):
    for i, (who, text) in enumerate(lines, 1):
        p = para(doc, "GT_Dialogue")
        add_text(p, f"{i}\t", size=10.5, color=BLUE, check=False)
        add_text(p, f"{who}：\t", bold=True, check=False)
        add_text(p, text)

def grid_table(doc, header, rows, widths, cat_rows=None, header_fill=BLUE_LIGHT):
    nrows = len(rows) + (1 if header else 0)
    t = doc.add_table(rows=nrows, cols=len(widths))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, widths)
    line = (4, "9DB7D9")
    ri = 0
    if header:
        for j, h in enumerate(header):
            c = t.cell(0, j)
            _clear(c)
            shade(c, header_fill)
            cell_borders(c, top=(8, BLUE), bottom=(8, BLUE))
            cell_margins(c)
            para(c, "GT_TableHead", h)
        ri = 1
    for r in rows:
        if r and r[0] == "#CAT":
            c = t.cell(ri, 0).merge(t.cell(ri, len(widths) - 1))
            for pp in list(c.paragraphs):
                pp._p.getparent().remove(pp._p)
            cell_borders(c, bottom=(6, BLUE))
            cell_margins(c, 100, 20)
            para(c, "GT_TableHead", "▍" + r[1], color=RED)
        else:
            for j, v in enumerate(r):
                c = t.cell(ri, j)
                _clear(c)
                cell_borders(c, bottom=line)
                cell_margins(c)
                if v.startswith("!!"):
                    pk = para(c, "GT_TableText", v[2:], size=26, color=BLUE_DARK, check=False)
                    pk.alignment = WD_ALIGN_PARAGRAPH.CENTER
                else:
                    para(c, "GT_TableText", v)
        ri += 1
    gap(doc)
    return t

def page_break(doc):
    p = doc.add_paragraph()
    p.add_run().add_break(WD_BREAK.PAGE)

def _page_field(run):
    for kind, txt in (("begin", None), (None, " PAGE "), ("end", None)):
        if kind:
            fc = OxmlElement("w:fldChar")
            fc.set(qn("w:fldCharType"), kind)
            run._r.append(fc)
        else:
            it = OxmlElement("w:instrText")
            it.set(qn("xml:space"), "preserve")
            it.text = txt
            run._r.append(it)

def _footer(ftr, text, odd):
    ftr.is_linked_to_previous = False
    f = ftr.paragraphs[0]
    for r in list(f.runs):
        r._r.getparent().remove(r._r)
    f.alignment = WD_ALIGN_PARAGRAPH.RIGHT if odd else WD_ALIGN_PARAGRAPH.LEFT
    if odd:
        add_text(f, text + "　", size=10, color=GREY, check=False)
        r = f.add_run()
        _page_field(r)
        r.font.size = Pt(12)
        r.font.bold = True
        r.font.color.rgb = _hex(BLUE)
    else:
        r = f.add_run()
        _page_field(r)
        r.font.size = Pt(12)
        r.font.bold = True
        r.font.color.rgb = _hex(BLUE)
        add_text(f, "　" + BOOK_TITLE, size=10, color=GREY, check=False)

_TAB_ID = [100]

def _thumb_tab(hdr, label, lesson_no, odd):
    hdr.is_linked_to_previous = False
    EMU = 360000
    w, h = int(0.9 * EMU), int(2.6 * EMU)
    y = int((3.0 + (lesson_no - 1) * 3.0) * EMU)
    _TAB_ID[0] += 1
    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    def run(txt, hp):
        return (f'<w:r><w:rPr><w:rFonts w:ascii="{FONT_VN}" w:hAnsi="{FONT_VN}" w:eastAsia="{FONT_JP}"/>'
                f'<w:b/><w:color w:val="FFFFFF"/><w:sz w:val="{hp}"/></w:rPr><w:t>{txt}</w:t></w:r>')
    pp = '<w:pPr><w:jc w:val="center"/><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
    align_str = "right" if odd else "left"
    xml = (
        f'<w:p {W} xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        f'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        f'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"><w:r><w:drawing>'
        f'<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="251659264" behindDoc="0" locked="1" layoutInCell="1" allowOverlap="1">'
        f'<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="page"><wp:align>{align_str}</wp:align></wp:positionH>'
        f'<wp:positionV relativeFrom="page"><wp:posOffset>{y}</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{w}" cy="{h}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
        f'<wp:docPr id="{_TAB_ID[0]}" name="ThumbTab {lesson_no}"/><wp:cNvGraphicFramePr/>'
        f'<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        f'<wps:wsp><wps:cNvSpPr/>'
        f'<wps:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f'<a:solidFill><a:srgbClr val="{RED}"/></a:solidFill><a:ln><a:noFill/></a:ln></wps:spPr>'
        f'<wps:txbx><w:txbxContent><w:p>{pp}{run(label, 14)}</w:p><w:p>{pp}{run(lesson_no, 32)}</w:p></w:txbxContent></wps:txbx>'
        f'<wps:bodyPr rot="0" vert="horz" wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="ctr"><a:noAutofit/></wps:bodyPr>'
        f'</wps:wsp></a:graphicData></a:graphic></wp:anchor></w:drawing></w:r></w:p>'
    )
    hdr.paragraphs[0]._p.addprevious(parse_xml(xml))

def start_section(doc, footer_text, lesson_no=None, first=False, odd_page=True):
    if first:
        sec = doc.sections[0]
    else:
        sec = doc.add_section(WD_SECTION.ODD_PAGE if odd_page else WD_SECTION.NEW_PAGE)
    _footer(sec.footer, footer_text, True)
    _footer(sec.even_page_footer, footer_text, False)
    if lesson_no:
        _thumb_tab(sec.header, "課", lesson_no, True)
        _thumb_tab(sec.even_page_header, "課", lesson_no, False)
    elif not first:
        for h in (sec.header, sec.even_page_header):
            h.is_linked_to_previous = False
    return sec

def level_tag(p, n):
    names = {1: "① Cơ bản", 2: "② Vận dụng", 3: "③ Giao tiếp"}
    add_text(p, " " + names[n], size=10, bold=True, color=BLUE, check=False)

def audio_qr(doc, lesson_no, tracks):
    t = doc.add_table(rows=1, cols=2)
    table_no_borders(t)
    set_col_widths(t, [13.7, 3.0])
    a, b = t.cell(0, 0), t.cell(0, 1)
    for c in (a, b):
        c.paragraphs[0]._p.getparent().remove(c.paragraphs[0]._p)
        cell_margins(c, 60, 60, 120, 120)
        va = OxmlElement("w:vAlign")
        va.set(qn("w:val"), "center")
        c._tc.get_or_add_tcPr().append(va)
    cell_borders(a, top=(6, BLUE), bottom=(6, BLUE), left=(6, BLUE))
    cell_borders(b, top=(6, BLUE), bottom=(6, BLUE), right=(6, BLUE))
    para(a, "GT_Note", f"♪ Audio Bài {lesson_no}: quét mã QR để mở thư mục nghe ({tracks}).", color=BLUE_DARK, bold=True, check=False)
    para(a, "GT_Note", "Giọng mỗi nhân vật cố định cho cả bộ sách (xem trang Nhân vật).", color=GREY, check=False)
    shade(b, "F4F8FC")
    trPr = t.rows[0]._tr.get_or_add_trPr()
    h = OxmlElement("w:trHeight")
    h.set(qn("w:val"), str(int(2.6 * 567)))
    h.set(qn("w:hRule"), "atLeast")
    trPr.append(h)
    para(b, "GT_Placeholder", f"[QR {lesson_no}]", check=False)
    gap(doc)

from .postprocess import save_docx


def set_book_title(title: str):
    global BOOK_TITLE
    BOOK_TITLE = title


def reset_state():
    STATE["lesson"] = 0
    STATE["learned"] = set()
    STATE["allowed"] = set()
    STATE["fade"] = True
    WARNINGS.clear()
    _TAB_ID[0] = 100


def vocab_table_4col(doc, rows):
    return grid_table(doc, ["Nhóm", "ことば", "Nghĩa", "＊"], rows, [3.2, 5.0, 7.3, 1.2])


def self_eval_table(doc, goals):
    rows = [[g, "", "", ""] for g in goals]
    return grid_table(doc, ["Tôi có thể…", "◎ Tốt", "○ Được", "△ Chưa"], rows, [11.0, 1.9, 1.9, 1.9])


def culture_box(doc, title, paragraphs, pic_code, pic_desc):
    t = doc.add_table(rows=1, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, [10.4, 6.3])
    c0, c1 = t.cell(0, 0), t.cell(0, 1)
    _clear(c0)
    _clear(c1)
    b = (6, "BFD4EC")
    cell_borders(c0, top=b, bottom=b, left=b, right=b)
    cell_borders(c1, top=b, bottom=b, left=b, right=b)
    cell_margins(c0, 100, 100, 140, 140)
    cell_margins(c1, 100, 100, 120, 120)
    shade(c1, "F4F8FC")
    para(c0, "GT_SubHead", title)
    for text in paragraphs:
        para(c0, "GT_Note", text)
    va = OxmlElement("w:vAlign")
    va.set(qn("w:val"), "center")
    c1._tc.get_or_add_tcPr().append(va)
    para(c1, "GT_Placeholder", f"[HÌNH {pic_code}] {pic_desc} | Nền trắng. Chỉ dùng chữ tiếng Nhật.", check=False)
    gap(doc)
    return t


def save_with_font_table(doc, out_path):
    save_docx(doc, out_path)
