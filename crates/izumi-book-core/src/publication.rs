//! `book_publication.yaml`: build every edition (student/teacher, print/screen, data) from one
//! baked book. Port of `src/izumi_book/publication.py` for the parsing and validation rules:
//! duplicate keys are refused, target names differing only in case are refused (Windows keeps
//! one folder), a student edition may never show answers or teacher notes, and a print target
//! requires a valid `print_spec.yaml`.
//!
//! Rendering a DOCX stays with the Python pipeline (PR-4 brings `render_ir.py`); this module
//! owns the YAML laws and the pure JSON projections (`project`, `qbank_questions`).

use crate::bake::write_pretty_json_file;
use crate::contract::{export_qbank_chapter_scope, export_studio_manifest};
use crate::preflight::check_print_spec;
use crate::series::{SeriesProfile, IZUMI_BOOK_TITLE};
use fancy_regex::Regex;
use indexmap::IndexMap;
use serde::de::{self, Deserializer, MapAccess, SeqAccess, Visitor};
use serde::Deserialize;
use serde_json::{Map, Number, Value};
use std::fmt;
use std::fs;
use std::path::{Path, PathBuf};

pub const FORMATS: [&str; 3] = ["docx", "qbank_json", "studio_manifest"];
pub const AUDIENCES: [&str; 2] = ["student", "teacher"];
pub const MEDIUMS: [&str; 2] = ["print", "screen"];
pub const FURIGANA_MODES: [&str; 2] = ["full", "progressive"];

/// `book_publication.yaml` cannot be used; the message lists every problem found.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PublicationError {
    pub message: String,
}

impl PublicationError {
    pub fn new(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
        }
    }
}

impl fmt::Display for PublicationError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for PublicationError {}

/// One edition to build.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Target {
    pub name: String,
    pub format: String,
    pub audience: Option<String>,
    pub medium: Option<String>,
    pub show_answers: bool,
    pub show_teacher_notes: bool,
    pub furigana_mode: String,
    pub include_explanations: bool,
}

/// The parsed `book_publication.yaml`.
#[derive(Debug, Clone)]
pub struct Publication {
    pub book_id: String,
    pub edition: String,
    pub title: String,
    pub print_spec: Option<Value>,
    pub targets: IndexMap<String, Target>,
}

// ---------------------------------------------------------------------------------------
// Strict YAML reading (duplicate keys refused, mapping order kept)
// ---------------------------------------------------------------------------------------

/// A YAML value parsed into `serde_json::Value`, refusing a key given twice in one mapping.
///
/// `yaml_serde` implements the YAML 1.2 core schema: unquoted `yes`/`no`/`on`/`off` are
/// strings here, while PyYAML (YAML 1.1) reads them as booleans. The publication files use
/// `true`/`false`, so both sides agree; a YAML 1.1 boolean shortcut is refused as "must be
/// true or false" instead of being silently accepted.
struct StrictYaml(Value);

impl<'de> de::Deserialize<'de> for StrictYaml {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        struct StrictVisitor;

        impl<'de> Visitor<'de> for StrictVisitor {
            type Value = StrictYaml;

            fn expecting(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
                formatter.write_str("a YAML value")
            }

            fn visit_bool<E: de::Error>(self, value: bool) -> Result<StrictYaml, E> {
                Ok(StrictYaml(Value::Bool(value)))
            }

            fn visit_i64<E: de::Error>(self, value: i64) -> Result<StrictYaml, E> {
                Ok(StrictYaml(Value::Number(value.into())))
            }

            fn visit_u64<E: de::Error>(self, value: u64) -> Result<StrictYaml, E> {
                Ok(StrictYaml(Value::Number(value.into())))
            }

            fn visit_f64<E: de::Error>(self, value: f64) -> Result<StrictYaml, E> {
                Ok(StrictYaml(
                    Number::from_f64(value)
                        .map(Value::Number)
                        .unwrap_or(Value::Null),
                ))
            }

            fn visit_str<E: de::Error>(self, value: &str) -> Result<StrictYaml, E> {
                Ok(StrictYaml(Value::String(value.to_string())))
            }

            fn visit_string<E: de::Error>(self, value: String) -> Result<StrictYaml, E> {
                Ok(StrictYaml(Value::String(value)))
            }

            fn visit_unit<E: de::Error>(self) -> Result<StrictYaml, E> {
                Ok(StrictYaml(Value::Null))
            }

            fn visit_none<E: de::Error>(self) -> Result<StrictYaml, E> {
                Ok(StrictYaml(Value::Null))
            }

            fn visit_some<D2: Deserializer<'de>>(
                self,
                deserializer: D2,
            ) -> Result<StrictYaml, D2::Error> {
                StrictYaml::deserialize(deserializer)
            }

