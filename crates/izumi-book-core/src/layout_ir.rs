//! Layout IR v1: the semantic, closed rendering contract between the Rust core and the thin
//! Python DOCX renderer (PR-4).
//!
//! The IR carries meaning only: block kinds, tones, semantic roles/icons, table content and
//! illustration metadata. Colours, fonts, paragraph styles, centimetres and DXA values stay in
//! the [`crate::design`] `ThemePack`/`PageSpec`, so `layout_ir.v1.json` never contains a raw
//! hex colour, a font name, a raw width or an absolute path from a personal computer.
//!
//! Illustration metadata follows section 2.5 of `docs/RUST_CORE_MIGRATION_PLAN.md`: every
//! `IllustrationCue` and `CultureSplit` block carries `code`, `alt_text`, `aspect_hint`
//! (`single` | `strip_3` | `strip_4`) and a deterministic `asset_key` such as
//! `illustrations/b01/1-01`, normalized from the `book_id` and the cue code. PR-4's renderer
//! resolves that key under the local assets root and falls back to the placeholder when the
//! picture has not been generated yet.

use crate::bake::plain;
use crate::design::{IconToken, PageId, PedagogyRole, SectionKind, TableKind, ThemeId};
use crate::publication::{project, Target};
use crate::series::{n3_section_jp_kana, n3_section_vn_label, JlptLevel, SeriesProfile};
use schemars::JsonSchema;
use serde::de::{self, Deserializer};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::fmt;

/// Version of the layout IR written into every document.
pub const IR_VERSION: &str = "1.0.0";

/// Sum of the per-mille column weights of a [`IrBlock::FormGrid`].
pub const FORM_GRID_TOTAL: u32 = 1000;

/// Ratios (width:height) at or above which a picture is a super-wide strip (section 2.5).
/// Ratios between 3.5:1 and 5.0:1 are dialogue scenes (kept single, cropped to 2.2-2.5:1 by the
/// renderer); 5.0:1 up to 7.0:1 splits into three panels, 7.0:1 and wider into four.
pub const ASPECT_STRIP3_RATIO: f64 = 5.0;
pub const ASPECT_STRIP4_RATIO: f64 = 7.0;

// ---------------------------------------------------------------------------------------
// Text & illustration vocabulary
// ---------------------------------------------------------------------------------------

/// Semantic tone of a text run (`docs/STYLE_GUIDE.md`); colours come from the `ThemePack`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum TextTone {
    /// Body text.
    #[default]
    Normal,
    /// Warning / answer emphasis (`alert` in the Python renderer).
    Alert,
    /// Secondary note (`muted` in the Python renderer).
    Muted,
}

/// One text run of a block. Ruby markup inside `text` (`漢字{かんじ}`) is content, not style.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct TextSpan {
    pub text: String,
    #[serde(default)]
    pub tone: TextTone,
}

impl TextSpan {
    pub fn normal(text: impl Into<String>) -> Self {
        Self {
            text: text.into(),
            tone: TextTone::Normal,
        }
    }

    pub fn alert(text: impl Into<String>) -> Self {
        Self {
            text: text.into(),
            tone: TextTone::Alert,
        }
    }

    pub fn muted(text: impl Into<String>) -> Self {
        Self {
            text: text.into(),
            tone: TextTone::Muted,
        }
    }
}

/// How the renderer should frame a picture (section 2.5: NetaYume local illustrations).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum AspectHint {
    /// Single picture (`<cue_slug>.{png,jpg}`).
    #[default]
    Single,
    /// Super-wide picture split into three panels (`_p01.._p03`).
    #[serde(rename = "strip_3")]
    Strip3,
    /// Super-wide picture split into four panels (`_p01.._p04`).
    #[serde(rename = "strip_4")]
    Strip4,
}

impl fmt::Display for AspectHint {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            AspectHint::Single => "single",
            AspectHint::Strip3 => "strip_3",
            AspectHint::Strip4 => "strip_4",
        })
    }
}

// ---------------------------------------------------------------------------------------
// Document & section envelope
// ---------------------------------------------------------------------------------------

/// Closed set of document sections: front matter, the lesson opening, the nine lesson
/// sections of `design::SectionKind`, and the end-of-book appendix.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum DocumentSectionKind {
    FrontMatter,
    Lesson,
    Dialogue,
    Vocabulary,
    Grammar,
    ExpressionNotes,
    Practice,
    ReadingWriting,
    ReviewPractice,
    Culture,
    SelfEvaluation,
    Appendix,
}

impl DocumentSectionKind {
    /// Maps one of the nine lesson section kinds from `design.rs`.
    pub fn from_section(kind: SectionKind) -> Self {
        match kind {
            SectionKind::Dialogue => DocumentSectionKind::Dialogue,
            SectionKind::Vocabulary => DocumentSectionKind::Vocabulary,
            SectionKind::Grammar => DocumentSectionKind::Grammar,
            SectionKind::ExpressionNotes => DocumentSectionKind::ExpressionNotes,
            SectionKind::Practice => DocumentSectionKind::Practice,
            SectionKind::ReadingWriting => DocumentSectionKind::ReadingWriting,
            SectionKind::ReviewPractice => DocumentSectionKind::ReviewPractice,
            SectionKind::Culture => DocumentSectionKind::Culture,
            SectionKind::SelfEvaluation => DocumentSectionKind::SelfEvaluation,
        }
    }
}

/// One section of the document, in reading order.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct LayoutSection {
    pub kind: DocumentSectionKind,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub number: Option<u8>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub lesson_no: Option<u16>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub title: Option<String>,
    pub blocks: Vec<IrBlock>,
}

/// The compiled, closed layout document of one target edition of one booklet.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct LayoutDocument {
    /// IR format version ([`IR_VERSION`]).
    pub schema_version: String,
    /// Booklet book id, e.g. `IZUMI_N5_B01`.
    pub book_id: String,
    /// Series namespace of the profile, e.g. `IZUMI`.
    pub series_code: String,
    /// Locale id of the profile (`vi`, `en`, `ja`).
    pub locale: String,
    /// Semantic theme id (`izumi-style-v2`); colours live in the `ThemePack`, not here.
    pub theme: String,
    /// Semantic page id (`a4`, `b5`); widths live in the `PageSpec`, not here.
    pub page: String,
    /// Target edition name from `book_publication.yaml`, e.g. `docx_student`.
    pub target: String,
    /// Audience (`student`, `teacher`); empty when the target does not declare one.
    pub audience: String,
    /// Medium (`print`, `screen`); empty when the target does not declare one.
    pub medium: String,
    /// Furigana mode of the target (`full`, `progressive`).
    pub furigana_mode: String,
    pub booklet_no: u16,
    pub jlpt_level: String,
    pub sections: Vec<LayoutSection>,
}

/// One cell of a [`IrBlock::FormGrid`]; its text spans carry the semantic tones.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct FormCell {
    pub spans: Vec<TextSpan>,
}

impl FormCell {
    fn new(text: impl Into<String>) -> Self {
        Self {
            spans: vec![TextSpan::normal(text)],
        }
    }

    fn empty() -> Self {
        Self { spans: Vec::new() }
    }
}

