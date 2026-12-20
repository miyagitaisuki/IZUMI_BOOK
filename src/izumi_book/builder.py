import io
import re
import struct
import zlib

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .config import (
    MAIN_CHARACTERS,
    SUPPORTING_CHARACTER_POLICY,
)
from .design import (
    AMBER_ACCENT,
    AMBER_DARK,
    AMBER_WASH,
    BANNER_GRADIENT_STOPS,
    BLUE,
    BLUE_DARK,
    COLUMNS_AUDIO,
    COLUMNS_BANNER,
    COLUMNS_CHARACTERS,
    COLUMNS_CULTURE,
    COLUMNS_SELF_EVAL,
    COLUMNS_TOC,
    COLUMNS_VOCAB,
    CONTENT_W,
    FONT_JP,
    FONT_VN,
    FONT_VN_LIGHT,
    FONT_VN_SEMIBOLD,
    GOOGLE_4,
    GRADIENT_BLUE_WHITE,
    GRADIENT_GEMINI,
    GREEN_ACCENT,
    GREEN_WASH,
    GREY,
    HAIRLINE,
    PLACEHOLDER_FILL,
    PREVIEW_BOOK_MAX,
    PREVIEW_BOOK_MIN,
    PREVIEW_BOOK_STEP,
    PREVIEW_ORANGE,
    PREVIEW_ORANGE_DARK,
    RED,
    RED_WASH,
    ROLES,
    SECTION_ICON,
    SECTION_ROLE,
    STYLE_SPECS,
)
from .icons import get_icon_bytes, list_icons

# JIS X 4051 / W3C JLReq textbook standard: 50% of base size, 4.5pt print floor
RUBY_RATIO = 0.50
RUBY_MIN_PT = 4.5
BOOK_TITLE = "IZUMI BOOK · Giáo trình Tiếng Nhật Hiện đại"

KANJI = r"一-龯々〆ヶ"
RUBY_RE = re.compile(r"([" + KANJI + r"]+)\{([^}]+)\}")
BARE_KANJI_RE = re.compile(r"[" + KANJI + r"]")


def _hex(c):
    return RGBColor.from_string(c)


def _rgb(h: str) -> tuple[int, int, int]:
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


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


def _use_current_word_layout(settings):
    """python-docx's template has no compatibilityMode, so Word lays it out as a Word 2007 file."""
    compat = settings.find(qn("w:compat"))
    if compat is None:
        compat = OxmlElement("w:compat")
        anchor = next(
            (
                settings.find(qn(f"w:{t}"))
                for t in (
                    "rsids",
                    "themeFontLang",
                    "clrSchemeMapping",
                    "shapeDefaults",
                    "decimalSymbol",
                    "listSeparator",
                )
                if settings.find(qn(f"w:{t}")) is not None
            ),
            None,
        )
        settings.append(compat) if anchor is None else anchor.addprevious(compat)
    for old in compat.findall(qn("w:compatSetting")):
        if old.get(qn("w:name")) == "compatibilityMode":
            compat.remove(old)
    mode = OxmlElement("w:compatSetting")
    for k, v in (
        ("name", "compatibilityMode"),
        ("uri", "http://schemas.microsoft.com/office/word"),
        ("val", "15"),
    ):
        mode.set(qn(f"w:{k}"), v)
    compat.append(mode)


def setup_document():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin, sec.right_margin = Cm(2.4), Cm(1.9)
    sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(2.0)
    sec.header_distance = sec.footer_distance = Cm(1.0)
    st_el = doc.settings.element
    st_el.insert(0, OxmlElement("w:mirrorMargins"))
    _use_current_word_layout(st_el)
    doc.settings.odd_and_even_pages_header_footer = True
    normal = doc.styles["Normal"]
    normal.font.size = Pt(11.5)
    _set_fonts(normal)
    normal.paragraph_format.line_spacing = 1.0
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
        if "line" in ex:
            pf.line_spacing_rule = WD_LINE_SPACING.AT_LEAST
            pf.line_spacing = Pt(ex["line"])
        pPr = st.element.get_or_add_pPr()
        if "border" in ex:
            _append_borders(pPr, ex["border"])
        if "outline" in ex:
            lvl = OxmlElement("w:outlineLvl")
            lvl.set(qn("w:val"), str(ex["outline"]))
            pPr.append(lvl)
    dl = doc.styles["GT_Dialogue"].paragraph_format.tab_stops
    dl.add_tab_stop(Cm(0.7))
    dl.add_tab_stop(Cm(3.0))
    ex = doc.styles["GT_Exercise"].paragraph_format.tab_stops
    ex.add_tab_stop(Cm(1.0))
    return doc


def _rpr(size=None, bold=None, color=None, italic=None, vn_font=FONT_VN, underline=None, underline_color=None):
    rpr = OxmlElement("w:rPr")
    rf = OxmlElement("w:rFonts")
    for k, v in (("w:ascii", vn_font), ("w:hAnsi", vn_font), ("w:cs", vn_font), ("w:eastAsia", FONT_JP)):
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
            s.set(qn("w:val"), str(round(size * 2)))
            rpr.append(s)
    if underline:
        u = OxmlElement("w:u")
        u.set(qn("w:val"), underline)
        if underline_color:
            u.set(qn("w:color"), underline_color)
        rpr.append(u)
    return rpr


def _plain_run(p, text, size, bold, color, italic, vn_font=None, underline=None, underline_color=None):
    r = p.add_run(text)
    if size:
        r.font.size = Pt(size)
    if bold is not None:
        r.font.bold = bold
    if italic is not None:
        r.font.italic = italic
    if color:
        r.font.color.rgb = _hex(color)
    rpr = r._r.get_or_add_rPr()
    if vn_font:
        _set_fonts(rpr, ascii_font=vn_font, ea_font=FONT_JP)
    if underline:
        u = OxmlElement("w:u")
        u.set(qn("w:val"), underline)
        if underline_color:
            u.set(qn("w:color"), underline_color)
        rpr.append(u)
    return r


