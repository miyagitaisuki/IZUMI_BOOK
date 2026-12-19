//! Locked design tokens for IZUMI BOOK (Style v2).
//!
//! Two deliberately separate layers:
//! 1. Closed semantic enums (role, style id, icon token, section kind, table kind).
//!    Adding a variant forces an exhaustive `match` to declare its colours, icon or role.
//! 2. Concrete [`ThemePack`] values and [`PageSpec`] geometry. Column widths are stored
//!    as proportional weights (per mille) and scaled by `PageSpec::content_width_cm`, so
//!    the same table geometry can be rendered on A4 or B5 without hard-coded centimetres.
//!
//! This mirrors `src/izumi_book/design.py` byte-for-byte on the Style v2 palette.

use serde::{Serialize, Serializer};
use serde_json::{json, Value};

/// A4 content width (21.0 cm page - 2.4 cm left - 1.9 cm right) = 16.7 cm.
pub const PAGE_A4_CONTENT_WIDTH_CM: f64 = 16.7;
/// B5 content width (17.6 cm page - 1.5 cm left - 1.5 cm right) = 14.6 cm.
pub const PAGE_B5_CONTENT_WIDTH_CM: f64 = 14.6;
/// OOXML twips (dxa) per centimetre (1440 dxa per inch / 2.54 cm per inch).
pub const DXA_PER_CM: f64 = 1440.0 / 2.54;
/// Neutral values always allowed by the colour whitelist.
pub const NEUTRAL_COLORS: [&str; 3] = ["auto", "FFFFFF", "000000"];
/// Header pastel fills recognised by the long-table header-row rule.
/// Matches `ROLE_PASTELS` in `design.py` (Style v2 washes + v2.0 washes + legacy blue light).
pub const HEADER_FILLS: [&str; 10] = [
    "EEF4FE", // BLUE_LIGHT
    "EBF7EE", // GREEN_WASH
    "FEF7E6", // AMBER_WASH
    "FCEEEF", // RED_WASH
    "F3F4F6", // GREY_WASH
    "E8F0FE", // v2.0 blue light
    "E6F4EA", // v2.0 green wash
    "FEF7E0", // v2.0 amber wash
    "FCEFED", // v2.0 red wash
    "E3EEF9", // LEGACY_BLUE_LIGHT
];

// ---------------------------------------------------------------------------------------
// ThemeId & PageSpec
// ---------------------------------------------------------------------------------------

/// Theme identifiers. Only `IzumiStyleV2` is locked in PR-1; a new theme forces a full
/// `ThemePack` declaration through the exhaustive `match` in [`theme`].
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum ThemeId {
    IzumiStyleV2,
}

impl ThemeId {
    pub const ALL: [ThemeId; 1] = [ThemeId::IzumiStyleV2];

    pub fn id(self) -> &'static str {
        match self {
            ThemeId::IzumiStyleV2 => "izumi-style-v2",
        }
    }

    pub fn parse(value: &str) -> Result<Self, String> {
        match value.trim().to_ascii_lowercase().as_str() {
            "izumi-style-v2" | "izumi_style_v2" => Ok(ThemeId::IzumiStyleV2),
            other => Err(format!(
                "Unknown theme '{other}' (supported: izumi-style-v2)"
            )),
        }
    }
}

impl Serialize for ThemeId {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        serializer.serialize_str(self.id())
    }
}

/// Page identifiers for [`PageSpec`].
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize)]
pub enum PageId {
    #[serde(rename = "a4")]
    A4,
    #[serde(rename = "b5")]
    B5,
}

impl PageId {
    pub const ALL: [PageId; 2] = [PageId::A4, PageId::B5];

    pub fn parse(value: &str) -> Result<Self, String> {
        match value.trim().to_ascii_lowercase().as_str() {
            "a4" => Ok(PageId::A4),
            "b5" => Ok(PageId::B5),
            other => Err(format!("Unknown page spec '{other}' (supported: a4, b5)")),
        }
    }