/// The closed set of 12 semantic block kinds. Unknown fields (for example an injected
/// `color`, `font` or `widths_cm`) are refused by `#[serde(deny_unknown_fields)]`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum IrBlock {
    /// Lesson opening banner (lesson number, title, can-do goals).
    LessonBanner {
        lesson_no: u16,
        lesson_id: String,
        title_jp: String,
        title_vn: String,
        goals: Vec<TextSpan>,
    },
    /// Audio strip / QR line below the banner.
    AudioStrip {
        lesson_no: u16,
        track_first: String,
        track_last: String,
    },
    /// Header of one of the profile's numbered sections.
    SectionHeader {
        section: DocumentSectionKind,
        number: u8,
        jp_kana: String,
        vn_label: String,
    },
    /// Styled paragraph (style is a semantic `StyleId` name, never a font or a colour).
    Paragraph { style: String, spans: Vec<TextSpan> },
    /// Grammar pattern box.
    PatternBox {
        title: String,
        pattern: String,
        /// N3 register label (`【硬い表現】`, `【話し言葉】`, `【書き・話し両方】`); empty for N5/N4.
        #[serde(default, skip_serializing_if = "String::is_empty")]
        register: String,
        explanation: Vec<TextSpan>,
        examples: Vec<String>,
        notes: Vec<TextSpan>,
    },
    /// Reading passage (lesson reading or an exercise passage).
    ReadingPassage {
        #[serde(default, skip_serializing_if = "Option::is_none")]
        title: Option<String>,
        text: String,
    },
    /// Kanji card with readings and vocabulary compounds.
    KanjiCard {
        stable_id: String,
        character: String,
        meaning: String,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        on: Option<String>,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        kun: Option<String>,
        compounds: Vec<Vec<String>>,
    },
    /// Semantic table (vocabulary, kanji words, exercises, appendices, front matter).
    SemanticTable {
        #[serde(default, skip_serializing_if = "Option::is_none")]
        table_kind: Option<String>,
        header: Vec<String>,
        rows: Vec<Vec<String>>,
    },
    /// Culture note split into text beside a picture (section 2.5 metadata included).
    CultureSplit {
        code: String,
        alt_text: String,
        aspect_hint: AspectHint,
        asset_key: String,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        title: Option<String>,
        paragraphs: Vec<String>,
    },
    /// Illustration cue / placeholder with section 2.5 asset metadata.
    IllustrationCue {
        code: String,
        alt_text: String,
        aspect_hint: AspectHint,
        asset_key: String,
        description: String,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        placement: Option<String>,
    },
    /// Safe callout escape hatch: tone comes from a `PedagogyRole`, decoration from an
    /// `IconToken`; no free colour or glyph literal.
    CalloutCard {
        #[schemars(with = "String")]
        role: PedagogyRole,
        #[schemars(with = "String")]
        icon: IconToken,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        title: Option<String>,
        lines: Vec<TextSpan>,
    },
    /// Safe form-grid escape hatch: per-mille column weights must add up to
    /// [`FORM_GRID_TOTAL`] (1000).
    FormGrid {
        column_weights: Vec<u32>,
        rows: Vec<Vec<FormCell>>,
    },
}

// ---------------------------------------------------------------------------------------
// Additive Deserialize impls for the design enums used by `CalloutCard`
// ---------------------------------------------------------------------------------------

impl<'de> Deserialize<'de> for PedagogyRole {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        let text = String::deserialize(deserializer)?;
        match text.as_str() {
            "grammar" => Ok(PedagogyRole::Grammar),
            "vocab" => Ok(PedagogyRole::Vocab),
            "dialogue" => Ok(PedagogyRole::Dialogue),
            "alert" => Ok(PedagogyRole::Alert),
            "muted" => Ok(PedagogyRole::Muted),
            other => Err(de::Error::custom(format!(
                "unknown pedagogy role '{other}'"
            ))),
        }
    }
}

impl<'de> Deserialize<'de> for IconToken {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        let text = String::deserialize(deserializer)?;
        IconToken::ALL
            .iter()
            .copied()
            .find(|icon| icon.id() == text)
            .ok_or_else(|| de::Error::custom(format!("unknown icon token '{text}'")))
    }
}

// ---------------------------------------------------------------------------------------
// Asset keys & aspect hints (section 2.5)
// ---------------------------------------------------------------------------------------

fn slug_chars(raw: &str) -> String {
    let mut out = String::new();
    let mut last_sep = false;
    for ch in raw.chars().flat_map(char::to_lowercase) {
        if ch.is_ascii_lowercase() || ch.is_ascii_digit() {
            out.push(ch);
            last_sep = false;
        } else if !out.is_empty() && !last_sep {
            out.push('-');
            last_sep = true;
        }
    }
    while out.ends_with('-') || out.ends_with('_') {
        out.pop();
    }
    out
}

/// Lowercase slug of a book id (`IZUMI_N5_B01` -> `b01`): the trailing `_` field, normalized
/// to `[a-z0-9_-]`; falls back to the whole id when the tail is empty.
pub fn book_slug(book_id: &str) -> String {
    let tail = book_id.rsplit('_').next().unwrap_or(book_id);
    let slug = slug_chars(tail);
    if slug.is_empty() {
        slug_chars(book_id)
    } else {
        slug
    }
}

/// Lowercase slug of a cue code (`1-01` -> `1-01`), only `[a-z0-9_-]`.
pub fn cue_slug(code: &str) -> String {
    slug_chars(code)
}

/// Deterministic illustration key from `book_id` + cue code:
/// `illustrations/<book_slug>/<cue_slug>` (e.g. `illustrations/b01/1-01`). Never carries a
/// file extension or an absolute path.
pub fn asset_key(book_id: &str, cue_code: &str) -> Result<String, String> {
    let book = book_slug(book_id);
    if book.is_empty() {
        return Err(format!("book id '{book_id}' has no usable slug"));
    }
    let cue = cue_slug(cue_code);
    if cue.is_empty() {
        return Err(format!("cue code '{cue_code}' has no usable slug"));
    }
    Ok(format!("illustrations/{book}/{cue}"))
}

/// Parses a ratio such as `5.6:1`, `6:1`, `7:1`, `4:3` or `3.9:1 (ngang)` into width/height.
pub fn parse_ratio(text: &str) -> Option<f64> {
    let head = text
        .trim()
        .split(|c: char| c.is_whitespace() || c == '(')
        .next()?;
    let (width, height) = head.split_once(':')?;
    let w: f64 = width.trim().parse().ok()?;
    let h: f64 = height.trim().parse().ok()?;
    if w > 0.0 && h > 0.0 {
        Some(w / h)
    } else {
        None
    }
}

/// Aspect hint for a cue `ratio` string (section 2.5): 5.0:1 up to 7.0:1 splits into three
/// panels, 7.0:1 and wider into four; everything else (single pictures, 4:3, dialogue scenes
/// at 4.2-4.6:1, unknown ratios) stays a single picture.
pub fn aspect_hint_for(ratio: Option<&str>) -> AspectHint {
    match ratio.and_then(parse_ratio) {
        Some(value) if value >= ASPECT_STRIP4_RATIO => AspectHint::Strip4,
        Some(value) if value >= ASPECT_STRIP3_RATIO => AspectHint::Strip3,
        _ => AspectHint::Single,
    }
}

// ---------------------------------------------------------------------------------------
// JSON Schema (schemars)
// ---------------------------------------------------------------------------------------

/// The committed `schemas/layout_ir.v1.schema.json`, generated from the Rust structs.
pub fn schema_json() -> Result<Value, String> {
    let schema = schemars::schema_for!(LayoutDocument);
    serde_json::to_value(&schema).map_err(|err| err.to_string())
}

/// Pretty schema text with a trailing newline (what `dump-ir-schema` writes).
pub fn schema_text() -> Result<String, String> {
    let value = schema_json()?;
    let text = serde_json::to_string_pretty(&value).map_err(|err| err.to_string())?;
    Ok(format!("{text}\n"))
}

// ---------------------------------------------------------------------------------------
// Compiler
// ---------------------------------------------------------------------------------------

fn value_str<'a>(value: &'a Value, key: &str) -> &'a str {
    value.get(key).and_then(Value::as_str).unwrap_or("")
}

fn opt_value_str(value: &Value, key: &str) -> Option<String> {
    value
        .get(key)
        .and_then(Value::as_str)
        .filter(|text| !text.is_empty())
        .map(str::to_string)
}

fn array_at<'a>(value: &'a Value, key: &str) -> &'a [Value] {
    value
        .get(key)
        .and_then(Value::as_array)
        .map_or(&[][..], Vec::as_slice)
}

fn row_strings(value: &Value) -> Vec<String> {
    match value {
        Value::Array(cells) => cells.iter().map(plain).collect(),
        other => vec![plain(other)],
    }
}

fn spans_from_rich(rich: &Value) -> Vec<TextSpan> {
    match rich {
        Value::String(text) => vec![TextSpan::normal(text.clone())],
        Value::Array(spans) => spans
            .iter()
            .filter_map(|span| {
                let text = span.get("text").and_then(Value::as_str)?;
                let tone = match span.get("tone").and_then(Value::as_str) {
                    Some("alert") => TextTone::Alert,
                    Some("muted") => TextTone::Muted,
                    _ => TextTone::Normal,
                };
                Some(TextSpan {
                    text: text.to_string(),
                    tone,
                })
            })
            .collect(),
        _ => Vec::new(),
    }
}

