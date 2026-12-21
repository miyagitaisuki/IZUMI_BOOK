//! `SeriesProfile`: the locked rules of one textbook series.
//!
//! The default profile (`SeriesId::IzumiJlpt21`) describes the 21-booklet N5-N3 series:
//! 6 N5 books, 6 N4 books and 9 N3 books; a kanji ceiling of 5 per lesson for N5/N4 and 6 for
//! N3 (mirrors `n3_builder.py::N3_DEFAULT_KANJI_CEILING`); the three N3 register labels
//! (`【硬い表現】`, `【話し言葉】`, `【書き・話し両方】`); 4 can-do goals per lesson; the nine
//! numbered sections; appendices A-F; and `audio_engine = "aivis"` only.
//!
//! A different series (for example "Tiếng Nhật Du lịch") is defined by building a
//! [`SeriesProfile`] value and calling [`SeriesProfile::validate`] - no core file has to
//! change. The `series_code` namespace keeps new `book_id` / `course_code` / `stable_id`
//! prefixes from colliding with the IZUMI series, `demix` or QBank.

use crate::design::SectionKind;
use crate::qc::BANNED_LINGUISTIC_TERMS;
use fancy_regex::Regex;
use serde::{Deserialize, Serialize};

/// The only audio engine allowed in every series (AivisSpeech; VOICEVOX is forbidden).
pub const AUDIO_ENGINE: &str = "aivis";
/// Brand printed in the footer of the IZUMI series.
pub const BRAND: &str = "IZUMI BOOK";
/// Exact number of can-do goals per lesson in the IZUMI series (`qc.GOALS_PER_LESSON`).
pub const GOALS_PER_LESSON: usize = 4;
/// Grammar points ceiling per lesson (`n3_builder.N3_GRAMMAR_CEILING`).
pub const GRAMMAR_CEILING: usize = 4;
/// Kanji cards ceiling per lesson for N5 and N4 (`qc.KANJI_PER_LESSON`).
pub const KANJI_CEILING_N5_N4: usize = 5;
/// Kanji cards ceiling per lesson for N3 (`n3_builder.N3_DEFAULT_KANJI_CEILING`).
pub const KANJI_CEILING_N3: usize = 6;
/// Whole-series kanji target (`bake.KANJI_TARGET`).
pub const KANJI_SERIES_TARGET: usize = 640;
/// Studio hosts of the IMEJI University cast (`config.STUDIO_HOSTS`).
pub const STUDIO_HOSTS: [&str; 4] = ["Izumi", "Hana", "Fumi", "Nagi"];
/// Art direction passed to IZUMI_STUDIO_RUST.
pub const ART_DIRECTION: &str = "Lemo-Opuscar";
/// Illustration style of the IZUMI series (`config.ILLUSTRATION_STYLE`).
pub const ILLUSTRATION_STYLE: &str = "realistic";
/// The three N3 register labels (`n3_builder.N3_ALLOWED_REGISTERS`), in source order.
pub const N3_ALLOWED_REGISTERS: [&str; 3] = ["【硬い表現】", "【話し言葉】", "【書き・話し両方】"];
/// Ruby form of each N3 register label (`n3_builder._REGISTER_RUBY`).
pub const N3_REGISTER_RUBY: [(&str, &str); 3] = [
    ("【硬い表現】", "【硬{かた}い表現{ひょうげん}】"),
    ("【話し言葉】", "【話{はな}し言葉{ことば}】"),
    (
        "【書き・話し両方】",
        "【書{か}き・話{はな}し両方{りょうほう}】",
    ),
];
/// N3 nine-section Japanese kana labels with ruby (`n3_builder._SECTION_JP_RUBY`).
pub const N3_SECTION_JP_KANA: [&str; 9] = [
    "本文{ほんぶん}・かいわ",
    "語彙{ごい}・連語{れんご}",
    "文法{ぶんぽう}・使{つか}い分{わ}け",
    "使{つか}い分{わ}け・表現{ひょうげん}ノート",
    "実践{じっせん}れんしゅう",
    "よみかき",
    "まとめのれんしゅう",
    "ぶんか",
    "じこひょうか",
];
/// N3 nine-section Vietnamese labels (`n3_builder.N3_SECTION_SPECS[].label_vn`).
pub const N3_SECTION_VN_LABEL: [&str; 9] = [
    "Văn bản ngữ cảnh & hội thoại",
    "Từ vựng, collocation & từ tượng thanh/tượng hình",
    "Ngữ pháp & nhãn văn phong",
    "Bảng đối chiếu cấu trúc dễ nhầm",
    "Bài tập thực hành (★ & ngữ pháp đoạn văn)",
    "Kanji, từ đồng âm & chiến thuật đọc hiểu",
    "Quét thông tin & thảo luận",
    "Văn hóa công sở & xã hội hiện đại",
    "Tự đánh giá 4 cột khớp Can-do",
];