def _ruby_run(p, base, reading, size, bold, color, vn_font=FONT_VN, underline=None, underline_color=None):
    base_hps = round(size * 2)
    rt_hps = max(round(base_hps * RUBY_RATIO), int(RUBY_MIN_PT * 2))
    raise_hps = round(0.85 * base_hps + 0.3 * rt_hps)
    r = OxmlElement("w:r")
    ruby = OxmlElement("w:ruby")
    pr = OxmlElement("w:rubyPr")
    for tag, val in (
        ("w:rubyAlign", "center"),
        ("w:hps", rt_hps),
        ("w:hpsRaise", raise_hps),
        ("w:hpsBaseText", base_hps),
        ("w:lid", "ja-JP"),
    ):
        e = OxmlElement(tag)
        e.set(qn("w:val"), str(val))
        pr.append(e)
    ruby.append(pr)
    rt = OxmlElement("w:rt")
    rr = OxmlElement("w:r")
    rr.append(_rpr(rt_hps / 2, None, color, vn_font=vn_font))
    t = OxmlElement("w:t")
    t.text = reading
    rr.append(t)
    rt.append(rr)
    ruby.append(rt)
    rb = OxmlElement("w:rubyBase")
    br = OxmlElement("w:r")
    br.append(_rpr(size, bold, color, vn_font=vn_font, underline=underline, underline_color=underline_color))
    t2 = OxmlElement("w:t")
    t2.text = base
    br.append(t2)
    rb.append(br)
    ruby.append(rb)
    r.append(ruby)
    p._p.append(r)


def validate_preview_book_code(book_code: int) -> int:
    """Validate spiral preview book code: multiples of 100 from 100 (Book 1) to 2100 (Book 21)."""
    if (
        isinstance(book_code, bool)
        or not isinstance(book_code, int)
        or book_code < PREVIEW_BOOK_MIN
        or book_code > PREVIEW_BOOK_MAX
        or book_code % PREVIEW_BOOK_STEP != 0
    ):
        raise ValueError(
            f"Invalid preview book_code={book_code!r}; expected multiple of "
            f"{PREVIEW_BOOK_STEP} in [{PREVIEW_BOOK_MIN}, {PREVIEW_BOOK_MAX}]"
        )
    return book_code


def preview_run(
    p,
    text: str,
    book_code: int,
    size=None,
    bold=None,
    color=None,
    italic=None,
    vn_font=None,
    check: bool = True,
):
    """Render an out-of-level vocab/grammar preview with orange dashed underline + superscript book code.

    Example: ``preview_run(p, "影響{えいきょう}", 1800)`` renders ``影響`` with ruby ``えいきょう``,
    an orange dashed underline beneath the base text (never under ruby), followed by superscript ``1800``.
    Out-of-level warnings are suppressed for explicitly tagged previews, while missing-furigana checks stay active.
    """
    code = validate_preview_book_code(book_code)
    if size is None:
        size = p.style.font.size.pt if p.style.font.size else 11.5
        eff_size = None
    else:
        eff_size = size
    rb_bold = True if (bold is None and p.style.font.bold) else bold
    rb_color = color or (str(p.style.font.color.rgb) if p.style.font.color and p.style.font.color.rgb else None)
    eff_vn = vn_font or FONT_VN
    pos = 0
    for m in RUBY_RE.finditer(text):
        if m.start() > pos:
            _plain_run(
                p,
                text[pos:m.start()],
                eff_size,
                bold,
                color,
                italic,
                vn_font=vn_font,
                underline="dash",
                underline_color=PREVIEW_ORANGE,
            )
        base, reading = m.group(1), m.group(2)
        if STATE["fade"] and all(ch in STATE["learned"] for ch in base):
            _plain_run(
                p,
                base,
                eff_size,
                bold,
                color,
                italic,
                vn_font=vn_font,
                underline="dash",
                underline_color=PREVIEW_ORANGE,
            )
        else:
            _ruby_run(
                p,
                base,
                reading,
                size,
                rb_bold,
                rb_color,
                vn_font=eff_vn,
                underline="dash",
                underline_color=PREVIEW_ORANGE,
            )
        pos = m.end()
    if pos < len(text):
        _plain_run(
            p,
            text[pos:],
            eff_size,
            bold,
            color,
            italic,
            vn_font=vn_font,
            underline="dash",
            underline_color=PREVIEW_ORANGE,
        )
    # Superscript book code placed AFTER <w:ruby> so it never collides with furigana.
    sup = p.add_run(str(code))
    sup.font.size = Pt(max(6.0, round(size * 0.56, 1)))
    sup.font.bold = True
    sup.font.color.rgb = _hex(PREVIEW_ORANGE_DARK)
    sup.font.superscript = True
    _set_fonts(sup._r.get_or_add_rPr(), ascii_font=FONT_VN_SEMIBOLD, ea_font=FONT_JP)
    if check:
        _check_bare_kanji(text)
    return p


def icon_run(
    p,
    name: str,
    height_mm: float = 4.0,
    trailing_space: bool = True,
    leading_space: bool = False,
):
    """Insert an inline Google Gradient pedagogy icon PNG scaled cleanly to ``height_mm``."""
    if leading_space:
        p.add_run(" ")
    r = p.add_run()
    r.add_picture(io.BytesIO(get_icon_bytes(name)), height=Cm(height_mm / 10.0))
    if trailing_space:
        p.add_run(" ")
    return r


STATE = {"lesson": 0, "learned": set(), "allowed": set(), "fade": True, "active_role": "grammar"}


def set_active_role(role_key: str) -> dict[str, str]:
    """Set the active section color role (must be a key in ROLES, default 'grammar')."""
    key = role_key if role_key in ROLES else "grammar"
    STATE["active_role"] = key
    return ROLES[key]


def current_role_key() -> str:
    """Return the active section role key (always a valid key in ROLES)."""
    key = STATE.get("active_role", "grammar")
    return key if key in ROLES else "grammar"


def current_role() -> dict[str, str]:
    """Return the active section role token dict (`accent`, `pastel`, `dark`)."""
    return ROLES[current_role_key()]
WARNINGS = []


def set_lesson(n, syllabus, fade=True):
    STATE["lesson"] = n
    STATE["fade"] = fade
    STATE["learned"] = set("".join(syllabus[k].get("kanji", "") for k in syllabus if k < n))
    STATE["allowed"] = set()
    for k in syllabus:
        if k <= n:
            STATE["allowed"] |= set(syllabus[k].get("vocab", [])) | set(syllabus[k].get("extra", []))