            fn visit_seq<A: SeqAccess<'de>>(self, mut seq: A) -> Result<StrictYaml, A::Error> {
                let mut out = Vec::new();
                while let Some(item) = seq.next_element::<StrictYaml>()? {
                    out.push(item.0);
                }
                Ok(StrictYaml(Value::Array(out)))
            }

            fn visit_map<A: MapAccess<'de>>(self, mut map: A) -> Result<StrictYaml, A::Error> {
                let mut out = Map::new();
                while let Some(key) = map.next_key::<StrictKey>()? {
                    let value: StrictYaml = map.next_value()?;
                    if out.contains_key(&key.0) {
                        return Err(de::Error::custom(format!(
                            "{} is given twice",
                            python_repr(&key.0)
                        )));
                    }
                    out.insert(key.0, value.0);
                }
                Ok(StrictYaml(Value::Object(out)))
            }
        }

        deserializer.deserialize_any(StrictVisitor)
    }
}

/// A YAML mapping key; scalar keys are converted the way Python's `str(key)` would.
struct StrictKey(String);

impl<'de> de::Deserialize<'de> for StrictKey {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        struct KeyVisitor;

        impl<'de> Visitor<'de> for KeyVisitor {
            type Value = StrictKey;

            fn expecting(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
                formatter.write_str("a mapping key")
            }

            fn visit_str<E: de::Error>(self, value: &str) -> Result<StrictKey, E> {
                Ok(StrictKey(value.to_string()))
            }

            fn visit_i64<E: de::Error>(self, value: i64) -> Result<StrictKey, E> {
                Ok(StrictKey(value.to_string()))
            }

            fn visit_u64<E: de::Error>(self, value: u64) -> Result<StrictKey, E> {
                Ok(StrictKey(value.to_string()))
            }

            fn visit_bool<E: de::Error>(self, value: bool) -> Result<StrictKey, E> {
                Ok(StrictKey(if value { "True" } else { "False" }.to_string()))
            }
        }

        deserializer.deserialize_any(KeyVisitor)
    }
}

fn python_repr(text: &str) -> String {
    format!("'{}'", text.replace('\\', "\\\\").replace('\'', "\\'"))
}

/// Parses one YAML document as a mapping of settings (duplicate keys are refused).
pub fn parse_yaml_mapping(text: &str) -> Result<Value, PublicationError> {
    let value: StrictYaml = yaml_serde::from_str(text)
        .map_err(|err| PublicationError::new(format!("invalid YAML: {err}")))?;
    if !value.0.is_object() {
        return Err(PublicationError::new(
            "the document must be a mapping of settings".to_string(),
        ));
    }
    Ok(value.0)
}

/// Reads one YAML file as a mapping; every read/parse problem is a [`PublicationError`].
pub fn read_yaml_mapping(path: &Path) -> Result<Value, PublicationError> {
    let text = fs::read_to_string(path)
        .map_err(|err| PublicationError::new(format!("cannot read {}: {err}", path.display())))?;
    parse_yaml_mapping(&text).map_err(|err| {
        PublicationError::new(format!("cannot read {}: {}", path.display(), err.message))
    })
}

/// Python truthiness of a JSON value.
fn truthy(value: Option<&Value>) -> bool {
    match value {
        None | Some(Value::Null) => false,
        Some(Value::Bool(flag)) => *flag,
        Some(Value::Number(number)) => number.as_f64().map(|v| v != 0.0).unwrap_or(false),
        Some(Value::String(text)) => !text.is_empty(),
        Some(Value::Array(items)) => !items.is_empty(),
        Some(Value::Object(map)) => !map.is_empty(),
    }
}

fn python_str(value: Option<&Value>) -> String {
    match value {
        None | Some(Value::Null) => "None".to_string(),
        Some(Value::Bool(true)) => "True".to_string(),
        Some(Value::Bool(false)) => "False".to_string(),
        Some(Value::String(text)) => text.clone(),
        Some(Value::Number(number)) => number.to_string(),
        Some(other) => other.to_string(),
    }
}

fn full_match(pattern: &str, value: &str) -> bool {
    match Regex::new(&format!("^(?:{pattern})$")) {
        Ok(regex) => regex
            .find(value)
            .ok()
            .flatten()
            .is_some_and(|m| m.start() == 0 && m.end() == value.len()),
        Err(_) => false,
    }
}

fn allowed_options(format: &str) -> &'static [&'static str] {
    match format {
        "docx" => &[
            "audience",
            "medium",
            "show_answers",
            "show_teacher_notes",
            "furigana_mode",
        ],
        "qbank_json" => &["include_explanations"],
        _ => &[],
    }
}

fn is_bool_option(key: &str) -> bool {
    matches!(
        key,
        "show_answers" | "show_teacher_notes" | "include_explanations"
    )
}

