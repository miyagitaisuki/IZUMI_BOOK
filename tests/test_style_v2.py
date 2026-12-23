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


def _run_colors(paragraph) -> list[str]:
    colors = []
    for r in paragraph._p.findall(f".//{qn('w:r')}"):
        c = r.find(f"{qn('w:rPr')}/{qn('w:color')}")
        if c is not None and c.get(qn("w:val")):
            colors.append(c.get(qn("w:val")))
    return colors


def test_lesson_opening_goals_unified_blue():
    gb.reset_state()
    doc = gb.setup_document()
    gb.section(doc, "5", "れんしゅう", "Luyện tập")
    assert gb.current_role_key() == "vocab"

    gb.lesson_banner(doc, 3, "はじめまして", "Rất vui được làm quen", ["Có thể tự giới thiệu tên"])
    assert gb.current_role_key() == "grammar"

    goal_head = next(p for p in doc.paragraphs if "Mục tiêu bài học" in p.text)
    assert design.BLUE_DARK in _run_colors(goal_head)
    assert design.GREEN_DARK not in _run_colors(goal_head)

    goal_item = next(p for p in doc.paragraphs if p.style.name == "GT_LessonGoal")
    assert design.BLUE in _run_colors(goal_item)
    assert design.GREEN_ACCENT not in _run_colors(goal_item)


def test_section_role_context_builder_inheritance():
    gb.reset_state()
    doc = gb.setup_document()

    gb.section(doc, "1", "かいわ", "Hội thoại")
    assert gb.current_role_key() == "dialogue"
    p_amb = gb.subhead(doc, "Lắng nghe hội thoại")
    assert design.AMBER_DARK in _run_colors(p_amb)
    ph_amb = gb.placeholder(doc, "1-01", "Minh họa hội thoại")
    assert f'w:color="{design.AMBER_ACCENT}"' in ph_amb._tc.xml
    tbl_amb = gb.grid_table(doc, ["Cột A", "Cột B"], [["a", "b"]], [7.0, 9.0])
    assert f'w:fill="{design.AMBER_WASH}"' in tbl_amb._tbl.xml
    assert design.AMBER_DARK in _run_colors(tbl_amb.cell(0, 0).paragraphs[0])

    gb.section(doc, "5", "れんしゅう", "Luyện tập")
    assert gb.current_role_key() == "vocab"
    p_grn = gb.subhead(doc, "I もじ Chữ")
    assert design.GREEN_DARK in _run_colors(p_grn)
    ph_grn = gb.placeholder(doc, "2-20", "Minh họa luyện tập")
    assert f'w:color="{design.GREEN_ACCENT}"' in ph_grn._tc.xml
    tbl_grn = gb.grid_table(doc, ["Hình", "ことば", "Nghĩa"], [["[HÌNH]", "かさ", "ô"]], [4.0, 6.0, 6.0])
    assert f'w:fill="{design.GREEN_WASH}"' in tbl_grn._tbl.xml
    assert design.GREEN_DARK in _run_colors(tbl_grn.cell(0, 0).paragraphs[0])

    # Explicit override still wins
    p_red = gb.subhead(doc, "Chú ý đặc biệt", color=design.RED)
    assert design.RED in _run_colors(p_red)

    gb.section(doc, "3", "ぶんぽう", "Ngữ pháp")
    assert gb.current_role_key() == "grammar"
    p_blu = gb.subhead(doc, "1. N1 は N2 です")
    assert design.BLUE_DARK in _run_colors(p_blu)


