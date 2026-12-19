"""Design tokens: the single source of truth for colour, type, spacing and table geometry.

Style v2 (Google Gradient Replica + Inter, 60/30/10 balance):
- 60% white (#FFFFFF) canvas
- 30% soft pastel washes (5–8% tint) for pedagogical containers
- 10% deep AAA accents (>= 7:1 on white) and Gemini blue->purple->pink gradients

Nothing outside this module should hard-code a colour, a paragraph spacing or a column width
for a standard component. Booklet scripts may override locally, but `layout.apply_layout`
re-establishes the vertical rhythm at save time.
"""
from __future__ import annotations

# --- Fonts -----------------------------------------------------------------------------
FONT_JP = "UD Digi Kyokasho NP"
FONT_VN = "Inter 18pt"
FONT_VN_LIGHT = "Inter 18pt Light"
FONT_VN_SEMIBOLD = "Inter 18pt SemiBold"

# --- Style v2 Google 4-colour semantic palette & AAA deep text (>= 7:1 on #FFFFFF) -----
G_BLUE = "4285F4"        # Gemini top blue / Google strip blue
G_RED = "D93025"         # alert accent / Google strip red
G_YELLOW = "F29900"      # dialogue & culture accent / Google strip yellow
G_GREEN = "1E8E3E"       # vocab, kanji, practice, can-do accent / Google strip green
GOOGLE_4 = (G_BLUE, G_RED, G_YELLOW, G_GREEN)

BLUE = "1A73E8"          # grammar & structure accent
BLUE_DARK = "174EA6"     # AAA emphasis (8.3:1 on white): grammar, patterns, lesson title
BLUE_LIGHT = "EEF4FE"    # grammar / table header pastel fill
BLUE_WASH = "F4F8FE"     # subtle blue wash
PLACEHOLDER_FILL = "F8FAFC"

RED = "A50E0E"           # AAA alert text (7.6:1 on white): expression notes, audio, alerts
RED_ACCENT = G_RED       # alert border & accent
RED_WASH = "FCEEEF"      # soft coral pastel wash

AMBER_ACCENT = G_YELLOW  # dialogue & culture accent
AMBER_DARK = "7A4100"    # AAA text (8.1:1 on white) for dialogue & culture
AMBER_WASH = "FEF7E6"    # dialogue & culture pastel wash

GREEN_ACCENT = G_GREEN   # vocab, kanji, practice, can-do accent
GREEN_DARK = "0D5A2A"    # AAA text (>= 7:1 on white) for vocab / kanji / can-do
GREEN_WASH = "EBF7EE"    # vocab / kanji pastel wash

GREY = "3C4043"          # AAA muted text (10.5:1 on white)
GREY_ACCENT = "5F6368"   # muted border / accent
GREY_WASH = "F3F4F6"     # muted pastel wash
HAIRLINE = "E2E8F0"      # subtle horizontal table rules (no vertical borders)

# --- Spiral preview marker (out-of-level vocab/grammar previewed for later books) ------
PREVIEW_ORANGE = "E67700"       # dashed underline under base text (distinct from AMBER/RED)
PREVIEW_ORANGE_DARK = "B45309"  # high-contrast superscript book code (e.g., 800, 1800, 2100)
PREVIEW_BOOK_MIN = 100
PREVIEW_BOOK_MAX = 2100
PREVIEW_BOOK_STEP = 100

# --- 4 Pedagogical Roles (Source 07 SSOT) ----------------------------------------------
ROLES: dict[str, dict[str, str]] = {
    "grammar":  {"accent": BLUE,         "pastel": BLUE_LIGHT, "dark": BLUE_DARK},
    "vocab":    {"accent": GREEN_ACCENT, "pastel": GREEN_WASH, "dark": GREEN_DARK},
    "dialogue": {"accent": AMBER_ACCENT, "pastel": AMBER_WASH, "dark": AMBER_DARK},
    "alert":    {"accent": RED_ACCENT,   "pastel": RED_WASH,   "dark": RED},
    "muted":    {"accent": GREY_ACCENT,  "pastel": GREY_WASH,  "dark": GREY},
}