fn choices_for(key: &str) -> Option<&'static [&'static str]> {
    match key {
        "audience" => Some(&AUDIENCES),
        "medium" => Some(&MEDIUMS),
        "furigana_mode" => Some(&FURIGANA_MODES),
        _ => None,
    }
}

fn parse_target(name: &str, raw: &Value, errors: &mut Vec<String>) -> Option<Target> {
    let at = format!("targets.{name}");
    if !full_match(r"[A-Za-z0-9_-]+", name) {
        errors.push(format!(
            "{at}: use only letters, digits, _ and - in a target name"
        ));
    }
    let Some(map) = raw.as_object() else {
        errors.push(format!("{at}.format must be one of {}", FORMATS.join(", ")));
        return None;
    };
    let format = map.get("format").and_then(Value::as_str).unwrap_or("");
    if !FORMATS.contains(&format) {
        errors.push(format!("{at}.format must be one of {}", FORMATS.join(", ")));
        return None;
    }
    let before = errors.len();
    let allowed = allowed_options(format);
    for key in map.keys() {
        if key != "format" && !allowed.contains(&key.as_str()) {
            errors.push(format!("{at}.{key} is not a setting of format {format}"));
        }
    }
    let mut sorted_allowed: Vec<&str> = allowed
        .iter()
        .copied()
        .filter(|key| map.contains_key(*key))
        .collect();
    sorted_allowed.sort_unstable();
    for key in sorted_allowed {
        let Some(value) = map.get(key) else {
            continue;
        };
        if is_bool_option(key) {
            if !value.is_boolean() {
                errors.push(format!("{at}.{key} must be true or false"));
            }
        } else if let Some(choices) = choices_for(key) {
            let chosen = value.as_str().unwrap_or("");
            if !choices.contains(&chosen) {
                errors.push(format!("{at}.{key} must be one of {}", choices.join(", ")));
            }
        }
    }
    for key in ["audience", "medium"] {
        if allowed.contains(&key) && !map.contains_key(key) {
            errors.push(format!("{at}.{key} is required"));
        }
    }
    let student = map.get("audience").and_then(Value::as_str) == Some("student");
    if student && (truthy(map.get("show_answers")) || truthy(map.get("show_teacher_notes"))) {
        errors.push(format!(
            "{at}: a student edition cannot show answers or teacher notes"
        ));
    }
    if errors.len() != before {
        return None;
    }
    let text = |key: &str, default: &str| {
        map.get(key)
            .and_then(Value::as_str)
            .unwrap_or(default)
            .to_string()
    };
    let flag = |key: &str| map.get(key).and_then(Value::as_bool).unwrap_or(false);
    Some(Target {
        name: name.to_string(),
        format: format.to_string(),
        audience: map
            .get("audience")
            .and_then(Value::as_str)
            .map(str::to_string),
        medium: map
            .get("medium")
            .and_then(Value::as_str)
            .map(str::to_string),
        show_answers: flag("show_answers"),
        show_teacher_notes: flag("show_teacher_notes"),
        furigana_mode: text("furigana_mode", "full"),
        include_explanations: flag("include_explanations"),
    })
}