def test_compose_inherits_active_section_role_and_remaps_default_blue():
    from izumi_book.compose import render_paragraph, render_table

    gb.reset_state()
    doc = gb.setup_document()

    # Opening: Mục tiêu bài học + ◆ bullet unified to blue
    p_goal_head = render_paragraph(doc, {"style": "GT_SubHead", "text": "Mục tiêu bài học"})
    assert design.BLUE_DARK in _run_colors(p_goal_head)
    p_goal = render_paragraph(
        doc,
        {
            "style": "GT_LessonGoal",
            "text": "◆ Có thể tự giới thiệu",
            "runs": [["◆ ", {"b": True, "color": design.GREEN_ACCENT}], ["Có thể tự giới thiệu", {}]],
        },
    )
    assert design.BLUE in _run_colors(p_goal)

    # Amber section 1 かいわ -> hardcoded blue intro remaps to AMBER_DARK, audio ♪ stays RED
    render_paragraph(doc, {"style": "GT_Section", "text": "1 かいわ Hội thoại"})
    p_intro = render_paragraph(
        doc,
        {
            "style": "GT_Body",
            "text": "Lắng nghe hội thoại Bài 1: ♪ 10-01",
            "runs": [
                ["Lắng nghe hội thoại Bài 1:", {"b": True, "color": design.BLUE_DARK}],
                [" ♪ 10-01", {"b": True, "color": design.RED}],
            ],
        },
    )
    intro_colors = _run_colors(p_intro)
    assert design.AMBER_DARK in intro_colors
    assert design.RED in intro_colors
    assert design.BLUE_DARK not in intro_colors

    # Green section 2 ことば -> Hình|ことば|Nghĩa table header & vocab words inherit GREEN, RED stays RED
    render_paragraph(doc, {"style": "GT_Section", "text": "2 ことば Từ vựng"})
    vocab_tbl = {
        "rows": [
            [
                {"fill": design.BLUE_LIGHT, "span": 1, "paras": [{"style": "GT_TableHead", "text": "Hình"}]},
                {"fill": design.BLUE_LIGHT, "span": 1, "paras": [{"style": "GT_TableHead", "text": "ことば"}]},
                {"fill": design.BLUE_LIGHT, "span": 1, "paras": [{"style": "GT_TableHead", "text": "Nghĩa"}]},
            ],
            [
                {"fill": None, "span": 1, "paras": [{"style": "GT_Placeholder", "text": "[HÌNH 3-02]"}]},
                {
                    "fill": None,
                    "span": 1,
                    "paras": [
                        {
                            "style": "GT_TableText",
                            "text": "＊わたし",
                            "runs": [["＊わたし", {"b": True, "color": design.BLUE_DARK}]],
                        }
                    ],
                },
                {
                    "fill": None,
                    "span": 1,
                    "paras": [
                        {
                            "style": "GT_TableText",
                            "text": "tôi",
                            "runs": [["tôi", {"color": design.RED}]],
                        }
                    ],
                },
            ],
        ]
    }
    assert render_table(doc, vocab_tbl) == "data"
    t = doc.tables[-1]
    assert f'w:fill="{design.GREEN_WASH}"' in t._tbl.xml
    assert design.GREEN_DARK in _run_colors(t.cell(0, 0).paragraphs[0])
    assert design.GREEN_DARK in _run_colors(t.cell(1, 1).paragraphs[0])
    assert design.RED in _run_colors(t.cell(1, 2).paragraphs[0])

    # Green section 5 れんしゅう -> GT_SubHead, GT_Example (例), and placeholder top border inherit GREEN
    render_paragraph(doc, {"style": "GT_Section", "text": "5 れんしゅう Luyện tập"})
    p_sub = render_paragraph(doc, {"style": "GT_SubHead", "text": "I もじ Chữ"})
    p_ex = render_paragraph(doc, {"style": "GT_Example", "text": "例{れい}）は → は"})
    assert design.GREEN_DARK in _run_colors(p_sub)
    assert design.GREEN_DARK in _run_colors(p_ex)
    ph_blk = {"rows": [[{"fill": design.PLACEHOLDER_FILL, "span": 1, "paras": [{"style": "GT_Placeholder", "text": "[HÌNH 2-20] minh họa"}]}]]}
    assert render_table(doc, ph_blk) == "placeholder"
    assert f'w:color="{design.GREEN_ACCENT}"' in doc.tables[-1]._tbl.xml


def test_render_ir_inherits_active_section_role():
    from izumi_book.renderer import render_ir

    gb.reset_state()
    doc = gb.setup_document()
    ctx = render_ir.RenderContext(tokens={}, assets_roots=(), content_width_cm=design.CONTENT_W)

    render_ir._render_section_header(doc, {"number": "5", "jp_kana": "れんしゅう", "vn_label": "Luyện tập"}, ctx)
    p_sub = render_ir._render_paragraph(
        doc,
        {"style": "GT_SubHead", "spans": [{"text": "I もじ Chữ", "tone": "normal"}]},
        ctx,
    )
    p_ex = render_ir._render_paragraph(
        doc,
        {"style": "GT_Example", "spans": [{"text": "例）かぎ → か[ぎ]", "tone": "normal"}]},
        ctx,
    )
    render_ir._render_semantic_table(
        doc,
        {"table_kind": "generic", "header": ["Cột 1", "Cột 2"], "rows": [["a", "b"]]},
        ctx,
    )
    assert design.GREEN_DARK in _run_colors(p_sub)
    assert design.GREEN_DARK in _run_colors(p_ex)
    assert f'w:fill="{design.GREEN_WASH}"' in doc.tables[-1]._tbl.xml
    assert design.GREEN_DARK in _run_colors(doc.tables[-1].cell(0, 0).paragraphs[0])