    pub fn id(self) -> &'static str {
        match self {
            PageId::A4 => "a4",
            PageId::B5 => "b5",
        }
    }

    pub fn spec(self) -> PageSpec {
        match self {
            PageId::A4 => PageSpec {
                id: self,
                width_cm: 21.0,
                height_cm: 29.7,
                content_width_cm: PAGE_A4_CONTENT_WIDTH_CM,
                margins_cm: Margins {
                    left_cm: 2.4,
                    right_cm: 1.9,
                    top_cm: 2.0,
                    bottom_cm: 2.0,
                },
            },
            PageId::B5 => PageSpec {
                id: self,
                width_cm: 17.6,
                height_cm: 25.0,
                content_width_cm: PAGE_B5_CONTENT_WIDTH_CM,
                margins_cm: Margins {
                    left_cm: 1.5,
                    right_cm: 1.5,
                    top_cm: 2.0,
                    bottom_cm: 2.0,
                },
            },
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
pub struct Margins {
    pub left_cm: f64,
    pub right_cm: f64,
    pub top_cm: f64,
    pub bottom_cm: f64,
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
pub struct PageSpec {
    pub id: PageId,
    pub width_cm: f64,
    pub height_cm: f64,
    pub content_width_cm: f64,
    pub margins_cm: Margins,
}

impl PageSpec {
    pub fn content_width_dxa(&self) -> f64 {
        self.content_width_cm * DXA_PER_CM
    }
}

// ---------------------------------------------------------------------------------------
// Pedagogy roles & styles & icons
// ---------------------------------------------------------------------------------------

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum PedagogyRole {
    Grammar,
    Vocab,
    Dialogue,
    Alert,
    Muted,
}

impl PedagogyRole {
    pub const ALL: [PedagogyRole; 5] = [
        PedagogyRole::Grammar,
        PedagogyRole::Vocab,
        PedagogyRole::Dialogue,
        PedagogyRole::Alert,
        PedagogyRole::Muted,
    ];
}

/// The 22 locked paragraph styles from `STYLE_SPECS` in `design.py`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum StyleId {
    GtBody,
    GtLessonTitle,
    GtLessonGoal,
    GtSection,
    GtSubHead,
    GtInstruction,
    GtDialogue,
    GtScene,
    GtExample,
    GtExercise,
    GtPattern,
    GtNote,
    GtTableText,
    GtTableHead,
    GtPlaceholder,
    GtCaption,
    GtFigure,
    GtReading,
    GtToc,
    GtGuide,
    GtGuideHead,
    GtSpacer,
}

impl StyleId {
    pub const ALL: [StyleId; 22] = [
        StyleId::GtBody,
        StyleId::GtLessonTitle,
        StyleId::GtLessonGoal,
        StyleId::GtSection,
        StyleId::GtSubHead,
        StyleId::GtInstruction,
        StyleId::GtDialogue,
        StyleId::GtScene,
        StyleId::GtExample,
        StyleId::GtExercise,
        StyleId::GtPattern,
        StyleId::GtNote,
        StyleId::GtTableText,
        StyleId::GtTableHead,
        StyleId::GtPlaceholder,
        StyleId::GtCaption,
        StyleId::GtFigure,
        StyleId::GtReading,
        StyleId::GtToc,
        StyleId::GtGuide,
        StyleId::GtGuideHead,
        StyleId::GtSpacer,
    ];

    pub fn name(self) -> &'static str {
        match self {
            StyleId::GtBody => "GT_Body",
            StyleId::GtLessonTitle => "GT_LessonTitle",
            StyleId::GtLessonGoal => "GT_LessonGoal",
            StyleId::GtSection => "GT_Section",
            StyleId::GtSubHead => "GT_SubHead",
            StyleId::GtInstruction => "GT_Instruction",
            StyleId::GtDialogue => "GT_Dialogue",
            StyleId::GtScene => "GT_Scene",
            StyleId::GtExample => "GT_Example",
            StyleId::GtExercise => "GT_Exercise",
            StyleId::GtPattern => "GT_Pattern",
            StyleId::GtNote => "GT_Note",
            StyleId::GtTableText => "GT_TableText",
            StyleId::GtTableHead => "GT_TableHead",
            StyleId::GtPlaceholder => "GT_Placeholder",
            StyleId::GtCaption => "GT_Caption",
            StyleId::GtFigure => "GT_Figure",
            StyleId::GtReading => "GT_Reading",
            StyleId::GtToc => "GT_TOC",
            StyleId::GtGuide => "GT_Guide",
            StyleId::GtGuideHead => "GT_GuideHead",
            StyleId::GtSpacer => "GT_Spacer",
        }
    }
}

impl Serialize for StyleId {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        serializer.serialize_str(self.name())
    }
}

/// The 14 locked pedagogy icon tokens from `icons.py::ICON_META`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum IconToken {
    Listen,
    Speak,
    Read,
    Write,
    Dialogue,
    Vocab,
    Grammar,
    Kanji,
    Culture,
    Alert,
    Important,
    Tip,
    Practice,
    Goal,
}

impl IconToken {
    pub const ALL: [IconToken; 14] = [
        IconToken::Listen,
        IconToken::Speak,
        IconToken::Read,
        IconToken::Write,
        IconToken::Dialogue,
        IconToken::Vocab,
        IconToken::Grammar,
        IconToken::Kanji,
        IconToken::Culture,
        IconToken::Alert,
        IconToken::Important,
        IconToken::Tip,
        IconToken::Practice,
        IconToken::Goal,
    ];