def add_text(p, text, size=None, bold=None, color=None, italic=None, check=True, vn_font=None):
    if size is None:
        size = p.style.font.size.pt if p.style.font.size else 11.5
        eff_size = None
    else:
        eff_size = size
    if bold is None and p.style.font.bold:
        rb_bold = True
    else:
        rb_bold = bold
    rb_color = color or (str(p.style.font.color.rgb) if p.style.font.color and p.style.font.color.rgb else None)
    eff_vn = vn_font or FONT_VN
    pos = 0
    for m in RUBY_RE.finditer(text):
        if m.start() > pos:
            _plain_run(p, text[pos:m.start()], eff_size, bold, color, italic, vn_font=vn_font)
        base, reading = m.group(1), m.group(2)
        if check and STATE["allowed"] and base not in STATE["allowed"]:
            WARNINGS.append(f"[Bài {STATE['lesson']}] Từ ngoài danh sách kiểm soát: {base}{{{reading}}}")
        if STATE["fade"] and all(ch in STATE["learned"] for ch in base):
            _plain_run(p, base, eff_size, bold, color, italic, vn_font=vn_font)
        else:
            _ruby_run(p, base, reading, size, rb_bold, rb_color, vn_font=eff_vn)
        pos = m.end()
    if pos < len(text):
        _plain_run(p, text[pos:], eff_size, bold, color, italic, vn_font=vn_font)
    if check:
        _check_bare_kanji(text)
    return p


def _check_bare_kanji(text):
    leftover = [ch for ch in BARE_KANJI_RE.findall(RUBY_RE.sub("", text)) if ch not in STATE["learned"]]
    if leftover:
        WARNINGS.append(f"[Bài {STATE['lesson']}] Chữ Hán thiếu furigana: {''.join(leftover)} trong: {text}")


def check_text(text):
    """Furigana / controlled-vocabulary checks for a paragraph that is drawn run by run."""
    for m in RUBY_RE.finditer(text):
        if STATE["allowed"] and m.group(1) not in STATE["allowed"]:
            WARNINGS.append(f"[Bài {STATE['lesson']}] Từ ngoài danh sách kiểm soát: {m.group(1)}{{{m.group(2)}}}")
    _check_bare_kanji(text)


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
    top, bottom, left, right = (
        round(v * 567) if isinstance(v, float) and 0 < v < 5.0 else v for v in (top, bottom, left, right)
    )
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
        gc.set(qn("w:w"), str(round(widths_cm[i] * 567)))
    for row in table.rows:
        trPr = row._tr.get_or_add_trPr()
        if trPr.find(qn("w:cantSplit")) is None:
            trPr.append(OxmlElement("w:cantSplit"))
        for i, c in enumerate(row.cells):
            c.width = Cm(widths_cm[i])


def _clear(cell):
    cell.paragraphs[0]._p.getparent().remove(cell.paragraphs[0]._p)


def _grad_fill_xml(colors, angle_deg: int = 0) -> str:
    """DrawingML <a:gradFill> XML snippet with evenly spaced stops (60000th of a degree)."""
    n = max(len(colors) - 1, 1)
    stops = "".join(
        f'<a:gs pos="{round(i * 100000 / n)}"><a:srgbClr val="{c}"/></a:gs>'
        for i, c in enumerate(colors)
    )
    return f'<a:gradFill rotWithShape="1"><a:gsLst>{stops}</a:gsLst><a:lin ang="{angle_deg * 60000}" scaled="1"/></a:gradFill>'


def _encode_rgb_png(width: int, height: int, raw_scanlines: bytes) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw_scanlines, 9))
        + chunk(b"IEND", b"")
    )


_GRAD_PNG_CACHE: dict[tuple, bytes] = {}


def _make_gradient_png(colors: tuple[str, ...], width: int = 400, height: int = 8) -> bytes:
    """Generate a smooth horizontal RGB gradient PNG using stdlib only (cached)."""
    key = ("grad", tuple(colors), width, height)
    if key in _GRAD_PNG_CACHE:
        return _GRAD_PNG_CACHE[key]
    rgbs = [_rgb(c) for c in colors]
    segs = max(len(rgbs) - 1, 1)
    row = bytearray([0])
    for x in range(width):
        t = (x / max(width - 1, 1)) * segs
        i = min(int(t), segs - 1)
        f = t - i
        r = round(rgbs[i][0] * (1 - f) + rgbs[i + 1][0] * f)
        g = round(rgbs[i][1] * (1 - f) + rgbs[i + 1][1] * f)
        b = round(rgbs[i][2] * (1 - f) + rgbs[i + 1][2] * f)
        row.extend((r, g, b))
    png = _encode_rgb_png(width, height, bytes(row) * height)
    _GRAD_PNG_CACHE[key] = png
    return png


def _smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _make_fade_bar_png(accent_hex: str, width: int = 640, height: int = 8) -> bytes:
    """Editorial hairline fade rule: solid accent (first 12%) easing smoothly to #FFFFFF via cubic smoothstep."""
    key = ("fade", accent_hex, width, height)
    if key in _GRAD_PNG_CACHE:
        return _GRAD_PNG_CACHE[key]
    ar, ag, ab = _rgb(accent_hex)
    row = bytearray([0])
    for x in range(width):
        ratio = x / max(width - 1, 1)
        f = 0.0 if ratio < 0.12 else _smoothstep((ratio - 0.12) / 0.80)
        r = round(ar * (1 - f) + 255 * f)
        g = round(ag * (1 - f) + 255 * f)
        b = round(ab * (1 - f) + 255 * f)
        row.extend((r, g, b))
    png = _encode_rgb_png(width, height, bytes(row) * height)
    _GRAD_PNG_CACHE[key] = png
    return png