/// Japanese kana label (with ruby) of an N3 lesson section.
pub fn n3_section_jp_kana(kind: SectionKind) -> &'static str {
    let index = (kind.number() as usize).saturating_sub(1);
    N3_SECTION_JP_KANA.get(index).copied().unwrap_or("")
}

/// Vietnamese label of an N3 lesson section.
pub fn n3_section_vn_label(kind: SectionKind) -> &'static str {
    let index = (kind.number() as usize).saturating_sub(1);
    N3_SECTION_VN_LABEL.get(index).copied().unwrap_or("")
}
/// Default title of the IZUMI series (`config.BookConfig.book_title`).
pub const IZUMI_BOOK_TITLE: &str = "IZUMI BOOK · Giáo trình Tiếng Nhật Hiện đại";

/// JLPT levels handled by the lesson contract v1 (closed set).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord, Serialize, Deserialize)]
pub enum JlptLevel {
    #[serde(rename = "N5")]
    N5,
    #[serde(rename = "N4")]
    N4,
    #[serde(rename = "N3")]
    N3,
}

impl JlptLevel {
    pub const ALL: [JlptLevel; 3] = [JlptLevel::N5, JlptLevel::N4, JlptLevel::N3];

    pub fn as_str(self) -> &'static str {
        match self {
            JlptLevel::N5 => "N5",
            JlptLevel::N4 => "N4",
            JlptLevel::N3 => "N3",
        }
    }

    pub fn parse(value: &str) -> Result<Self, String> {
        match value.trim().to_ascii_uppercase().as_str() {
            "N5" => Ok(JlptLevel::N5),
            "N4" => Ok(JlptLevel::N4),
            "N3" => Ok(JlptLevel::N3),
            other => Err(format!(
                "Unknown JLPT level '{other}' (supported: N5, N4, N3)"
            )),
        }
    }
}

/// UI label locale of a series.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize)]
pub enum Locale {
    #[serde(rename = "vi")]
    Vi,
    #[serde(rename = "en")]
    En,
    #[serde(rename = "ja")]
    Ja,
}

impl Locale {
    pub const ALL: [Locale; 3] = [Locale::Vi, Locale::En, Locale::Ja];

    pub fn id(self) -> &'static str {
        match self {
            Locale::Vi => "vi",
            Locale::En => "en",
            Locale::Ja => "ja",
        }
    }

    pub fn parse(value: &str) -> Result<Self, String> {
        match value.trim().to_ascii_lowercase().as_str() {
            "vi" => Ok(Locale::Vi),
            "en" => Ok(Locale::En),
            "ja" => Ok(Locale::Ja),
            other => Err(format!("Unknown locale '{other}' (supported: vi, en, ja)")),
        }
    }
}

/// Series identifier. `IzumiJlpt21` is the 21-booklet default; `Custom` carries the
/// `series_code` namespace of any other series (e.g. `IZUMI_TRAVEL`).
#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub enum SeriesId {
    IzumiJlpt21,
    Custom(String),
}

impl SeriesId {
    /// Namespace prefix of the series (`IZUMI` for the 21-booklet series).
    pub fn code(&self) -> &str {
        match self {
            SeriesId::IzumiJlpt21 => "IZUMI",
            SeriesId::Custom(code) => code,
        }
    }