fn rich_list_spans(items: &[Value]) -> Vec<TextSpan> {
    let mut out = Vec::new();
    for item in items {
        out.extend(spans_from_rich(item));
    }
    out
}

fn paragraph(style: &str, spans: Vec<TextSpan>) -> IrBlock {
    IrBlock::Paragraph {
        style: style.to_string(),
        spans,
    }
}

fn paragraph_plain(style: &str, text: &str) -> IrBlock {
    paragraph(style, vec![TextSpan::normal(text)])
}

fn find_cue<'a>(cues: &[&'a Value], code: &str) -> Option<&'a Value> {
    cues.iter()
        .find(|cue| value_str(cue, "code") == code)
        .copied()
}

fn illustration_block(cue: &Value, book_id: &str) -> Result<IrBlock, String> {
    let code = value_str(cue, "code").to_string();
    let key = asset_key(book_id, &code)?;
    let hint = aspect_hint_for(cue.get("ratio").and_then(Value::as_str));
    Ok(IrBlock::IllustrationCue {
        code,
        alt_text: value_str(cue, "alt_text").to_string(),
        aspect_hint: hint,
        asset_key: key,
        description: value_str(cue, "description").to_string(),
        placement: opt_value_str(cue, "placement"),
    })
}

const ROMAN: [&str; 10] = ["Ⅰ", "Ⅱ", "Ⅲ", "Ⅳ", "Ⅴ", "Ⅵ", "Ⅶ", "Ⅷ", "Ⅸ", "Ⅹ"];
const ANSWER_LINE: &str = "\t→ ＿＿＿＿＿＿＿＿＿＿＿＿＿＿＿＿";
const WRITE_LINE_CHARS: usize = 34;

fn roman(number: usize) -> String {
    if number >= 1 {
        if let Some(glyph) = ROMAN.get(number - 1) {
            return (*glyph).to_string();
        }
    }
    number.to_string()
}

fn level_label(level: u64) -> &'static str {
    match level {
        1 => "① Cơ bản",
        2 => "② Vận dụng",
        3 => "③ Giao tiếp",
        _ => "",
    }
}

fn semantic_table(kind: Option<&str>, header: Vec<String>, rows: Vec<Vec<String>>) -> IrBlock {
    IrBlock::SemanticTable {
        table_kind: kind.map(str::to_string),
        header,
        rows,
    }
}

fn table_block(kind: Option<&str>, table: &Value) -> IrBlock {
    let header: Vec<String> = array_at(table, "header").iter().map(plain).collect();
    let rows: Vec<Vec<String>> = array_at(table, "rows").iter().map(row_strings).collect();
    semantic_table(kind, header, rows)
}

fn question_blocks(items: &[Value]) -> Vec<IrBlock> {
    let mut out = Vec::new();
    for (index, item) in items.iter().enumerate() {
        let number = index + 1;
        let track = item
            .get("audio_ref")
            .and_then(Value::as_str)
            .map(|reference| format!("  ♪ {reference}"))
            .unwrap_or_default();
        let question = format!("({number})\t{}{track}", value_str(item, "question"));
        out.push(paragraph_plain("GT_Exercise", &question));
        if let Some(answer) = item.get("answer").and_then(Value::as_str) {
            out.push(paragraph(
                "GT_Exercise",
                vec![TextSpan::alert(format!("\t→ {answer}"))],
            ));
        } else {
            let lines = item
                .get("answer_lines")
                .and_then(Value::as_u64)
                .unwrap_or(0);
            for _ in 0..lines {
                out.push(paragraph_plain("GT_Exercise", ANSWER_LINE));
            }
        }
        if let Some(explanation) = item.get("explanation").and_then(Value::as_str) {
            out.push(paragraph(
                "GT_Note",
                vec![TextSpan::muted(format!("Giải thích: {explanation}"))],
            ));
        }
    }
    out
}

fn passage_block(passage: &Value) -> IrBlock {
    let text = if passage.get("text_ruby").and_then(Value::as_str).is_some() {
        value_str(passage, "text_ruby").to_string()
    } else {
        value_str(passage, "text").to_string()
    };
    IrBlock::ReadingPassage {
        title: opt_value_str(passage, "title"),
        text,
    }
}

fn dialogue_blocks(dialogues: &[Value]) -> Vec<IrBlock> {
    let mut out = Vec::new();
    for (index, dialogue) in dialogues.iter().enumerate() {
        let title = value_str(dialogue, "title");
        let track = value_str(dialogue, "audio_track");
        out.push(paragraph_plain(
            "GT_SubHead",
            &format!("{}　{title}  ♪ {track}", roman(index + 1)),
        ));
        for (line_no, line) in array_at(dialogue, "lines").iter().enumerate() {
            let text = format!(
                "{}	{}：	{}",
                line_no + 1,
                value_str(line, "speaker"),
                value_str(line, "text_ruby")
            );
            out.push(paragraph_plain("GT_Dialogue", &text));
        }
    }
    out
}

fn front_matter(lessons: &[Value]) -> LayoutSection {
    let mut blocks = vec![paragraph_plain("GT_LessonTitle", "目次{もくじ}　Mục lục")];
    let mut toc_rows: Vec<Vec<String>> = Vec::new();
    let mut cast_ids: Vec<String> = Vec::new();
    let mut cast_rows: Vec<Vec<String>> = Vec::new();
    for lesson in lessons {
        let number = lesson.get("lesson_no").and_then(Value::as_u64).unwrap_or(0);
        toc_rows.push(vec![
            format!("第{number}課"),
            value_str(lesson, "title_jp").to_string(),
            value_str(lesson, "title_vn").to_string(),
        ]);
        for character in array_at(lesson, "characters") {
            let id = value_str(character, "id").to_string();
            if !cast_ids.contains(&id) {
                cast_ids.push(id);
                cast_rows.push(vec![
                    value_str(character, "name").to_string(),
                    value_str(character, "voice_profile").to_string(),
                ]);
            }
        }
    }
    toc_rows.push(vec![
        "付録{ふろく}".to_string(),
        "ふろく".to_string(),
        "Phụ lục cuối sách".to_string(),
    ]);
    blocks.push(semantic_table(
        Some("table_of_contents"),
        Vec::new(),
        toc_rows,
    ));
    blocks.push(paragraph_plain(
        "GT_LessonTitle",
        "とうじょうじんぶつ　Nhân vật",
    ));
    blocks.push(semantic_table(
        Some("characters"),
        vec!["Nhân vật".to_string(), "Giọng audio".to_string()],
        cast_rows,
    ));
    LayoutSection {
        kind: DocumentSectionKind::FrontMatter,
        number: None,
        lesson_no: None,
        title: None,
        blocks,
    }
}

fn rich_text_plain_list(items: &[Value]) -> Vec<String> {
    items
        .iter()
        .map(|item| {
            spans_from_rich(item)
                .iter()
                .map(|span| span.text.clone())
                .collect::<Vec<String>>()
                .join("")
        })
        .filter(|text| !text.trim().is_empty())
        .collect()
}

fn n3_part<'a>(lesson: &'a Value, key: &str) -> &'a [Value] {
    lesson.get("n3").map(|n3| array_at(n3, key)).unwrap_or(&[])
}

fn dialogue_blocks_for(lesson: &Value) -> Vec<IrBlock> {
    let mut out: Vec<IrBlock> = Vec::new();
    let context = rich_text_plain_list(n3_part(lesson, "context_text"));
    if !context.is_empty() {
        out.push(paragraph_plain(
            "GT_SubHead",
            "本文{ほんぶん}　Văn bản ngữ cảnh",
        ));
        out.push(IrBlock::ReadingPassage {
            title: None,
            text: context.join("\n"),
        });
    }
    out.extend(dialogue_blocks(array_at(lesson, "dialogues")));
    out
}

