//! Canonical Lesson Contract v1: typed Rust mirror of `schemas/lesson_contract.v1.schema.json`,
//! plus the ecosystem exporters (`lesson_contract.json`, `studio_manifest.json`,
//! `qbank_chapter_scope.json`) ported 1-1 from `src/izumi_book/contracts.py`.
//!
//! The typed structs use `#[serde(deny_unknown_fields)]` exactly where the JSON schema sets
//! `additionalProperties: false`, so an invented key is rejected before anything is written.
//! Schema rules serde cannot express (min length, patterns, ceilings, `</?w:` in rich text,
//! `audio_manifest.engine == "aivis"`) are checked in [`validate_contract`].
//!
//! Documents are emitted from the original ordered JSON value: every key order and every
//! absent optional field stays byte-identical to what the Python pipeline writes, so the
//! 21-booklet series and `IZUMI_STUDIO_RUST` / `demix` keep working untouched.

use crate::series::{JlptLevel, SeriesProfile, AUDIO_ENGINE, N3_ALLOWED_REGISTERS};
use fancy_regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

pub const SCHEMA_VERSION: &str = "1.0.0";
pub const BRAND: &str = "IZUMI BOOK";
pub const STUDIO_CONSUMER: &str = "IZUMI_STUDIO_RUST";
pub const QBANK_CONSUMER: &str = "demix_qbank";