def test_grammar_summary_table_color_print_hierarchy():
    from izumi_book.compose import render_paragraph, render_table

    gb.reset_state()
    doc = gb.setup_document()
    render_paragraph(doc, {"style": "GT_Section", "text": "3 ぶんぽう Ngữ pháp"})
    gram_tbl = {
        "rows": [
            [
                {"fill": design.BLUE_LIGHT, "span": 1, "paras": [{"style": "GT_TableHead", "text": "Công thức cấu trúc"}]},
                {"fill": design.BLUE_LIGHT, "span": 1, "paras": [{"style": "GT_TableHead", "text": "Quy tắc chia"}]},
                {"fill": design.BLUE_LIGHT, "span": 1, "paras": [{"style": "GT_TableHead", "text": "Ý nghĩa ngữ pháp"}]},
                {"fill": design.BLUE_LIGHT, "span": 1, "paras": [{"style": "GT_TableHead", "text": "Sắc thái & Lưu ý"}]},
            ],
            [
                {"fill": None, "span": 1, "paras": [{"style": "GT_TableText", "text": "[V-ないでください]"}]},
                {"fill": None, "span": 1, "paras": [{"style": "GT_TableText", "text": "V-ない + でください"}]},
                {"fill": None, "span": 1, "paras": [{"style": "GT_TableText", "text": "Xin đừng làm V"}]},
                {"fill": None, "span": 1, "paras": [{"style": "GT_TableText", "text": "Lịch sự, tránh dùng với cấp trên"}]},
            ],
        ]
    }
    assert render_table(doc, gram_tbl) == "data"
    t = doc.tables[-1]
    # Bảng 2 matches Bảng 3: AMBER_WASH header, AMBER_ACCENT rules, clean white/zebra body (no full-yellow body)
    assert f'w:fill="{design.AMBER_WASH}"' in t.cell(0, 0)._tc.xml
    assert f'w:fill="{design.AMBER_WASH}"' not in t.cell(1, 0)._tc.xml
    assert f'w:color="{design.AMBER_ACCENT}"' in t.cell(0, 0)._tc.xml
    assert design.AMBER_DARK in _run_colors(t.cell(0, 0).paragraphs[0])
    assert design.AMBER_DARK in _run_colors(t.cell(1, 0).paragraphs[0])


def test_example_spot_unified_solo_and_duo_native_ruby(tmp_path):
    from PIL import Image
    from izumi_book.compose import (
        COLUMNS_EXAMPLE_SPOT_DUO,
        COLUMNS_EXAMPLE_SPOT_SOLO,
        render_example_spot,
    )

    img_path = tmp_path / "char.png"
    Image.new("RGB", (400, 400), "#FFFFFF").save(img_path)

    gb.reset_state()
    doc = gb.setup_document()
    assert round(sum(COLUMNS_EXAMPLE_SPOT_SOLO), 2) == design.CONTENT_W
    assert round(sum(COLUMNS_EXAMPLE_SPOT_DUO), 2) == design.CONTENT_W

    solo = {
        "type": "example_spot",
        "turns": [
            {"speaker": "ふみ", "text": "すしのほうが 刺身{さしみ}より 好{す}きです。", "img": "char.png", "alt": "Fumi"},
        ],
    }
    t_solo = render_example_spot(doc, solo, tmp_path)
    assert len(t_solo.rows) == 1
    solo_xml = t_solo.cell(0, 1)._tc.xml
    assert 'prst="wedgeEllipseCallout"' in solo_xml
    assert 'fmla="val 64000"' in solo_xml
    # Fumi: viền xanh dương (1A73E8), nền EEF4FE, chữ đen
    assert 'val="1A73E8"' in solo_xml
    assert 'val="EEF4FE"' in solo_xml
    assert "w:ruby" in solo_xml
    assert "w:cantSplit" in t_solo.rows[0]._tr.xml

    duo = {
        "type": "example_spot",
        "scene_img": "char.png",
        "scene_alt": "Hana và Nagi trò chuyện",
        "turns": [
            {"speaker": "はな", "text": "肉{にく}と 魚と どっちが 好{す}き？", "img": "char.png", "alt": "Hana"},
            {"speaker": "なぎ", "text": "肉{にく}のほうが 好{す}きです。", "img": "char.png", "alt": "Nagi"},
        ],
    }
    t_duo = render_example_spot(
        doc,
        duo,
        tmp_path,
        examples=[{"style": "GT_Example", "text": "東京{とうきょう}と 大阪{おおさか}と どちらが 賑{にぎ}やかですか。"}],
    )
    assert len(t_duo.rows) == 2
    assert "w:ruby" in t_duo.cell(0, 0)._tc.xml
    left_xml = t_duo.cell(0, 1)._tc.xml
    right_xml = t_duo.cell(0, 2)._tc.xml
    assert 'prst="wedgeEllipseCallout"' in left_xml
    assert 'prst="wedgeEllipseCallout"' in right_xml
    assert 'fmla="val 68000"' in left_xml
    assert 'fmla="val 68000"' in right_xml
    # Hana: viền cam (F26D21); Nagi: viền vàng (EAB308); không hiện tên nhân vật trong bong bóng
    assert 'val="F26D21"' in left_xml
    assert 'val="EAB308"' in right_xml
    assert "はな：" not in left_xml
    assert "なぎ：" not in right_xml
    assert "w:ruby" in left_xml
    assert "w:cantSplit" in t_duo.rows[0]._tr.xml
    assert "w:cantSplit" in t_duo.rows[1]._tr.xml