def _make_banner_bg_png(width: int = 1336, height: int = 128) -> bytes:
    """Refined editorial Google/Gemini banner background (high-DPI, smoothstep gradient + hairline Google 4-color bar).

    Follows Google Gemini & Material 3 design principles:
    - Authoritative Google Blue 700 (#0B57D0) -> Gemini Blue (#3186FF) -> Periwinkle (#749BFF) -> soft Lavender (#9B72CB)
    - Smooth cubic interpolation (zero banding) + subtle top-right radial ambient glow
    - Anti-aliased rounded corners (alpha-blended against #FFFFFF)
    - Delicate 1px white divider between lesson number badge and title label
    - Crisp hairline 4-color Google signature strip (~3.5% height) separated by a clean white breathing gap
    """
    key = ("banner_bg", width, height)
    if key in _GRAD_PNG_CACHE:
        return _GRAD_PNG_CACHE[key]

    bar_h = max(round(height * 0.042), 4)
    gap_h = max(round(height * 0.018), 2)
    grad_h = height - bar_h - gap_h
    radius = round(height * 0.14)
    div_x = round(width * (COLUMNS_BANNER[0] / CONTENT_W))
    div_y0, div_y1 = round(grad_h * 0.24), round(grad_h * 0.76)

    # Google Gemini editorial stops from design.py SSOT
    stops = [
        (0.00, _rgb(BANNER_GRADIENT_STOPS[0])),
        (0.38, _rgb(BANNER_GRADIENT_STOPS[1])),
        (0.72, _rgb(BANNER_GRADIENT_STOPS[2])),
        (1.00, _rgb(BANNER_GRADIENT_STOPS[3])),
    ]
    google_rgbs = [_rgb(c) for c in GOOGLE_4]

    def sample_horiz(ratio: float) -> tuple[float, float, float]:
        for idx in range(len(stops) - 1):
            p0, c0 = stops[idx]
            p1, c1 = stops[idx + 1]
            if ratio <= p1:
                f = _smoothstep((ratio - p0) / max(p1 - p0, 1e-6))
                return (
                    c0[0] * (1 - f) + c1[0] * f,
                    c0[1] * (1 - f) + c1[1] * f,
                    c0[2] * (1 - f) + c1[2] * f,
                )
        return tuple(float(v) for v in stops[-1][1])

    horiz_grad = [sample_horiz(x / max(width - 1, 1)) for x in range(width)]

    # Subtle ambient glow centered near upper-right (Gemini light diffusion feel)
    gx_c, gy_c = width * 0.84, grad_h * 0.20
    glow_rx, glow_ry = width * 0.34, grad_h * 1.15

    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type None
        in_grad = y < grad_h
        in_gap = grad_h <= y < grad_h + gap_h
        dy_glow = ((y - gy_c) / glow_ry) ** 2 if in_grad else 99.0

        for x in range(width):
            # Signed distance coverage for anti-aliased rounded corners (1px feather)
            cov = 1.0
            cx = cy = None
            if x < radius and y < radius:
                cx, cy = radius - 0.5, radius - 0.5
            elif x >= width - radius and y < radius:
                cx, cy = width - radius - 0.5, radius - 0.5
            elif x < radius and y >= height - radius:
                cx, cy = radius - 0.5, height - radius - 0.5
            elif x >= width - radius and y >= height - radius:
                cx, cy = width - radius - 0.5, height - radius - 0.5
            if cx is not None:
                dist = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
                cov = max(0.0, min(1.0, radius - dist + 0.5))

            if cov <= 0.0:
                raw.extend((255, 255, 255))
                continue

            if in_grad:
                gr, gg, gb_ = horiz_grad[x]
                # Soft luminous top-right radial glow (max ~14% white lift)
                dx_glow = (x - gx_c) / glow_rx
                d2 = dx_glow * dx_glow + dy_glow
                if d2 < 1.0:
                    glow = 0.14 * ((1.0 - d2) ** 2)
                    gr = gr + (255.0 - gr) * glow
                    gg = gg + (255.0 - gg) * glow
                    gb_ = gb_ + (255.0 - gb_) * glow
                # Subtle hairline white divider between lesson badge & title
                if div_y0 <= y <= div_y1 and abs(x - div_x) <= 0:
                    gr = gr * 0.65 + 255.0 * 0.35
                    gg = gg * 0.65 + 255.0 * 0.35
                    gb_ = gb_ * 0.65 + 255.0 * 0.35
                cr, cg, cb = gr, gg, gb_
            elif in_gap:
                cr, cg, cb = 255.0, 255.0, 255.0
            else:
                idx = min(int(x * 4 / width), 3)
                cr, cg, cb = google_rgbs[idx]

            if cov < 1.0:
                cr = cr * cov + 255.0 * (1.0 - cov)
                cg = cg * cov + 255.0 * (1.0 - cov)
                cb = cb * cov + 255.0 * (1.0 - cov)
            raw.extend((round(cr), round(cg), round(cb)))

    png = _encode_rgb_png(width, height, bytes(raw))
    _GRAD_PNG_CACHE[key] = png
    return png