SECTION_ROLE: dict[str, str] = {
    "1": "dialogue",
    "2": "vocab",
    "3": "grammar",
    "4": "alert",
    "5": "vocab",
    "6": "vocab",
    "7": "vocab",
    "8": "dialogue",
    "9": "vocab",
}

SECTION_ICON: dict[str, str] = {
    "1": "dialogue",
    "2": "vocab",
    "3": "grammar",
    "4": "alert",
    "5": "practice",
    "6": "kanji",
    "7": "practice",
    "8": "culture",
    "9": "goal",
}

# --- Gemini gradients (blue -> purple -> pink at bottom, matching thumb tab) -----------
GRADIENT_GEMINI = ("4285F4", "9B72CB", "D96570")
GRADIENT_BLUE_WHITE = ("1A73E8", "8AB4F8", "FFFFFF")
BANNER_GRADIENT_STOPS = ("0B57D0", "3186FF", "749BFF", GRADIENT_GEMINI[1])

# Google Gradient semantic pairs (top/bright -> bottom/deep) for pedagogy icons
ICON_GRADIENTS: dict[str, tuple[str, str]] = {
    "gemini":   ("4285F4", "9B72CB"),
    "grammar":  ("4285F4", "174EA6"),
    "vocab":    ("34A853", "0D5A2A"),
    "dialogue": ("FBBC04", "E67700"),
    "alert":    ("EE675C", "A50E0E"),
    "preview":  ("FF9E2C", "E67700"),
    "pink":     ("F28B82", "D96570"),
    "teal":     ("24C1E0", "1A73E8"),
    "purple":   ("AF87DC", "6D4AFF"),
}

# --- Legacy v1 & v2.0 fills recognized for backward compatibility ----------------------
LEGACY_RED = "C8102E"
LEGACY_BLUE = "1F5FAD"
LEGACY_BLUE_LIGHT = "E3EEF9"
LEGACY_PLACEHOLDER_FILL = "F4F8FC"

ROLE_PASTELS = frozenset({
    BLUE_LIGHT,
    GREEN_WASH,
    AMBER_WASH,
    RED_WASH,
    GREY_WASH,
    "E8F0FE",  # v2.0 blue light
    "E6F4EA",  # v2.0 green wash
    "FEF7E0",  # v2.0 amber wash
    "FCEFED",  # v2.0 red wash
    LEGACY_BLUE_LIGHT,
})

# --- Page ------------------------------------------------------------------------------
CONTENT_W = 16.7  # cm

# --- Vertical rhythm (pt) --------------------------------------------------------------
GAP_AFTER_TABLE = 8   # table -> running text, table -> table
GAP_BEFORE_TABLE = 4  # running text -> table
WRITE_ROW_CM = 0.9    # minimum height of a blank row students write in
GAP_LINKED = 4        # between two tables that form one unit (kanji card -> its compounds)
KANJI_BOX_CM = 1.4    # exact 1:1 square writing cell (1.4 x 1.4 cm, 6 per row = 8.4 cm)
KANJI_ROW_CM = 1.78   # card row height (>= 1.4 cm) so 34pt Kanji never crops

# Line pitch for Japanese running text. It equals the natural height of a line that carries
# ruby, so lines with and without furigana share one grid instead of jumping.
PITCH_JP_14 = 28
PITCH_JP_12 = 24

