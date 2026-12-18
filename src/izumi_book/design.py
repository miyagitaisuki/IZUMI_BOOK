"""Design tokens: the single source of truth for colour, type, spacing and table geometry.

Style v2 (Google Gradient, 60/30/10 balance):
- 60% white (#FFFFFF) canvas
- 30% soft pastel washes (5–8% tint) for pedagogical containers
- 10% deep AAA accents (>= 7:1 on white) and Gemini gradients

Nothing outside this module should hard-code a colour, a paragraph spacing or a column width
for a standard component. Booklet scripts may override locally, but `layout.apply_layout`
re-establishes the vertical rhythm at save time.
"""
from __future__ import annotations

# --- Fonts -----------------------------------------------------------------------------
FONT_JP = "UD Digi Kyokasho NP"
FONT_VN = "Times New Roman"

# --- Style v2 Google 4-colour semantic palette & AAA deep text (>= 7:1 on #FFFFFF) -----
G_BLUE = "4285F4"        # structure, grammar, dialogue accent
G_RED = "EA4335"         # wayfinding, section number, audio, alert accent
G_YELLOW = "FBBC04"      # expression notes, tips accent
G_GREEN = "34A853"       # can-do, kanji, reading, culture, self-eval accent

BLUE = "1A73E8"          # structure: rules, section titles (accessible Google Blue)
BLUE_DARK = "174EA6"     # AAA emphasis: sub-headings, patterns, Japanese key terms
BLUE_LIGHT = "E8F0FE"    # table header / pattern pastel fill (Blue tint)
BLUE_WASH = "F4F8FE"     # subtle blue wash
PLACEHOLDER_FILL = "F8FAFC"

RED = "A50E0E"           # AAA wayfinding: section number, audio code, alerts
RED_WASH = "FCEFED"      # soft coral pastel wash

AMBER_DARK = "7C4A03"    # AAA text on amber/white
AMBER_WASH = "FEF7E0"    # expression notes / tips pastel wash

GREEN_DARK = "0D5A2A"    # AAA text (>= 7:1 on white) for kanji / reading / culture / can-do
GREEN_WASH = "E6F4EA"    # kanji / culture / reading pastel wash

GREY = "475569"          # muted labels & captions
HAIRLINE = "CBD5E1"      # subtle horizontal table rules (no vertical borders)

# --- Gemini gradients (DrawingML <a:gradFill> hex stops) -------------------------------
GRADIENT_GEMINI = ("4285F4", "9B72CB", "D96570")
GRADIENT_BLUE_WHITE = ("174EA6", "4285F4", "FFFFFF")

# --- Legacy v1 fills recognized by compose.classify_table for backward compatibility ---
LEGACY_RED = "C8102E"
LEGACY_BLUE = "1F5FAD"
LEGACY_BLUE_LIGHT = "E3EEF9"
LEGACY_PLACEHOLDER_FILL = "F4F8FC"

# --- Page ------------------------------------------------------------------------------
CONTENT_W = 16.7  # cm

# --- Vertical rhythm (pt) --------------------------------------------------------------
GAP_AFTER_TABLE = 8   # table -> running text, table -> table
GAP_BEFORE_TABLE = 4  # running text -> table
WRITE_ROW_CM = 0.9    # minimum height of a blank row students write in
GAP_LINKED = 4        # between two tables that form one unit (kanji card -> its compounds)
KANJI_BOX_CM = 1.4    # exact 1:1 square writing cell (1.4 x 1.4 cm, 6 per row)

# Line pitch for Japanese running text. It equals the natural height of a line that carries
# ruby, so lines with and without furigana share one grid instead of jumping.
PITCH_JP_14 = 28
PITCH_JP_12 = 24