def _make_kanji_trace_png(border_hex: str = GREEN_ACCENT, box_px: int = 112, n: int = 6) -> bytes:
    """Exact 6:1 (6 x 1:1 square) Kanji tracing grid with 十字リーダー dashed crosshairs (pure stdlib)."""
    key = ("kanji_trace", border_hex, box_px, n)
    if key in _GRAD_PNG_CACHE:
        return _GRAD_PNG_CACHE[key]

    w = box_px * n
    h = box_px
    bc = _rgb(border_hex)
    div_c = (203, 213, 225)   # #CBD5E1 inner box divider
    dash_c = (189, 193, 198)  # #BDC1C6 十字リーダー crosshair
    mid = box_px // 2

    raw = bytearray()
    for y in range(h):
        raw.append(0)
        is_outer_y = y < 2 or y >= h - 2
        is_h_dash_row = abs(y - mid) == 0
        for x in range(w):
            if is_outer_y or x < 2 or x >= w - 2:
                raw.extend(bc)
                continue
            lx = x % box_px
            if x >= box_px and lx == 0:
                raw.extend(div_c)
                continue
            if (is_h_dash_row and 4 <= lx <= box_px - 5 and (lx // 6) % 2 == 0) or (
                lx == mid and 4 <= y <= h - 5 and (y // 6) % 2 == 0
            ):
                raw.extend(dash_c)
            else:
                raw.extend((255, 255, 255))

    png = _encode_rgb_png(w, h, bytes(raw))
    _GRAD_PNG_CACHE[key] = png
    return png


def allowed_decorative_pngs() -> set[bytes]:
    """All deterministic decorative PNGs generated by the engine (used by publication leak tests)."""
    pngs = {
        _make_gradient_png(GRADIENT_GEMINI),
        _make_gradient_png(GRADIENT_BLUE_WHITE),
        _make_banner_bg_png(),
        _make_kanji_trace_png(),
    }
    for role in ROLES.values():
        pngs.add(_make_fade_bar_png(role["accent"]))
    for stop in GRADIENT_GEMINI:
        pngs.add(_make_fade_bar_png(stop))
    for icon_name in list_icons():
        pngs.add(get_icon_bytes(icon_name))
    return pngs


def _add_behind_picture(p, png_bytes: bytes, width_cm: float, height_cm: float, name: str):
    """Embed a PNG behind text anchored flush to (column left, paragraph top)."""
    _TAB_ID[0] += 1
    pic = p.add_run().add_picture(io.BytesIO(png_bytes), width=Cm(width_cm), height=Cm(height_cm))
    inline = pic._inline
    cx = inline.extent.cx
    cy = inline.extent.cy
    graphic = inline.graphic
    parent = inline.getparent()
    anchor = parse_xml(
        f'<wp:anchor xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        f'distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="251658240" '
        f'behindDoc="1" locked="0" layoutInCell="0" allowOverlap="1">'
        f'<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="column"><wp:posOffset>0</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="paragraph"><wp:posOffset>0</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        f'<wp:effectExtent l="0" t="0" r="0" b="0"/>'
        f'<wp:wrapNone/>'
        f'<wp:docPr id="{_TAB_ID[0]}" name="{name}"/>'
        f'<wp:cNvGraphicFramePr/>'
        f'</wp:anchor>'
    )
    anchor.append(graphic)
    parent.replace(inline, anchor)
    return anchor


def gradient_bar(
    doc,
    width_cm: float = CONTENT_W,
    height_pt: float = 3.0,
    colors=GRADIENT_BLUE_WHITE,
    *,
    fade_accent: str | None = None,
    space_after_pt: float = 4.0,
):
    """Inline smooth gradient rule rendered as an embedded PNG for full Word/Docs/LibreOffice parity."""
    _TAB_ID[0] += 1
    p = doc.add_paragraph(style="GT_Spacer")
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after_pt)
    p.paragraph_format.line_spacing = Pt(max(height_pt, 2.0))
    p.paragraph_format.keep_with_next = True
    png = _make_fade_bar_png(fade_accent) if fade_accent else _make_gradient_png(tuple(colors))
    pic = p.add_run().add_picture(
        io.BytesIO(png),
        width=Cm(width_cm),
        height=Pt(height_pt),
    )
    pic._inline.docPr.set("name", f"GradientRule {_TAB_ID[0]}")
    return p


def _role_for_box(kind: str) -> dict[str, str]:
    if kind == "pattern":
        return ROLES["grammar"]
    if kind == "note":
        return ROLES["alert"]
    if kind in ("vocab", "green"):
        return ROLES["vocab"]
    return ROLES["dialogue"]


def box(doc, kind="pattern", width=CONTENT_W):
    role = _role_for_box(kind)
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, [width])
    c = t.cell(0, 0)
    _clear(c)
    cell_margins(c, 90, 90, 160, 140)
    shade(c, role["pastel"])
    cell_borders(c, left=(24, role["accent"]))
    return c


def reading_box(doc, paragraphs, title: str | None = None, width: float = CONTENT_W):
    """JLPT-style framed reading / passage-grammar box with centered bold title and crisp 4-sided border.

    If ``title`` is omitted and ``paragraphs`` has >= 2 lines where the first line is a bracketed
    header (e.g. ``【お知らせ】...``), that first line is automatically promoted to the centered bold title.
    """
    lines = [ln for ln in paragraphs if ln and ln.strip()]
    if not lines and not (title and title.strip()):
        return None
    eff_title = title
    body_lines = lines
    if eff_title is None and len(lines) >= 2 and lines[0].lstrip().startswith("【"):
        plain_first = RUBY_RE.sub(r"\1", lines[0]).strip()
        if "】" in plain_first and len(plain_first) <= 60 and "。" not in plain_first:
            eff_title = lines[0]
            body_lines = lines[1:]

    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, [width])
    c = t.cell(0, 0)
    _clear(c)
    shade(c, "FFFFFF")
    cell_borders(c, top=(8, GREY), bottom=(8, GREY), left=(8, GREY), right=(8, GREY))
    cell_margins(c, 130, 130, 180, 180)

    if eff_title:
        pt = para(c, "GT_Body", eff_title, bold=True)
        pt.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pt.paragraph_format.space_before = Pt(0)
        pt.paragraph_format.space_after = Pt(6)
        pt.paragraph_format.keep_with_next = True

    for idx, line in enumerate(body_lines):
        pb = para(c, "GT_Reading", line)
        if idx == len(body_lines) - 1:
            pb.paragraph_format.space_after = Pt(0)

    gap(doc)
    return t


def placeholder(doc, code, desc, height_cm=4.0, width=CONTENT_W, ratio=None):
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, [width])
    c = t.cell(0, 0)
    _clear(c)
    shade(c, PLACEHOLDER_FILL)
    role = current_role()
    cell_borders(c, top=(12, role["accent"]), bottom=(4, HAIRLINE), left=(4, HAIRLINE), right=(4, HAIRLINE))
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
    para(c, "GT_Placeholder", f"[HÌNH {code}] {desc} | {spec}", check=False, vn_font=FONT_VN_LIGHT)
    gap(doc)
    return c


def gap(doc, pt=4):
    p = doc.add_paragraph(style="GT_Body")
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = Pt(pt)
    return p


def _style_banner_table(t, lesson_no: int | str) -> None:
    """Apply Style v2 vertical Gemini blue->purple->pink gradient behind the 1x2 banner table."""
    trPr = t.rows[0]._tr.get_or_add_trPr()
    h = OxmlElement("w:trHeight")
    h.set(qn("w:val"), str(round(1.6 * 567)))
    h.set(qn("w:hRule"), "exact")
    trPr.append(h)


