"""Style v2 (Google Gradient Replica + Inter, 60/30/10) unit tests."""
from __future__ import annotations

from docx.oxml.ns import qn

from izumi_book import builder as gb
from izumi_book import design
from izumi_book import kanji as gk
from izumi_book.compose import classify_table


def _luminance(hex_rgb: str) -> float:
    def ch(v: int) -> float:
        s = v / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = int(hex_rgb[0:2], 16), int(hex_rgb[2:4], 16), int(hex_rgb[4:6], 16)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def _contrast(fg: str, bg: str = "FFFFFF") -> float:
    l1, l2 = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def test_aaa_text_contrast_on_white():
    for name in ("BLUE_DARK", "RED", "AMBER_DARK", "GREEN_DARK", "GREY"):
        ratio = _contrast(getattr(design, name), "FFFFFF")
        assert ratio >= 7.0, f"{name} ({getattr(design, name)}) contrast {ratio:.2f} < 7.0"
    for role_name, spec in design.ROLES.items():
        ratio = _contrast(spec["dark"], "FFFFFF")
        assert ratio >= 7.0, f"role {role_name} dark ({spec['dark']}) contrast {ratio:.2f} < 7.0"


def test_inter_modern_vietnamese_font_and_zero_double_line_styles():
    assert design.FONT_VN == "Inter 18pt"
    assert "border" not in design.STYLE_SPECS["GT_LessonTitle"][-1]
    assert "border" not in design.STYLE_SPECS["GT_Section"][-1]


def test_kanji_card_has_zero_crop_row_and_exact_1_to_1_tracing_grid():
    gb.reset_state()
    doc = gb.setup_document()
    t = gk.kanji_entry(doc, "学", "HỌC", "ガク", "まな・ぶ", [("学校{がっこう}", "がっこう", "trường học")])
    expected_dxa = round(design.KANJI_ROW_CM * 567)
    tr_height = t.rows[0]._tr.find(f"{qn('w:trPr')}/{qn('w:trHeight')}")
    assert tr_height is not None
    assert tr_height.get(qn("w:hRule")) == "atLeast"
    assert int(tr_height.get(qn("w:val"))) == expected_dxa
    assert round(sum(design.COLUMNS_KANJI_CARD), 2) == design.CONTENT_W
    assert "KanjiTrace 学" in t._tbl.xml


def test_gemini_gradient_present_in_banner_section_and_thumb_tab():
    gb.reset_state()
    doc = gb.setup_document()
    sec = gb.start_section(doc, "第1課", lesson_no=1, first=True)
    gb.lesson_banner(doc, 1, "はじめまして", "Xin chào", ["Mục tiêu 1"])
    gb.section(doc, "1", "かいわ", "Hội thoại")

    body_xml = doc.element.body.xml
    hdr_xml = sec.header._element.xml
    assert "BannerBg 1" in body_xml
    assert body_xml.count("GradientRule ") >= 2
    assert "<a:gradFill" in hdr_xml
    for stop in design.GRADIENT_GEMINI:
        assert stop in hdr_xml


def test_boxes_use_semantic_pastel_washes():
    gb.reset_state()
    doc = gb.setup_document()
    fills = []
    for kind in ("pattern", "note", "culture", "vocab"):
        cell = gb.box(doc, kind=kind)
        shd = cell._tc.find(f"{qn('w:tcPr')}/{qn('w:shd')}")
        fills.append(shd.get(qn("w:fill")))
    assert fills == [design.BLUE_LIGHT, design.RED_WASH, design.AMBER_WASH, design.GREEN_WASH]


def test_compose_classify_table_accepts_both_legacy_and_v2_fills():
    def cell(text, fill=None):
        return {"fill": fill, "span": 1, "paras": [{"style": "GT_TableText", "text": text}]}

    assert classify_table({"rows": [[cell("第1課", design.LEGACY_RED), cell("BÀI 1", design.LEGACY_BLUE)]]}) == "banner"
    assert classify_table({"rows": [[cell("第1課", design.RED), cell("BÀI 1", design.BLUE_DARK)]]}) == "banner"
    assert classify_table({"rows": [[cell("第1課", None), cell("B À I  1", None)]]}) == "banner"
    assert classify_table({"rows": [[cell("本", design.LEGACY_BLUE_LIGHT), cell("BẢN")]]}) == "kanji"
    assert classify_table({"rows": [[cell("本", design.GREEN_WASH), cell("BẢN")]]}) == "kanji"


def test_alert_wash_body_callout_stays_a_note_box():
    def block(*paras, fill):
        return {"rows": [[{"fill": fill, "span": 1, "paras": list(paras)}]]}

    body_alert = block(
        {"style": "GT_Body", "text": "◆ 〜中（きょう中に）： Gắn sau danh từ chỉ thời gian"},
        {"style": "GT_Note", "text": "Giải thích tiếng Việt"},
        fill=design.RED_WASH,
    )
    assert classify_table(body_alert) == "note"
    heading_alert = block({"style": "GT_SubHead", "text": "Luyện đọc văn bản Hán tự"}, fill=design.RED_WASH)
    assert classify_table(heading_alert) == "pattern"
    grammar_pattern = block({"style": "GT_Body", "text": "〔N₁ は N₂ の ...〕"}, fill=design.BLUE_LIGHT)
    assert classify_table(grammar_pattern) == "pattern"