    pub fn id(self) -> &'static str {
        match self {
            IconToken::Listen => "listen",
            IconToken::Speak => "speak",
            IconToken::Read => "read",
            IconToken::Write => "write",
            IconToken::Dialogue => "dialogue",
            IconToken::Vocab => "vocab",
            IconToken::Grammar => "grammar",
            IconToken::Kanji => "kanji",
            IconToken::Culture => "culture",
            IconToken::Alert => "alert",
            IconToken::Important => "important",
            IconToken::Tip => "tip",
            IconToken::Practice => "practice",
            IconToken::Goal => "goal",
        }
    }

    pub fn label(self) -> &'static str {
        match self {
            IconToken::Listen => "Tập nghe",
            IconToken::Speak => "Tập nói",
            IconToken::Read => "Tập đọc",
            IconToken::Write => "Tập viết",
            IconToken::Dialogue => "Hội thoại",
            IconToken::Vocab => "Từ vựng",
            IconToken::Grammar => "Ngữ pháp",
            IconToken::Kanji => "Kanji",
            IconToken::Culture => "Văn hóa",
            IconToken::Alert => "Chú ý",
            IconToken::Important => "Quan trọng",
            IconToken::Tip => "Mẹo / Ghi chú",
            IconToken::Practice => "Luyện tập",
            IconToken::Goal => "Mục tiêu",
        }
    }

    /// (top/bright, bottom/deep) gradient stops from `ICON_GRADIENTS` in `design.py`.
    pub fn gradient(self) -> (&'static str, &'static str) {
        match self {
            IconToken::Listen => ("4285F4", "9B72CB"),    // gemini
            IconToken::Speak => ("FBBC04", "E67700"),     // dialogue
            IconToken::Read => ("24C1E0", "1A73E8"),      // teal
            IconToken::Write => ("34A853", "0D5A2A"),     // vocab
            IconToken::Dialogue => ("FBBC04", "E67700"),  // dialogue
            IconToken::Vocab => ("34A853", "0D5A2A"),     // vocab
            IconToken::Grammar => ("4285F4", "174EA6"),   // grammar
            IconToken::Kanji => ("AF87DC", "6D4AFF"),     // purple
            IconToken::Culture => ("F28B82", "D96570"),   // pink
            IconToken::Alert => ("EE675C", "A50E0E"),     // alert
            IconToken::Important => ("FF9E2C", "E67700"), // preview
            IconToken::Tip => ("FBBC04", "E67700"),       // dialogue
            IconToken::Practice => ("34A853", "0D5A2A"),  // vocab
            IconToken::Goal => ("4285F4", "9B72CB"),      // gemini
        }
    }
}

impl Serialize for IconToken {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        serializer.serialize_str(self.id())
    }
}

/// The 9 lesson section kinds. Each maps exhaustively to a [`PedagogyRole`] and an
/// [`IconToken`] (mirrors `SECTION_ROLE` / `SECTION_ICON` in `design.py`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum SectionKind {
    Dialogue,
    Vocabulary,
    Grammar,
    ExpressionNotes,
    Practice,
    ReadingWriting,
    ReviewPractice,
    Culture,
    SelfEvaluation,
}

impl SectionKind {
    pub const ALL: [SectionKind; 9] = [
        SectionKind::Dialogue,
        SectionKind::Vocabulary,
        SectionKind::Grammar,
        SectionKind::ExpressionNotes,
        SectionKind::Practice,
        SectionKind::ReadingWriting,
        SectionKind::ReviewPractice,
        SectionKind::Culture,
        SectionKind::SelfEvaluation,
    ];

    pub fn id(self) -> &'static str {
        match self {
            SectionKind::Dialogue => "dialogue",
            SectionKind::Vocabulary => "vocabulary",
            SectionKind::Grammar => "grammar",
            SectionKind::ExpressionNotes => "expression_notes",
            SectionKind::Practice => "practice",
            SectionKind::ReadingWriting => "reading_writing",
            SectionKind::ReviewPractice => "review_practice",
            SectionKind::Culture => "culture",
            SectionKind::SelfEvaluation => "self_evaluation",
        }
    }

    pub fn number(self) -> u8 {
        match self {
            SectionKind::Dialogue => 1,
            SectionKind::Vocabulary => 2,
            SectionKind::Grammar => 3,
            SectionKind::ExpressionNotes => 4,
            SectionKind::Practice => 5,
            SectionKind::ReadingWriting => 6,
            SectionKind::ReviewPractice => 7,
            SectionKind::Culture => 8,
            SectionKind::SelfEvaluation => 9,
        }
    }

    pub fn role(self) -> PedagogyRole {
        match self {
            SectionKind::Dialogue => PedagogyRole::Dialogue,
            SectionKind::Vocabulary => PedagogyRole::Vocab,
            SectionKind::Grammar => PedagogyRole::Grammar,
            SectionKind::ExpressionNotes => PedagogyRole::Alert,
            SectionKind::Practice => PedagogyRole::Vocab,
            SectionKind::ReadingWriting => PedagogyRole::Vocab,
            SectionKind::ReviewPractice => PedagogyRole::Vocab,
            SectionKind::Culture => PedagogyRole::Dialogue,
            SectionKind::SelfEvaluation => PedagogyRole::Vocab,
        }
    }

    pub fn icon(self) -> IconToken {
        match self {
            SectionKind::Dialogue => IconToken::Dialogue,
            SectionKind::Vocabulary => IconToken::Vocab,
            SectionKind::Grammar => IconToken::Grammar,
            SectionKind::ExpressionNotes => IconToken::Alert,
            SectionKind::Practice => IconToken::Practice,
            SectionKind::ReadingWriting => IconToken::Kanji,
            SectionKind::ReviewPractice => IconToken::Practice,
            SectionKind::Culture => IconToken::Culture,
            SectionKind::SelfEvaluation => IconToken::Goal,
        }
    }

    pub fn jp_kana(self) -> &'static str {
        match self {
            SectionKind::Dialogue => "かいわ",
            SectionKind::Vocabulary => "ことば",
            SectionKind::Grammar => "ぶんぽう",
            SectionKind::ExpressionNotes => "ひょうげんノート",
            SectionKind::Practice => "れんしゅう",
            SectionKind::ReadingWriting => "よみかき",
            SectionKind::ReviewPractice => "まとめのれんしゅう",
            SectionKind::Culture => "ぶんか",
            SectionKind::SelfEvaluation => "じこひょうか",
        }
    }

    pub fn vn_label(self) -> &'static str {
        match self {
            SectionKind::Dialogue => "Hội thoại",
            SectionKind::Vocabulary => "Từ vựng",
            SectionKind::Grammar => "Ngữ pháp",
            SectionKind::ExpressionNotes => "Ghi chú cách nói",
            SectionKind::Practice => "Luyện tập",
            SectionKind::ReadingWriting => "Đọc – Viết",
            SectionKind::ReviewPractice => "Luyện tập tổng hợp",
            SectionKind::Culture => "Văn hóa",
            SectionKind::SelfEvaluation => "Tự đánh giá",
        }
    }
}