def lesson_banner(doc, no, title_jp, title_vn, goals):
    set_active_role("grammar")
    t = doc.add_table(rows=1, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, COLUMNS_BANNER)
    _style_banner_table(t, no)
    a, b = t.cell(0, 0), t.cell(0, 1)
    for c in (a, b):
        _clear(c)
        cell_margins(c, 0, 80, 120, 140)
        tcPr = c._tc.get_or_add_tcPr()
        va = OxmlElement("w:vAlign")
        va.set(qn("w:val"), "top")
        tcPr.append(va)

    pa = para(a, "GT_Body")
    pa.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pa.paragraph_format.space_before = Pt(7)
    pa.paragraph_format.space_after = Pt(0)
    pa.paragraph_format.keep_with_next = True
    _add_behind_picture(pa, _make_banner_bg_png(), CONTENT_W, 1.6, f"BannerBg {no}")
    add_text(pa, "第", size=14, bold=True, color="FFFFFF", check=False)
    add_text(pa, str(no), size=24, bold=True, color="FFFFFF", check=False, vn_font=FONT_VN_SEMIBOLD)
    add_text(pa, "課", size=14, bold=True, color="FFFFFF", check=False)

    pb = para(b, "GT_Body")
    pb.paragraph_format.space_before = Pt(11)
    pb.paragraph_format.space_after = Pt(0)
    pb.paragraph_format.keep_with_next = True
    add_text(pb, f"B À I  {no}", size=18, bold=True, color="FFFFFF", check=False, vn_font=FONT_VN_SEMIBOLD)

    lesson_title(doc, title_jp, title_vn)
    if goals:
        p_goal = para(doc, "GT_SubHead")
        add_text(p_goal, "Mục tiêu bài học", color=BLUE_DARK, check=False)
        icon_run(p_goal, "goal", height_mm=4.2, leading_space=True, trailing_space=False)
        for g in goals:
            pg = para(doc, "GT_LessonGoal")
            add_text(pg, "◆ ", size=10.5, bold=True, color=BLUE, check=False)
            add_text(pg, g)


def lesson_title(doc, title_jp, title_vn, check=True):
    """Two-level title: Japanese + Inter Light Vietnamese, closed by a single Gemini fade bar (zero double-lines)."""
    set_active_role("grammar")
    p = para(doc, "GT_LessonTitle")
    full = STYLE_SPECS["GT_LessonTitle"][0]
    ems = sum(1 if ord(ch) > 0x2E7F else 0.5 for ch in RUBY_RE.sub(r"\1", title_jp))
    fit = int(CONTENT_W * 72 / 2.54 / ems) if ems else full
    add_text(p, title_jp, size=fit if 0.75 * full <= fit < full else None, color=BLUE_DARK, check=check)
    if title_vn:
        add_text(p, "\n" + title_vn, size=14.5, bold=False, color=BLUE_DARK, check=check, vn_font=FONT_VN_LIGHT)
    gradient_bar(doc, CONTENT_W, height_pt=2.0, fade_accent=GRADIENT_GEMINI[0], space_after_pt=6.0)
    return p


def _append_borders(pPr, edges):
    b = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right"):
        if edge in edges:
            sz, col, *space = edges[edge]
            e = OxmlElement(f"w:{edge}")
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), str(sz))
            e.set(qn("w:space"), str(space[0] if space else 4))
            e.set(qn("w:color"), col)
            b.append(e)
    pPr.append(b)


def _p_border(p, **edges):
    """Direct paragraph border."""
    _append_borders(p._p.get_or_add_pPr(), edges)


def section(doc, num, jp, vn, icon: str | None = None):
    """Top-level GT_Section paragraph with uniform AAA role color, trailing Google Gradient icon, and seamless fade bar."""
    key = str(num).strip()
    role = set_active_role(SECTION_ROLE.get(key, "vocab"))
    icon_name = icon if icon is not None else SECTION_ICON.get(key)
    p = para(doc, "GT_Section")
    p.paragraph_format.space_after = Pt(0)
    _p_border(p, top=(4, "FFFFFF", 0), left=(28, role["accent"], 6))
    add_text(p, f"{num} ", size=16.5, bold=True, color=role["dark"], check=False, vn_font=FONT_VN_SEMIBOLD)
    add_text(p, jp, size=16.5, bold=True, color=role["dark"])
    if vn:
        add_text(p, "　" + vn, size=13.5, bold=False, color=role["dark"], check=False, vn_font=FONT_VN_LIGHT)
    if icon_name:
        icon_run(p, icon_name, height_mm=4.4, leading_space=True, trailing_space=False)
    gradient_bar(doc, CONTENT_W, height_pt=2.0, fade_accent=role["accent"], space_after_pt=4.0)
    return p


def subhead(doc, text, color=None, icon: str | None = None):
    p = para(doc, "GT_SubHead")
    eff_color = color if color is not None else current_role()["dark"]
    add_text(p, text, color=eff_color)
    if icon:
        icon_run(p, icon, height_mm=3.8, leading_space=True, trailing_space=False)
    return p


def audio(p, code):
    add_text(p, f" ♪ {code}", size=10, bold=True, color=RED, check=False, vn_font=FONT_VN_SEMIBOLD)


def dialogue(doc, lines):
    for i, (who, text) in enumerate(lines, 1):
        p = para(doc, "GT_Dialogue")
        add_text(p, f"{i}\t", size=10, bold=True, color=AMBER_ACCENT, check=False, vn_font=FONT_VN_SEMIBOLD)
        add_text(p, f"{who}：\t", bold=True, color=AMBER_DARK, check=False)
        add_text(p, text)


def _role_for_fill(header_fill: str | None, role_key: str | None) -> dict[str, str]:
    if header_fill == GREEN_WASH:
        return ROLES["vocab"]
    if header_fill == AMBER_WASH:
        return ROLES["dialogue"]
    if header_fill == RED_WASH:
        return ROLES["alert"]
    eff_key = role_key if role_key is not None else current_role_key()
    return ROLES.get(eff_key, ROLES["grammar"])