fn vocabulary_blocks(lesson: &Value) -> Vec<IrBlock> {
    let vocabulary = array_at(lesson, "vocabulary");
    if vocabulary.is_empty() {
        return Vec::new();
    }
    let mut rows: Vec<Vec<String>> = Vec::new();
    let mut last_group = String::new();
    for word in vocabulary {
        let group = value_str(word, "group");
        let group_cell = if group == last_group {
            String::new()
        } else {
            group.to_string()
        };
        rows.push(vec![
            group_cell,
            value_str(word, "word_ruby").to_string(),
            value_str(word, "meaning").to_string(),
            value_str(word, "note").to_string(),
        ]);
        last_group = group.to_string();
    }
    let mut blocks = vec![semantic_table(
        Some("vocab_four_column"),
        vec![
            "Nhóm".to_string(),
            "ことば".to_string(),
            "Nghĩa".to_string(),
            "＊".to_string(),
        ],
        rows,
    )];
    let onomatopoeia = n3_part(lesson, "onomatopoeia");
    if !onomatopoeia.is_empty() {
        let lines: Vec<TextSpan> = onomatopoeia
            .iter()
            .map(|pair| {
                let cells = row_strings(pair);
                let word = cells.first().cloned().unwrap_or_default();
                let meaning = cells.get(1).cloned().unwrap_or_default();
                TextSpan::normal(format!("・{word}：{meaning}"))
            })
            .collect();
        blocks.push(IrBlock::CalloutCard {
            role: SectionKind::Vocabulary.role(),
            icon: IconToken::Important,
            title: Some("オノマトペ".to_string()),
            lines,
        });
    }
    blocks
}

fn grammar_blocks(lesson: &Value) -> Vec<IrBlock> {
    array_at(lesson, "grammar_points")
        .iter()
        .map(|point| IrBlock::PatternBox {
            title: value_str(point, "title").to_string(),
            pattern: value_str(point, "pattern").to_string(),
            register: value_str(point, "register").to_string(),
            explanation: spans_from_rich(point.get("explanation").unwrap_or(&Value::Null)),
            examples: array_at(point, "examples").iter().map(plain).collect(),
            notes: rich_list_spans(array_at(point, "notes")),
        })
        .collect()
}

fn expression_notes_blocks(lesson: &Value, kind: SectionKind) -> Vec<IrBlock> {
    let mut out: Vec<IrBlock> = Vec::new();
    let contrast = n3_part(lesson, "contrast_rows");
    if !contrast.is_empty() {
        let rows: Vec<Vec<String>> = contrast
            .iter()
            .map(|row| {
                vec![
                    value_str(row, "pattern_pair").to_string(),
                    format!("◯ {}", value_str(row, "correct_example")),
                    format!("× {}", value_str(row, "wrong_example")),
                    value_str(row, "explanation").to_string(),
                ]
            })
            .collect();
        out.push(semantic_table(
            Some("n3_contrast"),
            vec![
                "Cặp cấu trúc".to_string(),
                "◯ Dùng đúng".to_string(),
                "× Dùng sai".to_string(),
                "Giải thích".to_string(),
            ],
            rows,
        ));
    }
    let notes = array_at(lesson, "expression_notes");
    if !notes.is_empty() {
        out.push(IrBlock::CalloutCard {
            role: kind.role(),
            icon: kind.icon(),
            title: None,
            lines: rich_list_spans(notes),
        });
    }
    out
}

fn exercise_blocks(
    lesson: &Value,
    section: u32,
    cues: &[&Value],
    book_id: &str,
) -> Result<Vec<IrBlock>, String> {
    let mut out: Vec<IrBlock> = Vec::new();
    let mut groups: Vec<String> = Vec::new();
    if section == 5 {
        let star = n3_part(lesson, "star_drills");
        if !star.is_empty() {
            out.push(paragraph_plain("GT_SubHead", "A. Bài tập dấu sao (★)"));
            for item in star {
                out.push(paragraph_plain("GT_Body", &plain(item)));
            }
        }
        let passages = n3_part(lesson, "passage_drills");
        if !passages.is_empty() {
            out.push(paragraph_plain(
                "GT_SubHead",
                "B. Ngữ pháp đoạn văn (文章{ぶんしょう}の文法{ぶんぽう})",
            ));
            for item in passages {
                let text = plain(item);
                let kept: Vec<&str> = text
                    .split('\n')
                    .filter(|line| !line.trim().is_empty())
                    .collect();
                out.push(IrBlock::ReadingPassage {
                    title: None,
                    text: kept.join("\n"),
                });
            }
        }
    }
    for exercise in array_at(lesson, "exercises") {
        if exercise.get("section").and_then(Value::as_u64) != Some(u64::from(section)) {
            continue;
        }
        let group = value_str(exercise, "group");
        if !group.is_empty() && !groups.iter().any(|known| known == group) {
            groups.push(group.to_string());
            out.push(paragraph_plain(
                "GT_SubHead",
                &format!("{}　{group}", roman(groups.len())),
            ));
        }
        let code = value_str(exercise, "code");
        let level = exercise.get("level").and_then(Value::as_u64).unwrap_or(1);
        let instruction = format!(
            "{code}.　{}  {}",
            value_str(exercise, "prompt"),
            level_label(level)
        );
        out.push(paragraph_plain("GT_Instruction", &instruction));
        if let Some(passage) = exercise.get("passage") {
            out.push(passage_block(passage));
        }
        if let Some(example) = exercise
            .get("example")
            .and_then(Value::as_str)
            .filter(|text| !text.is_empty())
        {
            out.push(paragraph_plain(
                "GT_Example",
                &format!("例{{れい}}）{example}"),
            ));
        }
        if let Some(image_code) = exercise.get("illustration").and_then(Value::as_str) {
            let cue = find_cue(cues, image_code)
                .ok_or_else(|| format!("exercise illustration '{image_code}' has no cue"))?;
            out.push(illustration_block(cue, book_id)?);
        }
        let table = exercise
            .get("table")
            .map(|value| table_block(Some("exercise_table"), value));
        let after = exercise.get("table_position").and_then(Value::as_str) == Some("after_items");
        if let Some(block) = &table {
            if !after {
                out.push(block.clone());
            }
        }
        out.extend(question_blocks(array_at(exercise, "items")));
        if let Some(block) = &table {
            if after {
                out.push(block.clone());
            }
        }
    }
    Ok(out)
}

fn reading_writing_blocks(lesson: &Value) -> Vec<IrBlock> {
    let mut out: Vec<IrBlock> = Vec::new();
    let kanji = array_at(lesson, "kanji");
    let kanji_words = array_at(lesson, "kanji_words");
    let mut part = 0usize;
    if !kanji.is_empty() || !kanji_words.is_empty() {
        part += 1;
        out.push(paragraph_plain(
            "GT_SubHead",
            &format!("{}　漢字{{かんじ}}　Chữ Hán", roman(part)),
        ));
        for line in value_str(lesson, "kanji_intro")
            .split('\n')
            .filter(|line| !line.trim().is_empty())
        {
            out.push(paragraph_plain("GT_Body", line));
        }
    }
    for card in kanji {
        out.push(IrBlock::KanjiCard {
            stable_id: value_str(card, "stable_id").to_string(),
            character: value_str(card, "char").to_string(),
            meaning: value_str(card, "meaning").to_string(),
            on: opt_value_str(card, "on"),
            kun: opt_value_str(card, "kun"),
            compounds: array_at(card, "compounds")
                .iter()
                .map(row_strings)
                .collect(),
        });
    }
    if !kanji_words.is_empty() {
        out.push(paragraph_plain("GT_SubHead", "Từ vựng của bài"));
        out.push(semantic_table(
            Some("kanji_words"),
            vec![
                "Từ".to_string(),
                "Cách đọc".to_string(),
                "Nghĩa".to_string(),
            ],
            kanji_words.iter().map(row_strings).collect(),
        ));
    }
    let homophones = n3_part(lesson, "homophones");
    if !homophones.is_empty() {
        part += 1;
        out.push(paragraph_plain(
            "GT_SubHead",
            &format!("{}　同音異義語{{どうおんいぎご}}", roman(part)),
        ));
        out.push(semantic_table(
            Some("kanji_words"),
            vec![
                "Từ".to_string(),
                "Cách đọc".to_string(),
                "Nghĩa".to_string(),
            ],
            homophones.iter().map(row_strings).collect(),
        ));
    }
    let strategy = n3_part(lesson, "reading_strategy");
    if !strategy.is_empty() {
        let lines: Vec<TextSpan> = strategy
            .iter()
            .map(|tip| TextSpan::normal(format!("・{}", plain(tip))))
            .collect();
        out.push(IrBlock::CalloutCard {
            role: SectionKind::ReadingWriting.role(),
            icon: IconToken::Tip,
            title: Some("読解{どっかい}のポイント".to_string()),
            lines,
        });
    }
    if let Some(reading) = lesson.get("reading") {
        part += 1;
        out.push(paragraph_plain(
            "GT_SubHead",
            &format!("{}　読{{よ}}みもの　Bài đọc", roman(part)),
        ));
        out.push(IrBlock::ReadingPassage {
            title: opt_value_str(reading, "title"),
            text: value_str(reading, "passage_ruby").to_string(),
        });
        out.push(paragraph_plain(
            "GT_Instruction",
            "しつもん　Trả lời câu hỏi.",
        ));
        out.extend(question_blocks(array_at(reading, "question_items")));
    }
    if let Some(writing) = lesson.get("writing") {
        part += 1;
        out.push(paragraph_plain(
            "GT_SubHead",
            &format!("{}　書{{か}}くれんしゅう　Luyện viết", roman(part)),
        ));
        let mut rows = vec![vec![FormCell::new(value_str(writing, "prompt"))]];
        let lines = writing.get("lines").and_then(Value::as_u64).unwrap_or(0);
        for _ in 0..lines {
            rows.push(vec![FormCell::new("＿".repeat(WRITE_LINE_CHARS))]);
        }
        out.push(IrBlock::FormGrid {
            column_weights: vec![FORM_GRID_TOTAL],
            rows,
        });
    }
    out
}