    pub fn parse(value: &str) -> Result<Self, String> {
        let trimmed = value.trim();
        let lowered = trimmed.to_ascii_lowercase();
        if matches!(
            lowered.as_str(),
            "izumi-jlpt-21" | "izumi_jlpt_21" | "izumi-jlpt21" | "izumi" | "izumi-book"
        ) {
            return Ok(SeriesId::IzumiJlpt21);
        }
        let code = trimmed.to_ascii_uppercase();
        if is_valid_namespace(&code) {
            Ok(SeriesId::Custom(code))
        } else {
            Err(format!(
                "Unknown series '{value}': use izumi-jlpt-21 or a SERIES_CODE matching ^[A-Z][A-Z0-9_]*$"
            ))
        }
    }

    /// The locked profile of a known series. A custom namespace has no built-in profile:
    /// its rules must be declared explicitly as a [`SeriesProfile`].
    pub fn profile(&self) -> Result<SeriesProfile, String> {
        match self {
            SeriesId::IzumiJlpt21 => Ok(SeriesProfile::izumi_jlpt21()),
            SeriesId::Custom(code) => Err(format!(
                "Series '{code}' has no built-in profile: declare a SeriesProfile with series_code '{code}'"
            )),
        }
    }
}

impl Serialize for SeriesId {
    fn serialize<S: serde::Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        serializer.serialize_str(&self.id())
    }
}

impl SeriesId {
    pub fn id(&self) -> String {
        match self {
            SeriesId::IzumiJlpt21 => "izumi-jlpt-21".to_string(),
            SeriesId::Custom(code) => code.to_ascii_lowercase(),
        }
    }
}

/// A booklet range bound to one JLPT level (`1..=6` N5, `7..=12` N4, `13..=21` N3).
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct LevelRange {
    pub level: JlptLevel,
    pub from: u16,
    pub to: u16,
}

impl LevelRange {
    pub fn contains(&self, booklet_no: u16) -> bool {
        self.from <= booklet_no && booklet_no <= self.to
    }
}

/// One appendix of a series (`A` .. `F` in the IZUMI series).
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct AppendixSpec {
    pub code: String,
    pub title_jp: String,
    pub title_vn: String,
}

/// Allowed illustration / audio preview code window (`1-01` .. `21-99`).
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PreviewCodeRange {
    pub start: String,
    pub end: String,
}

impl PreviewCodeRange {
    /// Splits a `book-seq` code such as `1-03` into its two numeric parts.
    pub fn parse_code(code: &str) -> Option<(u32, u32)> {
        let (book, seq) = code.split_once('-')?;
        if book.is_empty() || seq.is_empty() {
            return None;
        }
        if !book.chars().all(|c| c.is_ascii_digit()) || !seq.chars().all(|c| c.is_ascii_digit()) {
            return None;
        }
        Some((book.parse().ok()?, seq.parse().ok()?))
    }

    pub fn validate(&self) -> Result<(), String> {
        let start = Self::parse_code(&self.start).ok_or_else(|| {
            format!(
                "preview_code_range.start '{}' must look like 1-01",
                self.start
            )
        })?;
        let end = Self::parse_code(&self.end)
            .ok_or_else(|| format!("preview_code_range.end '{}' must look like 21-99", self.end))?;
        if start > end {
            return Err(format!(
                "preview_code_range start {} must not be after end {}",
                self.start, self.end
            ));
        }
        Ok(())
    }

    pub fn contains(&self, code: &str) -> bool {
        let Some(value) = Self::parse_code(code) else {
            return false;
        };
        let (Some(start), Some(end)) = (Self::parse_code(&self.start), Self::parse_code(&self.end))
        else {
            return false;
        };
        start <= value && value <= end
    }
}

/// Cast rules of a series (who may appear, how they are drawn).
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct CastPolicy {
    pub institution: String,
    pub main_characters: Vec<String>,
    pub allow_chibi: bool,
    pub supporting_characters_have_portrait: bool,
}

fn serialize_sections<S: serde::Serializer>(
    sections: &[SectionKind],
    serializer: S,
) -> Result<S::Ok, S::Error> {
    use serde::ser::SerializeSeq;
    let mut seq = serializer.serialize_seq(Some(sections.len()))?;
    for kind in sections {
        seq.serialize_element(kind.id())?;
    }
    seq.end()
}