def grid_table(doc, header, rows, widths, cat_rows=None, header_fill=None, role_key=None):
    role = _role_for_fill(header_fill, role_key)
    eff_fill = header_fill or role["pastel"]
    nrows = len(rows) + (1 if header else 0)
    t = doc.add_table(rows=nrows, cols=len(widths))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, widths)
    line = (4, HAIRLINE)
    ri = 0
    if header:
        for j, h in enumerate(header):
            c = t.cell(0, j)
            _clear(c)
            shade(c, eff_fill)
            cell_borders(c, top=(18, role["accent"]), bottom=(8, role["accent"]))
            cell_margins(c, 65, 65, 100, 100)
            para(c, "GT_TableHead", h, color=role["dark"])
        ri = 1
    for r in rows:
        if r and r[0] == "#CAT":
            c = t.cell(ri, 0).merge(t.cell(ri, len(widths) - 1))
            for pp in list(c.paragraphs):
                pp._p.getparent().remove(pp._p)
            cell_borders(c, bottom=(6, role["accent"]))
            cell_margins(c, 100, 20)
            para(c, "GT_TableHead", "▍" + r[1], color=role["dark"])
        else:
            for j, v in enumerate(r):
                c = t.cell(ri, j)
                _clear(c)
                cell_borders(c, bottom=line)
                cell_margins(c, 55, 55, 100, 100)
                if v.startswith("!!"):
                    pk = para(c, "GT_TableText", v[2:], size=26, color=role["dark"], check=False)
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
        add_text(f, text + "　", size=9.5, color=GREY, check=False, vn_font=FONT_VN_LIGHT)
        r = f.add_run()
        _page_field(r)
        r.font.size = Pt(11.5)
        r.font.bold = True
        r.font.color.rgb = _hex(BLUE_DARK)
        _set_fonts(r._r.get_or_add_rPr(), ascii_font=FONT_VN_SEMIBOLD)
    else:
        r = f.add_run()
        _page_field(r)
        r.font.size = Pt(11.5)
        r.font.bold = True
        r.font.color.rgb = _hex(BLUE_DARK)
        _set_fonts(r._r.get_or_add_rPr(), ascii_font=FONT_VN_SEMIBOLD)
        add_text(f, "　" + BOOK_TITLE, size=9.5, color=GREY, check=False, vn_font=FONT_VN_LIGHT)


_TAB_ID = [100]