/// Loads and validates `book_publication.yaml` against a series profile's `book_id` pattern.
pub fn load_publication(
    path: &Path,
    profile: &SeriesProfile,
) -> Result<Publication, PublicationError> {
    let data = read_yaml_mapping(path)?;
    let map = match &data {
        Value::Object(map) => map,
        other => {
            return Err(PublicationError::new(format!(
                "cannot read {}: {other}",
                path.display()
            )))
        }
    };
    let known = ["book_id", "edition", "title", "print_spec", "targets"];
    let mut errors: Vec<String> = Vec::new();
    for key in map.keys() {
        if !known.contains(&key.as_str()) {
            errors.push(format!("{key} is not a setting of book_publication.yaml"));
        }
    }
    let book_id_text = python_str(map.get("book_id"));
    if !full_match(&profile.book_id_pattern, &book_id_text) {
        errors.push(format!(
            "book_id must look like {}",
            profile.book_id(crate::series::JlptLevel::N5, 1)
        ));
    }
    let edition_ok = map
        .get("edition")
        .and_then(Value::as_str)
        .map(|text| full_match(r"\d+\.\d+\.\d+", text))
        .unwrap_or(false);
    if !edition_ok {
        errors.push(
            "edition must be a quoted \"Edition.Revision.Patch\", for example \"1.0.0\""
                .to_string(),
        );
    }
    let title_ok = map.get("title").map(Value::is_string).unwrap_or(true);
    if !title_ok {
        errors.push("title must be text".to_string());
    }
    let raw_targets = map.get("targets").and_then(Value::as_object);
    let empty_map = Map::new();
    let raw = match raw_targets {
        Some(targets) if !targets.is_empty() => targets,
        _ => {
            errors.push("targets must name at least one edition to build".to_string());
            &empty_map
        }
    };
    let mut targets: IndexMap<String, Option<Target>> = IndexMap::new();
    for (name, raw_target) in raw {
        let parsed = parse_target(name, raw_target, &mut errors);
        targets.insert(name.clone(), parsed);
    }
    let folded: Vec<String> = targets.keys().map(|name| name.to_lowercase()).collect();
    let unique_folded: std::collections::HashSet<&String> = folded.iter().collect();
    if unique_folded.len() < raw.len() {
        errors.push(
            "targets: two names differ only in case, which is one folder on Windows".to_string(),
        );
    }
    let print_needed = !truthy(map.get("print_spec"))
        && targets
            .values()
            .any(|target| target.as_ref().and_then(|t| t.medium.as_deref()) == Some("print"));
    if print_needed {
        errors.push("print_spec is required when a target has medium: print".to_string());
    }
    if !errors.is_empty() {
        return Err(PublicationError::new(errors.join("\n")));
    }
    let print_spec_path = map
        .get("print_spec")
        .filter(|value| truthy(Some(value)))
        .map(|value| {
            path.parent()
                .unwrap_or_else(|| Path::new("."))
                .join(python_str(Some(value)))
        });
    let print_spec = match print_spec_path {
        Some(spec_path) => Some(read_yaml_mapping(&spec_path)?),
        None => None,
    };
    let mut resolved: IndexMap<String, Target> = IndexMap::new();
    for (name, target) in targets {
        if let Some(target) = target {
            resolved.insert(name, target);
        }
    }
    let title = map
        .get("title")
        .and_then(Value::as_str)
        .filter(|text| !text.is_empty())
        .map(str::to_string)
        .unwrap_or_else(|| IZUMI_BOOK_TITLE.to_string());
    let edition = map
        .get("edition")
        .and_then(Value::as_str)
        .unwrap_or("")
        .to_string();
    Ok(Publication {
        book_id: python_str(map.get("book_id")),
        edition,
        title,
        print_spec,
        targets: resolved,
    })
}

/// Loads `book_publication.yaml` with the default 21-booklet series profile.
pub fn load_publication_default(path: &Path) -> Result<Publication, PublicationError> {
    load_publication(path, &SeriesProfile::izumi_jlpt21())
}

// ---------------------------------------------------------------------------------------
// JSON projections
// ---------------------------------------------------------------------------------------

/// Strips hidden keys from every nested object.
fn strip_hidden(value: &mut Value, hidden: &[&str]) {
    match value {
        Value::Object(map) => {
            for key in hidden {
                map.remove(*key);
            }
            for item in map.values_mut() {
                strip_hidden(item, hidden);
            }
        }
        Value::Array(items) => {
            for item in items {
                strip_hidden(item, hidden);
            }
        }
        _ => {}
    }
}

/// The baked book as one audience may see it. Hidden answers are removed from the data, not
/// just not drawn.
pub fn project(book: &Value, target: &Target) -> Value {
    let mut out = book.clone();
    let mut hidden: Vec<&str> = Vec::new();
    if !target.show_answers {
        hidden.push("answer");
    }
    if !target.show_teacher_notes {
        hidden.push("explanation");
    }
    if let Some(lessons) = out.get_mut("lessons").and_then(Value::as_array_mut) {
        for lesson in lessons.iter_mut() {
            if let Some(exercises) = lesson.get_mut("exercises").and_then(Value::as_array_mut) {
                for exercise in exercises.iter_mut() {
                    if let Some(items) = exercise.get_mut("items") {
                        strip_hidden(items, &hidden);
                    }
                }
            }
            if let Some(reading) = lesson.get_mut("reading") {
                if let Some(items) = reading.get_mut("question_items") {
                    strip_hidden(items, &hidden);
                }
            }
        }
    }
    if let Some(appendix) = out.get_mut("appendix").and_then(Value::as_object_mut) {
        if target.show_answers {
            if let Some(rows) = appendix.get_mut("F") {
                strip_hidden(rows, &hidden);
            }
        } else {
            appendix.remove("F");
        }
    }
    out
}