# name: (size, bold, colour, align, space_before, space_after, extra)
# extra keys: left / hanging / first (cm), keep, italic, line (pt, at least), outline (0-8),
#             border {edge: (eighths of a pt, colour, space pt)}
STYLE_SPECS = {
    "GT_Body": (11.5, False, None, None, 0, 5, {}),
    # No inherited bottom border on GT_LessonTitle or GT_Section: gradient_bar owns the rule (zero double-lines).
    "GT_LessonTitle": (23, True, BLUE_DARK, None, 6, 2, {"keep": True, "outline": 0}),
    "GT_LessonGoal": (11.5, False, None, None, 0, 3, {"left": 0.9, "hanging": 0.55}),
    "GT_Section": (16.5, True, BLUE_DARK, None, 16, 0, {"keep": True, "outline": 1, "left": 0.25}),
    "GT_SubHead": (13, True, BLUE_DARK, None, 10, 4, {"keep": True, "outline": 2}),
    "GT_Instruction": (11.5, True, None, None, 8, 4, {"keep": True}),
    "GT_Dialogue": (13.5, False, None, None, 0, 4, {"left": 3.0, "hanging": 3.0, "line": PITCH_JP_14}),
    "GT_Scene": (11.5, False, GREY, None, 4, 4, {"italic": True}),
    "GT_Example": (11.5, False, None, None, 0, 2, {"left": 1.0, "line": PITCH_JP_12}),
    "GT_Exercise": (11.5, False, None, None, 0, 3, {"left": 1.0, "hanging": 0.6, "line": PITCH_JP_12}),
    "GT_Pattern": (15.5, True, BLUE_DARK, "center", 2, 2, {}),
    "GT_Note": (10.5, False, None, None, 0, 3, {}),
    "GT_TableText": (10.5, False, None, None, 1, 1, {}),
    "GT_TableHead": (10.5, True, BLUE_DARK, None, 1, 1, {"keep": True}),
    "GT_Placeholder": (10, False, GREY, "center", 2, 2, {"italic": True}),
    "GT_Caption": (10, False, GREY, "center", 2, 8, {"italic": True}),
    "GT_Figure": (11.5, False, None, "center", 4, 2, {"keep": True}),
    "GT_Reading": (13.5, False, None, None, 0, 4, {"first": 0.7, "line": PITCH_JP_14}),
    "GT_TOC": (12, False, None, None, 2, 2, {}),
    "GT_Guide": (10.5, False, None, None, 0, 3, {}),
    "GT_GuideHead": (13.5, True, RED, None, 10, 4, {"keep": True}),
    "GT_Spacer": (2, False, None, None, 0, 0, {}),
}

HEADING_STYLES = frozenset({"GT_LessonTitle", "GT_Section", "GT_SubHead", "GT_Instruction", "GT_GuideHead"})

# --- Table geometry: header signature -> column widths (cm, total = CONTENT_W) ---------
COLUMNS_VOCAB = (3.2, 5.0, 7.3, 1.2)
COLUMNS_KANJI_WORDS = (4.6, 5.0, 7.1)
COLUMNS_SELF_EVAL = (11.0, 1.9, 1.9, 1.9)
COLUMNS_KANJI_CARD = (2.3, 5.8, 8.6)  # 8.4 cm (6 x 1.4 cm) tracing grid + 0.1 cm margin each side
COLUMNS_BANNER = (3.3, 13.4)
COLUMNS_AUDIO = (13.7, 3.0)
COLUMNS_CULTURE = (10.4, 6.3)

COLUMNS_TOC = (2.4, 7.6, 6.7)
COLUMNS_CHARACTERS = (2.6, 2.9, 7.8, 3.4)

TABLE_COLUMNS = {
    ("Nhóm", "ことば", "Nghĩa", "＊"): COLUMNS_VOCAB,
    ("Từ", "Cách đọc", "Nghĩa"): COLUMNS_KANJI_WORDS,
    ("Từ ghép (JLPT)", "Cách đọc", "Nghĩa tiếng Việt"): COLUMNS_KANJI_WORDS,
    ("Tôi có thể…", "◎ Tốt", "○ Được", "△ Chưa"): COLUMNS_SELF_EVAL,
    ("Tôi có thể…", "◎", "○", "△"): COLUMNS_SELF_EVAL,
    ("Mục tiêu Can-do", "Đánh giá"): (14.0, 2.7),
    ("Hình", "Nhân vật", "Hồ sơ", "Giọng audio"): COLUMNS_CHARACTERS,
    ("Chữ Hán", "Furigana", "Romaji", "Từ loại", "Nghĩa tiếng Việt", "Ví dụ thực tế"):
        (1.9, 2.5, 2.2, 1.9, 3.2, 5.0),
}