def _thumb_tab(hdr, label, lesson_no, odd):
    hdr.is_linked_to_previous = False
    EMU = 360000
    w, h = int(0.9 * EMU), int(2.6 * EMU)
    y = int((3.0 + (lesson_no - 1) * 3.0) * EMU)
    _TAB_ID[0] += 1
    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'

    def run(txt, hp):
        return (
            f'<w:r><w:rPr><w:rFonts w:ascii="{FONT_VN_SEMIBOLD}" w:hAnsi="{FONT_VN_SEMIBOLD}" w:eastAsia="{FONT_JP}"/>'
            f'<w:b/><w:color w:val="FFFFFF"/><w:sz w:val="{hp}"/></w:rPr><w:t>{txt}</w:t></w:r>'
        )

    pp = '<w:pPr><w:jc w:val="center"/><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
    x = int(21.0 * EMU) - w if odd else 0
    xml = (
        f'<w:p {W} xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        f'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        f'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"><w:r><w:drawing>'
        f'<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="251659264" behindDoc="0" locked="1" layoutInCell="1" allowOverlap="1">'
        f'<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="page"><wp:posOffset>{x}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="page"><wp:posOffset>{y}</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{w}" cy="{h}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
        f'<wp:docPr id="{_TAB_ID[0]}" name="ThumbTab {lesson_no}"/><wp:cNvGraphicFramePr/>'
        f'<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        f'<wps:wsp><wps:cNvSpPr/>'
        f'<wps:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f'{_grad_fill_xml(GRADIENT_GEMINI, angle_deg=90)}<a:ln><a:noFill/></a:ln></wps:spPr>'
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
    add_text(p, " " + names[n], size=9.5, bold=True, color=GREEN_ACCENT, check=False, vn_font=FONT_VN_SEMIBOLD)


def audio_qr(doc, lesson_no, tracks):
    t = doc.add_table(rows=1, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, COLUMNS_AUDIO)
    a, b = t.cell(0, 0), t.cell(0, 1)
    for c in (a, b):
        c.paragraphs[0]._p.getparent().remove(c.paragraphs[0]._p)
        cell_margins(c, 60, 60, 120, 120)
        va = OxmlElement("w:vAlign")
        va.set(qn("w:val"), "center")
        c._tc.get_or_add_tcPr().append(va)
    cell_borders(a, top=(4, HAIRLINE), bottom=(4, HAIRLINE), left=(18, BLUE))
    cell_borders(b, top=(4, HAIRLINE), bottom=(4, HAIRLINE), right=(4, HAIRLINE))
    p_aud = para(a, "GT_Note")
    add_text(p_aud, f"Audio Bài {lesson_no}: quét mã QR để mở thư mục nghe ({tracks}).", color=BLUE_DARK, bold=True, check=False)
    icon_run(p_aud, "listen", height_mm=3.8, leading_space=True, trailing_space=False)
    para(a, "GT_Note", "Giọng mỗi nhân vật cố định cho cả bộ sách (xem trang Nhân vật).", color=GREY, check=False, vn_font=FONT_VN_LIGHT)
    shade(b, PLACEHOLDER_FILL)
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
    STATE["active_role"] = "grammar"
    WARNINGS.clear()
    _TAB_ID[0] = 100


def vocab_table_4col(doc, rows):
    return grid_table(doc, ["Nhóm", "ことば", "Nghĩa", "＊"], rows, COLUMNS_VOCAB, role_key="vocab")


def self_eval_table(doc, goals):
    rows = [[g, "", "", ""] for g in goals]
    return grid_table(doc, ["Tôi có thể…", "◎ Tốt", "○ Được", "△ Chưa"], rows, COLUMNS_SELF_EVAL, role_key="vocab")


def culture_box(doc, title, paragraphs, pic_code, pic_desc):
    t = doc.add_table(rows=1, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, COLUMNS_CULTURE)
    c0, c1 = t.cell(0, 0), t.cell(0, 1)
    _clear(c0)
    _clear(c1)
    shade(c0, AMBER_WASH)
    shade(c1, PLACEHOLDER_FILL)
    cell_borders(c0, left=(24, AMBER_ACCENT), top=(4, HAIRLINE), bottom=(4, HAIRLINE))
    cell_borders(c1, top=(4, HAIRLINE), bottom=(4, HAIRLINE), right=(4, HAIRLINE))
    cell_margins(c0, 100, 100, 150, 140)
    cell_margins(c1, 100, 100, 120, 120)
    p_cult = para(c0, "GT_SubHead")
    add_text(p_cult, title, color=AMBER_DARK)
    icon_run(p_cult, "culture", height_mm=4.0, leading_space=True, trailing_space=False)
    for text in paragraphs:
        para(c0, "GT_Note", text)
    va = OxmlElement("w:vAlign")
    va.set(qn("w:val"), "center")
    c1._tc.get_or_add_tcPr().append(va)
    para(c1, "GT_Placeholder", f"[HÌNH {pic_code}] {pic_desc} | Nền trắng. Chỉ dùng chữ tiếng Nhật.", check=False, vn_font=FONT_VN_LIGHT)
    gap(doc)
    return t


def front_matter_toc(doc, toc_rows, style_note: str | None = None):
    """Render Front Matter Page 1: Mục lục (3-column clean table) + Hộp Phong cách vẽ chung."""
    p_toc = para(doc, "GT_LessonTitle", "目次{もくじ}")
    add_text(p_toc, "　Mục lục", size=15.5, bold=False, color=BLUE_DARK, check=False, vn_font=FONT_VN_LIGHT)
    gradient_bar(doc, CONTENT_W, height_pt=2.0, fade_accent=GRADIENT_GEMINI[0], space_after_pt=8.0)

    grid_table(
        doc,
        None,
        toc_rows,
        COLUMNS_TOC,
        role_key="grammar",
    )

    c_style = box(doc, "note")
    para(c_style, "GT_SubHead", "Phong cách vẽ chung", color=RED)
    note_body = style_note or (
        "Toàn bộ tranh minh họa nhân vật dùng phiên bản người thật (realistic, tỉ lệ người trưởng thành — "
        "tuyệt đối không dùng phong cách chibi); bong bóng thoại 100% tiếng Nhật có furigana trên nền trắng sạch. "
        + SUPPORTING_CHARACTER_POLICY
    )
    para(c_style, "GT_Note", note_body, check=False)


def front_matter_characters(doc, characters=MAIN_CHARACTERS):
    """Render Front Matter Page 2: Bảng Nhân vật chính NV-01..NV-04 (chống rớt dòng ở cột giọng audio)."""
    p_cast = para(doc, "GT_LessonTitle", "登場人物{とうじょうじんぶつ}")
    add_text(p_cast, "　Nhân vật", size=15.5, bold=False, color=BLUE_DARK, check=False, vn_font=FONT_VN_LIGHT)
    gradient_bar(doc, CONTENT_W, height_pt=2.0, fade_accent=GRADIENT_GEMINI[1], space_after_pt=6.0)
    para(
        doc,
        "GT_Note",
        "4 nhân vật chính dùng xuyên suốt bộ giáo trình tại Đại học IMEJI (có LoRA và ảnh chân dung người thật). "
        "Nhân vật phụ vẫn xuất hiện linh hoạt trong bài để tránh lặp nhưng không đưa lên trang này.",
        color=GREY,
        check=False,
    )

    widths = COLUMNS_CHARACTERS  # 3.4 cm audio col prevents wrapping for まい / 花音 / fumifumi / Nagi
    t = doc.add_table(rows=len(characters) + 1, cols=4)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_no_borders(t)
    set_col_widths(t, widths)
    headers = ("Hình", "Nhân vật", "Hồ sơ", "Giọng audio")
    for j, h in enumerate(headers):
        c = t.cell(0, j)
        _clear(c)
        shade(c, ROLES["grammar"]["pastel"])
        cell_borders(c, top=(14, BLUE), bottom=(6, BLUE))
        cell_margins(c, 70, 70, 100, 100)
        para(c, "GT_TableHead", h, color=BLUE_DARK, check=False)

    for ri, ch in enumerate(characters, start=1):
        # Col 0: Portrait placeholder
        c0 = t.cell(ri, 0)
        _clear(c0)
        shade(c0, PLACEHOLDER_FILL)
        cell_borders(c0, bottom=(4, HAIRLINE))
        cell_margins(c0, 80, 80, 60, 60)
        va = OxmlElement("w:vAlign")
        va.set(qn("w:val"), "center")
        c0._tc.get_or_add_tcPr().append(va)
        para(c0, "GT_Placeholder", f"[CHÂN DUNG\n{ch.id}]", check=False, vn_font=FONT_VN_LIGHT)

        # Col 1: Name
        c1 = t.cell(ri, 1)
        _clear(c1)
        cell_borders(c1, bottom=(4, HAIRLINE))
        cell_margins(c1, 80, 80, 90, 90)
        p1 = para(c1, "GT_TableText")
        add_text(p1, ch.display_name_vn, bold=True, color=BLUE_DARK, check=False)
        add_text(p1, f"\n{ch.name_jp}", size=10.5, check=False)
        add_text(p1, f"\n({ch.id})", size=9.0, color=GREY, check=False, vn_font=FONT_VN_SEMIBOLD)

        # Col 2: Profile
        c2 = t.cell(ri, 2)
        _clear(c2)
        cell_borders(c2, bottom=(4, HAIRLINE))
        cell_margins(c2, 80, 80, 90, 90)
        p2 = para(c2, "GT_TableText")
        add_text(p2, ch.role_vn, bold=True, check=False)
        add_text(p2, f" — {ch.specialty_vn}.\n", check=False)
        add_text(p2, f"Tính cách: {ch.personality_vn}.", color=GREY, check=False)

        # Col 3: Audio voice (explicit 2-line layout so まい / 花音 never break awkwardly)
        c3 = t.cell(ri, 3)
        _clear(c3)
        cell_borders(c3, bottom=(4, HAIRLINE))
        cell_margins(c3, 80, 80, 90, 90)
        va3 = OxmlElement("w:vAlign")
        va3.set(qn("w:val"), "center")
        c3._tc.get_or_add_tcPr().append(va3)
        p3 = para(c3, "GT_TableText")
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_text(p3, "AivisSpeech\n", size=9.0, color=GREY, check=False, vn_font=FONT_VN_LIGHT)
        add_text(p3, ch.aivis_voice, size=10.5, bold=True, color=BLUE_DARK, check=False)

    gap(doc)
    return t


def save_with_font_table(doc, out_path):
    save_docx(doc, out_path)