/// The locked rules of one textbook series.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct SeriesProfile {
    pub id: SeriesId,
    /// Namespace prefix shared by `book_id`, `course_code` and new `stable_id`s.
    pub series_code: String,
    pub title: String,
    pub brand: String,
    /// Full-match regex of a `book_id` (e.g. `IZUMI_N[345]_B\d{2}`).
    pub book_id_pattern: String,
    pub level_ranges: Vec<LevelRange>,
    pub lessons_per_book: u16,
    pub kanji_ceiling_n5_n4: usize,
    pub kanji_ceiling_n3: usize,
    pub kanji_target: usize,
    pub goals_per_lesson: usize,
    pub grammar_ceiling: usize,
    /// Ordered lesson sections; each kind is auto-numbered `1..N` in this order.
    #[serde(serialize_with = "serialize_sections")]
    pub section_order: Vec<SectionKind>,
    pub appendices: Vec<AppendixSpec>,
    pub locale: Locale,
    pub banned_terms: Vec<String>,
    /// Register labels allowed in grammar points of N3 (and later) lessons.
    pub allowed_registers: Vec<String>,
    /// First level at which a register label is required (`N3` for the IZUMI series).
    pub register_from_level: JlptLevel,
    pub cast_policy: CastPolicy,
    pub illustration_style: String,
    pub art_direction: String,
    pub preview_code_range: PreviewCodeRange,
    pub audio_engine: String,
    pub studio_hosts: Vec<String>,
}

impl SeriesProfile {
    /// The locked profile of the 21-booklet N5-N3 series (books 1-6 N5, 7-12 N4, 13-21 N3).
    pub fn izumi_jlpt21() -> Self {
        Self {
            id: SeriesId::IzumiJlpt21,
            series_code: "IZUMI".to_string(),
            title: IZUMI_BOOK_TITLE.to_string(),
            brand: BRAND.to_string(),
            book_id_pattern: r"IZUMI_N[345]_B\d{2}".to_string(),
            level_ranges: vec![
                LevelRange {
                    level: JlptLevel::N5,
                    from: 1,
                    to: 6,
                },
                LevelRange {
                    level: JlptLevel::N4,
                    from: 7,
                    to: 12,
                },
                LevelRange {
                    level: JlptLevel::N3,
                    from: 13,
                    to: 21,
                },
            ],
            lessons_per_book: 8,
            kanji_ceiling_n5_n4: KANJI_CEILING_N5_N4,
            kanji_ceiling_n3: KANJI_CEILING_N3,
            kanji_target: KANJI_SERIES_TARGET,
            goals_per_lesson: GOALS_PER_LESSON,
            grammar_ceiling: GRAMMAR_CEILING,
            section_order: SectionKind::ALL.to_vec(),
            appendices: vec![
                AppendixSpec {
                    code: "A".to_string(),
                    title_jp: "ことばリスト".to_string(),
                    title_vn: "Danh sách từ vựng".to_string(),
                },
                AppendixSpec {
                    code: "B".to_string(),
                    title_jp: "ぶんぽうリスト".to_string(),
                    title_vn: "Danh sách ngữ pháp".to_string(),
                },
                AppendixSpec {
                    code: "C".to_string(),
                    title_jp: "どうしのかつよう".to_string(),
                    title_vn: "Bảng chia động từ".to_string(),
                },
                AppendixSpec {
                    code: "D".to_string(),
                    title_jp: "漢字リスト".to_string(),
                    title_vn: "Danh sách chữ Hán".to_string(),
                },
                AppendixSpec {
                    code: "E".to_string(),
                    title_jp: "スクリプト".to_string(),
                    title_vn: "Lời thoại hội thoại".to_string(),
                },
                AppendixSpec {
                    code: "F".to_string(),
                    title_jp: "こたえ".to_string(),
                    title_vn: "Đáp án".to_string(),
                },
            ],
            locale: Locale::Vi,
            banned_terms: BANNED_LINGUISTIC_TERMS
                .iter()
                .map(|term| (*term).to_string())
                .collect(),
            allowed_registers: N3_ALLOWED_REGISTERS
                .iter()
                .map(|label| (*label).to_string())
                .collect(),
            register_from_level: JlptLevel::N3,
            cast_policy: CastPolicy {
                institution: "Đại học IMEJI".to_string(),
                main_characters: STUDIO_HOSTS.iter().map(|n| (*n).to_string()).collect(),
                allow_chibi: false,
                supporting_characters_have_portrait: false,
            },
            illustration_style: ILLUSTRATION_STYLE.to_string(),
            art_direction: ART_DIRECTION.to_string(),
            preview_code_range: PreviewCodeRange {
                start: "1-01".to_string(),
                end: "21-99".to_string(),
            },
            audio_engine: AUDIO_ENGINE.to_string(),
            studio_hosts: STUDIO_HOSTS.iter().map(|n| (*n).to_string()).collect(),
        }
    }