/// Every exercise with all that is needed to answer it, keyed by `stable_id`.
pub fn qbank_questions(lesson: &Value, include_explanations: bool) -> Value {
    let mut keep: Vec<&str> = vec!["stable_id", "question", "answer", "audio_ref"];
    if include_explanations {
        keep.push("explanation");
    }
    let shown = [
        "stable_id",
        "prompt",
        "example",
        "passage",
        "table",
        "illustration",
        "open_answer",
    ];
    let reading = lesson.get("reading").cloned().unwrap_or(Value::Null);
    let mut groups: Vec<(Map<String, Value>, Vec<Value>)> = Vec::new();
    if let Some(exercises) = lesson.get("exercises").and_then(Value::as_array) {
        for exercise in exercises {
            let mut group = Map::new();
            for key in shown {
                if let Some(value) = exercise.get(key) {
                    group.insert(key.to_string(), value.clone());
                }
            }
            let items = exercise
                .get("items")
                .and_then(Value::as_array)
                .cloned()
                .unwrap_or_default();
            groups.push((group, items));
        }
    }
    let mut reading_group = Map::new();
    reading_group.insert(
        "stable_id".to_string(),
        reading.get("stable_id").cloned().unwrap_or(Value::Null),
    );
    let mut passage = Map::new();
    passage.insert(
        "text_ruby".to_string(),
        reading
            .get("passage_ruby")
            .cloned()
            .unwrap_or_else(|| Value::String(String::new())),
    );
    reading_group.insert("passage".to_string(), Value::Object(passage));
    let reading_items = reading
        .get("question_items")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    groups.push((reading_group, reading_items));

    let rendered_groups: Vec<Value> = groups
        .into_iter()
        .map(|(mut group, items)| {
            let questions: Vec<Value> = items
                .iter()
                .map(|question| {
                    let mut out = Map::new();
                    for key in &keep {
                        if let Some(value) = question.get(*key) {
                            out.insert((*key).to_string(), value.clone());
                        }
                    }
                    Value::Object(out)
                })
                .collect();
            group.insert("questions".to_string(), Value::Array(questions));
            Value::Object(group)
        })
        .collect();

    let mut out = Map::new();
    out.insert(
        "format".to_string(),
        Value::String("izumi_question_interchange".to_string()),
    );
    out.insert(
        "schema_version".to_string(),
        lesson.get("schema_version").cloned().unwrap_or(Value::Null),
    );
    out.insert(
        "lesson_id".to_string(),
        lesson.get("stable_id").cloned().unwrap_or(Value::Null),
    );
    for key in ["booklet_no", "lesson_no", "jlpt_level"] {
        out.insert(
            key.to_string(),
            lesson.get(key).cloned().unwrap_or(Value::Null),
        );
    }
    out.insert("groups".to_string(), Value::Array(rendered_groups));
    Value::Object(out)
}

/// The `book_id` the baked book must carry (`IZUMI_N5_B01` for the default series).
pub fn expected_book_id(book: &Value, profile: &SeriesProfile) -> String {
    let level = book
        .get("jlpt_level")
        .and_then(Value::as_str)
        .and_then(|text| crate::series::JlptLevel::parse(text).ok());
    let booklet = book.get("booklet_no").and_then(Value::as_u64).unwrap_or(0);
    match (level, u16::try_from(booklet).ok()) {
        (Some(level), Some(booklet)) => profile.book_id(level, booklet),
        _ => format!(
            "IZUMI_{}_B{booklet:02}",
            book.get("jlpt_level").and_then(Value::as_str).unwrap_or("")
        ),
    }
}

/// Refuses a publication whose `book_id` names another book.
pub fn check_book_id(
    book: &Value,
    publication: &Publication,
    profile: &SeriesProfile,
) -> Result<(), PublicationError> {
    let expected = expected_book_id(book, profile);
    if publication.book_id != expected {
        return Err(PublicationError::new(format!(
            "book_id is {} but the baked book is {expected}",
            publication.book_id
        )));
    }
    Ok(())
}

/// Refuses unknown `--target` names.
pub fn check_targets(publication: &Publication, only: &[String]) -> Result<(), PublicationError> {
    let mut unknown: Vec<&String> = only
        .iter()
        .filter(|name| !publication.targets.contains_key(*name))
        .collect();
    unknown.sort();
    unknown.dedup();
    if !unknown.is_empty() {
        let names: Vec<&str> = unknown.iter().map(|name| name.as_str()).collect();
        return Err(PublicationError::new(format!(
            "unknown target: {}",
            names.join(", ")
        )));
    }
    Ok(())
}

/// Checks the print spec of the targets about to be built (`None` when no print target runs).
pub fn check_print_targets(
    publication: &Publication,
    only: &[String],
) -> Result<(), PublicationError> {
    let any_print = publication
        .targets
        .iter()
        .filter(|(name, _)| only.is_empty() || only.contains(name))
        .any(|(_, target)| target.medium.as_deref() == Some("print"));
    if !any_print {
        return Ok(());
    }
    let errors = check_print_spec(publication.print_spec.as_ref());
    if errors.is_empty() {
        Ok(())
    } else {
        Err(PublicationError::new(errors.join("\n")))
    }
}