# name: (size, bold, colour, align, space_before, space_after, extra)
# extra keys: left / hanging / first (cm), keep, italic, line (pt, at least), outline (0-8),
#             border {edge: (eighths of a pt, colour, space pt)}
STYLE_SPECS = {
    "GT_Body": (12, False, None, None, 0, 6, {}),
    "GT_LessonTitle": (26, True, BLUE_DARK, None, 8, 6,
                       {"keep": True, "outline": 0, "border": {"bottom": (12, BLUE, 4)}}),
    "GT_LessonGoal": (12, False, None, None, 0, 3, {"left": 1.0, "hanging": 0.6}),
    "GT_Section": (18, True, BLUE_DARK, None, 18, 4,
                   {"keep": True, "outline": 1, "left": 0.3,
                    # The white top rule closes the box: without it Word stretches the bar over space_before.
                    "border": {"top": (4, "FFFFFF", 1), "left": (32, RED, 4), "bottom": (6, BLUE_LIGHT, 2)}}),
    "GT_SubHead": (14, True, BLUE_DARK, None, 10, 4, {"keep": True, "outline": 2}),
    "GT_Instruction": (12, True, None, None, 8, 4, {"keep": True}),
    "GT_Dialogue": (14, False, None, None, 0, 4, {"left": 3.0, "hanging": 3.0, "line": PITCH_JP_14}),
    "GT_Scene": (12, False, GREY, None, 4, 4, {"italic": True}),
    "GT_Example": (12, False, None, None, 0, 2, {"left": 1.0, "line": PITCH_JP_12}),
    "GT_Exercise": (12, False, None, None, 0, 3, {"left": 1.0, "hanging": 0.6, "line": PITCH_JP_12}),
    "GT_Pattern": (16, True, BLUE_DARK, "center", 2, 2, {}),
    "GT_Note": (11, False, None, None, 0, 3, {}),
    "GT_TableText": (11, False, None, None, 1, 1, {}),
    "GT_TableHead": (11, True, BLUE_DARK, None, 1, 1, {"keep": True}),
    "GT_Placeholder": (10.5, False, BLUE, "center", 2, 2, {"italic": True}),
    "GT_Caption": (10.5, False, GREY, "center", 2, 8, {"italic": True}),
    "GT_Figure": (12, False, None, "center", 4, 2, {"keep": True}),
    "GT_Reading": (14, False, None, None, 0, 4, {"first": 0.7, "line": PITCH_JP_14}),
    "GT_TOC": (13, False, None, None, 2, 2, {}),
    "GT_Guide": (11, False, None, None, 0, 3, {}),
    "GT_GuideHead": (14, True, RED, None, 10, 4, {"keep": True}),
    "GT_Spacer": (2, False, None, None, 0, 0, {}),
}

HEADING_STYLES = frozenset({"GT_LessonTitle", "GT_Section", "GT_SubHead", "GT_Instruction", "GT_GuideHead"})

# --- Table geometry: header signature -> column widths (cm, total = CONTENT_W) ---------
COLUMNS_VOCAB = (3.2, 5.0, 7.3, 1.2)
COLUMNS_KANJI_WORDS = (4.6, 5.0, 7.1)
COLUMNS_SELF_EVAL = (11.0, 1.9, 1.9, 1.9)
COLUMNS_KANJI_CARD = (2.7, 5.6) + (KANJI_BOX_CM,) * 6
COLUMNS_BANNER = (3.2, 13.5)
COLUMNS_AUDIO = (13.7, 3.0)
COLUMNS_CULTURE = (10.4, 6.3)

COLUMNS_TOC = (2.4, 7.6, 6.7)

TABLE_COLUMNS = {
    ("Nhóm", "ことば", "Nghĩa", "＊"): COLUMNS_VOCAB,
    ("Từ", "Cách đọc", "Nghĩa"): COLUMNS_KANJI_WORDS,
    ("Tôi có thể…", "◎ Tốt", "○ Được", "△ Chưa"): COLUMNS_SELF_EVAL,
    ("Tôi có thể…", "◎", "○", "△"): COLUMNS_SELF_EVAL,
    ("Mục tiêu Can-do", "Đánh giá"): (14.0, 2.7),
    ("Hình", "Nhân vật", "Hồ sơ", "Giọng audio"): (2.6, 2.9, 8.0, 3.2),
    ("Chữ Hán", "Furigana", "Romaji", "Từ loại", "Nghĩa tiếng Việt", "Ví dụ thực tế"):
        (1.9, 2.5, 2.2, 1.9, 3.2, 5.0),
}