    /// Validates the profile. The list is empty when the profile can be used.
    pub fn validate(&self) -> Vec<String> {
        let mut issues = Vec::new();
        if !is_valid_namespace(&self.series_code) {
            issues.push(format!(
                "series_code '{}' must match ^[A-Z][A-Z0-9_]*$",
                self.series_code
            ));
        }
        if self.series_code != self.id.code() {
            issues.push(format!(
                "series_code '{}' does not match SeriesId '{}'",
                self.series_code,
                self.id.code()
            ));
        }
        if self.brand.trim().is_empty() {
            issues.push("brand must not be empty".to_string());
        }
        match book_id_regex(&self.book_id_pattern) {
            Ok(_) => {}
            Err(err) => issues.push(format!("book_id_pattern is not a valid regex: {err}")),
        }
        if self.level_ranges.is_empty() {
            issues.push("level_ranges must name at least one booklet range".to_string());
        }
        let mut seen_books: Vec<u16> = Vec::new();
        for range in &self.level_ranges {
            if range.from == 0 || range.from > range.to {
                issues.push(format!(
                    "level_range {} is empty or starts at 0 ({}..={})",
                    range.level.as_str(),
                    range.from,
                    range.to
                ));
            }
            for book in range.from..=range.to {
                if seen_books.contains(&book) {
                    issues.push(format!("booklet {book} belongs to two level ranges"));
                }
                seen_books.push(book);
            }
        }
        if !self
            .level_ranges
            .iter()
            .any(|range| range.level == self.register_from_level)
        {
            issues.push(format!(
                "register_from_level {} is not part of level_ranges",
                self.register_from_level.as_str()
            ));
        }
        if self.lessons_per_book == 0 {
            issues.push("lessons_per_book must be at least 1".to_string());
        }
        if self.goals_per_lesson == 0 {
            issues.push("goals_per_lesson must be at least 1".to_string());
        }
        if self.grammar_ceiling == 0 {
            issues.push("grammar_ceiling must be at least 1".to_string());
        }
        if self.section_order.is_empty() {
            issues.push("section_order must list at least one section".to_string());
        }
        let mut seen_sections: Vec<SectionKind> = Vec::new();
        for kind in &self.section_order {
            if seen_sections.contains(kind) {
                issues.push(format!("section_order lists '{}' twice", kind.id()));
            }
            seen_sections.push(*kind);
        }
        let mut seen_codes: Vec<&str> = Vec::new();
        for appendix in &self.appendices {
            if appendix.code.trim().is_empty() {
                issues.push("appendix code must not be empty".to_string());
            }
            if seen_codes.contains(&appendix.code.as_str()) {
                issues.push(format!("appendix '{}' is listed twice", appendix.code));
            }
            seen_codes.push(&appendix.code);
            if appendix.title_vn.trim().is_empty() && self.locale == Locale::Vi {
                issues.push(format!(
                    "appendix '{}' needs a Vietnamese title for locale vi",
                    appendix.code
                ));
            }
        }
        if self.illustration_style.trim().is_empty() {
            issues.push("illustration_style must not be empty".to_string());
        }
        if self.art_direction.trim().is_empty() {
            issues.push("art_direction must not be empty".to_string());
        }
        if self.audio_engine != AUDIO_ENGINE {
            issues.push(format!(
                "audio_engine must be '{AUDIO_ENGINE}', not '{}'",
                self.audio_engine
            ));
        }
        if self.cast_policy.allow_chibi && self.illustration_style == ILLUSTRATION_STYLE {
            issues.push(format!(
                "illustration_style '{ILLUSTRATION_STYLE}' forbids chibi characters"
            ));
        }
        if let Err(err) = self.preview_code_range.validate() {
            issues.push(err);
        }
        if self.locale == Locale::Vi {
            for term in &self.banned_terms {
                if term.trim().is_empty() {
                    issues.push("banned_terms must not contain an empty term".to_string());
                }
            }
        }
        issues
    }