/// Writes the data-target files of one lesson (`qbank_chapter_scope.json`, `qbank_questions.json`
/// or `studio_manifest.json`) into `folder`, mirroring `publication.publish`.
pub fn export_lesson_targets(
    lesson: &Value,
    target: &Target,
    folder: &Path,
    profile: &SeriesProfile,
) -> Result<Vec<PathBuf>, String> {
    let mut files = Vec::new();
    if target.format == "studio_manifest" {
        files.push(export_studio_manifest(
            lesson,
            profile,
            &folder.join("studio_manifest.json"),
        )?);
    } else {
        files.push(export_qbank_chapter_scope(
            lesson,
            profile,
            &folder.join("qbank_chapter_scope.json"),
        )?);
        files.push(write_pretty_json_file(
            &qbank_questions(lesson, target.include_explanations),
            &folder.join("qbank_questions.json"),
        )?);
    }
    Ok(files)
}

/// Files of a student folder that this build will not replace. Any of them may hold answers.
pub fn foreign_files(folder: &Path, own: &[PathBuf]) -> Vec<String> {
    let mut out = Vec::new();
    let Ok(entries) = fs::read_dir(folder) else {
        return out;
    };
    let mut stack: Vec<PathBuf> = entries
        .filter_map(|entry| entry.ok().map(|e| e.path()))
        .collect();
    stack.sort();
    while let Some(path) = stack.pop() {
        if path.is_dir() {
            if let Ok(children) = fs::read_dir(&path) {
                let mut child_paths: Vec<PathBuf> = children
                    .filter_map(|entry| entry.ok().map(|e| e.path()))
                    .collect();
                child_paths.sort();
                stack.extend(child_paths);
            }
            continue;
        }
        if own.iter().any(|own_path| own_path == &path) {
            continue;
        }
        let name = path
            .file_name()
            .map(|value| value.to_string_lossy().to_lowercase())
            .unwrap_or_default();
        if matches!(name.as_str(), "desktop.ini" | "thumbs.db" | ".ds_store")
            || name.starts_with("~$")
        {
            continue;
        }
        out.push(path.display().to_string());
    }
    out.sort();
    out
}