def test_kanji_stroke_strip_matches_writing_box_size(tmp_path):
    from PIL import Image
    from izumi_book.compose import render_image

    # 2-stroke strip (e.g. 入): 225x116 px (109 px pitch per box) -> ~2.89 cm wide (1.4 cm/box)
    stroke_img = tmp_path / "kanji_stroke_5165.png"
    Image.new("RGB", (225, 116), "#FFFFFF").save(stroke_img)
    gb.reset_state()
    doc = gb.setup_document()
    p = render_image(doc, {"type": "img", "src": "kanji_stroke_5165.png", "w_cm": 13.2}, tmp_path)
    extent = p._p.find(f".//{qn('wp:extent')}")
    assert extent is not None
    w_cm = int(extent.get("cx")) / 360000.0
    assert 2.75 <= w_cm <= 3.05


def test_jis_ruby_proportions_compact():
    assert gb.RUBY_RATIO == 0.50
    assert gb.RUBY_MIN_PT == 4.5
    gb.reset_state()
    doc = gb.setup_document()
    assert doc.styles["Normal"].paragraph_format.line_spacing == 1.0
    p = gb.para(doc, "GT_Example")
    gb.add_text(p, "一番{いちばん}", size=11.0, check=False)
    hps = p._p.find(f".//{qn('w:hps')}")
    assert hps is not None
    assert int(hps.get(qn("w:val"))) == 11  # 5.5pt ruby on 11pt base (50% JIS X 4051)


def test_grammar_example_numbering_and_dialogue_overlay(tmp_path):
    from PIL import Image
    from izumi_book.compose import _split_dialogue_example, render_image

    parts = _split_dialogue_example("東京と 大阪と どちらが いい？ — 東京のほうが いいです。")
    assert len(parts) == 2
    assert parts[1].startswith("—")

    img_path = tmp_path / "scene.jpg"
    Image.new("RGB", (640, 360), "#EEEEEE").save(img_path)
    gb.reset_state()
    doc = gb.setup_document()
    gb.set_active_role("dialogue")
    p = render_image(
        doc,
        {
            "type": "img",
            "src": "scene.jpg",
            "w_cm": 13.5,
            "overlay_bubbles": [
                {"speaker": "ふみ", "text": "どっちのほうが好{す}き？", "highlight": "どっちのほうが好{す}き", "tone": "grammar"},
                {"speaker": "はな", "text": "すしが一番{いちばん}好{す}き。", "highlight": "一番{いちばん}好{す}き", "tone": "dialogue"},
            ],
        },
        tmp_path,
    )
    xml = p._p.xml
    assert xml.count('prst="wedgeEllipseCallout"') == 2
    assert 'w:highlight w:val="yellow"' in xml
    assert "ふみ：" not in xml
    assert "はな：" not in xml
    assert "w:ruby" in xml