    /// JLPT level of a booklet number, `None` when the booklet is outside the series.
    pub fn level_for_booklet(&self, booklet_no: u16) -> Option<JlptLevel> {
        self.level_ranges
            .iter()
            .find(|range| range.contains(booklet_no))
            .map(|range| range.level)
    }

    /// Kanji cards ceiling per lesson for a JLPT level (`5` for N5/N4, `6` for N3).
    pub fn kanji_ceiling_for(&self, level: JlptLevel) -> usize {
        match level {
            JlptLevel::N5 | JlptLevel::N4 => self.kanji_ceiling_n5_n4,
            JlptLevel::N3 => self.kanji_ceiling_n3,
        }
    }

    /// Kanji ceiling of a booklet: resolved through its level range.
    pub fn kanji_ceiling_for_booklet(&self, booklet_no: u16) -> Option<usize> {
        self.level_for_booklet(booklet_no)
            .map(|level| self.kanji_ceiling_for(level))
    }

    /// `IZUMI_N5_B01` (`{series_code}_{level}_B{booklet:02}`), the `book_id` and `course_code`.
    pub fn book_id(&self, level: JlptLevel, booklet_no: u16) -> String {
        format!("{}_{}_B{:02}", self.series_code, level.as_str(), booklet_no)
    }

    /// `course_code` of a booklet (same shape as [`SeriesProfile::book_id`]).
    pub fn course_code(&self, level: JlptLevel, booklet_no: u16) -> String {
        self.book_id(level, booklet_no)
    }

    /// True when `value` full-matches the profile's `book_id_pattern`.
    pub fn matches_book_id(&self, value: &str) -> bool {
        match book_id_regex(&self.book_id_pattern) {
            Ok(regex) => regex
                .find(value)
                .ok()
                .flatten()
                .is_some_and(|m| m.start() == 0 && m.end() == value.len()),
            Err(_) => false,
        }
    }

    /// Section kinds in order, auto-numbered `1..N`.
    pub fn numbered_sections(&self) -> Vec<(u8, SectionKind)> {
        self.section_order
            .iter()
            .enumerate()
            .filter_map(|(index, kind)| u8::try_from(index + 1).ok().map(|number| (number, *kind)))
            .collect()
    }

    /// True when a lesson of `level` must label grammar points with a register.
    pub fn requires_register(&self, level: JlptLevel) -> bool {
        level >= self.register_from_level
    }

    /// True when `label` is one of the allowed register labels of the series.
    pub fn is_allowed_register(&self, label: &str) -> bool {
        self.allowed_registers.iter().any(|item| item == label)
    }

    /// Ruby form of a register label, `None` when the label is unknown.
    pub fn register_ruby(&self, label: &str) -> Option<String> {
        if !self.is_allowed_register(label) {
            return None;
        }
        N3_REGISTER_RUBY
            .iter()
            .find(|(plain, _)| *plain == label)
            .map(|(_, ruby)| (*ruby).to_string())
    }

    /// Section title printed for a locale (`vi` = `design.py` label, `en`, `ja` kana).
    pub fn section_label(&self, kind: SectionKind) -> &'static str {
        match self.locale {
            Locale::Vi => kind.vn_label(),
            Locale::Ja => kind.jp_kana(),
            Locale::En => match kind {
                SectionKind::Dialogue => "Dialogue",
                SectionKind::Vocabulary => "Vocabulary",
                SectionKind::Grammar => "Grammar",
                SectionKind::ExpressionNotes => "Expression notes",
                SectionKind::Practice => "Practice",
                SectionKind::ReadingWriting => "Reading & Writing",
                SectionKind::ReviewPractice => "Review practice",
                SectionKind::Culture => "Culture",
                SectionKind::SelfEvaluation => "Self-evaluation",
            },
        }
    }
}

fn is_valid_namespace(code: &str) -> bool {
    let mut chars = code.chars();
    match chars.next() {
        Some(first) if first.is_ascii_uppercase() => {}
        _ => return false,
    }
    chars.all(|c| c.is_ascii_uppercase() || c.is_ascii_digit() || c == '_')
}