// ---------------------------------------------------------------------------------------
// Typed mirror of the JSON schema
// ---------------------------------------------------------------------------------------

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct RichSpan {
    pub text: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub tone: Option<Tone>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Tone {
    Alert,
    Muted,
}

/// `rich_text`: a plain string, or non-empty spans carrying a semantic tone.
#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(untagged)]
pub enum RichText {
    Plain(String),
    Spans(Vec<RichSpan>),
}

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct QuestionItem {
    pub question: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stable_id: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub answer: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub explanation: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub audio_ref: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub answer_lines: Option<u32>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Table {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub header: Option<Vec<String>>,
    pub rows: Vec<Vec<String>>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Passage {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub title: Option<String>,
    pub text_ruby: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(untagged)]
pub enum CultureBlock {
    Paragraph(CultureParagraph),
    Table(CultureTable),
    Illustration(CultureIllustration),
}

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct CultureParagraph {
    #[serde(rename = "type")]
    pub kind: ConstParagraph,
    pub text: RichText,
}

#[derive(Debug, Clone, Copy, Deserialize, Serialize)]
pub enum ConstParagraph {
    #[serde(rename = "paragraph")]
    Paragraph,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct CultureTable {
    #[serde(rename = "type")]
    pub kind: ConstTable,
    pub table: Table,
}

#[derive(Debug, Clone, Copy, Deserialize, Serialize)]
pub enum ConstTable {
    #[serde(rename = "table")]
    Table,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct CultureIllustration {
    #[serde(rename = "type")]
    pub kind: ConstIllustration,
    pub code: String,
}

#[derive(Debug, Clone, Copy, Deserialize, Serialize)]
pub enum ConstIllustration {
    #[serde(rename = "illustration")]
    Illustration,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct CultureNote {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stable_id: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub title: Option<String>,
    pub blocks: Vec<CultureBlock>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Writing {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stable_id: Option<String>,
    pub prompt: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub lines: Option<u32>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum SkillType {
    Reception,
    Production,
    Interaction,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct CanDoStructured {
    pub skill_type: SkillType,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub condition: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub topic_setting: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub object: Option<String>,
    pub action: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Character {
    pub id: String,
    pub name: String,
    pub voice_profile: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub studio_host_bridge: Option<String>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct DialogueLine {
    pub speaker: String,
    pub text_ruby: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Dialogue {
    pub scene_id: String,
    pub title: String,
    pub audio_track: String,
    pub lines: Vec<DialogueLine>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stable_id: Option<String>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct VocabularyItem {
    pub group: String,
    pub word_ruby: String,
    pub meaning: String,
    pub note: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stable_id: Option<String>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct GrammarPoint {
    pub title: String,
    pub pattern: String,
    pub explanation: String,
    pub examples: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stable_id: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub notes: Option<Vec<RichText>>,
    /// N3 register label (`【硬い表現】`, `【話し言葉】`, `【書き・話し両方】`).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub register: Option<String>,
}

/// Knowledge-base reference of a lesson (`kb_refs[]`; optional, N3).
#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct KbRef {
    pub slot_type: String,
    pub kb_id: String,
}

/// One row of the N3 contrast table (`n3.contrast_rows[]`).
#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct N3ContrastRow {
    pub pattern_pair: String,
    pub correct_example: String,
    pub wrong_example: String,
    pub explanation: String,
}

/// Optional N3 9-section extension payload (`n3`); every part is optional so
/// N5/N4 contracts and partial N3 lessons stay valid.
#[derive(Debug, Clone, Default, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct N3Extension {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub context_text: Option<Vec<RichText>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub onomatopoeia: Option<Vec<Vec<String>>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub contrast_rows: Option<Vec<N3ContrastRow>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub star_drills: Option<Vec<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub passage_drills: Option<Vec<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub homophones: Option<Vec<Vec<String>>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub reading_strategy: Option<Vec<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub info_search_prompt: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub discussion_prompts: Option<Vec<String>>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct KanjiItem {
    pub char: String,
    pub meaning: String,
    pub on: String,
    pub kun: String,
    pub compounds: Vec<Vec<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stable_id: Option<String>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Reading {
    pub passage_ruby: String,
    pub questions: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stable_id: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub title: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub question_items: Option<Vec<QuestionItem>>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum TablePosition {
    BeforeItems,
    AfterItems,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Exercise {
    /// 1, 2 or 3 (checked by [`validate_contract`]).
    pub level: u32,
    pub prompt: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stable_id: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub section: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub code: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub group: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub example: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub passage: Option<Passage>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub table: Option<Table>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub table_position: Option<TablePosition>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub illustration: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub open_answer: Option<bool>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub items: Option<Vec<QuestionItem>>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct AudioTrack {
    pub track_id: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub title: Option<String>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct AudioManifest {
    pub engine: String,
    pub tracks: Vec<AudioTrack>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Placement {
    Opening,
    Dialogue,
    Vocabulary,
    Grammar,
    Exercise,
    Reading,
    Culture,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct IllustrationCue {
    pub code: String,
    pub description: String,
    pub language: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stable_id: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ratio: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub alt_text: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub placement: Option<Placement>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct QbankScope {
    pub vocab_items: Vec<String>,
    pub grammar_points: Vec<String>,
    pub kanji_list: Vec<String>,
}

/// Canonical Lesson Contract v1 (`schemas/lesson_contract.v1.schema.json`).
#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct LessonContractV1 {
    pub schema_version: String,
    pub brand: String,
    pub booklet_no: u32,
    pub lesson_no: u32,
    pub jlpt_level: JlptLevel,
    pub title_jp: String,
    pub title_vn: String,
    pub can_do_goals: Vec<String>,
    pub characters: Vec<Character>,
    pub dialogues: Vec<Dialogue>,
    pub vocabulary: Vec<VocabularyItem>,
    pub grammar_points: Vec<GrammarPoint>,
    pub kanji: Vec<KanjiItem>,
    pub reading: Reading,
    pub exercises: Vec<Exercise>,
    pub audio_manifest: AudioManifest,
    pub illustration_cues: Vec<IllustrationCue>,
    pub qbank_scope: QbankScope,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stable_id: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub can_do_structured: Option<Vec<CanDoStructured>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub expression_notes: Option<Vec<RichText>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub kanji_intro: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub kanji_words: Option<Vec<Vec<String>>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub writing: Option<Writing>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub culture_note: Option<CultureNote>,
    /// Optional N3 knowledge-base references (`kb_id` backfill).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub kb_refs: Option<Vec<KbRef>>,
    /// Optional N3 9-section payload (context text, onomatopoeia, contrast, drills, ...).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub n3: Option<N3Extension>,
}

// ---------------------------------------------------------------------------------------
// Validation
// ---------------------------------------------------------------------------------------

fn stable_id_regex() -> Result<&'static Regex, String> {
    static RE: OnceLock<Result<Regex, String>> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"^[A-Z][A-Z0-9]*(_[A-Z0-9]+)+$").map_err(|err| err.to_string()))
        .as_ref()
        .map_err(|err| err.to_owned())
}

fn word_xml_regex() -> Result<&'static Regex, String> {
    static RE: OnceLock<Result<Regex, String>> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"</?w:").map_err(|err| err.to_string()))
        .as_ref()
        .map_err(|err| err.to_owned())
}

/// True when any JSON `null` appears in the document; the schema allows none.
fn find_null(value: &Value, path: &str, out: &mut Vec<String>) {
    match value {
        Value::Null => out.push(format!("{path}: null is not allowed")),
        Value::Array(items) => {
            for (i, item) in items.iter().enumerate() {
                find_null(item, &format!("{path}[{i}]"), out);
            }
        }
        Value::Object(map) => {
            for (key, item) in map {
                let child = if path.is_empty() {
                    key.clone()
                } else {
                    format!("{path}.{key}")
                };
                find_null(item, &child, out);
            }
        }
        _ => {}
    }
}

fn check_stable_id(value: &Option<String>, path: &str, errors: &mut Vec<String>) {
    let Some(sid) = value else {
        return;
    };
    match stable_id_regex() {
        Ok(regex) => {
            if !regex
                .find(sid)
                .ok()
                .flatten()
                .is_some_and(|m| m.start() == 0 && m.end() == sid.len())
            {
                errors.push(format!(
                    "{path}.stable_id: '{sid}' is not a valid stable_id"
                ));
            }
        }
        Err(err) => errors.push(format!(
            "{path}.stable_id: cannot compile stable_id regex: {err}"
        )),
    }
}

fn check_rich_text(value: &RichText, path: &str, errors: &mut Vec<String>) {
    let check_span = |text: &str, at: String, errors: &mut Vec<String>| {
        if text.is_empty() {
            errors.push(format!("{at}: must not be empty"));
        }
        match word_xml_regex() {
            Ok(regex) => {
                if regex.find(text).ok().flatten().is_some() {
                    errors.push(format!("{at}: raw Word XML is not allowed in text"));
                }
            }
            Err(err) => errors.push(format!("{at}: cannot compile Word XML regex: {err}")),
        }
    };
    match value {
        RichText::Plain(text) => check_span(text, path.to_string(), errors),
        RichText::Spans(spans) => {
            if spans.is_empty() {
                errors.push(format!("{path}: must contain at least one span"));
            }
            for (i, span) in spans.iter().enumerate() {
                check_span(&span.text, format!("{path}[{i}].text"), errors);
            }
        }
    }
}

fn check_plain_text(text: &str, path: &str, errors: &mut Vec<String>) {
    if text.is_empty() {
        errors.push(format!("{path}: must not be empty"));
    }
    match word_xml_regex() {
        Ok(regex) => {
            if regex.find(text).ok().flatten().is_some() {
                errors.push(format!("{path}: raw Word XML is not allowed in text"));
            }
        }
        Err(err) => errors.push(format!("{path}: cannot compile Word XML regex: {err}")),
    }
}

fn check_question_item(item: &QuestionItem, path: &str, errors: &mut Vec<String>) {
    check_stable_id(&item.stable_id, path, errors);
    if item.question.is_empty() {
        errors.push(format!("{path}.question: must not be empty"));
    }
    for (name, value) in [
        ("answer", &item.answer),
        ("explanation", &item.explanation),
        ("audio_ref", &item.audio_ref),
    ] {
        if let Some(text) = value {
            if text.is_empty() {
                errors.push(format!("{path}.{name}: must not be empty"));
            }
        }
    }
}

fn check_table(table: &Table, path: &str, errors: &mut Vec<String>) {
    if let Some(header) = &table.header {
        if header.is_empty() {
            errors.push(format!("{path}.header: must contain at least one cell"));
        }
    }
    if table.rows.is_empty() {
        errors.push(format!("{path}.rows: must contain at least one row"));
    }
    for (i, row) in table.rows.iter().enumerate() {
        if row.is_empty() {
            errors.push(format!("{path}.rows[{i}]: must contain at least one cell"));
        }
    }
}

/// Validates a contract value against the v1 schema rules.
///
/// Returns the typed contract on success, otherwise the list of `path: message` problems.
pub fn validate_contract(value: &Value) -> Result<LessonContractV1, Vec<String>> {
    let mut errors = Vec::new();
    find_null(value, "", &mut errors);

    let deserializer = value.clone();
    let typed: Result<LessonContractV1, _> = serde_path_to_error::deserialize(deserializer)
        .map_err(|err| {
            let path = err.path().to_string();
            let message = err.into_inner().to_string();
            if path.is_empty() || path == "." {
                message
            } else {
                format!("{path}: {message}")
            }
        });
    let typed = match typed {
        Ok(contract) => contract,
        Err(message) => {
            errors.push(message);
            return Err(errors);
        }
    };

    // --- root scalars -----------------------------------------------------------------
    if typed.schema_version != SCHEMA_VERSION {
        errors.push(format!(
            "schema_version: must be '{SCHEMA_VERSION}', not '{}'",
            typed.schema_version
        ));
    }
    if typed.brand != BRAND {
        errors.push(format!("brand: must be '{BRAND}', not '{}'", typed.brand));
    }
    if !(1..=21).contains(&typed.booklet_no) {
        errors.push(format!("booklet_no: {} is outside 1..21", typed.booklet_no));
    }
    if !(1..=8).contains(&typed.lesson_no) {
        errors.push(format!("lesson_no: {} is outside 1..8", typed.lesson_no));
    }
    if typed.title_jp.is_empty() {
        errors.push("title_jp: must not be empty".to_string());
    }
    if typed.title_vn.is_empty() {
        errors.push("title_vn: must not be empty".to_string());
    }
    check_stable_id(&typed.stable_id, "", &mut errors);

    if typed.can_do_goals.is_empty() {
        errors.push("can_do_goals: must contain at least one goal".to_string());
    }
    for (i, goal) in typed.can_do_goals.iter().enumerate() {
        if goal.is_empty() {
            errors.push(format!("can_do_goals[{i}]: must not be empty"));
        }
    }
    if let Some(structured) = &typed.can_do_structured {
        for (i, item) in structured.iter().enumerate() {
            if item.action.is_empty() {
                errors.push(format!("can_do_structured[{i}].action: must not be empty"));
            }
        }
    }
    if let Some(notes) = &typed.expression_notes {
        for (i, note) in notes.iter().enumerate() {
            check_rich_text(note, &format!("expression_notes[{i}]"), &mut errors);
        }
    }
    if let Some(words) = &typed.kanji_words {
        for (i, word) in words.iter().enumerate() {
            if word.len() != 3 {
                errors.push(format!(
                    "kanji_words[{i}]: must hold exactly 3 strings (word_ruby, reading, meaning)"
                ));
            }
        }
    }
    if let Some(writing) = &typed.writing {
        check_stable_id(&writing.stable_id, "writing", &mut errors);
        if writing.prompt.is_empty() {
            errors.push("writing.prompt: must not be empty".to_string());
        }
    }
    if let Some(culture) = &typed.culture_note {
        check_stable_id(&culture.stable_id, "culture_note", &mut errors);
        if culture.blocks.is_empty() {
            errors.push("culture_note.blocks: must contain at least one block".to_string());
        }
        for (i, block) in culture.blocks.iter().enumerate() {
            let at = format!("culture_note.blocks[{i}]");
            match block {
                CultureBlock::Paragraph(paragraph) => {
                    check_rich_text(&paragraph.text, &format!("{at}.text"), &mut errors);
                }
                CultureBlock::Table(table) => {
                    check_table(&table.table, &format!("{at}.table"), &mut errors)
                }
                CultureBlock::Illustration(illustration) => {
                    if illustration.code.is_empty() {
                        errors.push(format!("{at}.code: must not be empty"));
                    }
                }
            }
        }
    }

    // --- collections ------------------------------------------------------------------
    if typed.characters.is_empty() {
        errors.push("characters: must contain at least one character".to_string());
    }
    if typed.dialogues.is_empty() {
        errors.push("dialogues: must contain at least one dialogue".to_string());
    }
    for (i, dialogue) in typed.dialogues.iter().enumerate() {
        check_stable_id(&dialogue.stable_id, &format!("dialogues[{i}]"), &mut errors);
        if dialogue.lines.is_empty() {
            errors.push(format!(
                "dialogues[{i}].lines: must contain at least one line"
            ));
        }
    }
    if typed.vocabulary.is_empty() {
        errors.push("vocabulary: must contain at least one word".to_string());
    }
    for (i, word) in typed.vocabulary.iter().enumerate() {
        check_stable_id(&word.stable_id, &format!("vocabulary[{i}]"), &mut errors);
    }
    if typed.grammar_points.is_empty() {
        errors.push("grammar_points: must contain at least one point".to_string());
    }
    if typed.grammar_points.len() > 4 {
        errors.push(format!(
            "grammar_points: {} points exceed the maximum of 4",
            typed.grammar_points.len()
        ));
    }
    for (i, point) in typed.grammar_points.iter().enumerate() {
        let at = format!("grammar_points[{i}]");
        check_stable_id(&point.stable_id, &at, &mut errors);
        if point.examples.is_empty() {
            errors.push(format!("{at}.examples: must contain at least one example"));
        }
        if let Some(notes) = &point.notes {
            for (j, note) in notes.iter().enumerate() {
                check_rich_text(note, &format!("{at}.notes[{j}]"), &mut errors);
            }
        }
        match &point.register {
            Some(label) => {
                if !N3_ALLOWED_REGISTERS.contains(&label.as_str()) {
                    errors.push(format!(
                        "{at}.register: '{label}' is not one of {}",
                        N3_ALLOWED_REGISTERS.join(", ")
                    ));
                }
            }
            None if typed.jlpt_level == JlptLevel::N3 => {
                errors.push(format!("{at}.register: required for N3 lessons"));
            }
            None => {}
        }
    }
    if let Some(refs) = &typed.kb_refs {
        let mut seen: Vec<(String, String)> = Vec::new();
        for (i, item) in refs.iter().enumerate() {
            let at = format!("kb_refs[{i}]");
            if !matches!(item.slot_type.as_str(), "kanji" | "vocab" | "grammar") {
                errors.push(format!(
                    "{at}.slot_type: '{}' must be kanji, vocab or grammar",
                    item.slot_type
                ));
            }
            if item.kb_id.trim().is_empty() {
                errors.push(format!("{at}.kb_id: must not be empty"));
            }
            let key = (item.slot_type.clone(), item.kb_id.clone());
            if seen.contains(&key) {
                errors.push(format!(
                    "{at}: duplicate kb_ref {}:{}",
                    item.slot_type, item.kb_id
                ));
            } else {
                seen.push(key);
            }
        }
    }
    if let Some(n3) = &typed.n3 {
        if let Some(context) = &n3.context_text {
            for (i, text) in context.iter().enumerate() {
                check_rich_text(text, &format!("n3.context_text[{i}]"), &mut errors);
            }
        }
        if let Some(pairs) = &n3.onomatopoeia {
            for (i, pair) in pairs.iter().enumerate() {
                if pair.len() != 2 {
                    errors.push(format!(
                        "n3.onomatopoeia[{i}]: must hold exactly 2 strings (word, meaning)"
                    ));
                }
                for (j, text) in pair.iter().enumerate() {
                    check_plain_text(text, &format!("n3.onomatopoeia[{i}][{j}]"), &mut errors);
                }
            }
        }
        if let Some(rows) = &n3.contrast_rows {
            for (i, row) in rows.iter().enumerate() {
                for (name, text) in [
                    ("pattern_pair", &row.pattern_pair),
                    ("correct_example", &row.correct_example),
                    ("wrong_example", &row.wrong_example),
                    ("explanation", &row.explanation),
                ] {
                    check_plain_text(text, &format!("n3.contrast_rows[{i}].{name}"), &mut errors);
                }
            }
        }
        for (name, items) in [
            ("star_drills", n3.star_drills.as_deref().unwrap_or(&[])),
            (
                "passage_drills",
                n3.passage_drills.as_deref().unwrap_or(&[]),
            ),
            (
                "reading_strategy",
                n3.reading_strategy.as_deref().unwrap_or(&[]),
            ),
            (
                "discussion_prompts",
                n3.discussion_prompts.as_deref().unwrap_or(&[]),
            ),
        ] {
            for (i, text) in items.iter().enumerate() {
                check_plain_text(text, &format!("n3.{name}[{i}]"), &mut errors);
            }
        }
        if let Some(pairs) = &n3.homophones {
            for (i, pair) in pairs.iter().enumerate() {
                if pair.len() != 3 {
                    errors.push(format!(
                        "n3.homophones[{i}]: must hold exactly 3 strings (word_ruby, reading, meaning)"
                    ));
                }
                for (j, text) in pair.iter().enumerate() {
                    check_plain_text(text, &format!("n3.homophones[{i}][{j}]"), &mut errors);
                }
            }
        }
        if let Some(prompt) = &n3.info_search_prompt {
            check_plain_text(prompt, "n3.info_search_prompt", &mut errors);
        }
    }
    for (i, kanji) in typed.kanji.iter().enumerate() {
        let at = format!("kanji[{i}]");
        check_stable_id(&kanji.stable_id, &at, &mut errors);
        if kanji.char.chars().count() != 1 {
            errors.push(format!("{at}.char: must be exactly one character"));
        }
        for (j, compound) in kanji.compounds.iter().enumerate() {
            if compound.len() != 3 {
                errors.push(format!("{at}.compounds[{j}]: must hold exactly 3 strings"));
            }
        }
    }
    check_stable_id(&typed.reading.stable_id, "reading", &mut errors);
    if typed.reading.questions.is_empty() {
        errors.push("reading.questions: must contain at least one question".to_string());
    }
    if let Some(items) = &typed.reading.question_items {
        for (j, item) in items.iter().enumerate() {
            check_question_item(item, &format!("reading.question_items[{j}]"), &mut errors);
        }
    }
    if typed.exercises.is_empty() {
        errors.push("exercises: must contain at least one exercise".to_string());
    }
    for (i, exercise) in typed.exercises.iter().enumerate() {
        let at = format!("exercises[{i}]");
        check_stable_id(&exercise.stable_id, &at, &mut errors);
        if !(1..=3).contains(&exercise.level) {
            errors.push(format!("{at}.level: {} is not 1, 2 or 3", exercise.level));
        }
        if let Some(section) = exercise.section {
            if !(1..=9).contains(&section) {
                errors.push(format!("{at}.section: {section} is outside 1..9"));
            }
        }
        if let Some(passage) = &exercise.passage {
            if passage.text_ruby.is_empty() {
                errors.push(format!("{at}.passage.text_ruby: must not be empty"));
            }
        }
        if let Some(table) = &exercise.table {
            check_table(table, &format!("{at}.table"), &mut errors);
        }
        if let Some(items) = &exercise.items {
            for (j, item) in items.iter().enumerate() {
                check_question_item(item, &format!("{at}.items[{j}]"), &mut errors);
            }
        }
    }
    if typed.audio_manifest.engine != AUDIO_ENGINE {
        return {
            errors.push(format!(
                "audio_manifest.engine must be '{AUDIO_ENGINE}', not '{}'",
                typed.audio_manifest.engine
            ));
            Err(errors)
        };
    }
    if typed.audio_manifest.tracks.is_empty() {
        errors.push("audio_manifest.tracks: must contain at least one track".to_string());
    }
    if typed.illustration_cues.is_empty() {
        errors.push("illustration_cues: must contain at least one cue".to_string());
    }
    for (i, cue) in typed.illustration_cues.iter().enumerate() {
        let at = format!("illustration_cues[{i}]");
        check_stable_id(&cue.stable_id, &at, &mut errors);
        if cue.language != "ja" {
            errors.push(format!(
                "{at}.language: must be 'ja', not '{}'",
                cue.language
            ));
        }
        if let Some(alt_text) = &cue.alt_text {
            if alt_text.is_empty() {
                errors.push(format!("{at}.alt_text: must not be empty"));
            }
        }
    }
    if errors.is_empty() {
        Ok(typed)
    } else {
        Err(errors)
    }
}

/// True when `value` is a valid v1 contract.
pub fn is_valid_contract(value: &Value) -> bool {
    validate_contract(value).is_ok()
}

// ---------------------------------------------------------------------------------------
// Ecosystem exporters
// ---------------------------------------------------------------------------------------

fn write_pretty_json(value: &Value, out_path: &Path) -> Result<PathBuf, String> {
    if let Some(parent) = out_path.parent() {
        fs::create_dir_all(parent)
            .map_err(|err| format!("cannot create {}: {err}", parent.display()))?;
    }
    let mut text = serde_json::to_string_pretty(value).map_err(|err| err.to_string())?;
    text.push('\n');
    fs::write(out_path, text)
        .map_err(|err| format!("cannot write {}: {err}", out_path.display()))?;
    Ok(out_path.to_path_buf())
}

fn validate_or_message(value: &Value) -> Result<LessonContractV1, String> {
    validate_contract(value).map_err(|errors| errors.join("\n"))
}

/// Writes the canonical `lesson_contract.json` (validated, 2-space indent, trailing newline).
pub fn export_lesson_contract(contract: &Value, out_path: &Path) -> Result<PathBuf, String> {
    validate_or_message(contract)?;
    write_pretty_json(contract, out_path)
}

/// Adds a defaulted key at the end of an object, mirroring `{**item, "key": item.get("key", "")}`.
fn with_default_key(item: &Value, key: &str, default: &str) -> Value {
    match item {
        Value::Object(map) => {
            let mut out = map.clone();
            if !out.contains_key(key) {
                out.insert(key.to_string(), Value::String(default.to_string()));
            }
            Value::Object(out)
        }
        other => other.clone(),
    }
}

/// Builds the `studio_manifest.json` payload for `IZUMI_STUDIO_RUST` / `textts`.
pub fn studio_manifest(contract: &Value, profile: &SeriesProfile) -> Result<Value, String> {
    let typed = validate_or_message(contract)?;
    let mut manifest = Map::new();
    manifest.insert(
        "schema_version".to_string(),
        Value::String(typed.schema_version),
    );
    manifest.insert(
        "consumer".to_string(),
        Value::String(STUDIO_CONSUMER.to_string()),
    );
    manifest.insert("brand".to_string(), Value::String(typed.brand));
    manifest.insert("booklet_no".to_string(), Value::from(typed.booklet_no));
    manifest.insert("lesson_no".to_string(), Value::from(typed.lesson_no));
    manifest.insert(
        "jlpt_level".to_string(),
        Value::String(typed.jlpt_level.as_str().to_string()),
    );
    manifest.insert("title_jp".to_string(), Value::String(typed.title_jp));
    manifest.insert("title_vn".to_string(), Value::String(typed.title_vn));
    manifest.insert(
        "audio_engine".to_string(),
        Value::String(AUDIO_ENGINE.to_string()),
    );
    manifest.insert(
        "studio_hosts".to_string(),
        Value::Array(
            profile
                .studio_hosts
                .iter()
                .cloned()
                .map(Value::String)
                .collect(),
        ),
    );
    manifest.insert(
        "art_direction".to_string(),
        Value::String(profile.art_direction.clone()),
    );

    let tracks: Vec<Value> = contract
        .get("audio_manifest")
        .and_then(|value| value.get("tracks"))
        .and_then(Value::as_array)
        .map(|items| {
            items
                .iter()
                .map(|item| with_default_key(item, "title", ""))
                .collect()
        })
        .unwrap_or_default();
    manifest.insert("tracks".to_string(), Value::Array(tracks));

    let cues: Vec<Value> = contract
        .get("illustration_cues")
        .and_then(Value::as_array)
        .map(|items| {
            items
                .iter()
                .map(|item| with_default_key(item, "ratio", ""))
                .collect()
        })
        .unwrap_or_default();
    manifest.insert("illustration_cues".to_string(), Value::Array(cues));
    manifest.insert(
        "dialogues".to_string(),
        contract
            .get("dialogues")
            .cloned()
            .unwrap_or_else(|| Value::Array(Vec::new())),
    );
    Ok(Value::Object(manifest))
}

/// Builds the `qbank_chapter_scope.json` payload for `demix` / QBank.
pub fn qbank_chapter_scope(contract: &Value, profile: &SeriesProfile) -> Result<Value, String> {
    let typed = validate_or_message(contract)?;
    let level = typed.jlpt_level;
    let booklet = u16::try_from(typed.booklet_no).unwrap_or(u16::MAX);
    let mut scope = Map::new();
    scope.insert(
        "schema_version".to_string(),
        Value::String(typed.schema_version),
    );
    scope.insert(
        "consumer".to_string(),
        Value::String(QBANK_CONSUMER.to_string()),
    );
    scope.insert("textbook_name".to_string(), Value::String(typed.brand));
    scope.insert(
        "course_code".to_string(),
        Value::String(profile.course_code(level, booklet)),
    );
    scope.insert("booklet_no".to_string(), Value::from(typed.booklet_no));
    scope.insert("lesson_no".to_string(), Value::from(typed.lesson_no));
    scope.insert(
        "jlpt_level".to_string(),
        Value::String(level.as_str().to_string()),
    );
    scope.insert(
        "can_do_goals".to_string(),
        Value::Array(typed.can_do_goals.into_iter().map(Value::String).collect()),
    );
    scope.insert(
        "vocab_items".to_string(),
        Value::Array(
            typed
                .qbank_scope
                .vocab_items
                .into_iter()
                .map(Value::String)
                .collect(),
        ),
    );
    scope.insert(
        "grammar_points".to_string(),
        Value::Array(
            typed
                .qbank_scope
                .grammar_points
                .into_iter()
                .map(Value::String)
                .collect(),
        ),
    );
    scope.insert(
        "kanji_list".to_string(),
        Value::Array(
            typed
                .qbank_scope
                .kanji_list
                .into_iter()
                .map(Value::String)
                .collect(),
        ),
    );
    scope.insert(
        "audio_engine".to_string(),
        Value::String(AUDIO_ENGINE.to_string()),
    );
    Ok(Value::Object(scope))
}

/// Writes the `studio_manifest.json` for `IZUMI_STUDIO_RUST`.
pub fn export_studio_manifest(
    contract: &Value,
    profile: &SeriesProfile,
    out_path: &Path,
) -> Result<PathBuf, String> {
    let manifest = studio_manifest(contract, profile)?;
    write_pretty_json(&manifest, out_path)
}

/// Writes the `qbank_chapter_scope.json` for `demix` / QBank.
pub fn export_qbank_chapter_scope(
    contract: &Value,
    profile: &SeriesProfile,
    out_path: &Path,
) -> Result<PathBuf, String> {
    let scope = qbank_chapter_scope(contract, profile)?;
    write_pretty_json(&scope, out_path)
}

/// Loads a lesson contract from a `.json` export. `.py` lesson sources stay with the Python
/// pipeline (`python -m izumi_book export-contract`); the Rust core never executes Python.
pub fn load_contract_file(path: &Path) -> Result<Value, String> {
    let is_json = path
        .extension()
        .and_then(|ext| ext.to_str())
        .is_some_and(|ext| ext.eq_ignore_ascii_case("json"));
    if !is_json {
        return Err(format!(
            "Unsupported lesson source: {} (export it to .json first; only .json contracts are read by the Rust core)",
            path.display()
        ));
    }
    let text =
        fs::read_to_string(path).map_err(|err| format!("cannot read {}: {err}", path.display()))?;
    serde_json::from_str(&text).map_err(|err| format!("{}: invalid JSON: {err}", path.display()))
}

/// Reads a JSON file into a value (used by `bake` and `preflight`).
pub fn read_json_file(path: &Path) -> Result<Value, String> {
    let text =
        fs::read_to_string(path).map_err(|err| format!("cannot read {}: {err}", path.display()))?;
    serde_json::from_str(&text).map_err(|err| format!("{}: invalid JSON: {err}", path.display()))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::series::SeriesId;
    use serde_json::json;
    use std::path::PathBuf;

    fn sample_contract() -> Value {
        let path = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("../../examples/sample_publication/lesson_01.json");
        read_json_file(&path).expect("sample lesson_01.json must load")
    }

    #[test]
    fn sample_contract_is_valid() {
        let contract = sample_contract();
        let typed = validate_contract(&contract).expect("sample must validate");
        assert_eq!(typed.jlpt_level, JlptLevel::N5);
        assert_eq!(typed.lesson_no, 1);
        assert_eq!(typed.audio_manifest.engine, "aivis");
    }

    #[test]
    fn extended_v1_contract_is_valid() {
        let mut contract = sample_contract();
        let obj = contract.as_object_mut().expect("object");
        obj.insert("stable_id".into(), json!("B01_L01"));
        obj.insert(
            "can_do_structured".into(),
            json!([{"skill_type": "interaction", "action": "hỏi và trả lời", "condition": "khi đối phương nói chậm"}]),
        );
        obj.insert(
            "expression_notes".into(),
            json!([[{"text": "Chú giải phụ.", "tone": "muted"}]]),
        );
        obj.insert(
            "kanji_intro".into(),
            json!("Năm chữ dùng để viết tên và trường."),
        );
        obj.insert(
            "kanji_words".into(),
            json!([["日本{にほん}", "にほん", "Nhật Bản"]]),
        );
        obj.insert(
            "writing".into(),
            json!({"stable_id": "B01_L01_WRT01", "prompt": "Viết ba câu về lớp của bạn.", "lines": 3}),
        );
        obj.insert(
            "culture_note".into(),
            json!({"stable_id": "B01_L01_CUL01", "title": "おじぎ", "blocks": [
                {"type": "paragraph", "text": "Người Nhật cúi chào khi gặp nhau."},
                {"type": "table", "table": {"header": ["Góc", "Khi nào"], "rows": [["15°", "gặp người quen"]]}},
                {"type": "illustration", "code": "1-03"}
            ]}),
        );
        validate_contract(&contract).expect("extended contract must validate");
    }

    #[test]
    fn unknown_fields_are_rejected() {
        let mut contract = sample_contract();
        contract
            .as_object_mut()
            .expect("object")
            .insert("invented_field".into(), json!("x"));
        let errors = validate_contract(&contract).expect_err("must fail");
        assert!(
            errors.iter().any(|e| e.contains("invented_field")),
            "{errors:?}"
        );

        let mut nested = sample_contract();
        nested["exercises"][0]["items"][0]["colour"] = json!("C8102E");
        let errors = validate_contract(&nested).expect_err("must fail");
        assert!(errors.iter().any(|e| e.contains("colour")), "{errors:?}");
    }

    #[test]
    fn audio_engine_must_be_aivis() {
        let mut contract = sample_contract();
        contract["audio_manifest"]["engine"] = json!("voicevox");
        let errors = validate_contract(&contract).expect_err("must fail");
        assert!(errors.iter().any(|e| e.contains("aivis")), "{errors:?}");
    }

    #[test]
    fn schema_rules_are_checked() {
        let mut contract = sample_contract();
        contract["title_jp"] = json!("");
        contract["voice_profile"] = json!("x");
        let errors = validate_contract(&contract).expect_err("must fail");
        assert!(errors
            .iter()
            .any(|e| e.contains("invented") || e.contains("unknown field")));
        // `voice_profile` at the root is an unknown field; put it back into characters.
        let mut contract = sample_contract();
        contract["characters"][0]["voice_profile"] = json!("ok");
        contract["title_jp"] = json!("");
        let errors = validate_contract(&contract).expect_err("must fail");
        assert!(errors.iter().any(|e| e.contains("title_jp")), "{errors:?}");

        let mut contract = sample_contract();
        contract["expression_notes"] = json!([[{"text": "<w:r><w:t>x</w:t></w:r>"}]]);
        let errors = validate_contract(&contract).expect_err("must fail");
        assert!(errors.iter().any(|e| e.contains("Word XML")), "{errors:?}");

        let mut contract = sample_contract();
        contract["expression_notes"] = json!([[{"text": "x", "color": "C8102E"}]]);
        assert!(validate_contract(&contract).is_err());

        let mut contract = sample_contract();
        contract["vocabulary"][0]["stable_id"] = json!("b01_l01");
        let errors = validate_contract(&contract).expect_err("must fail");
        assert!(errors.iter().any(|e| e.contains("stable_id")), "{errors:?}");
    }

    #[test]
    fn null_is_rejected_everywhere() {
        let mut contract = sample_contract();
        contract["illustration_cues"][0]["alt_text"] = Value::Null;
        let errors = validate_contract(&contract).expect_err("must fail");
        assert!(errors.iter().any(|e| e.contains("null")), "{errors:?}");
    }

    #[test]
    fn exporters_match_contracts_py() {
        let contract = sample_contract();
        let profile = SeriesProfile::izumi_jlpt21();
        let studio = studio_manifest(&contract, &profile).expect("manifest");
        let keys: Vec<&str> = studio
            .as_object()
            .expect("object")
            .keys()
            .map(String::as_str)
            .collect();
        assert_eq!(
            keys,
            vec![
                "schema_version",
                "consumer",
                "brand",
                "booklet_no",
                "lesson_no",
                "jlpt_level",
                "title_jp",
                "title_vn",
                "audio_engine",
                "studio_hosts",
                "art_direction",
                "tracks",
                "illustration_cues",
                "dialogues",
            ]
        );
        assert_eq!(studio["audio_engine"], "aivis");
        assert_eq!(
            studio["studio_hosts"],
            json!(["Izumi", "Hana", "Fumi", "Nagi"])
        );
        assert_eq!(studio["art_direction"], "Lemo-Opuscar");
        assert_eq!(
            studio["tracks"][0]["title"],
            "Hội thoại: Gặp gỡ tại sảnh trường"
        );

        let scope = qbank_chapter_scope(&contract, &profile).expect("scope");
        assert_eq!(scope["textbook_name"], "IZUMI BOOK");
        assert_eq!(scope["course_code"], "IZUMI_N5_B01");
        assert_eq!(scope["consumer"], "demix_qbank");
        let keys: Vec<&str> = scope
            .as_object()
            .expect("object")
            .keys()
            .map(String::as_str)
            .collect();
        assert_eq!(
            keys,
            vec![
                "schema_version",
                "consumer",
                "textbook_name",
                "course_code",
                "booklet_no",
                "lesson_no",
                "jlpt_level",
                "can_do_goals",
                "vocab_items",
                "grammar_points",
                "kanji_list",
                "audio_engine",
            ]
        );
    }

    #[test]
    fn studio_manifest_defaults_missing_ratio_and_title() {
        let mut contract = sample_contract();
        contract["illustration_cues"][0]
            .as_object_mut()
            .expect("object")
            .remove("ratio");
        contract["audio_manifest"]["tracks"][0]
            .as_object_mut()
            .expect("object")
            .remove("title");
        let before = contract.clone();
        let studio = studio_manifest(&contract, &SeriesProfile::izumi_jlpt21()).expect("manifest");
        assert_eq!(studio["illustration_cues"][0]["ratio"], "");
        assert_eq!(studio["tracks"][0]["title"], "");
        assert_eq!(contract, before, "the contract must not be modified");
    }

    #[test]
    fn a_custom_series_prefixes_the_course_code() {
        let contract = sample_contract();
        let mut travel = SeriesProfile::izumi_jlpt21();
        travel.id = SeriesId::Custom("IZUMI_TRAVEL".to_string());
        travel.series_code = "IZUMI_TRAVEL".to_string();
        let scope = qbank_chapter_scope(&contract, &travel).expect("scope");
        assert_eq!(scope["course_code"], "IZUMI_TRAVEL_N5_B01");
    }

    #[test]
    fn n3_extension_is_optional_and_validated() {
        let mut contract = sample_contract();
        contract["jlpt_level"] = json!("N3");
        contract["booklet_no"] = json!(13);
        contract["grammar_points"][0]["register"] = json!("【硬い表現】");
        contract["grammar_points"][1]["register"] = json!("【書き・話し両方】");
        contract["kb_refs"] = json!([
            {"slot_type": "kanji", "kb_id": "KNJ-0398"},
            {"slot_type": "grammar", "kb_id": "GRM-0002"}
        ]);
        contract["n3"] = json!({
            "context_text": ["【お知{し}らせ】本文{ほんぶん}です。"],
            "onomatopoeia": [["うっかり", "lỡ quên"]],
            "contrast_rows": [{
                "pattern_pair": "A / B",
                "correct_example": "A です。",
                "wrong_example": "B です。",
                "explanation": "Giải thích."
            }],
            "star_drills": ["1. 問題{もんだい}です。"],
            "passage_drills": ["文{ぶん}です。"],
            "homophones": [["校正{こうせい}", "こうせい", "hiệu đính"]],
            "reading_strategy": ["Chú ý trợ từ."],
            "info_search_prompt": "Tìm thông tin.",
            "discussion_prompts": ["Bạn nghĩ sao?"]
        });
        validate_contract(&contract).expect("N3 extension must validate");

        // N5 sample (no register / kb_refs / n3) still validates: optional fields.
        let n5 = sample_contract();
        assert_eq!(n5["jlpt_level"], "N5");
        validate_contract(&n5).expect("N5 contract");

        // register is required for N3 lessons
        let mut missing = contract.clone();
        missing["grammar_points"][0]
            .as_object_mut()
            .expect("grammar point")
            .remove("register");
        let errors = validate_contract(&missing).expect_err("missing register");
        assert!(
            errors
                .iter()
                .any(|e| e.contains("register: required for N3")),
            "{errors:?}"
        );

        // invalid register label
        let mut bad_label = contract.clone();
        bad_label["grammar_points"][0]["register"] = json!("【Sai】");
        let errors = validate_contract(&bad_label).expect_err("invalid register");
        assert!(
            errors.iter().any(|e| e.contains("is not one of")),
            "{errors:?}"
        );

        // duplicate kb_refs
        let mut dup = contract.clone();
        dup["kb_refs"] = json!([
            {"slot_type": "kanji", "kb_id": "KNJ-0398"},
            {"slot_type": "kanji", "kb_id": "KNJ-0398"}
        ]);
        let errors = validate_contract(&dup).expect_err("duplicate kb_refs");
        assert!(
            errors.iter().any(|e| e.contains("duplicate kb_ref")),
            "{errors:?}"
        );

        // malformed n3 payloads are refused
        let mut bad_pairs = contract.clone();
        bad_pairs["n3"]["onomatopoeia"] = json!([["only-one"]]);
        assert!(validate_contract(&bad_pairs).is_err());
        let mut word_xml = contract.clone();
        word_xml["n3"]["star_drills"] = json!(["<w:r>x</w:r>"]);
        let errors = validate_contract(&word_xml).expect_err("word xml in n3");
        assert!(errors.iter().any(|e| e.contains("Word XML")), "{errors:?}");
    }
}