fn culture_blocks(lesson: &Value, cues: &[&Value], book_id: &str) -> Result<Vec<IrBlock>, String> {
    let Some(note) = lesson.get("culture_note") else {
        return Ok(Vec::new());
    };
    let blocks = array_at(note, "blocks");
    let paragraphs: Vec<String> = blocks
        .iter()
        .filter(|block| value_str(block, "type") == "paragraph")
        .map(|block| value_str(block, "text").to_string())
        .collect();
    let title = opt_value_str(note, "title");
    let last_is_illustration = blocks
        .last()
        .map(|block| value_str(block, "type") == "illustration")
        .unwrap_or(false);
    if !paragraphs.is_empty() && blocks.len() == paragraphs.len() + 1 && last_is_illustration {
        let Some(last) = blocks.last() else {
            return Ok(Vec::new());
        };
        let code = value_str(last, "code").to_string();
        let cue = find_cue(cues, &code)
            .ok_or_else(|| format!("culture illustration '{code}' has no cue"))?;
        let key = asset_key(book_id, &code)?;
        let hint = aspect_hint_for(cue.get("ratio").and_then(Value::as_str));
        let alt_text = value_str(cue, "alt_text").to_string();
        return Ok(vec![IrBlock::CultureSplit {
            code,
            alt_text,
            aspect_hint: hint,
            asset_key: key,
            title,
            paragraphs,
        }]);
    }
    let mut out = Vec::new();
    if let Some(heading) = &title {
        out.push(paragraph_plain("GT_SubHead", heading));
    }
    for block in blocks {
        match value_str(block, "type") {
            "paragraph" => {
                out.push(paragraph_plain("GT_Body", value_str(block, "text")));
            }
            "table" => {
                out.push(table_block(
                    Some("culture"),
                    block.get("table").unwrap_or(&Value::Null),
                ));
            }
            "illustration" => {
                let code = value_str(block, "code");
                let cue = find_cue(cues, code)
                    .ok_or_else(|| format!("culture illustration '{code}' has no cue"))?;
                out.push(illustration_block(cue, book_id)?);
            }
            _ => {}
        }
    }
    Ok(out)
}

fn self_evaluation_blocks(lesson: &Value) -> Vec<IrBlock> {
    let goals = array_at(lesson, "can_do_goals");
    if goals.is_empty() {
        return Vec::new();
    }
    let mut rows: Vec<Vec<FormCell>> = vec![vec![
        FormCell::new("Tôi có thể…"),
        FormCell::new("◎ Tốt"),
        FormCell::new("○ Được"),
        FormCell::new("△ Chưa"),
    ]];
    for goal in goals {
        rows.push(vec![
            FormCell {
                spans: spans_from_rich(goal),
            },
            FormCell::empty(),
            FormCell::empty(),
            FormCell::empty(),
        ]);
    }
    vec![IrBlock::FormGrid {
        column_weights: TableKind::SelfEvaluation.weights().to_vec(),
        rows,
    }]
}

fn lesson_sections(
    lesson: &Value,
    profile: &SeriesProfile,
    book_id: &str,
    level: JlptLevel,
) -> Result<Vec<LayoutSection>, String> {
    let raw_no = lesson.get("lesson_no").and_then(Value::as_u64).unwrap_or(0);
    let lesson_no =
        u16::try_from(raw_no).map_err(|_| format!("lesson_no {raw_no} is out of range"))?;
    let cues: Vec<&Value> = array_at(lesson, "illustration_cues").iter().collect();

    let mut used: Vec<String> = array_at(lesson, "exercises")
        .iter()
        .filter_map(|exercise| exercise.get("illustration").and_then(Value::as_str))
        .map(str::to_string)
        .collect();
    if let Some(note) = lesson.get("culture_note") {
        for block in array_at(note, "blocks") {
            if value_str(block, "type") == "illustration" {
                used.push(value_str(block, "code").to_string());
            }
        }
    }

    let mut opening = vec![IrBlock::LessonBanner {
        lesson_no,
        lesson_id: value_str(lesson, "stable_id").to_string(),
        title_jp: value_str(lesson, "title_jp").to_string(),
        title_vn: value_str(lesson, "title_vn").to_string(),
        goals: array_at(lesson, "can_do_goals")
            .iter()
            .map(|goal| TextSpan::normal(plain(goal)))
            .collect(),
    }];
    let manifest = lesson.get("audio_manifest").unwrap_or(&Value::Null);
    let tracks = array_at(manifest, "tracks");
    opening.push(IrBlock::AudioStrip {
        lesson_no,
        track_first: tracks
            .first()
            .map(|track| value_str(track, "track_id").to_string())
            .unwrap_or_default(),
        track_last: tracks
            .last()
            .map(|track| value_str(track, "track_id").to_string())
            .unwrap_or_default(),
    });
    for cue in &cues {
        let code = value_str(cue, "code");
        if !used.iter().any(|known| known == code) {
            opening.push(illustration_block(cue, book_id)?);
        }
    }

    let mut sections = vec![LayoutSection {
        kind: DocumentSectionKind::Lesson,
        number: None,
        lesson_no: Some(lesson_no),
        title: Some(format!("第{lesson_no}課")),
        blocks: opening,
    }];

    for (number, kind) in profile.numbered_sections() {
        let body: Vec<IrBlock> = match kind {
            SectionKind::Dialogue => dialogue_blocks_for(lesson),
            SectionKind::Vocabulary => vocabulary_blocks(lesson),
            SectionKind::Grammar => grammar_blocks(lesson),
            SectionKind::ExpressionNotes => expression_notes_blocks(lesson, kind),
            SectionKind::Practice => exercise_blocks(lesson, u32::from(number), &cues, book_id)?,
            SectionKind::ReadingWriting => reading_writing_blocks(lesson),
            SectionKind::ReviewPractice => {
                let mut blocks = exercise_blocks(lesson, u32::from(number), &cues, book_id)?;
                if let Some(n3) = lesson.get("n3") {
                    if let Some(prompt) = opt_value_str(n3, "info_search_prompt") {
                        blocks.push(paragraph_plain(
                            "GT_SubHead",
                            "A. 情報検索{じょうほうけんさく}",
                        ));
                        blocks.push(paragraph_plain("GT_Body", &prompt));
                    }
                    let discussion = array_at(n3, "discussion_prompts");
                    if !discussion.is_empty() {
                        blocks.push(paragraph_plain("GT_SubHead", "B. Thảo luận quan điểm"));
                        for prompt in discussion {
                            blocks
                                .push(paragraph_plain("GT_Body", &format!("・{}", plain(prompt))));
                        }
                    }
                }
                blocks
            }
            SectionKind::Culture => culture_blocks(lesson, &cues, book_id)?,
            SectionKind::SelfEvaluation => self_evaluation_blocks(lesson),
        };
        if body.is_empty() {
            continue;
        }
        let doc_kind = DocumentSectionKind::from_section(kind);
        let (jp_kana, vn_label) = if level == JlptLevel::N3 {
            (
                n3_section_jp_kana(kind).to_string(),
                n3_section_vn_label(kind).to_string(),
            )
        } else {
            (
                kind.jp_kana().to_string(),
                profile.section_label(kind).to_string(),
            )
        };
        let mut blocks = vec![IrBlock::SectionHeader {
            section: doc_kind,
            number,
            jp_kana,
            vn_label: vn_label.clone(),
        }];
        blocks.extend(body);
        sections.push(LayoutSection {
            kind: doc_kind,
            number: Some(number),
            lesson_no: Some(lesson_no),
            title: Some(vn_label),
            blocks,
        });
    }
    Ok(sections)
}