// ---------------------------------------------------------------------------------------
// Table geometry (proportional weights in per mille of content width)
// ---------------------------------------------------------------------------------------

/// Table geometry kinds derived from `TABLE_COLUMNS` / `COLUMNS_*` in `design.py`.
/// Weights are proportional per-mille ratios (sum 1000), never raw centimetres.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum TableKind {
    LessonBanner,
    Audio,
    VocabFourColumn,
    KanjiWords,
    SelfEvaluation,
    KanjiCard,
    Characters,
    GoalEvaluation,
    KanjiDetail,
    TableOfContents,
    Culture,
}

impl TableKind {
    pub const ALL: [TableKind; 11] = [
        TableKind::LessonBanner,
        TableKind::Audio,
        TableKind::VocabFourColumn,
        TableKind::KanjiWords,
        TableKind::SelfEvaluation,
        TableKind::KanjiCard,
        TableKind::Characters,
        TableKind::GoalEvaluation,
        TableKind::KanjiDetail,
        TableKind::TableOfContents,
        TableKind::Culture,
    ];

    pub fn id(self) -> &'static str {
        match self {
            TableKind::LessonBanner => "lesson_banner",
            TableKind::Audio => "audio",
            TableKind::VocabFourColumn => "vocab_four_column",
            TableKind::KanjiWords => "kanji_words",
            TableKind::SelfEvaluation => "self_evaluation",
            TableKind::KanjiCard => "kanji_card",
            TableKind::Characters => "characters",
            TableKind::GoalEvaluation => "goal_evaluation",
            TableKind::KanjiDetail => "kanji_detail",
            TableKind::TableOfContents => "table_of_contents",
            TableKind::Culture => "culture",
        }
    }

    /// Proportional weights in per mille (dimensionless; 1000 = full content width).
    pub fn weights(self) -> &'static [u32] {
        match self {
            TableKind::LessonBanner => &[198, 802],
            TableKind::Audio => &[820, 180],
            TableKind::VocabFourColumn => &[192, 299, 437, 72],
            TableKind::KanjiWords => &[276, 299, 425],
            TableKind::SelfEvaluation => &[658, 114, 114, 114],
            TableKind::KanjiCard => &[138, 347, 515],
            TableKind::Characters => &[156, 174, 467, 203],
            TableKind::GoalEvaluation => &[838, 162],
            TableKind::KanjiDetail => &[114, 150, 132, 114, 191, 299],
            TableKind::TableOfContents => &[144, 455, 401],
            TableKind::Culture => &[623, 377],
        }
    }

    /// Normalised ratios (each 0..=1, sum = 1.0).
    pub fn ratios(self) -> Vec<f64> {
        let weights = self.weights();
        let total: f64 = weights.iter().map(|w| f64::from(*w)).sum();
        weights.iter().map(|w| f64::from(*w) / total).collect()
    }

    pub fn widths_cm(self, page: &PageSpec) -> Vec<f64> {
        self.ratios()
            .into_iter()
            .map(|r| r * page.content_width_cm)
            .collect()
    }

    pub fn widths_dxa(self, page: &PageSpec) -> Vec<f64> {
        self.ratios()
            .into_iter()
            .map(|r| r * page.content_width_dxa())
            .collect()
    }
}

// ---------------------------------------------------------------------------------------
// ThemePack
// ---------------------------------------------------------------------------------------

#[derive(Debug, Clone, Copy, Serialize)]
pub struct Colors {
    pub g_blue: &'static str,
    pub g_red: &'static str,
    pub g_yellow: &'static str,
    pub g_green: &'static str,
    pub blue: &'static str,
    pub blue_dark: &'static str,
    pub blue_light: &'static str,
    pub blue_wash: &'static str,
    pub placeholder_fill: &'static str,
    pub red: &'static str,
    pub red_accent: &'static str,
    pub red_wash: &'static str,
    pub amber_accent: &'static str,
    pub amber_dark: &'static str,
    pub amber_wash: &'static str,
    pub green_accent: &'static str,
    pub green_dark: &'static str,
    pub green_wash: &'static str,
    pub grey: &'static str,
    pub grey_accent: &'static str,
    pub grey_wash: &'static str,
    pub hairline: &'static str,
    pub preview_orange: &'static str,
    pub preview_orange_dark: &'static str,
}