/// Document path of one edition target.
pub fn docx_path(publication: &Publication, target: &Target, folder: &Path) -> PathBuf {
    folder.join(format!(
        "{}_{}_{}.docx",
        publication.book_id, publication.edition, target.name
    ))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::bake::bake_book;
    use crate::contract::read_json_file;
    use std::fs;

    fn sample_dir() -> PathBuf {
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../examples/sample_publication")
    }

    fn sample_lessons() -> Vec<Value> {
        vec![
            read_json_file(&sample_dir().join("lesson_01.json")).expect("lesson_01"),
            read_json_file(&sample_dir().join("lesson_02.json")).expect("lesson_02"),
        ]
    }

    fn temp_dir(tag: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("izumi_pub_{tag}_{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).expect("create temp dir");
        dir
    }

    #[test]
    fn the_sample_publication_loads() {
        let publication = load_publication_default(&sample_dir().join("book_publication.yaml"))
            .expect("sample publication");
        assert_eq!(publication.book_id, "IZUMI_N5_B01");
        assert_eq!(publication.edition, "1.0.0");
        assert_eq!(publication.title, IZUMI_BOOK_TITLE);
        let names: Vec<&str> = publication.targets.keys().map(String::as_str).collect();
        assert_eq!(
            names,
            vec!["docx_student", "docx_teacher", "qbank", "audio"]
        );
        let student = &publication.targets["docx_student"];
        assert_eq!(student.format, "docx");
        assert_eq!(student.audience.as_deref(), Some("student"));
        assert_eq!(student.medium.as_deref(), Some("print"));
        assert!(!student.show_answers);
        assert_eq!(student.furigana_mode, "progressive");
        let teacher = &publication.targets["docx_teacher"];
        assert!(teacher.show_answers && teacher.show_teacher_notes);
        assert_eq!(teacher.furigana_mode, "full");
        assert!(publication.targets["qbank"].include_explanations);
        let spec = publication.print_spec.expect("print spec");
        assert_eq!(spec["binding"], "perfect");
        assert!(check_print_spec(Some(&spec)).is_empty());
    }

    #[test]
    fn publication_rules_are_checked() {
        let base = fs::read_to_string(sample_dir().join("book_publication.yaml")).expect("read");
        let dir = temp_dir("rules");
        fs::copy(
            sample_dir().join("print_spec.yaml"),
            dir.join("print_spec.yaml"),
        )
        .expect("copy");
        let cases: [(&str, &str, &str); 8] = [
            (
                "student answers",
                "show_answers: false",
                "show_answers: true",
            ),
            ("required audience", "    audience: student\n", ""),
            (
                "unknown setting",
                "show_answers: false",
                "show_answer: false",
            ),
            ("bool type", "show_answers: false", "show_answers: \"no\""),
            ("format", "format: qbank_json", "format: h5p_json"),
            ("case collision", "  docx_teacher:", "  DOCX_student:"),
            ("edition", "edition: \"1.0.0\"", "edition: 1.0"),
            (
                "unknown root",
                "book_id: IZUMI_N5_B01",
                "book_id: IZUMI_N5_B01\npage_size: A4",
            ),
        ];
        for (label, from, to) in cases {
            let text = base.replace(from, to);
            assert_ne!(text, base, "case '{label}' did not change the file");
            let path = dir.join("p.yaml");
            fs::write(&path, text).expect("write");
            let error = load_publication_default(&path).expect_err(label);
            let expected = match label {
                "student answers" => "student edition",
                "required audience" => "audience is required",
                "unknown setting" => "show_answer is not",
                "bool type" => "true or false",
                "format" => "format must be",
                "case collision" => "differ only in case",
                "edition" => "edition",
                _ => "page_size is not a setting",
            };
            assert!(
                error.message.contains(expected),
                "case '{label}': expected '{expected}' in '{}'",
                error.message
            );
        }
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn a_yaml_key_given_twice_is_refused() {
        let dir = temp_dir("dup");
        let text = fs::read_to_string(sample_dir().join("book_publication.yaml"))
            .expect("read")
            .replace("docx_teacher:", "docx_student:");
        fs::write(dir.join("p.yaml"), text).expect("write");
        let error = load_publication_default(&dir.join("p.yaml")).expect_err("duplicate key");
        assert!(error.message.contains("given twice"), "{}", error.message);
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn print_spec_is_required_for_print_targets() {
        let dir = temp_dir("printspec");
        let text = fs::read_to_string(sample_dir().join("book_publication.yaml"))
            .expect("read")
            .replace("print_spec: print_spec.yaml\n", "");
        fs::write(dir.join("p.yaml"), text).expect("write");
        let error = load_publication_default(&dir.join("p.yaml")).expect_err("print spec");
        assert!(
            error.message.contains("print_spec is required"),
            "{}",
            error.message
        );
        let missing = fs::read_to_string(sample_dir().join("book_publication.yaml"))
            .expect("read")
            .replace("print_spec: print_spec.yaml", "print_spec: missing.yaml");
        fs::write(dir.join("q.yaml"), missing).expect("write");
        let error = load_publication_default(&dir.join("q.yaml")).expect_err("missing spec");
        assert!(error.message.contains("cannot read"), "{}", error.message);
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn project_hides_answers_and_notes() {
        let book = bake_book(&sample_lessons(), None, "", false)
            .expect("bake")
            .book;
        let publication = load_publication_default(&sample_dir().join("book_publication.yaml"))
            .expect("publication");
        let student = project(&book, &publication.targets["docx_student"]);
        let text = crate::bake::canonical_python_json(&student, false);
        assert!(!student["appendix"]
            .as_object()
            .expect("appendix")
            .contains_key("F"));
        assert!(!text.contains("\"answer\""));
        let exercise_item = &student["lessons"][0]["exercises"][0]["items"][0];
        assert!(exercise_item.get("answer").is_none());
        assert!(exercise_item.get("explanation").is_none());
        assert!(student["lessons"][0]["reading"]["question_items"][1]
            .get("explanation")
            .is_none());

        let teacher = project(&book, &publication.targets["docx_teacher"]);
        let teacher_text = crate::bake::canonical_python_json(&teacher, false);
        assert!(teacher_text.contains("\"answer\""));
        assert!(
            teacher["appendix"]["F"]
                .as_array()
                .map(Vec::len)
                .unwrap_or(0)
                > 0
        );

        let notes_hidden_book = {
            let mut target = publication.targets["docx_teacher"].clone();
            target.show_teacher_notes = false;
            project(&book, &target)
        };
        let shown = crate::bake::canonical_python_json(&notes_hidden_book["lessons"], false);
        assert!(shown.contains("ゆいさんは学生{がくせい}です。"));
        assert!(!shown.contains("Xem câu cuối của bài đọc."));
    }

    #[test]
    fn qbank_questions_hold_what_is_needed_to_answer() {
        let book = bake_book(&sample_lessons(), None, "", false)
            .expect("bake")
            .book;
        let data = qbank_questions(&book["lessons"][1], false);
        assert_eq!(data["format"], "izumi_question_interchange");
        assert_eq!(data["lesson_id"], "B01_L02");
        let groups = data["groups"].as_array().expect("groups");
        assert_eq!(groups.len(), 2);
        let drill = &groups[0];
        assert_eq!(
            drill["table"]["rows"][0],
            serde_json::json!(["金曜日{きんようび}", "としょかん"])
        );
        assert_eq!(
            drill["questions"][0],
            serde_json::json!({
                "stable_id": "B01_L02_EX01_Q01",
                "question": "金曜日{きんようび}にどこへ行{い}きますか。",
                "answer": "図書館{としょかん}へ行{い}きます。",
                "audio_ref": "2-02"
            })
        );
        assert!(!crate::bake::canonical_python_json(&data, false).contains("explanation"));
        let with_explanations = qbank_questions(&book["lessons"][0], true);
        assert!(
            crate::bake::canonical_python_json(&with_explanations, false).contains("explanation")
        );
        let reading = &groups[1];
        assert!(reading["passage"]["text_ruby"]
            .as_str()
            .unwrap_or("")
            .contains("水曜日"));

        let first = qbank_questions(&book["lessons"][0], false);
        let shape: Vec<(bool, usize)> = first["groups"]
            .as_array()
            .expect("groups")
            .iter()
            .map(|group| {
                (
                    group
                        .get("open_answer")
                        .and_then(Value::as_bool)
                        .unwrap_or(false),
                    group["questions"].as_array().map(Vec::len).unwrap_or(0),
                )
            })
            .collect();
        assert_eq!(shape, vec![(false, 2), (true, 0), (false, 2)]);
    }

    #[test]
    fn book_id_and_targets_are_checked() {
        let book = bake_book(&sample_lessons(), None, "", false)
            .expect("bake")
            .book;
        let publication = load_publication_default(&sample_dir().join("book_publication.yaml"))
            .expect("publication");
        assert!(check_book_id(&book, &publication, &SeriesProfile::izumi_jlpt21()).is_ok());
        let mut other = book.clone();
        other["booklet_no"] = serde_json::json!(2);
        let error = check_book_id(&other, &publication, &SeriesProfile::izumi_jlpt21())
            .expect_err("wrong book");
        assert!(error.message.contains("IZUMI_N5_B02"), "{}", error.message);
        let error =
            check_targets(&publication, &["docx_studnet".to_string()]).expect_err("unknown");
        assert!(
            error.message.contains("unknown target: docx_studnet"),
            "{}",
            error.message
        );
    }

    #[test]
    fn data_targets_export_expected_files() {
        let book = bake_book(&sample_lessons(), None, "", false)
            .expect("bake")
            .book;
        let publication = load_publication_default(&sample_dir().join("book_publication.yaml"))
            .expect("publication");
        let profile = SeriesProfile::izumi_jlpt21();
        let dir = temp_dir("export");
        let mut names = Vec::new();
        for lesson in book["lessons"].as_array().expect("lessons") {
            let sid = lesson
                .get("stable_id")
                .and_then(Value::as_str)
                .unwrap_or("");
            let files = export_lesson_targets(
                lesson,
                &publication.targets["qbank"],
                &dir.join(sid),
                &profile,
            )
            .expect("qbank export");
            for file in files {
                names.push(
                    file.file_name()
                        .map(|n| n.to_string_lossy().to_string())
                        .unwrap_or_default(),
                );
            }
            let files = export_lesson_targets(
                lesson,
                &publication.targets["audio"],
                &dir.join(sid),
                &profile,
            )
            .expect("audio export");
            for file in files {
                names.push(
                    file.file_name()
                        .map(|n| n.to_string_lossy().to_string())
                        .unwrap_or_default(),
                );
            }
        }
        assert_eq!(
            names
                .iter()
                .filter(|n| *n == "qbank_questions.json")
                .count(),
            2
        );
        assert_eq!(
            names
                .iter()
                .filter(|n| *n == "qbank_chapter_scope.json")
                .count(),
            2
        );
        assert_eq!(
            names
                .iter()
                .filter(|n| *n == "studio_manifest.json")
                .count(),
            2
        );
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn foreign_files_ignore_office_locks() {
        let dir = temp_dir("foreign");
        fs::write(dir.join("~$UMI.docx"), b"x").expect("lock");
        fs::write(dir.join("desktop.ini"), b"x").expect("ini");
        fs::write(dir.join("stale.docx"), b"x").expect("stale");
        let own = vec![docx_path(
            &Publication {
                book_id: "IZUMI_N5_B01".to_string(),
                edition: "1.0.0".to_string(),
                title: String::new(),
                print_spec: None,
                targets: IndexMap::new(),
            },
            &Target {
                name: "docx_student".to_string(),
                format: "docx".to_string(),
                audience: Some("student".to_string()),
                medium: Some("print".to_string()),
                show_answers: false,
                show_teacher_notes: false,
                furigana_mode: "full".to_string(),
                include_explanations: false,
            },
            &dir,
        )];
        let files = foreign_files(&dir, &own);
        assert_eq!(files.len(), 1);
        assert!(files[0].ends_with("stale.docx"), "{files:?}");
        let _ = fs::remove_dir_all(&dir);
    }
}