fn appendix_table_rows(code: &str, row: &Value) -> Vec<String> {
    let lesson = row.get("lesson_no").and_then(Value::as_u64).unwrap_or(0);
    match code {
        "A" => vec![
            value_str(row, "word_ruby").to_string(),
            value_str(row, "meaning").to_string(),
            lesson.to_string(),
        ],
        "B" => vec![
            value_str(row, "pattern").to_string(),
            value_str(row, "explanation").to_string(),
            lesson.to_string(),
        ],
        "C" => vec![
            value_str(row, "word_ruby").to_string(),
            value_str(row, "reading").to_string(),
            value_str(row, "meaning").to_string(),
            lesson.to_string(),
        ],
        "D" => vec![
            value_str(row, "char").to_string(),
            value_str(row, "meaning").to_string(),
            value_str(row, "on").to_string(),
            value_str(row, "kun").to_string(),
            array_at(row, "words")
                .iter()
                .map(plain)
                .collect::<Vec<String>>()
                .join("・"),
            lesson.to_string(),
        ],
        _ => row_strings(row),
    }
}

fn appendix_blocks(code: &str, rows: &[Value], profile: &SeriesProfile) -> Vec<IrBlock> {
    let mut out = Vec::new();
    let heading = profile
        .appendices
        .iter()
        .find(|appendix| appendix.code == code)
        .map(|appendix| format!("{code}　{}　{}", appendix.title_jp, appendix.title_vn))
        .unwrap_or_else(|| code.to_string());
    out.push(paragraph_plain("GT_Section", &heading));
    if rows.is_empty() {
        out.push(paragraph_plain("GT_Body", "Cuốn này không có mục nào."));
        return out;
    }
    match code {
        "A" | "B" | "C" | "D" => {
            let header: Vec<String> = match code {
                "A" => vec!["ことば", "Nghĩa", "Bài"],
                "B" => vec!["Mẫu", "Nghĩa / chức năng", "Bài"],
                "C" => vec!["Động từ", "Cách đọc", "Nghĩa", "Bài"],
                _ => vec!["Chữ", "Hán Việt", "Âm On", "Âm Kun", "Từ ví dụ", "Bài"],
            }
            .into_iter()
            .map(str::to_string)
            .collect();
            let body: Vec<Vec<String>> = rows
                .iter()
                .map(|row| appendix_table_rows(code, row))
                .collect();
            out.push(semantic_table(
                Some(&format!("appendix_{}", code.to_lowercase())),
                header,
                body,
            ));
        }
        "E" => {
            let dialogues: Vec<Value> = rows
                .iter()
                .map(|row| {
                    let mut dialogue = serde_json::Map::new();
                    dialogue.insert(
                        "title".to_string(),
                        Value::String(value_str(row, "title").to_string()),
                    );
                    dialogue.insert(
                        "audio_track".to_string(),
                        Value::String(value_str(row, "audio_track").to_string()),
                    );
                    dialogue.insert(
                        "lines".to_string(),
                        Value::Array(array_at(row, "lines").to_vec()),
                    );
                    Value::Object(dialogue)
                })
                .collect();
            out.extend(dialogue_blocks(&dialogues));
        }
        "F" => {
            let mut last_lesson: Option<u64> = None;
            for row in rows {
                let lesson = row.get("lesson_no").and_then(Value::as_u64).unwrap_or(0);
                if last_lesson != Some(lesson) {
                    last_lesson = Some(lesson);
                    out.push(paragraph_plain("GT_SubHead", &format!("Bài {lesson}")));
                }
                let items = array_at(row, "items");
                let parts: Vec<String> = items
                    .iter()
                    .filter_map(|item| {
                        let number = item.get("no").and_then(Value::as_u64)?;
                        let answer = item.get("answer").and_then(Value::as_str)?;
                        Some(format!("({number}) {answer}"))
                    })
                    .collect();
                let answers = if parts.is_empty() {
                    "Đáp án mở".to_string()
                } else {
                    parts.join("　")
                };
                out.push(paragraph_plain(
                    "GT_Exercise",
                    &format!("{}\t{answers}", value_str(row, "label")),
                ));
            }
        }
        _ => {
            out.push(semantic_table(
                Some("appendix_other"),
                Vec::new(),
                rows.iter().map(row_strings).collect(),
            ));
        }
    }
    out
}

fn appendix_section(
    appendix: &serde_json::Map<String, Value>,
    profile: &SeriesProfile,
) -> LayoutSection {
    let mut blocks = vec![paragraph_plain(
        "GT_LessonTitle",
        "付録{ふろく}　Phụ lục cuối sách",
    )];
    for (code, value) in appendix {
        let rows = value.as_array().map_or(&[][..], Vec::as_slice);
        blocks.extend(appendix_blocks(code, rows, profile));
    }
    LayoutSection {
        kind: DocumentSectionKind::Appendix,
        number: None,
        lesson_no: None,
        title: Some("付録{ふろく}　Phụ lục cuối sách".to_string()),
        blocks,
    }
}

/// Compiles one baked book edition into the deterministic Layout IR v1.
///
/// * `book` — the `baked_book.json` value (lessons with permanent `stable_id`s and appendix);
/// * `target` — the edition from `book_publication.yaml` (its hidden answers/notes are
///   projected out before compiling);
/// * `profile` — the [`SeriesProfile`] of the series (section order, labels, locale);
/// * `theme` / `page` — semantic ids only; no colour, font or width is copied into the IR.
pub fn compile_layout_ir(
    book: &Value,
    target: &Target,
    profile: &SeriesProfile,
    theme: ThemeId,
    page: PageId,
) -> Result<LayoutDocument, String> {
    let projected = project(book, target);
    let raw_booklet = projected
        .get("booklet_no")
        .and_then(Value::as_u64)
        .unwrap_or(0);
    let booklet_no = u16::try_from(raw_booklet)
        .map_err(|_| format!("booklet_no {raw_booklet} is out of range"))?;
    let level_text = projected
        .get("jlpt_level")
        .and_then(Value::as_str)
        .unwrap_or("");
    let level = JlptLevel::parse(level_text)?;
    let book_id = profile.book_id(level, booklet_no);
    let lessons = array_at(&projected, "lessons");
    if lessons.is_empty() {
        return Err("baked book has no lessons".to_string());
    }

    let mut sections = Vec::new();
    sections.push(front_matter(lessons));
    for lesson in lessons {
        sections.extend(lesson_sections(lesson, profile, &book_id, level)?);
    }
    if let Some(appendix) = projected.get("appendix").and_then(Value::as_object) {
        if !appendix.is_empty() {
            sections.push(appendix_section(appendix, profile));
        }
    }

    Ok(LayoutDocument {
        schema_version: IR_VERSION.to_string(),
        book_id,
        series_code: profile.series_code.clone(),
        locale: profile.locale.id().to_string(),
        theme: theme.id().to_string(),
        page: page.id().to_string(),
        target: target.name.clone(),
        audience: target.audience.clone().unwrap_or_default(),
        medium: target.medium.clone().unwrap_or_default(),
        furigana_mode: target.furigana_mode.clone(),
        booklet_no,
        jlpt_level: level.as_str().to_string(),
        sections,
    })
}