/// Compiles a `book_id_pattern` anchored to full-match (`^(?:pattern)$`).
/// Profiles are validated rarely, so one compilation per call is cheap and allocates nothing.
fn book_id_regex(pattern: &str) -> Result<Regex, String> {
    Regex::new(&format!("^(?:{pattern})$")).map_err(|err| err.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_profile_covers_the_21_booklets() {
        let profile = SeriesProfile::izumi_jlpt21();
        assert!(profile.validate().is_empty(), "{:?}", profile.validate());
        assert_eq!(profile.level_for_booklet(1), Some(JlptLevel::N5));
        assert_eq!(profile.level_for_booklet(6), Some(JlptLevel::N5));
        assert_eq!(profile.level_for_booklet(7), Some(JlptLevel::N4));
        assert_eq!(profile.level_for_booklet(12), Some(JlptLevel::N4));
        assert_eq!(profile.level_for_booklet(13), Some(JlptLevel::N3));
        assert_eq!(profile.level_for_booklet(21), Some(JlptLevel::N3));
        assert_eq!(profile.level_for_booklet(0), None);
        assert_eq!(profile.level_for_booklet(22), None);
    }

    #[test]
    fn default_profile_locks_kanji_ceilings_and_register_labels() {
        let profile = SeriesProfile::izumi_jlpt21();
        assert_eq!(profile.kanji_ceiling_for(JlptLevel::N5), 5);
        assert_eq!(profile.kanji_ceiling_for(JlptLevel::N4), 5);
        assert_eq!(profile.kanji_ceiling_for(JlptLevel::N3), 6);
        assert_eq!(profile.kanji_ceiling_for_booklet(13), Some(6));
        assert_eq!(profile.goals_per_lesson, 4);
        assert_eq!(profile.grammar_ceiling, 4);
        assert_eq!(profile.audio_engine, "aivis");
        assert_eq!(
            profile.allowed_registers,
            vec!["【硬い表現】", "【話し言葉】", "【書き・話し両方】"]
        );
        assert!(profile.is_allowed_register("【話し言葉】"));
        assert!(!profile.is_allowed_register("【書き言葉】"));
        assert_eq!(
            profile.register_ruby("【硬い表現】").as_deref(),
            Some("【硬{かた}い表現{ひょうげん}】")
        );
        assert!(profile.requires_register(JlptLevel::N3));
        assert!(!profile.requires_register(JlptLevel::N4));
    }

    #[test]
    fn sections_are_numbered_in_order_and_appendices_are_a_to_f() {
        let profile = SeriesProfile::izumi_jlpt21();
        let numbered = profile.numbered_sections();
        assert_eq!(numbered.len(), 9);
        assert_eq!(numbered[0], (1, SectionKind::Dialogue));
        assert_eq!(numbered[8], (9, SectionKind::SelfEvaluation));
        let codes: Vec<&str> = profile.appendices.iter().map(|a| a.code.as_str()).collect();
        assert_eq!(codes, vec!["A", "B", "C", "D", "E", "F"]);
        assert_eq!(profile.section_label(SectionKind::Dialogue), "Hội thoại");
    }

    #[test]
    fn book_id_and_course_code_use_the_series_namespace() {
        let profile = SeriesProfile::izumi_jlpt21();
        assert_eq!(profile.book_id(JlptLevel::N5, 1), "IZUMI_N5_B01");
        assert_eq!(profile.course_code(JlptLevel::N3, 21), "IZUMI_N3_B21");
        assert!(profile.matches_book_id("IZUMI_N5_B01"));
        assert!(profile.matches_book_id("IZUMI_N3_B21"));
        assert!(!profile.matches_book_id("IZUMI_N5_B001"));
        assert!(!profile.matches_book_id("xIZUMI_N5_B01"));
    }

    #[test]
    fn preview_code_range_accepts_only_codes_inside_the_window() {
        let profile = SeriesProfile::izumi_jlpt21();
        assert!(profile.preview_code_range.contains("1-01"));
        assert!(profile.preview_code_range.contains("21-99"));
        assert!(profile.preview_code_range.contains("12-40"));
        assert!(!profile.preview_code_range.contains("22-01"));
        assert!(!profile.preview_code_range.contains("0-01"));
        assert!(!profile.preview_code_range.contains("abc"));
        assert!(!profile.preview_code_range.contains("1-"));
    }

    #[test]
    fn a_new_travel_series_is_defined_without_touching_core_code() {
        let travel = SeriesProfile {
            id: SeriesId::Custom("IZUMI_TRAVEL".to_string()),
            series_code: "IZUMI_TRAVEL".to_string(),
            title: "Tiếng Nhật Du lịch".to_string(),
            brand: "IZUMI TRAVEL".to_string(),
            book_id_pattern: r"IZUMI_TRAVEL_B\d{2}".to_string(),
            level_ranges: vec![LevelRange {
                level: JlptLevel::N5,
                from: 1,
                to: 4,
            }],
            lessons_per_book: 6,
            kanji_ceiling_n5_n4: 0,
            kanji_ceiling_n3: 0,
            kanji_target: 0,
            goals_per_lesson: 3,
            grammar_ceiling: 3,
            section_order: vec![
                SectionKind::Dialogue,
                SectionKind::Vocabulary,
                SectionKind::Practice,
                SectionKind::Culture,
            ],
            appendices: vec![
                AppendixSpec {
                    code: "A".to_string(),
                    title_jp: "ことば".to_string(),
                    title_vn: "Từ vựng".to_string(),
                },
                AppendixSpec {
                    code: "B".to_string(),
                    title_jp: "フレーズ".to_string(),
                    title_vn: "Mẫu câu".to_string(),
                },
            ],
            locale: Locale::En,
            banned_terms: vec![],
            allowed_registers: vec![],
            register_from_level: JlptLevel::N5,
            cast_policy: CastPolicy {
                institution: String::new(),
                main_characters: vec!["Izumi".to_string()],
                allow_chibi: false,
                supporting_characters_have_portrait: false,
            },
            illustration_style: "realistic".to_string(),
            art_direction: "Lemo-Opuscar".to_string(),
            preview_code_range: PreviewCodeRange {
                start: "1-01".to_string(),
                end: "12-99".to_string(),
            },
            audio_engine: "aivis".to_string(),
            studio_hosts: vec!["Izumi".to_string()],
        };
        assert!(travel.validate().is_empty(), "{:?}", travel.validate());
        assert_eq!(travel.book_id(JlptLevel::N5, 1), "IZUMI_TRAVEL_N5_B01");
        assert_eq!(travel.kanji_ceiling_for(JlptLevel::N5), 0);
        assert_eq!(travel.numbered_sections().len(), 4);
        assert_eq!(travel.section_label(SectionKind::Dialogue), "Dialogue");
        assert!(travel.matches_book_id("IZUMI_TRAVEL_B01"));
        assert!(!travel.matches_book_id("IZUMI_N5_B01"));
        assert_eq!(
            SeriesId::parse("IZUMI_TRAVEL"),
            Ok(SeriesId::Custom("IZUMI_TRAVEL".to_string()))
        );
        assert!(SeriesId::parse("bad code").is_err());
        assert_eq!(SeriesId::parse("izumi-jlpt-21"), Ok(SeriesId::IzumiJlpt21));
        assert_eq!(
            SeriesId::IzumiJlpt21.profile().map(|p| p.series_code),
            Ok("IZUMI".to_string())
        );
        assert!(SeriesId::Custom("IZUMI_TRAVEL".to_string())
            .profile()
            .is_err());
    }

    #[test]
    fn invalid_profiles_are_refused() {
        let mut broken = SeriesProfile::izumi_jlpt21();
        broken.audio_engine = "voicevox".to_string();
        broken.series_code = "lower".to_string();
        broken.book_id_pattern = "([".to_string();
        broken.section_order.push(SectionKind::Dialogue);
        broken.appendices.push(AppendixSpec {
            code: "A".to_string(),
            title_jp: "x".to_string(),
            title_vn: "x".to_string(),
        });
        broken.preview_code_range.end = "0-01".to_string();
        let issues = broken.validate();
        assert!(issues.iter().any(|i| i.contains("audio_engine")));
        assert!(issues.iter().any(|i| i.contains("series_code")));
        assert!(issues.iter().any(|i| i.contains("book_id_pattern")));
        assert!(issues.iter().any(|i| i.contains("section_order lists")));
        assert!(issues
            .iter()
            .any(|i| i.contains("appendix 'A' is listed twice")));
        assert!(issues.iter().any(|i| i.contains("preview_code_range")));
    }
}