impl Colors {
    pub fn tokens(&self) -> [&'static str; 24] {
        [
            self.g_blue,
            self.g_red,
            self.g_yellow,
            self.g_green,
            self.blue,
            self.blue_dark,
            self.blue_light,
            self.blue_wash,
            self.placeholder_fill,
            self.red,
            self.red_accent,
            self.red_wash,
            self.amber_accent,
            self.amber_dark,
            self.amber_wash,
            self.green_accent,
            self.green_dark,
            self.green_wash,
            self.grey,
            self.grey_accent,
            self.grey_wash,
            self.hairline,
            self.preview_orange,
            self.preview_orange_dark,
        ]
    }
}

#[derive(Debug, Clone, Copy, Serialize)]
pub struct Gradients {
    pub gemini: [&'static str; 3],
    pub blue_white: [&'static str; 3],
    pub banner_stops: [&'static str; 4],
}

impl Gradients {
    pub fn tokens(&self) -> [&'static str; 10] {
        [
            self.gemini[0],
            self.gemini[1],
            self.gemini[2],
            self.blue_white[0],
            self.blue_white[1],
            self.blue_white[2],
            self.banner_stops[0],
            self.banner_stops[1],
            self.banner_stops[2],
            self.banner_stops[3],
        ]
    }
}

#[derive(Debug, Clone, Copy, Serialize)]
pub struct LegacyColors {
    pub legacy_red: &'static str,
    pub legacy_blue: &'static str,
    pub legacy_blue_light: &'static str,
    pub legacy_placeholder_fill: &'static str,
}

impl LegacyColors {
    pub fn tokens(&self) -> [&'static str; 4] {
        [
            self.legacy_red,
            self.legacy_blue,
            self.legacy_blue_light,
            self.legacy_placeholder_fill,
        ]
    }
}

#[derive(Debug, Clone, Copy, Serialize)]
pub struct FontSet {
    pub jp: &'static str,
    pub vn: &'static str,
    pub vn_light: &'static str,
    pub vn_semibold: &'static str,
}

impl FontSet {
    pub fn tokens(&self) -> [&'static str; 4] {
        [self.jp, self.vn, self.vn_light, self.vn_semibold]
    }

    pub fn is_allowed(&self, value: &str) -> bool {
        self.tokens().contains(&value)
    }
}

#[derive(Debug, Clone, Copy, Serialize)]
pub struct RoleTone {
    pub accent: &'static str,
    pub pastel: &'static str,
    pub dark: &'static str,
}

#[derive(Debug, Clone, Copy, Serialize)]
pub struct RoleSpec {
    pub role: PedagogyRole,
    pub tone: RoleTone,
}

#[derive(Debug, Clone, Copy, Serialize)]
pub struct ThemePack {
    pub id: ThemeId,
    pub colors: Colors,
    pub google_4: [&'static str; 4],
    pub gradients: Gradients,
    pub roles: [RoleSpec; 5],
    pub pastel_washes: [&'static str; 5],
    pub legacy_colors: LegacyColors,
    pub fonts: FontSet,
    pub styles: [StyleId; 22],
    pub icons: [IconToken; 14],
}

impl ThemePack {
    /// Every Style v2 colour token (base palette + gradients + icon gradient stops).
    pub fn theme_colors(&self) -> Vec<&'static str> {
        let mut out: Vec<&'static str> = Vec::new();
        out.extend(self.colors.tokens());
        out.extend(self.google_4);
        out.extend(self.gradients.tokens());
        for icon in self.icons {
            let (top, bottom) = icon.gradient();
            out.push(top);
            out.push(bottom);
        }
        out.sort_unstable();
        out.dedup();
        out
    }

    /// Colour whitelist gate: ThemePack palette + neutral values, plus the four legacy
    /// colours only when `--allow-legacy` is active.
    pub fn is_allowed_color(&self, value: &str, allow_legacy: bool) -> bool {
        let v = value.trim().to_ascii_uppercase();
        if v.is_empty() {
            return false;
        }
        if NEUTRAL_COLORS.iter().any(|n| n.eq_ignore_ascii_case(&v)) {
            return true;
        }
        if self.theme_colors().iter().any(|token| *token == v) {
            return true;
        }
        allow_legacy && self.legacy_colors.tokens().iter().any(|token| *token == v)
    }

    pub fn is_allowed_font(&self, value: &str) -> bool {
        self.fonts.is_allowed(value.trim())
    }

    /// `name` is the resolved style name (via `styles.xml` id -> name mapping when available).
    pub fn is_allowed_style(&self, name: &str) -> bool {
        self.styles.iter().any(|style| style.name() == name)
    }

    pub fn style_names(&self) -> [&'static str; 22] {
        let names: Vec<&'static str> = self.styles.iter().map(|s| s.name()).collect();
        // `styles` is a fixed 22-element array, so this conversion cannot fail.
        let mut out = [""; 22];
        for (slot, name) in out.iter_mut().zip(names) {
            *slot = name;
        }
        out
    }

    pub fn tone_for(&self, role: PedagogyRole) -> RoleTone {
        let index = match role {
            PedagogyRole::Grammar => 0,
            PedagogyRole::Vocab => 1,
            PedagogyRole::Dialogue => 2,
            PedagogyRole::Alert => 3,
            PedagogyRole::Muted => 4,
        };
        self.roles[index].tone
    }
}

pub const IZUMI_STYLE_V2: ThemePack = ThemePack {
    id: ThemeId::IzumiStyleV2,
    colors: Colors {
        g_blue: "4285F4",
        g_red: "D93025",
        g_yellow: "F29900",
        g_green: "1E8E3E",
        blue: "1A73E8",
        blue_dark: "174EA6",
        blue_light: "EEF4FE",
        blue_wash: "F4F8FE",
        placeholder_fill: "F8FAFC",
        red: "A50E0E",
        red_accent: "D93025",
        red_wash: "FCEEEF",
        amber_accent: "F29900",
        amber_dark: "7A4100",
        amber_wash: "FEF7E6",
        green_accent: "1E8E3E",
        green_dark: "0D5A2A",
        green_wash: "EBF7EE",
        grey: "3C4043",
        grey_accent: "5F6368",
        grey_wash: "F3F4F6",
        hairline: "E2E8F0",
        preview_orange: "E67700",
        preview_orange_dark: "B45309",
    },
    google_4: ["4285F4", "D93025", "F29900", "1E8E3E"],
    gradients: Gradients {
        gemini: ["4285F4", "9B72CB", "D96570"],
        blue_white: ["1A73E8", "8AB4F8", "FFFFFF"],
        banner_stops: ["0B57D0", "3186FF", "749BFF", "9B72CB"],
    },
    roles: [
        RoleSpec {
            role: PedagogyRole::Grammar,
            tone: RoleTone {
                accent: "1A73E8",
                pastel: "EEF4FE",
                dark: "174EA6",
            },
        },
        RoleSpec {
            role: PedagogyRole::Vocab,
            tone: RoleTone {
                accent: "1E8E3E",
                pastel: "EBF7EE",
                dark: "0D5A2A",
            },
        },
        RoleSpec {
            role: PedagogyRole::Dialogue,
            tone: RoleTone {
                accent: "F29900",
                pastel: "FEF7E6",
                dark: "7A4100",
            },
        },
        RoleSpec {
            role: PedagogyRole::Alert,
            tone: RoleTone {
                accent: "D93025",
                pastel: "FCEEEF",
                dark: "A50E0E",
            },
        },
        RoleSpec {
            role: PedagogyRole::Muted,
            tone: RoleTone {
                accent: "5F6368",
                pastel: "F3F4F6",
                dark: "3C4043",
            },
        },
    ],
    pastel_washes: ["EEF4FE", "EBF7EE", "FEF7E6", "FCEEEF", "F3F4F6"],
    legacy_colors: LegacyColors {
        legacy_red: "C8102E",
        legacy_blue: "1F5FAD",
        legacy_blue_light: "E3EEF9",
        legacy_placeholder_fill: "F4F8FC",
    },
    fonts: FontSet {
        jp: "UD Digi Kyokasho NP",
        vn: "Inter 18pt",
        vn_light: "Inter 18pt Light",
        vn_semibold: "Inter 18pt SemiBold",
    },
    styles: StyleId::ALL,
    icons: IconToken::ALL,
};

/// Resolve a [`ThemeId`] to its locked [`ThemePack`] through an exhaustive match.
pub fn theme(id: ThemeId) -> &'static ThemePack {
    match id {
        ThemeId::IzumiStyleV2 => &IZUMI_STYLE_V2,
    }
}

/// Recursively sort JSON object keys so serialisation/hash is independent of map order.
fn canonicalize(value: Value) -> Value {
    match value {
        Value::Object(map) => {
            let mut entries: Vec<(String, Value)> = map.into_iter().collect();
            entries.sort_by(|a, b| a.0.cmp(&b.0));
            let mut sorted = serde_json::Map::new();
            for (key, item) in entries {
                sorted.insert(key, canonicalize(item));
            }
            Value::Object(sorted)
        }
        Value::Array(items) => Value::Array(items.into_iter().map(canonicalize).collect()),
        other => other,
    }
}

/// Full `dump-tokens` JSON payload for a theme + page selection (canonical key order).
pub fn dump_tokens(theme_id: ThemeId, page_id: PageId) -> Value {
    let pack = theme(theme_id);
    let page = page_id.spec();
    let pages: Vec<Value> = PageId::ALL.iter().map(|id| json!(id.spec())).collect();
    let sections: Vec<Value> = SectionKind::ALL
        .iter()
        .map(|section| {
            json!({
                "id": section.id(),
                "number": section.number(),
                "role": section.role(),
                "icon": section.icon().id(),
                "icon_label": section.icon().label(),
                "jp_kana": section.jp_kana(),
                "vn_label": section.vn_label(),
            })
        })
        .collect();
    let icons: Vec<Value> = pack
        .icons
        .iter()
        .map(|icon| {
            let (top, bottom) = icon.gradient();
            json!({
                "id": icon.id(),
                "label": icon.label(),
                "gradient": { "top": top, "bottom": bottom },
            })
        })
        .collect();
    let styles: Vec<&'static str> = StyleId::ALL.iter().map(|style| style.name()).collect();
    let tables: Vec<Value> = TableKind::ALL
        .iter()
        .map(|table| {
            let ratios = table.ratios();
            let widths_cm: Vec<f64> = ratios
                .iter()
                .map(|ratio| ratio * page.content_width_cm)
                .collect();
            json!({
                "id": table.id(),
                "weights": table.weights(),
                "ratios": ratios,
                "widths_cm": widths_cm,
            })
        })
        .collect();

    let raw = json!({
        "theme": {
            "id": pack.id,
            "colors": pack.colors,
            "google_4": pack.google_4,
            "gradients": pack.gradients,
            "roles": pack.roles,
            "pastel_washes": pack.pastel_washes,
            "legacy_colors": pack.legacy_colors,
            "fonts": pack.fonts,
            "styles": styles,
            "icons": icons,
        },
        "page": page,
        "pages": pages,
        "sections": sections,
        "tables": tables,
        "neutral_colors": NEUTRAL_COLORS,
        "counts": {
            "styles": StyleId::ALL.len(),
            "roles": PedagogyRole::ALL.len(),
            "icons": IconToken::ALL.len(),
            "sections": SectionKind::ALL.len(),
            "tables": TableKind::ALL.len(),
        },
    });
    canonicalize(raw)
}

/// SHA-256 of the canonical compact JSON of [`dump_tokens`] (lowercase hex).
pub fn tokens_sha256(theme_id: ThemeId, page_id: PageId) -> String {
    use sha2::{Digest, Sha256};
    let payload = dump_tokens(theme_id, page_id);
    let text = payload.to_string();
    let digest = Sha256::digest(text.as_bytes());
    let mut out = String::with_capacity(digest.len() * 2);
    for byte in digest {
        out.push_str(&format!("{byte:02x}"));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn locked_counts_match_style_v2() {
        let pack = theme(ThemeId::IzumiStyleV2);
        assert_eq!(pack.styles.len(), 22);
        assert_eq!(pack.roles.len(), 5);
        assert_eq!(pack.icons.len(), 14);
        assert_eq!(SectionKind::ALL.len(), 9);
        assert_eq!(TableKind::ALL.len(), 11);
        assert_eq!(pack.fonts.tokens().len(), 4);
    }

    #[test]
    fn style_and_icon_ids_are_unique() {
        let mut styles: Vec<&str> = StyleId::ALL.iter().map(|s| s.name()).collect();
        styles.sort_unstable();
        styles.dedup();
        assert_eq!(styles.len(), 22);

        let mut icons: Vec<&str> = IconToken::ALL.iter().map(|i| i.id()).collect();
        icons.sort_unstable();
        icons.dedup();
        assert_eq!(icons.len(), 14);

        let mut sections: Vec<&str> = SectionKind::ALL.iter().map(|s| s.id()).collect();
        sections.sort_unstable();
        sections.dedup();
        assert_eq!(sections.len(), 9);
    }

    #[test]
    fn every_section_maps_to_a_declared_role_and_tone() {
        let pack = theme(ThemeId::IzumiStyleV2);
        for section in SectionKind::ALL {
            let role = section.role();
            assert!(PedagogyRole::ALL.contains(&role));
            let tone = pack.tone_for(role);
            assert!(pack.is_allowed_color(tone.accent, false));
            assert!(pack.is_allowed_color(tone.pastel, false));
            assert!(pack.is_allowed_color(tone.dark, false));
            assert!(IconToken::ALL.contains(&section.icon()));
        }
    }

    #[test]
    fn page_specs_lock_content_widths() {
        let a4 = PageId::A4.spec();
        let b5 = PageId::B5.spec();
        assert!((a4.content_width_cm - 16.7).abs() < 1e-9);
        assert!((b5.content_width_cm - 14.6).abs() < 1e-9);
        assert!(b5.content_width_cm < a4.content_width_cm);
        // 16.7 cm = 9467.7 dxa, the width python-docx rounds to 9468/9469.
        assert!((a4.content_width_dxa() - 9_467.716_535).abs() < 1e-2);
    }

    #[test]
    fn table_ratios_are_proportional_and_scale_with_page() {
        let a4 = PageId::A4.spec();
        let b5 = PageId::B5.spec();
        for table in TableKind::ALL {
            let ratios = table.ratios();
            let sum: f64 = ratios.iter().sum();
            assert!((sum - 1.0).abs() < 1e-9, "{} ratios sum {sum}", table.id());
            let widths_a4 = table.widths_cm(&a4);
            let widths_b5 = table.widths_cm(&b5);
            let total_a4: f64 = widths_a4.iter().sum();
            let total_b5: f64 = widths_b5.iter().sum();
            assert!((total_a4 - 16.7).abs() < 1e-9);
            assert!((total_b5 - 14.6).abs() < 1e-9);
        }
        let vocab = TableKind::VocabFourColumn.widths_cm(&a4);
        let expected = [3.2, 5.0, 7.3, 1.2];
        for (got, want) in vocab.iter().zip(expected) {
            assert!((got - want).abs() < 0.01, "got {got}, want {want}");
        }
    }

    #[test]
    fn color_whitelist_rejects_unknown_and_gates_legacy() {
        let pack = theme(ThemeId::IzumiStyleV2);
        assert!(pack.is_allowed_color("4285F4", false));
        assert!(pack.is_allowed_color("ebf7ee", false));
        assert!(pack.is_allowed_color("auto", false));
        assert!(pack.is_allowed_color("FFFFFF", false));
        assert!(pack.is_allowed_color("000000", false));
        assert!(!pack.is_allowed_color("ABCDEF", false));
        assert!(!pack.is_allowed_color("C8102E", false));
        assert!(pack.is_allowed_color("C8102E", true));
        assert!(pack.is_allowed_color("1F5FAD", true));
        assert!(pack.is_allowed_color("E3EEF9", true));
        assert!(pack.is_allowed_color("F4F8FC", true));
        assert!(!pack.is_allowed_color("123456", true));
    }

    #[test]
    fn palettes_cover_design_py_constants() {
        let pack = theme(ThemeId::IzumiStyleV2);
        let tokens = pack.theme_colors();
        for expected in [
            "4285F4", "D93025", "F29900", "1E8E3E", "1A73E8", "174EA6", "EEF4FE", "F4F8FE",
            "F8FAFC", "A50E0E", "FCEEEF", "7A4100", "FEF7E6", "0D5A2A", "EBF7EE", "3C4043",
            "5F6368", "F3F4F6", "E2E8F0", "E67700", "B45309", "9B72CB", "D96570", "8AB4F8",
            "0B57D0", "3186FF", "749BFF", "34A853", "FBBC04", "EE675C", "FF9E2C", "F28B82",
            "24C1E0", "AF87DC", "6D4AFF",
        ] {
            assert!(
                tokens.contains(&expected),
                "missing palette token {expected}"
            );
        }
        let fonts = pack.fonts.tokens();
        assert!(fonts.contains(&"UD Digi Kyokasho NP"));
        assert!(fonts.contains(&"Inter 18pt"));
        assert!(fonts.contains(&"Inter 18pt Light"));
        assert!(fonts.contains(&"Inter 18pt SemiBold"));
        assert!(!pack.is_allowed_font("Comic Sans MS"));
    }

    #[test]
    fn dump_tokens_json_is_complete() {
        let payload = dump_tokens(ThemeId::IzumiStyleV2, PageId::A4);
        assert_eq!(payload["theme"]["id"], "izumi-style-v2");
        assert_eq!(payload["page"]["id"], "a4");
        assert_eq!(payload["theme"]["styles"].as_array().unwrap().len(), 22);
        assert_eq!(payload["theme"]["icons"].as_array().unwrap().len(), 14);
        assert_eq!(payload["theme"]["roles"].as_array().unwrap().len(), 5);
        assert_eq!(payload["sections"].as_array().unwrap().len(), 9);
        assert_eq!(payload["tables"].as_array().unwrap().len(), 11);
        assert_eq!(payload["pages"].as_array().unwrap().len(), 2);
        assert_eq!(payload["theme"]["legacy_colors"]["legacy_red"], "C8102E");
        assert_eq!(payload["theme"]["fonts"]["jp"], "UD Digi Kyokasho NP");
        assert_eq!(payload["theme"]["gradients"]["gemini"][1], "9B72CB");
        assert_eq!(payload["counts"]["styles"], 22);
    }

    #[test]
    fn tokens_sha256_snapshot_is_locked() {
        assert_eq!(
            tokens_sha256(ThemeId::IzumiStyleV2, PageId::A4),
            "826452614b026b1192b479b4a7bf8382f1688306dc425aa968783dd741c24c02"
        );
        assert_eq!(
            tokens_sha256(ThemeId::IzumiStyleV2, PageId::B5),
            "94b5a8ccfdc44097af4c42ec1766325840afb3b21705a520629ce1ca433268db"
        );
        // Deterministic canonical JSON: same call twice, keys sorted at every level.
        let first = serde_json::to_string(&dump_tokens(ThemeId::IzumiStyleV2, PageId::A4)).unwrap();
        let second =
            serde_json::to_string(&dump_tokens(ThemeId::IzumiStyleV2, PageId::A4)).unwrap();
        assert_eq!(first, second);
        assert!(first.starts_with(r#"{"counts":"#));
    }

    #[test]
    fn theme_and_page_parsing_is_strict() {
        assert_eq!(ThemeId::parse("izumi-style-v2"), Ok(ThemeId::IzumiStyleV2));
        assert!(ThemeId::parse("izumi-style-v7").is_err());
        assert_eq!(PageId::parse("A4"), Ok(PageId::A4));
        assert_eq!(PageId::parse("b5"), Ok(PageId::B5));
        assert!(PageId::parse("letter").is_err());
    }
}