// ---------------------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;
    use crate::bake::bake_book;
    use crate::contract::read_json_file;
    use fancy_regex::Regex as FancyRegex;
    use sha2::{Digest, Sha256};
    use std::path::PathBuf;

    fn sample_dir() -> PathBuf {
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../examples/sample_publication")
    }

    fn baked_book() -> Value {
        let lessons = vec![
            read_json_file(&sample_dir().join("lesson_01.json")).expect("lesson_01"),
            read_json_file(&sample_dir().join("lesson_02.json")).expect("lesson_02"),
        ];
        bake_book(&lessons, None, "", false).expect("bake").book
    }

    fn sample_target() -> Target {
        Target {
            name: "docx_student".to_string(),
            format: "docx".to_string(),
            audience: Some("student".to_string()),
            medium: Some("print".to_string()),
            show_answers: false,
            show_teacher_notes: false,
            furigana_mode: "progressive".to_string(),
            include_explanations: false,
        }
    }

    fn teacher_target() -> Target {
        Target {
            name: "docx_teacher".to_string(),
            format: "docx".to_string(),
            audience: Some("teacher".to_string()),
            medium: Some("screen".to_string()),
            show_answers: true,
            show_teacher_notes: true,
            furigana_mode: "full".to_string(),
            include_explanations: true,
        }
    }

    fn compile(book: &Value, target: &Target) -> LayoutDocument {
        compile_layout_ir(
            book,
            target,
            &SeriesProfile::izumi_jlpt21(),
            ThemeId::IzumiStyleV2,
            PageId::A4,
        )
        .expect("compile")
    }

    fn ir_text(doc: &LayoutDocument) -> String {
        serde_json::to_string_pretty(doc).expect("pretty json")
    }

    fn sha256_hex(text: &str) -> String {
        let mut hasher = Sha256::new();
        hasher.update(text.as_bytes());
        format!("{:x}", hasher.finalize())
    }

    fn collect_blocks<'a>(doc: &'a LayoutDocument, out: &mut Vec<&'a IrBlock>) {
        for section in &doc.sections {
            for block in &section.blocks {
                out.push(block);
            }
        }
    }

    fn block_kind(block: &IrBlock) -> &'static str {
        match block {
            IrBlock::LessonBanner { .. } => "lesson_banner",
            IrBlock::AudioStrip { .. } => "audio_strip",
            IrBlock::SectionHeader { .. } => "section_header",
            IrBlock::Paragraph { .. } => "paragraph",
            IrBlock::PatternBox { .. } => "pattern_box",
            IrBlock::ReadingPassage { .. } => "reading_passage",
            IrBlock::KanjiCard { .. } => "kanji_card",
            IrBlock::SemanticTable { .. } => "semantic_table",
            IrBlock::CultureSplit { .. } => "culture_split",
            IrBlock::IllustrationCue { .. } => "illustration_cue",
            IrBlock::CalloutCard { .. } => "callout_card",
            IrBlock::FormGrid { .. } => "form_grid",
        }
    }

    #[test]
    fn compiling_twice_is_byte_identical() {
        let book = baked_book();
        let first = compile(&book, &sample_target());
        let second = compile(&book, &sample_target());
        let first_text = ir_text(&first);
        let second_text = ir_text(&second);
        assert_eq!(first_text, second_text);
        assert_eq!(sha256_hex(&first_text), sha256_hex(&second_text));
        assert!(
            first_text.contains("\"strip_3\"")
                || first_text.contains("\"aspect_hint\": \"single\"")
        );
        assert_eq!(first.schema_version, IR_VERSION);
        assert_eq!(first.book_id, "IZUMI_N5_B01");
        assert_eq!(first.theme, "izumi-style-v2");
        assert_eq!(first.page, "a4");
        assert_eq!(first.target, "docx_student");
    }

    #[test]
    fn the_sample_ir_uses_all_twelve_block_kinds() {
        let doc = compile(&baked_book(), &sample_target());
        let mut blocks = Vec::new();
        collect_blocks(&doc, &mut blocks);
        let kinds: Vec<&str> = blocks.iter().map(|block| block_kind(block)).collect();
        for expected in [
            "lesson_banner",
            "audio_strip",
            "section_header",
            "paragraph",
            "pattern_box",
            "reading_passage",
            "kanji_card",
            "semantic_table",
            "culture_split",
            "illustration_cue",
            "callout_card",
            "form_grid",
        ] {
            assert!(kinds.contains(&expected), "missing block kind {expected}");
        }
        // Also check the serialized `kind` tag matches the snake_case vocabulary.
        let text = ir_text(&doc);
        for expected in [
            "lesson_banner",
            "audio_strip",
            "section_header",
            "paragraph",
            "pattern_box",
            "reading_passage",
            "kanji_card",
            "semantic_table",
            "culture_split",
            "illustration_cue",
            "callout_card",
            "form_grid",
        ] {
            assert!(
                text.contains(&format!("\"kind\": \"{expected}\"")),
                "serialized kind {expected} missing"
            );
        }
        // FormGrid weights must add up to the per-mille total.
        for block in blocks {
            if let IrBlock::FormGrid { column_weights, .. } = block {
                assert_eq!(column_weights.iter().sum::<u32>(), FORM_GRID_TOTAL);
                assert!(!column_weights.is_empty());
            }
        }
    }

    #[test]
    fn student_teacher_projection_hides_and_shows_answers() {
        let book = baked_book();
        let student = ir_text(&compile(&book, &sample_target()));
        let teacher = ir_text(&compile(&book, &teacher_target()));
        assert!(!student.contains("Giải thích:"));
        assert!(teacher.contains("Giải thích:"));
        assert!(teacher.contains("→ "));
        assert!(!student.contains("\"answer\""));
    }

    #[test]
    fn zero_raw_style_in_the_sample_ir() {
        let doc = compile(&baked_book(), &sample_target());
        let text = ir_text(&doc);
        let hex = FancyRegex::new(r"#[0-9A-Fa-f]{6}").expect("hex regex");
        assert!(!hex.is_match(&text).expect("hex match"));
        let theme = crate::design::theme(ThemeId::IzumiStyleV2);
        for token in theme.theme_colors() {
            assert!(
                !text.contains(token),
                "raw colour token {token} leaked into the IR"
            );
        }
        for font in ["UD Digi Kyokasho", "Inter 18pt"] {
            assert!(!text.contains(font), "font name {font} leaked into the IR");
        }
        for field in ["\"widths_cm\"", "\"dxa\""] {
            assert!(!text.contains(field), "raw geometry field {field} leaked");
        }
        for path in ["D:\\", "C:\\", "/Users/", "/home/"] {
            assert!(!text.contains(path), "absolute path fragment {path} leaked");
        }
    }

    #[test]
    fn asset_keys_are_deterministic_slugs_never_absolute_paths() {
        assert_eq!(
            asset_key("IZUMI_N5_B01", "1-01").expect("key"),
            "illustrations/b01/1-01"
        );
        assert_eq!(
            asset_key("IZUMI_N3_B21", "13-02").expect("key"),
            "illustrations/b21/13-02"
        );
        assert_eq!(
            asset_key("IZUMI_N5_B01", " 1-01 ").expect("trimmed"),
            "illustrations/b01/1-01"
        );
        let key = asset_key("D:\\books\\IZUMI_N5_B01", "1.01").expect("normalized");
        assert_eq!(key, "illustrations/b01/1-01");
        for sample in [&key, &asset_key("IZUMI_N5_B01", "1-01").expect("key")] {
            assert!(!sample.starts_with('/'));
            assert!(!sample.contains(':'));
            assert!(!sample.contains('.'));
            assert!(!sample.contains('\\'));
            for segment in sample.split('/').skip(1) {
                assert!(!segment.is_empty());
                assert!(segment.chars().all(|ch| ch.is_ascii_lowercase()
                    || ch.is_ascii_digit()
                    || ch == '_'
                    || ch == '-'));
            }
        }
        assert!(asset_key("IZUMI_N5_B01", "").is_err());
        assert!(asset_key("", "1-01").is_err());
    }

    #[test]
    fn aspect_hints_split_super_wide_cues_and_keep_single_pictures() {
        assert_eq!(aspect_hint_for(None), AspectHint::Single);
        assert_eq!(aspect_hint_for(Some("1:1")), AspectHint::Single);
        assert_eq!(aspect_hint_for(Some("4:3")), AspectHint::Single);
        assert_eq!(aspect_hint_for(Some("3.9:1 (ngang)")), AspectHint::Single);
        assert_eq!(aspect_hint_for(Some("4.2:1")), AspectHint::Single);
        assert_eq!(aspect_hint_for(Some("5.6:1")), AspectHint::Strip3);
        assert_eq!(aspect_hint_for(Some("6:1")), AspectHint::Strip3);
        assert_eq!(aspect_hint_for(Some("7:1")), AspectHint::Strip4);
        assert_eq!(aspect_hint_for(Some("8:1")), AspectHint::Strip4);
        assert_eq!(
            aspect_hint_for(Some("khong-phai-ty-le")),
            AspectHint::Single
        );
        assert_eq!(AspectHint::Single.to_string(), "single");
        assert_eq!(AspectHint::Strip3.to_string(), "strip_3");
        assert_eq!(AspectHint::Strip4.to_string(), "strip_4");
    }

    #[test]
    fn cue_blocks_carry_metadata_from_the_lesson() {
        let mut book = baked_book();
        let cues = book["lessons"][1]["illustration_cues"]
            .as_array_mut()
            .expect("cues of lesson 2");
        cues[0]["ratio"] = Value::String("6:1".to_string());
        let doc = compile(&book, &sample_target());
        let mut blocks = Vec::new();
        collect_blocks(&doc, &mut blocks);
        let mut found_cue = false;
        let mut found_split = false;
        for block in blocks {
            match block {
                IrBlock::IllustrationCue {
                    code,
                    alt_text,
                    aspect_hint,
                    asset_key,
                    ..
                } if code == "2-01" => {
                    found_cue = true;
                    assert_eq!(*aspect_hint, AspectHint::Strip3);
                    assert_eq!(asset_key, "illustrations/b01/2-01");
                    assert!(!alt_text.is_empty());
                }
                IrBlock::CultureSplit {
                    code,
                    aspect_hint,
                    asset_key,
                    alt_text,
                    title,
                    paragraphs,
                } if code == "1-03" => {
                    found_split = true;
                    assert_eq!(*aspect_hint, AspectHint::Single);
                    assert_eq!(asset_key, "illustrations/b01/1-03");
                    assert!(!alt_text.is_empty());
                    assert_eq!(title.as_deref(), Some("おじぎ"));
                    assert!(!paragraphs.is_empty());
                }
                _ => {}
            }
        }
        assert!(found_cue, "illustration cue 2-01 missing");
        assert!(found_split, "culture split 1-03 missing");
    }

    #[test]
    fn unknown_fields_are_refused_by_the_ir_blocks() {
        let doc = compile(&baked_book(), &sample_target());
        let mut value = serde_json::to_value(&doc).expect("to value");
        let sections = value["sections"].as_array_mut().expect("sections");
        let mut mutated = false;
        'outer: for section in sections.iter_mut() {
            if let Some(blocks) = section.get_mut("blocks").and_then(Value::as_array_mut) {
                for block in blocks.iter_mut() {
                    if block.get("kind").and_then(Value::as_str) == Some("paragraph") {
                        block["accent"] = Value::String("#FF0000".to_string());
                        mutated = true;
                        break 'outer;
                    }
                }
            }
        }
        assert!(mutated, "no paragraph block to mutate");
        let result = serde_json::from_value::<LayoutDocument>(value);
        assert!(result.is_err(), "unknown field must be refused");
        // A clean document round-trips.
        let clean = serde_json::to_value(compile(&baked_book(), &sample_target())).expect("value");
        let parsed: LayoutDocument = serde_json::from_value(clean).expect("round trip");
        assert_eq!(parsed.book_id, "IZUMI_N5_B01");
    }

    #[test]
    fn schema_generation_matches_the_committed_schema_file() {
        let committed = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("../../schemas/layout_ir.v1.schema.json");
        let on_disk =
            std::fs::read_to_string(&committed).expect("schemas/layout_ir.v1.schema.json");
        assert_eq!(on_disk, schema_text().expect("generated schema"));
        let value = schema_json().expect("schema value");
        let compact = serde_json::to_string(&value).expect("compact schema");
        for kind in [
            "lesson_banner",
            "audio_strip",
            "section_header",
            "paragraph",
            "pattern_box",
            "reading_passage",
            "kanji_card",
            "semantic_table",
            "culture_split",
            "illustration_cue",
            "callout_card",
            "form_grid",
        ] {
            assert!(
                compact.contains(&format!("\"{kind}\"")),
                "schema misses block kind {kind}"
            );
        }
        assert!(compact.contains("\"strip_3\""));
        assert!(compact.contains("\"strip_4\""));
        assert!(compact.contains("\"single\""));
    }

    fn n3_baked_book() -> Value {
        let lesson = read_json_file(
            &PathBuf::from(env!("CARGO_MANIFEST_DIR"))
                .join("../../tests/fixtures/n3_sample/lesson_01.json"),
        )
        .expect("N3 fixture lesson");
        bake_book(&[lesson], None, "", false).expect("bake N3").book
    }

    #[test]
    fn n3_lesson_compiles_nine_n3_sections_and_register_labels() {
        let book = n3_baked_book();
        let doc = compile(&book, &sample_target());
        assert_eq!(doc.book_id, "IZUMI_N3_B13");
        assert_eq!(doc.jlpt_level, "N3");
        let lesson_sections: Vec<&LayoutSection> = doc
            .sections
            .iter()
            .filter(|section| {
                !matches!(
                    section.kind,
                    DocumentSectionKind::FrontMatter
                        | DocumentSectionKind::Lesson
                        | DocumentSectionKind::Appendix
                )
            })
            .collect();
        assert_eq!(
            lesson_sections.len(),
            9,
            "N3 lesson must emit all nine sections"
        );
        let titles: Vec<String> = lesson_sections
            .iter()
            .map(|section| section.title.clone().unwrap_or_default())
            .collect();
        assert_eq!(
            titles,
            vec![
                "Văn bản ngữ cảnh & hội thoại",
                "Từ vựng, collocation & từ tượng thanh/tượng hình",
                "Ngữ pháp & nhãn văn phong",
                "Bảng đối chiếu cấu trúc dễ nhầm",
                "Bài tập thực hành (★ & ngữ pháp đoạn văn)",
                "Kanji, từ đồng âm & chiến thuật đọc hiểu",
                "Quét thông tin & thảo luận",
                "Văn hóa công sở & xã hội hiện đại",
                "Tự đánh giá 4 cột khớp Can-do",
            ]
        );
        let headers: Vec<(u8, String, String)> = lesson_sections
            .iter()
            .filter_map(|section| {
                section.blocks.iter().find_map(|block| match block {
                    IrBlock::SectionHeader {
                        number,
                        jp_kana,
                        vn_label,
                        ..
                    } => Some((*number, jp_kana.clone(), vn_label.clone())),
                    _ => None,
                })
            })
            .collect();
        assert_eq!(headers.len(), 9);
        assert_eq!(
            headers[0],
            (1, "本文{ほんぶん}・かいわ".to_string(), titles[0].clone())
        );
        assert_eq!(headers[2].1, "文法{ぶんぽう}・使{つか}い分{わ}け");
        assert_eq!(headers[8].1, "じこひょうか");

        let mut registers: Vec<String> = Vec::new();
        let mut extras: Vec<String> = Vec::new();
        for section in &lesson_sections {
            for block in &section.blocks {
                match block {
                    IrBlock::PatternBox { register, .. } => registers.push(register.clone()),
                    IrBlock::CalloutCard {
                        title: Some(title), ..
                    } => extras.push(title.clone()),
                    IrBlock::SemanticTable {
                        table_kind: Some(kind),
                        ..
                    } => extras.push(kind.clone()),
                    _ => {}
                }
            }
        }
        assert_eq!(
            registers,
            vec!["【書き・話し両方】", "【硬い表現】", "【話し言葉】"]
        );
        for expected in ["オノマトペ", "n3_contrast", "読解{どっかい}のポイント"] {
            assert!(
                extras.iter().any(|item| item == expected),
                "missing N3 block {expected}: {extras:?}"
            );
        }
    }
}
