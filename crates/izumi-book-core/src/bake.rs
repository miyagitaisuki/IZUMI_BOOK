//! Bake pass: validated lesson contracts -> one normalised book with permanent stable IDs.
//!
//! Full port of `src/izumi_book/bake.py`. IDs are issued once and kept in a registry file next
//! to the baked data. An item that carries no `stable_id` in its source is recognised by its
//! content, never by its position, so inserting, deleting or reordering items leaves every
//! other ID untouched. IDs of deleted items are retired and never issued again. When it is
//! unclear whether an item was edited or replaced, the bake stops with [`BakeError::doubt`]
//! and asks instead of guessing: an ID given to the wrong item cannot be taken back.
//!
//! Byte-level compatibility with `bake.py`:
//! * documents are ordered maps (`serde_json` `preserve_order`), so key order and absent
//!   optional fields stay identical to Python's `dict`;
//! * the content digest is SHA-256 over `json.dumps(item, ensure_ascii=False, sort_keys=True)`
//!   (first 16 hex chars), reproduced by [`canonical_python_json`];
//! * [`ratio`] is a faithful port of `difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()`.

use crate::contract::{read_json_file, validate_contract};
use crate::series::{SeriesProfile, AUDIO_ENGINE};
use fancy_regex::Regex;
use indexmap::IndexMap;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use sha2::{Digest, Sha256};
use std::cmp::Ordering;
use std::collections::{HashMap, HashSet};
use std::fs::{self, OpenOptions};
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

pub const BAKE_FORMAT: &str = "1.0";
pub const REGISTRY_FORMAT: u64 = 1;
/// At or above `SAME` an unlabelled item is the old one with its wording fixed; between the two
/// thresholds only the author can tell.
pub const SAME: f64 = 0.85;
pub const MAYBE: f64 = 0.6;

const LISTS: [(&str, &str); 5] = [
    ("dialogues", "DLG"),
    ("vocabulary", "VOC"),
    ("grammar_points", "GRM"),
    ("exercises", "EX"),
    ("illustration_cues", "ILL"),
];
const SINGLES: [(&str, &str); 3] = [
    ("reading", "RDG"),
    ("writing", "WRT"),
    ("culture_note", "CUL"),
];

/// Bake failure. `doubt` marks the cases only the author can settle (`BakeDoubt` in Python,
/// exit code 3 of the CLI); a plain error lists every problem found.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct BakeError {
    pub doubt: bool,
    pub message: String,
}

impl BakeError {
    pub fn error(message: impl Into<String>) -> Self {
        Self {
            doubt: false,
            message: message.into(),
        }
    }

    pub fn doubt(message: impl Into<String>) -> Self {
        Self {
            doubt: true,
            message: message.into(),
        }
    }
}

impl std::fmt::Display for BakeError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for BakeError {}

/// Result of one bake. Neither the contracts nor the registry passed in are modified.
#[derive(Debug, Clone)]
pub struct BakeResult {
    pub book: Value,
    pub registry: Registry,
    pub warnings: Vec<String>,
}

/// The permanent ID registry of one booklet (`registry_format = 1`).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Registry {
    pub registry_format: u64,
    pub next: IndexMap<String, i64>,
    pub ids: IndexMap<String, RegEntry>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RegEntry {
    pub status: String,
    pub kind: String,
    pub lesson: String,
    pub scope: String,
    pub digest: String,
    pub key: Option<String>,
    pub text: String,
}

impl Registry {
    pub fn new() -> Self {
        Self {
            registry_format: REGISTRY_FORMAT,
            next: IndexMap::new(),
            ids: IndexMap::new(),
        }
    }
}

impl Default for Registry {
    fn default() -> Self {
        Self::new()
    }
}

// ---------------------------------------------------------------------------------------
// Python-compatible JSON helpers
// ---------------------------------------------------------------------------------------

/// Escapes a string exactly like `json.dumps(..., ensure_ascii=False)`.
pub fn python_json_escape(text: &str) -> String {
    let mut out = String::with_capacity(text.len() + 2);
    out.push('"');
    for ch in text.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{08}' => out.push_str("\\b"),
            '\u{0c}' => out.push_str("\\f"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

/// Python `repr(float)`: integral floats keep their `.0`.
fn python_float_repr(value: f64) -> String {
    if value.is_nan() {
        return "NaN".to_string();
    }
    if value.is_infinite() {
        return if value > 0.0 {
            "Infinity".to_string()
        } else {
            "-Infinity".to_string()
        };
    }
    if value == value.trunc() && value.abs() < 1e16 {
        return format!("{value:.1}");
    }
    let rendered = format!("{value}");
    if rendered.contains(['.', 'e', 'E']) {
        rendered
    } else {
        format!("{rendered}.0")
    }
}

fn dumps_python(value: &Value, sort_keys: bool, out: &mut String) {
    match value {
        Value::Null => out.push_str("null"),
        Value::Bool(true) => out.push_str("true"),
        Value::Bool(false) => out.push_str("false"),
        Value::Number(number) => {
            if let Some(int) = number.as_i64() {
                out.push_str(&int.to_string());
            } else if let Some(uint) = number.as_u64() {
                out.push_str(&uint.to_string());
            } else if let Some(float) = number.as_f64() {
                out.push_str(&python_float_repr(float));
            } else {
                out.push_str(&number.to_string());
            }
        }
        Value::String(text) => out.push_str(&python_json_escape(text)),
        Value::Array(items) => {
            out.push('[');
            for (index, item) in items.iter().enumerate() {
                if index > 0 {
                    out.push_str(", ");
                }
                dumps_python(item, sort_keys, out);
            }
            out.push(']');
        }
        Value::Object(map) => {
            out.push('{');
            let mut entries: Vec<(&String, &Value)> = map.iter().collect();
            if sort_keys {
                entries.sort_by(|a, b| a.0.cmp(b.0));
            }
            for (index, (key, item)) in entries.iter().enumerate() {
                if index > 0 {
                    out.push_str(", ");
                }
                out.push_str(&python_json_escape(key));
                out.push_str(": ");
                dumps_python(item, sort_keys, out);
            }
            out.push('}');
        }
    }
}

/// `json.dumps(value, ensure_ascii=False, sort_keys=sort_keys)` with Python's default separators.
pub fn canonical_python_json(value: &Value, sort_keys: bool) -> String {
    let mut out = String::new();
    dumps_python(value, sort_keys, &mut out);
    out
}

/// Python `repr(str)`: single quotes unless the text holds one and no double quote.
pub fn python_repr(text: &str) -> String {
    let quote = if text.contains('\'') && !text.contains('"') {
        '"'
    } else {
        '\''
    };
    let mut out = String::new();
    out.push(quote);
    for ch in text.chars() {
        match ch {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c == quote => {
                out.push('\\');
                out.push(c);
            }
            c if (c as u32) < 0x20 || (c as u32) == 0x7f => {
                out.push_str(&format!("\\x{:02x}", c as u32));
            }
            c => out.push(c),
        }
    }
    out.push(quote);
    out
}

/// Python `repr(list[str])`.
pub fn python_repr_list(items: &[String]) -> String {
    let inner: Vec<String> = items.iter().map(|item| python_repr(item)).collect();
    format!("[{}]", inner.join(", "))
}

/// First 40 characters of a text (`text[:40]` in Python).
fn take40(text: &str) -> String {
    text.chars().take(40).collect()
}

/// Drops every `stable_id` key, recursively, like `_digest.clean`.
fn clean_for_digest(value: &Value) -> Value {
    match value {
        Value::Object(map) => {
            let mut out = Map::new();
            for (key, item) in map {
                if key != "stable_id" {
                    out.insert(key.clone(), clean_for_digest(item));
                }
            }
            Value::Object(out)
        }
        Value::Array(items) => Value::Array(items.iter().map(clean_for_digest).collect()),
        other => other.clone(),
    }
}

/// Content digest: SHA-256 of the sorted-key JSON, first 16 hex characters.
pub fn content_digest(item: &Value) -> String {
    let cleaned = clean_for_digest(item);
    let canonical = canonical_python_json(&cleaned, true);
    let hash = Sha256::digest(canonical.as_bytes());
    let mut hex = String::with_capacity(16);
    for byte in hash.iter().take(8) {
        hex.push_str(&format!("{byte:02x}"));
    }
    hex
}

// ---------------------------------------------------------------------------------------
// Ruby text (builder.py RUBY_RE)
// ---------------------------------------------------------------------------------------

const RUBY_PATTERN: &str = r"([一-龯々〆ヶ]+)\{([^}]+)\}";

fn ruby_regex() -> Result<&'static Regex, String> {
    static RE: OnceLock<Result<Regex, String>> = OnceLock::new();
    RE.get_or_init(|| Regex::new(RUBY_PATTERN).map_err(|err| err.to_string()))
        .as_ref()
        .map_err(|err| err.to_owned())
}

fn ruby_sub(text: &str, group: usize) -> String {
    let Ok(regex) = ruby_regex() else {
        return text.to_string();
    };
    let mut out = String::with_capacity(text.len());
    let mut last = 0;
    for captures in regex.captures_iter(text).flatten() {
        let Some(full) = captures.get(0) else {
            continue;
        };
        if full.start() < last {
            continue;
        }
        out.push_str(&text[last..full.start()]);
        if let Some(part) = captures.get(group) {
            out.push_str(part.as_str());
        }
        last = full.end();
    }
    out.push_str(&text[last..]);
    out
}

/// Text with the furigana stripped: `漢字{かんじ}` -> `漢字`.
pub fn base_text(text: &str) -> String {
    ruby_sub(text, 1)
}

/// Reading text: `漢字{かんじ}` -> `かんじ`.
pub fn reading_text(text: &str) -> String {
    ruby_sub(text, 2)
}

/// Text of a `rich_text` value (plain string or toned spans).
pub fn plain(rich: &Value) -> String {
    match rich {
        Value::String(text) => text.clone(),
        Value::Array(spans) => spans
            .iter()
            .filter_map(|span| span.get("text").and_then(Value::as_str))
            .collect(),
        _ => String::new(),
    }
}

// ---------------------------------------------------------------------------------------
// difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
// ---------------------------------------------------------------------------------------

struct SequenceMatcher {
    a: Vec<char>,
    b: Vec<char>,
    b2j: HashMap<char, Vec<usize>>,
}

impl SequenceMatcher {
    fn new(a: &str, b: &str) -> Self {
        let a_chars: Vec<char> = a.chars().collect();
        let b_chars: Vec<char> = b.chars().collect();
        let mut b2j: HashMap<char, Vec<usize>> = HashMap::new();
        for (index, ch) in b_chars.iter().enumerate() {
            b2j.entry(*ch).or_default().push(index);
        }
        Self {
            a: a_chars,
            b: b_chars,
            b2j,
        }
    }

    fn find_longest_match(
        &self,
        alo: usize,
        ahi: usize,
        blo: usize,
        bhi: usize,
    ) -> (usize, usize, usize) {
        let mut besti = alo;
        let mut bestj = blo;
        let mut bestsize = 0;
        let mut j2len: HashMap<usize, usize> = HashMap::new();
        for i in alo..ahi {
            let mut newj2len: HashMap<usize, usize> = HashMap::new();
            if let Some(indices) = self.b2j.get(&self.a[i]) {
                for &j in indices {
                    if j < blo {
                        continue;
                    }
                    if j >= bhi {
                        break;
                    }
                    let previous = if j == 0 {
                        0
                    } else {
                        j2len.get(&(j - 1)).copied().unwrap_or(0)
                    };
                    let k = previous + 1;
                    newj2len.insert(j, k);
                    if k > bestsize {
                        besti = i + 1 - k;
                        bestj = j + 1 - k;
                        bestsize = k;
                    }
                }
            }
            j2len = newj2len;
        }
        while besti > alo && bestj > blo && self.a[besti - 1] == self.b[bestj - 1] {
            besti -= 1;
            bestj -= 1;
            bestsize += 1;
        }
        while besti + bestsize < ahi
            && bestj + bestsize < bhi
            && self.a[besti + bestsize] == self.b[bestj + bestsize]
        {
            bestsize += 1;
        }
        (besti, bestj, bestsize)
    }

    fn matching_blocks(&self) -> Vec<(usize, usize, usize)> {
        let la = self.a.len();
        let lb = self.b.len();
        let mut queue = vec![(0usize, la, 0usize, lb)];
        let mut blocks: Vec<(usize, usize, usize)> = Vec::new();
        while let Some((alo, ahi, blo, bhi)) = queue.pop() {
            let (i, j, k) = self.find_longest_match(alo, ahi, blo, bhi);
            if k > 0 {
                blocks.push((i, j, k));
                if alo < i && blo < j {
                    queue.push((alo, i, blo, j));
                }
                if i + k < ahi && j + k < bhi {
                    queue.push((i + k, ahi, j + k, bhi));
                }
            }
        }
        blocks.sort_unstable();
        blocks.push((la, lb, 0));
        blocks
    }

    fn ratio(&self) -> f64 {
        let matches: usize = self.matching_blocks().iter().map(|block| block.2).sum();
        let total = self.a.len() + self.b.len();
        if total == 0 {
            1.0
        } else {
            2.0 * matches as f64 / total as f64
        }
    }
}

/// Wording similarity of two texts, identical to Python's `difflib` ratio.
pub fn ratio(a: &str, b: &str) -> f64 {
    SequenceMatcher::new(a, b).ratio()
}

fn percent(value: f64) -> String {
    format!("{:.0}%", value * 100.0)
}

// ---------------------------------------------------------------------------------------
// Entities of a lesson
// ---------------------------------------------------------------------------------------

#[derive(Debug, Clone)]
enum Location {
    Lesson,
    ListItem { list: &'static str, index: usize },
    ExerciseItem { exercise: usize, item: usize },
    Single { name: &'static str },
    ReadingQuestion { index: usize },
    Kanji { index: usize },
}

impl Location {
    fn path(&self) -> String {
        match self {
            Location::Lesson => "lesson".to_string(),
            Location::ListItem { list, index } => format!("{list}[{index}]"),
            Location::ExerciseItem { exercise, item } => {
                format!("exercises[{exercise}].items[{item}]")
            }
            Location::Single { name } => (*name).to_string(),
            Location::ReadingQuestion { index } => format!("reading.question_items[{index}]"),
            Location::Kanji { index } => format!("kanji[{index}]"),
        }
    }

    fn kind(&self) -> &'static str {
        match self {
            Location::Lesson => "LESSON",
            Location::ListItem { list, .. } => LISTS
                .iter()
                .find(|(name, _)| name == list)
                .map(|(_, kind)| *kind)
                .unwrap_or("Q"),
            Location::ExerciseItem { .. } => "Q",
            Location::Single { name } => SINGLES
                .iter()
                .find(|(single, _)| single == name)
                .map(|(_, kind)| *kind)
                .unwrap_or("Q"),
            Location::ReadingQuestion { .. } => "Q",
            Location::Kanji { .. } => "KNJ",
        }
    }

    fn get<'a>(&self, lesson: &'a Value) -> Option<&'a Value> {
        match self {
            Location::Lesson => Some(lesson),
            Location::ListItem { list, index } => lesson.get(*list)?.get(*index),
            Location::ExerciseItem { exercise, item } => lesson
                .get("exercises")?
                .get(*exercise)?
                .get("items")?
                .get(*item),
            Location::Single { name } => lesson.get(*name),
            Location::ReadingQuestion { index } => {
                lesson.get("reading")?.get("question_items")?.get(*index)
            }
            Location::Kanji { index } => lesson.get("kanji")?.get(*index),
        }
    }

    fn get_mut<'a>(&self, lesson: &'a mut Value) -> Option<&'a mut Value> {
        match self {
            Location::Lesson => Some(lesson),
            Location::ListItem { list, index } => lesson.get_mut(*list)?.get_mut(*index),
            Location::ExerciseItem { exercise, item } => lesson
                .get_mut("exercises")?
                .get_mut(*exercise)?
                .get_mut("items")?
                .get_mut(*item),
            Location::Single { name } => lesson.get_mut(*name),
            Location::ReadingQuestion { index } => lesson
                .get_mut("reading")?
                .get_mut("question_items")?
                .get_mut(*index),
            Location::Kanji { index } => lesson.get_mut("kanji")?.get_mut(*index),
        }
    }
}

fn array_len(value: Option<&Value>) -> usize {
    value.and_then(Value::as_array).map(Vec::len).unwrap_or(0)
}

/// Every location of a lesson that can carry a `stable_id`, the lesson itself included,
/// in the same order as `bake.iter_entities`.
fn locations(lesson: &Value) -> Vec<Location> {
    let mut out = vec![Location::Lesson];
    for (list, _) in LISTS {
        let count = array_len(lesson.get(list));
        for index in 0..count {
            out.push(Location::ListItem { list, index });
            if list == "exercises" {
                let items = array_len(
                    lesson
                        .get(list)
                        .and_then(|value| value.get(index))
                        .and_then(|value| value.get("items")),
                );
                for item in 0..items {
                    out.push(Location::ExerciseItem {
                        exercise: index,
                        item,
                    });
                }
            }
        }
    }
    for (name, _) in SINGLES {
        if lesson.get(name).is_some() {
            out.push(Location::Single { name });
        }
    }
    let questions = array_len(
        lesson
            .get("reading")
            .and_then(|reading| reading.get("question_items")),
    );
    for index in 0..questions {
        out.push(Location::ReadingQuestion { index });
    }
    let kanji = array_len(lesson.get("kanji"));
    for index in 0..kanji {
        out.push(Location::Kanji { index });
    }
    out
}

/// Every `(path, object)` of a lesson that can carry a `stable_id` (for preflight checks).
pub fn iter_entities(lesson: &Value) -> Vec<(String, &Value)> {
    locations(lesson)
        .into_iter()
        .filter_map(|location| {
            let path = location.path();
            location.get(lesson).map(|item| (path, item))
        })
        .collect()
}

fn kanji_stable_id(ch: &str) -> String {
    let code = ch.chars().next().map(|c| c as u32).unwrap_or(0);
    format!("KANJI_U{code:04X}")
}

/// `(section, letter, exercise index)` of every exercise as printed; exercises without a
/// letter get A, B, C... inside their section.
pub fn exercise_labels(lesson: &Value) -> Vec<(u32, String, usize)> {
    let mut letters: Vec<String> = Vec::new();
    for a in b'A'..=b'Z' {
        letters.push((a as char).to_string());
    }
    for a in b'A'..=b'Z' {
        for b in b'A'..=b'Z' {
            letters.push(format!("{}{}", a as char, b as char));
        }
    }
    let exercises = lesson.get("exercises").and_then(Value::as_array);
    let mut used: HashSet<(u32, Option<String>)> = HashSet::new();
    if let Some(items) = exercises {
        for exercise in items {
            let section = exercise.get("section").and_then(Value::as_u64).unwrap_or(5) as u32;
            let code = exercise
                .get("code")
                .and_then(Value::as_str)
                .map(str::to_string);
            used.insert((section, code));
        }
    }
    let mut out = Vec::new();
    if let Some(items) = exercises {
        for (index, exercise) in items.iter().enumerate() {
            let section = exercise.get("section").and_then(Value::as_u64).unwrap_or(5) as u32;
            let given = exercise
                .get("code")
                .and_then(Value::as_str)
                .filter(|code| !code.is_empty());
            let code = match given {
                Some(code) => code.to_string(),
                None => letters
                    .iter()
                    .find(|letter| !used.contains(&(section, Some((*letter).clone()))))
                    .cloned()
                    .unwrap_or_default(),
            };
            used.insert((section, Some(code.clone())));
            out.push((section, code, index));
        }
    }
    out
}

/// What JSON Schema cannot see: codes that point at nothing, questions stored twice differently.
pub fn check_references(lesson: &Value) -> Vec<String> {
    let mut out = Vec::new();
    let cues: Vec<&str> = lesson
        .get("illustration_cues")
        .and_then(Value::as_array)
        .map(|items| {
            items
                .iter()
                .filter_map(|cue| cue.get("code").and_then(Value::as_str))
                .collect()
        })
        .unwrap_or_default();
    let tracks: HashSet<&str> = lesson
        .get("audio_manifest")
        .and_then(|manifest| manifest.get("tracks"))
        .and_then(Value::as_array)
        .map(|items| {
            items
                .iter()
                .filter_map(|track| track.get("track_id").and_then(Value::as_str))
                .collect()
        })
        .unwrap_or_default();

    let mut seen_codes: HashMap<&str, usize> = HashMap::new();
    for code in &cues {
        *seen_codes.entry(*code).or_default() += 1;
    }
    let mut repeated: Vec<&str> = seen_codes
        .into_iter()
        .filter(|(_, count)| *count > 1)
        .map(|(code, _)| code)
        .collect();
    repeated.sort_unstable();
    for code in repeated {
        out.push(format!(
            "illustration_cues: code {} is used twice",
            python_repr(code)
        ));
    }

    let dialogues = lesson.get("dialogues").and_then(Value::as_array);
    if let Some(items) = dialogues {
        for (i, dialogue) in items.iter().enumerate() {
            let track = dialogue
                .get("audio_track")
                .and_then(Value::as_str)
                .unwrap_or("");
            if !tracks.contains(track) {
                out.push(format!(
                    "dialogues[{i}].audio_track {} is not in audio_manifest",
                    python_repr(track)
                ));
            }
        }
    }
    let exercises = lesson.get("exercises").and_then(Value::as_array);
    if let Some(items) = exercises {
        for (i, exercise) in items.iter().enumerate() {
            if let Some(illustration) = exercise.get("illustration").and_then(Value::as_str) {
                if !cues.contains(&illustration) {
                    out.push(format!(
                        "exercises[{i}].illustration {} is not in illustration_cues",
                        python_repr(illustration)
                    ));
                }
            }
        }
    }
    let blocks = lesson
        .get("culture_note")
        .and_then(|note| note.get("blocks"))
        .and_then(Value::as_array);
    if let Some(items) = blocks {
        for (i, block) in items.iter().enumerate() {
            if block.get("type").and_then(Value::as_str) == Some("illustration") {
                let code = block.get("code").and_then(Value::as_str).unwrap_or("");
                if !cues.contains(&code) {
                    out.push(format!(
                        "culture_note.blocks[{i}].code {} is not in illustration_cues",
                        python_repr(code)
                    ));
                }
            }
        }
    }
    for location in locations(lesson) {
        let Some(item) = location.get(lesson) else {
            continue;
        };
        if let Some(audio_ref) = item.get("audio_ref").and_then(Value::as_str) {
            if !tracks.contains(audio_ref) {
                out.push(format!(
                    "{}.audio_ref {} is not in audio_manifest",
                    location.path(),
                    python_repr(audio_ref)
                ));
            }
        }
    }
    if let Some(reading) = lesson.get("reading") {
        if let Some(items) = reading.get("question_items").and_then(Value::as_array) {
            let registered: Vec<&str> = items
                .iter()
                .filter_map(|item| item.get("question").and_then(Value::as_str))
                .collect();
            let questions: Vec<&str> = reading
                .get("questions")
                .and_then(Value::as_array)
                .map(|items| items.iter().filter_map(Value::as_str).collect())
                .unwrap_or_default();
            if registered != questions {
                out.push(
                    "reading.question_items and reading.questions are not the same questions in the same order"
                        .to_string(),
                );
            }
        }
    }
    out
}

fn str_field<'a>(item: &'a Value, key: &str) -> &'a str {
    item.get(key).and_then(Value::as_str).unwrap_or("")
}

/// `(key, text)`. Equal keys mean the same item; texts are compared when no key decides.
fn identity(kind: &str, item: &Value) -> (Option<String>, String) {
    match kind {
        "Q" => {
            let question = str_field(item, "question").to_string();
            (Some(question.clone()), question)
        }
        "VOC" => (
            Some(base_text(str_field(item, "word_ruby"))),
            format!(
                "{} {}",
                str_field(item, "word_ruby"),
                str_field(item, "meaning")
            ),
        ),
        "GRM" => (
            Some(str_field(item, "pattern").to_string()),
            format!(
                "{} {}",
                str_field(item, "pattern"),
                str_field(item, "explanation")
            ),
        ),
        "DLG" => {
            let mut parts = vec![str_field(item, "title").to_string()];
            if let Some(lines) = item.get("lines").and_then(Value::as_array) {
                for line in lines {
                    parts.push(str_field(line, "text_ruby").to_string());
                }
            }
            (None, parts.join("\n"))
        }
        "EX" => {
            let passage = item
                .get("passage")
                .and_then(|passage| passage.get("text_ruby"))
                .and_then(Value::as_str)
                .unwrap_or("");
            let mut parts = vec![str_field(item, "prompt").to_string(), passage.to_string()];
            if let Some(items) = item.get("items").and_then(Value::as_array) {
                for question in items {
                    parts.push(str_field(question, "question").to_string());
                }
            }
            (
                Some(str_field(item, "prompt").to_string()),
                parts.join("\n"),
            )
        }
        "ILL" => (None, str_field(item, "description").to_string()),
        "RDG" => (None, str_field(item, "passage_ruby").to_string()),
        "WRT" => (None, str_field(item, "prompt").to_string()),
        _ => {
            let mut parts = vec![str_field(item, "title").to_string()];
            if let Some(blocks) = item.get("blocks").and_then(Value::as_array) {
                for block in blocks {
                    if let Some(text) = block.get("text") {
                        parts.push(plain(text));
                    }
                }
            }
            (None, parts.join("\n"))
        }
    }
}

// ---------------------------------------------------------------------------------------
// Registry files
// ---------------------------------------------------------------------------------------

/// Loads and validates an ID registry (`registry_format = 1`).
pub fn load_registry(path: &Path) -> Result<Registry, BakeError> {
    let text = fs::read_to_string(path)
        .map_err(|err| BakeError::error(format!("cannot read {}: {err}", path.display())))?;
    match serde_json::from_str::<Registry>(&text) {
        Ok(registry) if registry.registry_format == REGISTRY_FORMAT => Ok(registry),
        _ => Err(BakeError::error(format!(
            "{} is not an ID registry of format {REGISTRY_FORMAT}, or it is damaged: restore a backup",
            path.display()
        ))),
    }
}

/// One bake at a time per registry: two at once would issue the same ID twice. Fails at once.
#[derive(Debug)]
pub struct RegistryLock {
    lock_path: PathBuf,
}

impl Drop for RegistryLock {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.lock_path);
    }
}

/// Takes `<registry>.lock`, refusing to wait when another bake holds it.
pub fn registry_lock(path: &Path) -> Result<RegistryLock, BakeError> {
    let lock_path = PathBuf::from(format!("{}.lock", path.display()));
    if let Some(parent) = lock_path.parent() {
        if !parent.as_os_str().is_empty() {
            fs::create_dir_all(parent).map_err(|err| {
                BakeError::error(format!("cannot create {}: {err}", parent.display()))
            })?;
        }
    }
    match OpenOptions::new().write(true).create_new(true).open(&lock_path) {
        Ok(_) => Ok(RegistryLock { lock_path }),
        Err(err) if err.kind() == std::io::ErrorKind::AlreadyExists => Err(BakeError::error(
            format!(
                "{} exists: another bake is using this registry. If none is running, an earlier one was killed: delete that file and retry",
                lock_path.display()
            ),
        )),
        Err(err) => Err(BakeError::error(format!(
            "cannot create {}: {err}",
            lock_path.display()
        ))),
    }
}

/// Replaces a file in one step: a crash must not leave half a registry behind.
pub fn write_pretty_json_file(data: &Value, path: &Path) -> Result<PathBuf, String> {
    let mut text = serde_json::to_string_pretty(data).map_err(|err| err.to_string())?;
    text.push('\n');
    write_text_atomic(&text, path)
}

/// Writes a registry with the same layout `bake.write_json` produces.
pub fn write_registry(registry: &Registry, path: &Path) -> Result<PathBuf, String> {
    let mut text = serde_json::to_string_pretty(registry).map_err(|err| err.to_string())?;
    text.push('\n');
    write_text_atomic(&text, path)
}

fn write_text_atomic(text: &str, path: &Path) -> Result<PathBuf, String> {
    if let Some(parent) = path.parent() {
        if !parent.as_os_str().is_empty() {
            fs::create_dir_all(parent)
                .map_err(|err| format!("cannot create {}: {err}", parent.display()))?;
        }
    }
    let file_name = path
        .file_name()
        .map(|name| name.to_string_lossy().to_string())
        .unwrap_or_else(|| "output.json".to_string());
    let tmp = path.with_file_name(format!("{file_name}.{}.tmp", std::process::id()));
    let result = fs::write(&tmp, text)
        .and_then(|_| fs::rename(&tmp, path))
        .map_err(|err| format!("cannot write {}: {err}", path.display()));
    if result.is_err() {
        let _ = fs::remove_file(&tmp);
    }
    result.map(|_| path.to_path_buf())
}

// ---------------------------------------------------------------------------------------
// ID issuer
// ---------------------------------------------------------------------------------------

fn counter_regex() -> Result<&'static Regex, String> {
    static RE: OnceLock<Result<Regex, String>> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"^(.+?)(\d+)$").map_err(|err| err.to_string()))
        .as_ref()
        .map_err(|err| err.to_owned())
}

struct Issuer {
    reg: Registry,
    lessons: HashSet<String>,
    seen: HashSet<String>,
    issued: Vec<(String, String)>,
    warnings: Vec<String>,
    errors: Vec<String>,
}

impl Issuer {
    fn new(registry: Registry, lessons: HashSet<String>) -> Self {
        Self {
            reg: registry,
            lessons,
            seen: HashSet::new(),
            issued: Vec::new(),
            warnings: Vec::new(),
            errors: Vec::new(),
        }
    }

    /// An ID written in the source. All of them are claimed before anything is issued.
    fn claim(&mut self, sid: &str, kind: &str, where_: &str, kanji_char: Option<&str>) {
        if self.seen.contains(sid) {
            self.errors
                .push(format!("{where_}: stable_id {sid} is used twice"));
        }
        self.seen.insert(sid.to_string());
        let known = self.reg.ids.get(sid).cloned();
        if let Some(entry) = known {
            if entry.status == "retired" {
                self.errors.push(format!(
                    "{where_}: stable_id {sid} is retired and cannot be used again"
                ));
            } else if entry.kind != kind {
                self.errors.push(format!(
                    "{where_}: stable_id {sid} already belongs to a {} item",
                    entry.kind
                ));
            } else if !self.lessons.contains(&entry.lesson) {
                self.errors.push(format!(
                    "{where_}: stable_id {sid} belongs to {}, which is not in this bake. To move an item, bake both lessons together",
                    entry.lesson
                ));
            } else if let Some(ch) = kanji_char {
                if entry.key.as_deref() != Some(ch) {
                    self.errors.push(format!(
                        "{where_}: stable_id {sid} already belongs to the kanji {}",
                        entry.key.as_deref().unwrap_or("")
                    ));
                }
            }
        }
        if let Ok(regex) = counter_regex() {
            if let Ok(Some(captures)) = regex.captures(sid) {
                let prefix = captures.get(1).map(|m| m.as_str()).unwrap_or("");
                let digits = captures.get(2).map(|m| m.as_str()).unwrap_or("0");
                if let Ok(number) = digits.parse::<i64>() {
                    let current = self.reg.next.get(prefix).copied().unwrap_or(1);
                    self.reg
                        .next
                        .insert(prefix.to_string(), current.max(number + 1));
                }
            }
        }
    }

    fn assign(
        &mut self,
        items: &mut [&mut Value],
        kind: &str,
        scope: &str,
        lesson: &str,
        where_: &str,
    ) {
        let ident: Vec<(String, Option<String>, String)> = items
            .iter()
            .map(|item| {
                let (key, text) = identity(kind, item);
                (content_digest(item), key, text)
            })
            .collect();
        let todo: Vec<usize> = (0..items.len())
            .filter(|&index| {
                items[index]
                    .as_object()
                    .map(|map| !map.contains_key("stable_id"))
                    .unwrap_or(true)
            })
            .collect();
        let ids = self.reg.ids.clone();
        let free: Vec<String> = ids
            .iter()
            .filter(|(sid, entry)| {
                entry.status == "active"
                    && entry.kind == kind
                    && entry.scope == scope
                    && !self.seen.contains(*sid)
            })
            .map(|(sid, _)| sid.clone())
            .collect();
        let old: Vec<(String, RegEntry)> = ids
            .iter()
            .filter(|(_, entry)| {
                entry.status == "active" && entry.kind == kind && entry.scope == scope
            })
            .map(|(sid, entry)| (sid.clone(), entry.clone()))
            .collect();

        // Repeated values are counted inside each side separately, exactly like the two
        // `Counter` calls in `bake.py::_Issuer.assign`: an item whose wording equals one old
        // entry is not a twin, while two identical items on the same side cannot be told apart.
        let ident_texts: Vec<String> = ident.iter().map(|(_, _, text)| text.clone()).collect();
        let old_texts: Vec<String> = old.iter().map(|(_, entry)| entry.text.clone()).collect();
        let mut twins: HashSet<String> = HashSet::new();
        for group in [&ident_texts, &old_texts] {
            let mut counts: HashMap<&str, usize> = HashMap::new();
            for text in group {
                *counts.entry(text.as_str()).or_default() += 1;
            }
            for (text, count) in counts {
                if count > 1 {
                    twins.insert(text.to_string());
                }
            }
        }

        let ident_keys: Vec<Option<String>> = ident.iter().map(|(_, key, _)| key.clone()).collect();
        let old_keys: Vec<Option<String>> =
            old.iter().map(|(_, entry)| entry.key.clone()).collect();
        let mut shared: HashSet<Option<String>> = HashSet::new();
        shared.insert(None);
        for group in [&ident_keys, &old_keys] {
            let mut counts: HashMap<&Option<String>, usize> = HashMap::new();
            for key in group {
                *counts.entry(key).or_default() += 1;
            }
            for (key, count) in counts {
                if count > 1 {
                    shared.insert(key.clone());
                }
            }
        }

        let mut ctx = AssignCtx {
            items,
            ident,
            ids,
            twins,
            shared,
            todo,
            free,
            warnings: Vec::new(),
            new_ids: Vec::new(),
            seen: &mut self.seen,
            next: &mut self.reg.next,
            where_: where_.to_string(),
        };
        ctx.run(kind, scope, lesson);

        let AssignCtx {
            ids: new_ids_map,
            warnings,
            new_ids,
            ..
        } = ctx;
        self.reg.ids = new_ids_map;
        self.warnings.extend(warnings);
        self.issued.extend(new_ids);
    }

    /// The registered lesson absent from this bake that shares most unchanged items with this
    /// unregistered one: `(old lesson, items in common, its items)`.
    fn repeats(&self, lesson: &Value) -> Option<(String, usize, usize)> {
        let own: HashSet<String> = locations(lesson)
            .into_iter()
            .filter(|location| !matches!(location, Location::Lesson))
            .filter_map(|location| location.get(lesson).map(content_digest))
            .collect();
        let mut old: IndexMap<String, HashSet<String>> = IndexMap::new();
        for entry in self.reg.ids.values() {
            if entry.status == "active" && entry.kind != "LESSON" {
                old.entry(entry.lesson.clone())
                    .or_default()
                    .insert(entry.digest.clone());
            }
        }
        let lesson_sid = str_field(lesson, "stable_id");
        if old.contains_key(lesson_sid) {
            return None;
        }
        let mut common: Vec<(usize, String)> = Vec::new();
        for (sid, digests) in &old {
            if self.lessons.contains(sid) {
                continue;
            }
            let shared = own.intersection(digests).count();
            if shared > 0 {
                common.push((shared, sid.clone()));
            }
        }
        let (count, sid) = common.into_iter().max()?;
        let total = old.get(&sid).map(HashSet::len).unwrap_or(0);
        Some((sid, count, total))
    }

    /// Retires what disappeared from the baked lessons; returns the cases only the author can settle.
    fn retire(&mut self) -> Vec<String> {
        let ids = self.reg.ids.clone();
        let gone: Vec<String> = ids
            .iter()
            .filter(|(sid, entry)| {
                entry.status == "active"
                    && self.lessons.contains(&entry.lesson)
                    && !self.seen.contains(*sid)
            })
            .map(|(sid, _)| sid.clone())
            .collect();
        let mut doubts = Vec::new();
        for (sid, where_) in &self.issued {
            let Some(new_entry) = ids.get(sid) else {
                continue;
            };
            for old in gone.iter().filter(|old| {
                ids.get(*old)
                    .map(|entry| entry.kind == new_entry.kind)
                    .unwrap_or(false)
            }) {
                let Some(old_entry) = ids.get(old) else {
                    continue;
                };
                let similarity = ratio(&new_entry.text, &old_entry.text);
                if similarity == 1.0 || (similarity >= MAYBE && old_entry.scope == new_entry.scope)
                {
                    doubts.push(format!(
                        "{where_} looks like {old} ({} alike)",
                        percent(similarity)
                    ));
                }
            }
        }
        for sid in &gone {
            if let Some(entry) = self.reg.ids.get_mut(sid) {
                entry.status = "retired".to_string();
            }
            self.warnings
                .push(format!("{sid}: item removed, ID retired"));
        }
        doubts
    }
}

#[derive(Debug, Clone, Copy)]
enum AlikeRule {
    SharesQuestions,
    SameKey,
    RatioAtLeast(f64),
}

struct AssignCtx<'a, 'b, 'c> {
    items: &'a mut [&'b mut Value],
    ident: Vec<(String, Option<String>, String)>,
    ids: IndexMap<String, RegEntry>,
    twins: HashSet<String>,
    shared: HashSet<Option<String>>,
    todo: Vec<usize>,
    free: Vec<String>,
    warnings: Vec<String>,
    new_ids: Vec<(String, String)>,
    seen: &'c mut HashSet<String>,
    next: &'c mut IndexMap<String, i64>,
    where_: String,
}

impl AssignCtx<'_, '_, '_> {
    fn take(&mut self, index: usize, sid: &str) {
        if let Some(object) = self.items[index].as_object_mut() {
            object.insert("stable_id".to_string(), Value::String(sid.to_string()));
        }
        self.todo.retain(|&value| value != index);
        self.free.retain(|value| value != sid);
    }

    fn shares_questions(&self, index: usize, sid: &str) -> bool {
        let new: HashSet<&str> = self.items[index]
            .get("items")
            .and_then(Value::as_array)
            .map(|items| {
                items
                    .iter()
                    .filter_map(|item| item.get("question").and_then(Value::as_str))
                    .collect()
            })
            .unwrap_or_default();
        let old: HashSet<&str> = self
            .ids
            .values()
            .filter(|entry| entry.scope == sid && entry.status == "active")
            .map(|entry| entry.text.as_str())
            .collect();
        let common = new.intersection(&old).count();
        common > 0 && 2 * common >= new.len().min(old.len())
    }

    fn same_item(&self, rule: AlikeRule, index: usize, sid: &str) -> bool {
        let Some(entry) = self.ids.get(sid) else {
            return false;
        };
        match rule {
            AlikeRule::SharesQuestions => self.shares_questions(index, sid),
            AlikeRule::SameKey => {
                self.ident[index].1.is_some()
                    && self.ident[index].1 == entry.key
                    && !self.shared.contains(&self.ident[index].1)
            }
            AlikeRule::RatioAtLeast(min) => ratio(&self.ident[index].2, &entry.text) >= min,
        }
    }

    fn take_most_alike(&mut self, rule: AlikeRule) {
        let mut pairs: Vec<(f64, usize, String)> = Vec::new();
        for &index in &self.todo {
            for sid in &self.free {
                let Some(entry) = self.ids.get(sid) else {
                    continue;
                };
                if self.twins.contains(&self.ident[index].2) || self.twins.contains(&entry.text) {
                    continue;
                }
                if !self.same_item(rule, index, sid) {
                    continue;
                }
                pairs.push((ratio(&self.ident[index].2, &entry.text), index, sid.clone()));
            }
        }
        pairs.sort_by(|a, b| {
            b.0.partial_cmp(&a.0)
                .unwrap_or(Ordering::Equal)
                .then(a.1.cmp(&b.1))
                .then(a.2.cmp(&b.2))
        });
        for (similarity, index, sid) in pairs {
            if self.todo.contains(&index) && self.free.contains(&sid) {
                if similarity < 1.0 {
                    let old_text = self
                        .ids
                        .get(&sid)
                        .map(|entry| entry.text.clone())
                        .unwrap_or_default();
                    self.warnings.push(format!(
                        "{}[{index}]: wording changed, kept {sid}: {} -> {}",
                        self.where_,
                        python_repr(&take40(&old_text)),
                        python_repr(&take40(&self.ident[index].2))
                    ));
                }
                self.take(index, &sid);
            }
        }
    }

    fn run(&mut self, kind: &str, scope: &str, lesson: &str) {
        // Unchanged items first.
        let snapshot = self.todo.clone();
        for index in snapshot {
            let found = self
                .free
                .iter()
                .find(|sid| {
                    self.ids
                        .get(*sid)
                        .map(|entry| entry.digest == self.ident[index].0)
                        .unwrap_or(false)
                })
                .cloned();
            if let Some(sid) = found {
                self.take(index, &sid);
            }
        }
        if kind == "EX" {
            // Adding a question changes most of the text of a short exercise: look at its
            // questions first.
            self.take_most_alike(AlikeRule::SharesQuestions);
        }
        self.take_most_alike(AlikeRule::SameKey);
        if kind != "VOC" {
            // Two short words look alike without being the same word.
            self.take_most_alike(AlikeRule::RatioAtLeast(SAME));
        }
        let snapshot = self.todo.clone();
        for index in snapshot {
            let prefix = format!("{scope}_{kind}");
            let sid = self.issue(&prefix);
            if let Some(object) = self.items[index].as_object_mut() {
                object.insert("stable_id".to_string(), Value::String(sid.clone()));
            }
            self.new_ids
                .push((sid, format!("{}[{index}]", self.where_)));
        }
        let entries: Vec<(String, RegEntry)> = self
            .items
            .iter()
            .enumerate()
            .map(|(index, item)| {
                let stable_id = item
                    .get("stable_id")
                    .and_then(Value::as_str)
                    .unwrap_or("")
                    .to_string();
                let (digest, key, text) = &self.ident[index];
                (
                    stable_id,
                    RegEntry {
                        status: "active".to_string(),
                        kind: kind.to_string(),
                        lesson: lesson.to_string(),
                        scope: scope.to_string(),
                        digest: digest.clone(),
                        key: key.clone(),
                        text: text.clone(),
                    },
                )
            })
            .collect();
        for (stable_id, entry) in entries {
            self.seen.insert(stable_id.clone());
            self.ids.insert(stable_id, entry);
        }
    }

    fn issue(&mut self, prefix: &str) -> String {
        let mut n = self.next.get(prefix).copied().unwrap_or(1);
        loop {
            let candidate = format!("{prefix}{n:02}");
            if self.ids.contains_key(&candidate) || self.seen.contains(&candidate) {
                n += 1;
            } else {
                break;
            }
        }
        self.next.insert(prefix.to_string(), n + 1);
        format!("{prefix}{n:02}")
    }
}

// ---------------------------------------------------------------------------------------
// Bake
// ---------------------------------------------------------------------------------------

fn lesson_no_of(lesson: &Value) -> u32 {
    lesson.get("lesson_no").and_then(Value::as_u64).unwrap_or(0) as u32
}

fn ensure_question_items(lesson: &mut Value) {
    let Some(reading) = lesson.get_mut("reading").and_then(Value::as_object_mut) else {
        return;
    };
    if reading.contains_key("question_items") {
        return;
    }
    let questions: Vec<String> = reading
        .get("questions")
        .and_then(Value::as_array)
        .map(|items| {
            items
                .iter()
                .filter_map(|item| item.as_str().map(str::to_string))
                .collect()
        })
        .unwrap_or_default();
    let items: Vec<Value> = questions
        .into_iter()
        .map(|question| {
            let mut map = Map::new();
            map.insert("question".to_string(), Value::String(question));
            Value::Object(map)
        })
        .collect();
    reading.insert("question_items".to_string(), Value::Array(items));
}

/// Bakes the lessons of one booklet with the default 21-booklet series profile.
pub fn bake_book(
    contracts: &[Value],
    registry: Option<&Registry>,
    prior_kanji: &str,
    accept_new_ids: bool,
) -> Result<BakeResult, BakeError> {
    bake_book_with_profile(
        contracts,
        registry,
        prior_kanji,
        accept_new_ids,
        &SeriesProfile::izumi_jlpt21(),
    )
}

/// Bakes the lessons of one booklet under a series profile (appendices and kanji target come
/// from the profile). Neither the contracts nor the registry passed in are modified.
pub fn bake_book_with_profile(
    contracts: &[Value],
    registry: Option<&Registry>,
    prior_kanji: &str,
    accept_new_ids: bool,
    profile: &SeriesProfile,
) -> Result<BakeResult, BakeError> {
    let mut lessons: Vec<Value> = contracts.to_vec();
    if lessons.is_empty() {
        return Err(BakeError::error("no lesson to bake"));
    }
    let mut errors: Vec<String> = Vec::new();
    for (index, contract) in lessons.iter().enumerate() {
        if let Err(issues) = validate_contract(contract) {
            for issue in issues {
                errors.push(format!("lesson file {}: {issue}", index + 1));
            }
        }
    }
    if !errors.is_empty() {
        return Err(BakeError::error(errors.join("\n")));
    }
    lessons.sort_by_key(lesson_no_of);
    let booklets: HashSet<(u64, String)> = lessons
        .iter()
        .map(|lesson| {
            (
                lesson
                    .get("booklet_no")
                    .and_then(Value::as_u64)
                    .unwrap_or(0),
                lesson
                    .get("jlpt_level")
                    .and_then(Value::as_str)
                    .unwrap_or("")
                    .to_string(),
            )
        })
        .collect();
    if booklets.len() > 1 {
        return Err(BakeError::error(
            "bake one booklet at a time: booklet_no and jlpt_level must be the same in every lesson",
        ));
    }
    let lesson_numbers: HashSet<u32> = lessons.iter().map(lesson_no_of).collect();
    if lesson_numbers.len() < lessons.len() {
        return Err(BakeError::error("the same lesson_no is given twice"));
    }

    for lesson in lessons.iter_mut() {
        if let Some(object) = lesson.as_object_mut() {
            if !object.contains_key("stable_id") {
                let booklet = object
                    .get("booklet_no")
                    .and_then(Value::as_u64)
                    .unwrap_or(0);
                let number = object.get("lesson_no").and_then(Value::as_u64).unwrap_or(0);
                object.insert(
                    "stable_id".to_string(),
                    Value::String(format!("B{booklet:02}_L{number:02}")),
                );
            }
        }
    }
    let lesson_ids: HashSet<String> = lessons
        .iter()
        .filter_map(|lesson| {
            lesson
                .get("stable_id")
                .and_then(Value::as_str)
                .map(str::to_string)
        })
        .collect();
    let start_registry = registry.cloned().unwrap_or_default();
    let mut issuer = Issuer::new(start_registry, lesson_ids);

    for lesson in lessons.iter_mut() {
        let at = format!("lesson {}: ", lesson_no_of(lesson));
        for problem in check_references(lesson) {
            errors.push(format!("{at}{problem}"));
        }
        ensure_question_items(lesson);
        for location in locations(lesson) {
            let kind = location.kind();
            if kind == "KNJ" {
                let default_id = location
                    .get(lesson)
                    .map(|item| kanji_stable_id(str_field(item, "char")))
                    .unwrap_or_default();
                if let Some(item) = location.get_mut(lesson).and_then(Value::as_object_mut) {
                    if !item.contains_key("stable_id") {
                        item.insert("stable_id".to_string(), Value::String(default_id));
                    }
                }
            }
            let sid = location
                .get(lesson)
                .map(|item| str_field(item, "stable_id").to_string())
                .unwrap_or_default();
            if sid.starts_with("KANJI_U") {
                let ch = location
                    .get(lesson)
                    .map(|item| str_field(item, "char"))
                    .unwrap_or("");
                if kind != "KNJ" || sid != kanji_stable_id(ch) {
                    errors.push(format!(
                        "{at}{}: stable_id {sid} belongs to another kanji",
                        location.path()
                    ));
                }
            } else if !sid.is_empty() {
                let ch = if kind == "KNJ" {
                    location
                        .get(lesson)
                        .map(|item| str_field(item, "char").to_string())
                } else {
                    None
                };
                issuer.claim(
                    &sid,
                    kind,
                    &format!("{at}{}", location.path()),
                    ch.as_deref(),
                );
            }
        }
    }
    errors.extend(issuer.errors.iter().cloned());
    if !errors.is_empty() {
        return Err(BakeError::error(errors.join("\n")));
    }

    let mut moved: Vec<(u32, String)> = Vec::new();
    for lesson in &lessons {
        if let Some((old, shared, total)) = issuer.repeats(lesson) {
            let number = lesson_no_of(lesson);
            issuer.warnings.push(format!(
                "lesson {number} gets new IDs, but {shared} of {total} items of {old} are in it. A renumbered lesson must carry stable_id {old}"
            ));
            if 2 * shared >= total {
                moved.push((number, old));
            }
        }
    }
    if !moved.is_empty() && !accept_new_ids {
        let mut lines =
            vec!["A lesson seems to have been renumbered. Nothing was saved.".to_string()];
        for (number, old) in &moved {
            lines.push(format!("lesson {number} repeats the content of {old}"));
        }
        lines.push(
            "Same lesson: write that stable_id at the top of the lesson source. Different lesson: bake again with --accept-new-ids."
                .to_string(),
        );
        return Err(BakeError::doubt(lines.join("\n")));
    }

    for lesson in lessons.iter_mut() {
        let lesson_id = str_field(lesson, "stable_id").to_string();
        let at = format!("lesson {}: ", lesson_no_of(lesson));
        issuer.reg.ids.insert(
            lesson_id.clone(),
            RegEntry {
                status: "active".to_string(),
                kind: "LESSON".to_string(),
                lesson: lesson_id.clone(),
                scope: String::new(),
                digest: String::new(),
                key: None,
                text: str_field(lesson, "title_jp").to_string(),
            },
        );
        if let Some(kanji) = lesson.get("kanji").and_then(Value::as_array) {
            for card in kanji {
                let sid = str_field(card, "stable_id").to_string();
                if !sid.starts_with("KANJI_U") {
                    let ch = str_field(card, "char").to_string();
                    issuer.reg.ids.insert(
                        sid.clone(),
                        RegEntry {
                            status: "active".to_string(),
                            kind: "KNJ".to_string(),
                            lesson: lesson_id.clone(),
                            scope: lesson_id.clone(),
                            digest: content_digest(card),
                            key: Some(ch.clone()),
                            text: ch,
                        },
                    );
                }
            }
        }
        for (name, kind) in LISTS {
            let at_name = format!("{at}{name}");
            let mut items: Vec<&mut Value> = lesson
                .get_mut(name)
                .and_then(Value::as_array_mut)
                .map(|array| array.iter_mut().collect())
                .unwrap_or_default();
            issuer.assign(&mut items, kind, &lesson_id, &lesson_id, &at_name);
        }
        for (name, kind) in SINGLES {
            let at_name = format!("{at}{name}");
            let mut items: Vec<&mut Value> = lesson
                .get_mut(name)
                .map(|item| vec![item])
                .unwrap_or_default();
            issuer.assign(&mut items, kind, &lesson_id, &lesson_id, &at_name);
        }
        let exercise_count = array_len(lesson.get("exercises"));
        for index in 0..exercise_count {
            let exercise_id = lesson
                .get("exercises")
                .and_then(|items| items.get(index))
                .map(|item| str_field(item, "stable_id").to_string())
                .unwrap_or_default();
            let has_items = lesson
                .get("exercises")
                .and_then(|items| items.get(index))
                .and_then(|item| item.get("items"))
                .is_some();
            if has_items {
                let mut items: Vec<&mut Value> = lesson
                    .get_mut("exercises")
                    .and_then(|value| value.get_mut(index))
                    .and_then(|value| value.get_mut("items"))
                    .and_then(Value::as_array_mut)
                    .map(|array| array.iter_mut().collect())
                    .unwrap_or_default();
                issuer.assign(
                    &mut items,
                    "Q",
                    &exercise_id,
                    &lesson_id,
                    &format!("{at}exercises[{index}].items"),
                );
            }
        }
        let reading_id = lesson
            .get("reading")
            .map(|reading| str_field(reading, "stable_id").to_string())
            .unwrap_or_default();
        let has_questions = lesson
            .get("reading")
            .and_then(|reading| reading.get("question_items"))
            .is_some();
        if has_questions {
            let mut items: Vec<&mut Value> = lesson
                .get_mut("reading")
                .and_then(|value| value.get_mut("question_items"))
                .and_then(Value::as_array_mut)
                .map(|array| array.iter_mut().collect())
                .unwrap_or_default();
            issuer.assign(
                &mut items,
                "Q",
                &reading_id,
                &lesson_id,
                &format!("{at}reading.question_items"),
            );
        }
    }

    let doubts = issuer.retire();
    if !doubts.is_empty() && !accept_new_ids {
        let mut lines =
            vec!["Cannot tell an edited item from a replaced one. Nothing was saved.".to_string()];
        lines.extend(doubts);
        lines.push(
            "Same item: write that stable_id into the lesson source. Different item: bake again with --accept-new-ids."
                .to_string(),
        );
        return Err(BakeError::doubt(lines.join("\n")));
    }

    let (kanji, kanji_warnings) = collect_kanji(&lessons, prior_kanji, profile);
    let appendix = build_appendix(&lessons, profile);

    let first = lessons.first().cloned().unwrap_or(Value::Null);
    let mut book = Map::new();
    book.insert(
        "bake_format".to_string(),
        Value::String(BAKE_FORMAT.to_string()),
    );
    book.insert(
        "brand".to_string(),
        first.get("brand").cloned().unwrap_or(Value::Null),
    );
    book.insert(
        "booklet_no".to_string(),
        first.get("booklet_no").cloned().unwrap_or(Value::Null),
    );
    book.insert(
        "jlpt_level".to_string(),
        first.get("jlpt_level").cloned().unwrap_or(Value::Null),
    );
    book.insert("lessons".to_string(), Value::Array(lessons));
    book.insert("kanji".to_string(), kanji);
    book.insert("appendix".to_string(), appendix);

    let mut warnings = issuer.warnings.clone();
    warnings.extend(kanji_warnings);
    Ok(BakeResult {
        book: Value::Object(book),
        registry: issuer.reg.clone(),
        warnings,
    })
}

fn collect_kanji(lessons: &[Value], prior: &str, profile: &SeriesProfile) -> (Value, Vec<String>) {
    let mut known: Vec<char> = Vec::new();
    for ch in prior.chars() {
        if !known.contains(&ch) {
            known.push(ch);
        }
    }
    let start = known.len();
    let mut taught: Vec<Value> = Vec::new();
    let mut warnings: Vec<String> = Vec::new();
    for lesson in lessons {
        let number = lesson_no_of(lesson);
        let kanji = lesson.get("kanji").and_then(Value::as_array);
        if let Some(cards) = kanji {
            for card in cards {
                let ch_str = str_field(card, "char");
                let Some(ch) = ch_str.chars().next() else {
                    continue;
                };
                if known.contains(&ch) {
                    warnings.push(format!("lesson {number}: kanji {ch} was already taught"));
                    continue;
                }
                known.push(ch);
                let mut entry = Map::new();
                entry.insert("no".to_string(), Value::from(known.len()));
                entry.insert("char".to_string(), Value::String(ch.to_string()));
                entry.insert(
                    "stable_id".to_string(),
                    card.get("stable_id").cloned().unwrap_or(Value::Null),
                );
                entry.insert("lesson_no".to_string(), Value::from(number));
                taught.push(Value::Object(entry));
            }
        }
    }
    let prior_text: String = known.iter().take(start).collect();
    let mut out = Map::new();
    out.insert("prior".to_string(), Value::String(prior_text));
    out.insert("taught".to_string(), Value::Array(taught));
    out.insert("total".to_string(), Value::from(known.len()));
    out.insert(
        "series_target".to_string(),
        Value::from(profile.kanji_target),
    );
    (Value::Object(out), warnings)
}

/// Data of the appendices (A-F for the IZUMI series). C lists the verbs only: the contract
/// holds no conjugated forms.
fn build_appendix(lessons: &[Value], profile: &SeriesProfile) -> Value {
    let mut buckets: IndexMap<String, Vec<Value>> = IndexMap::new();
    for appendix in &profile.appendices {
        buckets.insert(appendix.code.clone(), Vec::new());
    }
    let codes: Vec<String> = buckets.keys().cloned().collect();
    let has = |code: &str| codes.iter().any(|item| item == code);

    for lesson in lessons {
        let number = lesson_no_of(lesson);
        let reading = lesson.get("reading").cloned().unwrap_or(Value::Null);

        let vocabulary = lesson.get("vocabulary").and_then(Value::as_array);
        if let Some(words) = vocabulary {
            for word in words {
                let word_ruby = str_field(word, "word_ruby");
                let mut row = Map::new();
                row.insert(
                    "stable_id".to_string(),
                    word.get("stable_id").cloned().unwrap_or(Value::Null),
                );
                row.insert(
                    "word_ruby".to_string(),
                    Value::String(word_ruby.to_string()),
                );
                row.insert(
                    "reading".to_string(),
                    Value::String(reading_text(word_ruby)),
                );
                row.insert(
                    "meaning".to_string(),
                    Value::String(str_field(word, "meaning").to_string()),
                );
                row.insert("lesson_no".to_string(), Value::from(number));
                let row_value = Value::Object(row);
                if has("A") {
                    if let Some(bucket) = buckets.get_mut("A") {
                        bucket.push(row_value.clone());
                    }
                }
                if has("C") {
                    let group = str_field(word, "group");
                    let group = group.trim().to_lowercase();
                    if group.starts_with("động từ") {
                        if let Some(bucket) = buckets.get_mut("C") {
                            bucket.push(row_value);
                        }
                    }
                }
            }
        }

        if let Some(points) = lesson.get("grammar_points").and_then(Value::as_array) {
            let rows: Vec<Value> = points
                .iter()
                .map(|point| {
                    let mut row = Map::new();
                    row.insert(
                        "stable_id".to_string(),
                        point.get("stable_id").cloned().unwrap_or(Value::Null),
                    );
                    row.insert(
                        "pattern".to_string(),
                        Value::String(str_field(point, "pattern").to_string()),
                    );
                    row.insert(
                        "explanation".to_string(),
                        Value::String(str_field(point, "explanation").to_string()),
                    );
                    row.insert("lesson_no".to_string(), Value::from(number));
                    Value::Object(row)
                })
                .collect();
            if let Some(bucket) = buckets.get_mut("B") {
                bucket.extend(rows);
            }
        }

        if let Some(cards) = lesson.get("kanji").and_then(Value::as_array) {
            let rows: Vec<Value> = cards
                .iter()
                .map(|card| {
                    let mut row = Map::new();
                    row.insert(
                        "stable_id".to_string(),
                        card.get("stable_id").cloned().unwrap_or(Value::Null),
                    );
                    row.insert(
                        "char".to_string(),
                        Value::String(str_field(card, "char").to_string()),
                    );
                    row.insert(
                        "meaning".to_string(),
                        Value::String(str_field(card, "meaning").to_string()),
                    );
                    row.insert(
                        "on".to_string(),
                        Value::String(str_field(card, "on").to_string()),
                    );
                    row.insert(
                        "kun".to_string(),
                        Value::String(str_field(card, "kun").to_string()),
                    );
                    let words: Vec<Value> = card
                        .get("compounds")
                        .and_then(Value::as_array)
                        .map(|compounds| {
                            compounds
                                .iter()
                                .filter_map(|compound| {
                                    compound.as_array().and_then(|parts| parts.first()).cloned()
                                })
                                .collect()
                        })
                        .unwrap_or_default();
                    row.insert("words".to_string(), Value::Array(words));
                    row.insert("lesson_no".to_string(), Value::from(number));
                    Value::Object(row)
                })
                .collect();
            if let Some(bucket) = buckets.get_mut("D") {
                bucket.extend(rows);
            }
        }

        if let Some(dialogues) = lesson.get("dialogues").and_then(Value::as_array) {
            let rows: Vec<Value> = dialogues
                .iter()
                .map(|dialogue| {
                    let mut row = Map::new();
                    row.insert(
                        "stable_id".to_string(),
                        dialogue.get("stable_id").cloned().unwrap_or(Value::Null),
                    );
                    row.insert(
                        "audio_track".to_string(),
                        Value::String(str_field(dialogue, "audio_track").to_string()),
                    );
                    row.insert(
                        "title".to_string(),
                        Value::String(str_field(dialogue, "title").to_string()),
                    );
                    row.insert(
                        "lines".to_string(),
                        dialogue
                            .get("lines")
                            .cloned()
                            .unwrap_or_else(|| Value::Array(Vec::new())),
                    );
                    row.insert("lesson_no".to_string(), Value::from(number));
                    Value::Object(row)
                })
                .collect();
            if let Some(bucket) = buckets.get_mut("E") {
                bucket.extend(rows);
            }
        }

        let mut sources: Vec<(String, Value, Vec<Value>)> = Vec::new();
        for (section, code, index) in exercise_labels(lesson) {
            let exercise = lesson
                .get("exercises")
                .and_then(|items| items.get(index))
                .cloned()
                .unwrap_or(Value::Null);
            let items = exercise
                .get("items")
                .and_then(Value::as_array)
                .cloned()
                .unwrap_or_default();
            sources.push((format!("{section}-{code}"), exercise, items));
        }
        let reading_items = reading
            .get("question_items")
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_default();
        sources.push(("Bài đọc".to_string(), reading, reading_items));

        for (label, owner, items) in sources {
            let mut answers: Vec<Value> = Vec::new();
            for (position, question) in items.iter().enumerate() {
                if question.get("answer").is_none() {
                    continue;
                }
                let mut answer = Map::new();
                answer.insert("no".to_string(), Value::from(position + 1));
                for key in ["stable_id", "answer", "explanation"] {
                    if let Some(value) = question.get(key) {
                        answer.insert(key.to_string(), value.clone());
                    }
                }
                answers.push(Value::Object(answer));
            }
            let open_answer = owner
                .get("open_answer")
                .and_then(Value::as_bool)
                .unwrap_or(false);
            if !answers.is_empty() || open_answer {
                let mut row = Map::new();
                row.insert(
                    "stable_id".to_string(),
                    owner.get("stable_id").cloned().unwrap_or(Value::Null),
                );
                row.insert("label".to_string(), Value::String(label));
                row.insert("lesson_no".to_string(), Value::from(number));
                row.insert("open_answer".to_string(), Value::Bool(open_answer));
                row.insert("items".to_string(), Value::Array(answers));
                if let Some(bucket) = buckets.get_mut("F") {
                    bucket.push(Value::Object(row));
                }
            }
        }
    }

    let mut out = Map::new();
    for (code, rows) in buckets {
        out.insert(code, Value::Array(rows));
    }
    Value::Object(out)
}

/// Reads a baked book (`bake_format == "1.0"`) for `preflight` and `--prior`.
pub fn load_baked_book(path: &Path) -> Result<Value, BakeError> {
    let book = read_json_file(path).map_err(BakeError::error)?;
    let Some(object) = book.as_object() else {
        return Err(BakeError::error(format!(
            "{} is not a baked book of format {BAKE_FORMAT} (run izumi-book bake)",
            path.display()
        )));
    };
    let format_ok = object.get("bake_format").and_then(Value::as_str) == Some(BAKE_FORMAT);
    let has_keys = ["lessons", "kanji", "appendix"]
        .iter()
        .all(|key| object.contains_key(*key));
    if !format_ok || !has_keys {
        return Err(BakeError::error(format!(
            "{} is not a baked book of format {BAKE_FORMAT} (run izumi-book bake)",
            path.display()
        )));
    }
    let parts_ok = object.get("booklet_no").is_some()
        && object.get("jlpt_level").is_some()
        && object
            .get("kanji")
            .and_then(Value::as_object)
            .map(|kanji| {
                ["prior", "taught", "total"]
                    .iter()
                    .all(|k| kanji.contains_key(*k))
            })
            .unwrap_or(false)
        && object
            .get("appendix")
            .and_then(Value::as_object)
            .map(|appendix| {
                "ABCDEF"
                    .chars()
                    .all(|code| appendix.contains_key(&code.to_string()))
            })
            .unwrap_or(false);
    let lessons = object.get("lessons").and_then(Value::as_array);
    let Some(lessons) = lessons.filter(|items| !items.is_empty()) else {
        return Err(BakeError::error(if !parts_ok {
            format!("{} is damaged: bake the book again", path.display())
        } else {
            format!("{} has no lesson", path.display())
        }));
    };
    if !parts_ok {
        return Err(BakeError::error(format!(
            "{} is damaged: bake the book again",
            path.display()
        )));
    }
    for (index, lesson) in lessons.iter().enumerate() {
        if let Err(issues) = validate_contract(lesson) {
            return Err(BakeError::error(format!(
                "{}: lesson {}: {}",
                path.display(),
                index + 1,
                issues.join("; ")
            )));
        }
        if lesson
            .get("reading")
            .and_then(|reading| reading.get("question_items"))
            .is_none()
        {
            return Err(BakeError::error(format!(
                "{}: lesson {} was not baked",
                path.display(),
                index + 1
            )));
        }
    }
    Ok(book)
}

/// Characters taught by earlier booklets, in order (`--prior`).
pub fn prior_kanji_from_books(books: &[Value]) -> String {
    let mut out = String::new();
    for book in books {
        if let Some(taught) = book
            .get("kanji")
            .and_then(|kanji| kanji.get("taught"))
            .and_then(Value::as_array)
        {
            for card in taught {
                if let Some(ch) = card.get("char").and_then(Value::as_str) {
                    out.push_str(ch);
                }
            }
        }
    }
    out
}

/// Default audio engine of every series.
pub fn allowed_audio_engine() -> &'static str {
    AUDIO_ENGINE
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    use std::path::PathBuf;

    fn sample_dir() -> PathBuf {
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../examples/sample_publication")
    }

    fn sample_lessons() -> Vec<Value> {
        vec![
            read_json_file(&sample_dir().join("lesson_01.json")).expect("lesson_01"),
            read_json_file(&sample_dir().join("lesson_02.json")).expect("lesson_02"),
        ]
    }

    fn entity_ids(book: &Value) -> Vec<String> {
        let mut out = Vec::new();
        if let Some(lessons) = book.get("lessons").and_then(Value::as_array) {
            for lesson in lessons {
                for (_, item) in iter_entities(lesson) {
                    if let Some(sid) = item.get("stable_id").and_then(Value::as_str) {
                        out.push(sid.to_string());
                    }
                }
            }
        }
        out
    }

    fn vocab_ids(result: &BakeResult, lesson: usize) -> IndexMap<String, String> {
        let mut out = IndexMap::new();
        let words = result.book["lessons"][lesson]["vocabulary"]
            .as_array()
            .expect("vocabulary");
        for word in words {
            out.insert(
                str_field(word, "word_ruby").to_string(),
                str_field(word, "stable_id").to_string(),
            );
        }
        out
    }

    #[test]
    fn ratio_matches_python_difflib() {
        // Reference values from Python 3.15 difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
        let cases: [(&str, &str, f64); 7] = [
            ("", "", 1.0),
            ("abc", "abc", 1.0),
            ("abcd", "abce", 0.75),
            ("日本語{にほんご}", "日本語{ニホンゴ}", 0.5555555555555556),
            (
                "Viết ba câu tự giới thiệu bản thân.",
                "Viết lịch cuối tuần của gia đình bạn.",
                0.5277777777777778,
            ),
            (
                "学生{がくせい} 先生{せんせい}",
                "学生{がくせい} 先生{せんせい}です",
                0.9444444444444444,
            ),
            ("土曜日{どようび}", "水曜日{すいようび}", 0.7368421052631579),
        ];
        for (a, b, expected) in cases {
            let got = ratio(a, b);
            assert!(
                (got - expected).abs() < 1e-12,
                "ratio({a:?}, {b:?}) = {got}, expected {expected}"
            );
        }
    }

    #[test]
    fn python_json_helpers_match_expected_shapes() {
        assert_eq!(python_json_escape("a\"b\\c\n"), "\"a\\\"b\\\\c\\n\"");
        assert_eq!(python_repr("xin chào"), "'xin chào'");
        assert_eq!(python_repr("it's"), "\"it's\"");
        assert_eq!(
            python_repr_list(&["a".to_string(), "b".to_string()]),
            "['a', 'b']"
        );
        assert_eq!(python_float_repr(1.0), "1.0");
        assert_eq!(python_float_repr(0.5), "0.5");
        let value = json!({"b": 2, "a": [1, "x", null, true]});
        assert_eq!(
            canonical_python_json(&value, true),
            "{\"a\": [1, \"x\", null, true], \"b\": 2}"
        );
    }

    #[test]
    fn content_digest_matches_python_bake() {
        // Golden digests computed with `izumi_book.bake._digest` (Python).
        assert_eq!(
            content_digest(&json!({"question": "（　）に何{なに}を入れますか。", "answer": "は"})),
            "9837f1e590d5671c"
        );
        assert_eq!(
            content_digest(
                &json!({"group": "Danh từ", "word_ruby": "日本語{にほんご}", "meaning": "tiếng Nhật", "note": ""})
            ),
            "5de6b937219f842d"
        );
        // A stable_id never changes the digest.
        assert_eq!(
            content_digest(
                &json!({"question": "（　）に何{なに}を入れますか。", "answer": "は", "stable_id": "B01_L01_EX01_Q01"})
            ),
            "9837f1e590d5671c"
        );
    }

    #[test]
    fn ruby_text_helpers_strip_and_read() {
        assert_eq!(base_text("日本語{にほんご}です"), "日本語です");
        assert_eq!(reading_text("日本語{にほんご}です"), "にほんごです");
        assert_eq!(
            base_text("学生{がくせい}は学生{がくせい}です"),
            "学生は学生です"
        );
        assert_eq!(plain(&json!("abc")), "abc");
        assert_eq!(
            plain(&json!([{"text": "a", "tone": "alert"}, {"text": "b"}])),
            "ab"
        );
    }

    #[test]
    fn bake_labels_every_entity_once_and_is_repeatable() {
        let source = sample_lessons();
        let before = source.clone();
        let first = bake_book(&source, None, "", false).expect("bake");
        assert_eq!(source, before, "the source contracts must not be modified");
        let ids = entity_ids(&first.book);
        let unique: HashSet<&String> = ids.iter().collect();
        assert_eq!(ids.len(), unique.len());
        for expected in [
            "B01_L01",
            "B01_L01_VOC05",
            "B01_L01_EX01_Q02",
            "B01_L01_RDG01_Q01",
            "KANJI_U65E5",
        ] {
            assert!(ids.iter().any(|sid| sid == expected), "missing {expected}");
        }
        let registry = first.registry.clone();
        let again = bake_book(&source, Some(&first.registry), "", false).expect("rebake");
        assert_eq!(again.book, first.book);
        assert_eq!(again.registry, registry);
        assert!(again.warnings.is_empty(), "{:?}", again.warnings);
        assert_eq!(
            first.registry, registry,
            "registry passed in is not modified"
        );
    }

    #[test]
    fn inserting_deleting_and_reordering_keeps_old_ids() {
        let first = bake_book(&sample_lessons(), None, "", false).expect("bake");
        let old = vocab_ids(&first, 0);
        let mut changed = sample_lessons();
        let new_word =
            json!({"group": "Danh từ", "word_ruby": "駅{えき}", "meaning": "nhà ga", "note": ""});
        {
            let vocab = changed[0]["vocabulary"].as_array_mut().expect("vocab");
            let removed = vocab.remove(1);
            assert_eq!(str_field(&removed, "word_ruby"), "学生{がくせい}");
            let mut reordered = vec![new_word.clone()];
            reordered.extend(vocab.drain(..).rev());
            changed[0]["vocabulary"] = Value::Array(reordered);
        }
        {
            let items = changed[0]["exercises"][0]["items"]
                .as_array_mut()
                .expect("items");
            items.insert(
                0,
                json!({"question": "ジョン ／ 会社員{かいしゃいん}", "answer": "ジョンさんは会社員{かいしゃいん}です。"}),
            );
        }
        let second = bake_book(&changed, Some(&first.registry), "", false).expect("bake 2");
        let now = vocab_ids(&second, 0);
        for (word, sid) in &now {
            if word != "駅{えき}" {
                assert_eq!(Some(sid), old.get(word), "word {word}");
            }
        }
        assert_eq!(
            now.get("駅{えき}").map(String::as_str),
            Some("B01_L01_VOC06")
        );
        let item_ids: Vec<String> = second.book["lessons"][0]["exercises"][0]["items"]
            .as_array()
            .expect("items")
            .iter()
            .map(|item| str_field(item, "stable_id").to_string())
            .collect();
        assert_eq!(
            item_ids,
            vec!["B01_L01_EX01_Q03", "B01_L01_EX01_Q01", "B01_L01_EX01_Q02"]
        );
        let retired = old.get("学生{がくせい}").expect("retired id");
        assert_eq!(second.registry.ids[retired].status, "retired");
        assert!(second.warnings.iter().any(|w| w.contains(retired)));

        let third = bake_book(&sample_lessons(), Some(&second.registry), "", true).expect("bake 3");
        assert_eq!(
            vocab_ids(&third, 0)
                .get("学生{がくせい}")
                .map(String::as_str),
            Some("B01_L01_VOC07")
        );
    }

    #[test]
    fn fixing_an_answer_or_a_typo_keeps_the_id() {
        let first = bake_book(&sample_lessons(), None, "", false).expect("bake");
        let mut fixed = sample_lessons();
        fixed[0]["exercises"][0]["items"][0]["answer"] =
            json!("はい、ゆいさんは学生{がくせい}です。");
        fixed[0]["vocabulary"][0]["word_ruby"] = json!("日本語{ニホンゴ}");
        let passage =
            str_field(&fixed[0]["reading"], "passage_ruby").replace("毎日", "まいにち毎日");
        fixed[0]["reading"]["passage_ruby"] = json!(passage);
        let second = bake_book(&fixed, Some(&first.registry), "", false).expect("bake 2");
        assert_eq!(entity_ids(&second.book), entity_ids(&first.book));
        assert_eq!(second.warnings.len(), 2, "{:?}", second.warnings);
        assert!(second.warnings.iter().all(|w| w.starts_with("lesson 1:")));
        assert!(second
            .warnings
            .iter()
            .all(|w| w.contains("wording changed")));
    }

    #[test]
    fn bake_asks_when_an_item_may_be_edited_or_replaced() {
        let first = bake_book(&sample_lessons(), None, "", false).expect("bake");
        let mut changed = sample_lessons();
        changed[1]["writing"]["prompt"] = json!("Viết lịch cuối tuần của gia đình bạn.");
        let doubt = bake_book(&changed, Some(&first.registry), "", false).expect_err("doubt");
        assert!(doubt.doubt, "{doubt:?}");
        assert!(doubt.message.contains("B01_L02_WRT01"), "{}", doubt.message);
        assert_eq!(first.registry.ids["B01_L02_WRT01"].status, "active");
        let other = bake_book(&changed, Some(&first.registry), "", true).expect("accepted");
        assert_eq!(
            str_field(&other.book["lessons"][1]["writing"], "stable_id"),
            "B01_L02_WRT02"
        );
        changed[1]["writing"]["stable_id"] = json!("B01_L02_WRT01");
        let same = bake_book(&changed, Some(&first.registry), "", false).expect("same id");
        assert_eq!(
            str_field(&same.book["lessons"][1]["writing"], "stable_id"),
            "B01_L02_WRT01"
        );
        let retired = bake_book(&changed, Some(&other.registry), "", false).expect_err("retired");
        assert!(retired.message.contains("retired"), "{}", retired.message);
    }

    #[test]
    fn source_ids_win_and_duplicates_or_foreign_kinds_are_refused() {
        let mut contracts = sample_lessons();
        contracts[0]["vocabulary"][2]["stable_id"] = json!("B01_L01_VOC09");
        let result = bake_book(&contracts, None, "", false).expect("bake");
        let ids: Vec<String> = vocab_ids(&result, 0).into_values().collect();
        assert_eq!(
            ids,
            vec![
                "B01_L01_VOC10",
                "B01_L01_VOC11",
                "B01_L01_VOC09",
                "B01_L01_VOC12",
                "B01_L01_VOC13"
            ]
        );
        contracts[1]["vocabulary"][0]["stable_id"] = json!("B01_L01_VOC09");
        let duplicate = bake_book(&contracts, None, "", false).expect_err("duplicate");
        assert!(
            duplicate.message.contains("used twice"),
            "{}",
            duplicate.message
        );

        let mut wrong_kind = sample_lessons();
        wrong_kind[0]["grammar_points"][0]["stable_id"] = json!("B01_L01_VOC09");
        let refused = bake_book(&wrong_kind, Some(&result.registry), "", false).expect_err("kind");
        assert!(refused.message.contains("VOC"), "{}", refused.message);
    }

    #[test]
    fn baking_one_lesson_does_not_retire_the_others() {
        let first = bake_book(&sample_lessons(), None, "", false).expect("bake");
        let second =
            bake_book(&sample_lessons()[..1], Some(&first.registry), "", false).expect("bake 1");
        assert!(second
            .registry
            .ids
            .values()
            .all(|entry| entry.status == "active"));
    }

    #[test]
    fn broken_lessons_are_refused_with_a_reason() {
        type Mutation = Box<dyn Fn(&mut Value)>;
        let mutations: Vec<(&str, Mutation)> = vec![
            (
                "illustration",
                Box::new(|c| c["exercises"][0]["illustration"] = json!("9-99")),
            ),
            (
                "audio_ref",
                Box::new(|c| c["exercises"][0]["items"][0]["audio_ref"] = json!("9-99")),
            ),
            (
                "question_items",
                Box::new(|c| {
                    if let Some(questions) = c["reading"]["questions"].as_array_mut() {
                        questions.reverse();
                    }
                }),
            ),
            (
                "title_jp",
                Box::new(|c| {
                    c.as_object_mut().expect("object").remove("title_jp");
                }),
            ),
            ("one booklet", Box::new(|c| c["booklet_no"] = json!(2))),
        ];
        for (expected, mutate) in mutations {
            let mut contracts = sample_lessons();
            mutate(&mut contracts[0]);
            let error = bake_book(&contracts, None, "", false).expect_err(expected);
            assert!(
                error.message.contains(expected),
                "expected '{expected}' in {}",
                error.message
            );
        }
    }

    #[test]
    fn kanji_accumulate_over_lessons_and_books() {
        let book = bake_book(&sample_lessons(), None, "山川", false)
            .expect("bake")
            .book;
        assert_eq!(book["kanji"]["total"], 12);
        assert_eq!(book["kanji"]["series_target"], 640);
        let taught: String = book["kanji"]["taught"]
            .as_array()
            .expect("taught")
            .iter()
            .filter_map(|card| card.get("char").and_then(Value::as_str))
            .collect();
        assert_eq!(taught, "日本人学生月火水木金");
        assert_eq!(book["kanji"]["taught"][0]["no"], 3);
        let repeated = bake_book(&sample_lessons(), None, "月", false).expect("bake 2");
        assert_eq!(repeated.book["kanji"]["total"], 10);
        assert!(repeated.warnings.iter().any(|w| w.contains('月')));
    }

    #[test]
    fn appendix_is_collected_from_the_lessons() {
        let book = bake_book(&sample_lessons(), None, "", false)
            .expect("bake")
            .book;
        let appendix = book["appendix"].as_object().expect("appendix");
        let counts: Vec<usize> = appendix
            .values()
            .map(|rows| rows.as_array().map(Vec::len).unwrap_or(0))
            .collect();
        assert_eq!(counts, vec![10, 3, 2, 10, 2, 5]);
        assert_eq!(appendix["A"][5]["reading"], "げつようび");
        let labels: Vec<(String, bool)> = appendix["F"]
            .as_array()
            .expect("F")
            .iter()
            .take(3)
            .map(|row| {
                (
                    row["label"].as_str().unwrap_or("").to_string(),
                    row["open_answer"].as_bool().unwrap_or(false),
                )
            })
            .collect();
        assert_eq!(
            labels,
            vec![
                ("5-A".to_string(), false),
                ("7-A".to_string(), true),
                ("Bài đọc".to_string(), false)
            ]
        );
    }

    #[test]
    fn repeated_questions_are_never_matched_by_guess() {
        let drill = |answers: &[&str]| {
            let mut contracts = sample_lessons();
            let items: Vec<Value> = answers
                .iter()
                .map(|answer| json!({"question": "（　）に何{なに}を入れますか。", "answer": answer}))
                .collect();
            contracts[0]["exercises"][0]["items"] = Value::Array(items);
            contracts
        };
        let first = bake_book(&drill(&["は", "を", "に"]), None, "", false).expect("bake");
        let doubt =
            bake_book(&drill(&["が", "に"]), Some(&first.registry), "", false).expect_err("doubt");
        assert!(
            doubt.doubt && doubt.message.contains("EX01_Q0"),
            "{}",
            doubt.message
        );
        let same = bake_book(
            &drill(&["に", "は", "を"]),
            Some(&first.registry),
            "",
            false,
        )
        .expect("same");
        let suffix: Vec<String> = same.book["lessons"][0]["exercises"][0]["items"]
            .as_array()
            .expect("items")
            .iter()
            .map(|item| {
                str_field(item, "stable_id")
                    .chars()
                    .rev()
                    .take(3)
                    .collect::<String>()
                    .chars()
                    .rev()
                    .collect()
            })
            .collect();
        assert_eq!(suffix, vec!["Q03", "Q01", "Q02"]);
    }

    #[test]
    fn exercises_that_differ_only_in_example_are_never_matched_by_guess() {
        let two = |a: Option<&str>, b: Option<&str>| {
            let mut contracts = sample_lessons();
            let mut exercises = Vec::new();
            for example in [a, b].into_iter().flatten() {
                exercises.push(json!({"section": 5, "level": 1, "prompt": "Nói theo mẫu.", "example": example}));
            }
            contracts[0]["exercises"] = Value::Array(exercises);
            contracts
        };
        let first = bake_book(&two(Some("AAAA"), Some("BBBB")), None, "", false).expect("bake");
        let swapped = bake_book(
            &two(Some("BBBB"), Some("AAAA")),
            Some(&first.registry),
            "",
            false,
        )
        .expect("swapped")
        .book["lessons"][0]["exercises"]
            .clone();
        let ids: Vec<String> = swapped
            .as_array()
            .expect("exercises")
            .iter()
            .map(|e| str_field(e, "stable_id").to_string())
            .collect();
        assert_eq!(ids, vec!["B01_L01_EX02", "B01_L01_EX01"]);
        for (a, b) in [(Some("BBBB!"), Some("AAAA!")), (None, Some("BBBB!"))] {
            let doubt = bake_book(&two(a, b), Some(&first.registry), "", false).expect_err("doubt");
            assert!(
                doubt.doubt && doubt.message.contains("B01_L01_EX01"),
                "{}",
                doubt.message
            );
        }
    }

    #[test]
    fn a_prompt_used_twice_does_not_identify_an_exercise() {
        let two = |qs: &[&str]| {
            let mut contracts = sample_lessons();
            let exercises: Vec<Value> = qs
                .iter()
                .map(|q| json!({"section": 5, "level": 1, "prompt": "Nói theo mẫu.", "items": [{"question": q}]}))
                .collect();
            contracts[0]["exercises"] = Value::Array(exercises);
            contracts
        };
        let first = bake_book(
            &two(&["学校{がっこう}はどこですか。", "いま何時{なんじ}ですか。"]),
            None,
            "",
            false,
        )
        .expect("bake");
        let doubt = bake_book(
            &two(&["これはだれの本{ほん}ですか。", "きのう雨{あめ}でしたか。"]),
            Some(&first.registry),
            "",
            false,
        )
        .expect_err("doubt");
        assert!(
            doubt.doubt && doubt.message.contains("EX0"),
            "{}",
            doubt.message
        );
    }

    #[test]
    fn an_id_cannot_be_taken_from_a_lesson_outside_this_bake() {
        let first = bake_book(&sample_lessons(), None, "", false).expect("bake");
        let mut lesson = sample_lessons()[0].clone();
        lesson["vocabulary"][0]["stable_id"] = json!("B01_L02_VOC01");
        let error = bake_book(&[lesson], Some(&first.registry), "", false).expect_err("refused");
        assert!(
            error.message.contains("not in this bake"),
            "{}",
            error.message
        );
    }

    #[test]
    fn renumbering_a_lesson_is_noticed_and_can_keep_the_ids() {
        let first = bake_book(&sample_lessons(), None, "", false).expect("bake");
        let mut contracts = sample_lessons();
        contracts[1]["lesson_no"] = json!(3);
        let doubt = bake_book(&contracts, Some(&first.registry), "", false).expect_err("doubt");
        assert!(
            doubt.doubt && doubt.message.contains("B01_L02"),
            "{}",
            doubt.message
        );
        let only_second = [contracts[1].clone()];
        let doubt_single =
            bake_book(&only_second, Some(&first.registry), "", false).expect_err("doubt");
        assert!(doubt_single.doubt && doubt_single.message.contains("B01_L02"));
        let accepted = bake_book(&contracts, Some(&first.registry), "", true).expect("accepted");
        assert!(accepted.warnings.iter().any(|w| w.contains("B01_L02")));
        contracts[1]["stable_id"] = json!("B01_L02");
        let kept = bake_book(&contracts, Some(&first.registry), "", false).expect("kept");
        assert_eq!(entity_ids(&kept.book), entity_ids(&first.book));
    }

    #[test]
    fn the_same_lesson_twice_is_refused() {
        let mut contracts = sample_lessons();
        contracts[1]["lesson_no"] = json!(1);
        let error = bake_book(&contracts, None, "", false).expect_err("duplicate");
        assert!(error.message.contains("given twice"), "{}", error.message);
    }

    #[test]
    fn moving_an_item_to_another_lesson_is_questioned() {
        let first = bake_book(&sample_lessons(), None, "", false).expect("bake");
        let mut contracts = sample_lessons();
        let moved = contracts[0]["vocabulary"]
            .as_array_mut()
            .and_then(|v| v.pop())
            .expect("vocab");
        contracts[1]["vocabulary"]
            .as_array_mut()
            .expect("vocab")
            .push(moved);
        let doubt = bake_book(&contracts, Some(&first.registry), "", false).expect_err("doubt");
        assert!(
            doubt.doubt && doubt.message.contains("B01_L01_VOC05"),
            "{}",
            doubt.message
        );
    }

    #[test]
    fn short_words_that_look_alike_are_not_the_same_word() {
        let first = bake_book(&sample_lessons(), None, "", false).expect("bake");
        let mut contracts = sample_lessons();
        contracts[1]["vocabulary"][1]["word_ruby"] = json!("土曜日{どようび}");
        let doubt = bake_book(&contracts, Some(&first.registry), "", false).expect_err("doubt");
        assert!(
            doubt.doubt && doubt.message.contains("B01_L02_VOC02"),
            "{}",
            doubt.message
        );
    }

    #[test]
    fn damaged_counter_never_issues_an_id_in_use() {
        let first = bake_book(&sample_lessons(), None, "", false).expect("bake");
        let mut registry = first.registry.clone();
        registry.next.insert("B01_L01_VOC".to_string(), 1);
        let mut contracts = sample_lessons();
        contracts[0]["vocabulary"]
            .as_array_mut()
            .expect("vocab")
            .push(json!({"group": "Danh từ", "word_ruby": "駅{えき}", "meaning": "nhà ga", "note": ""}));
        let result = bake_book(&contracts, Some(&registry), "", false).expect("bake");
        let ids: Vec<String> = vocab_ids(&result, 0).into_values().collect();
        assert_eq!(ids.last().map(String::as_str), Some("B01_L01_VOC06"));
    }

    #[test]
    fn kanji_ids_are_one_per_character() {
        let mut contracts = sample_lessons();
        contracts[0]["kanji"][0]["stable_id"] = json!("B01_L01_KNJ01");
        let first = bake_book(&contracts, None, "", false).expect("bake");
        contracts[0]["kanji"][0]["stable_id"] = json!("KANJI_U65E5");
        contracts[0]["kanji"][1]["stable_id"] = json!("B01_L01_KNJ01");
        let error = bake_book(&contracts, Some(&first.registry), "", false).expect_err("kanji");
        assert!(error.message.contains('日'), "{}", error.message);

        let mut wrong = sample_lessons();
        wrong[0]["vocabulary"][0]["stable_id"] = json!("KANJI_U65E5");
        let error = bake_book(&wrong, None, "", false).expect_err("another kanji");
        assert!(error.message.contains("another kanji"), "{}", error.message);
    }

    #[test]
    fn exercise_letters_do_not_collide() {
        let mut made = vec![json!({"code": "B"}), json!({}), json!({})];
        made.extend((0..25).map(|_| json!({})));
        let lesson = json!({"exercises": made});
        let letters: Vec<String> = exercise_labels(&lesson)
            .into_iter()
            .map(|(_, code, _)| code)
            .collect();
        assert_eq!(&letters[..3], &["B", "A", "C"]);
        assert_eq!(&letters[letters.len() - 2..], &["AA", "AB"]);
        let unique: HashSet<&String> = letters.iter().collect();
        assert_eq!(letters.len(), unique.len());
    }

    #[test]
    fn registry_lock_refuses_a_second_bake() {
        let dir = std::env::temp_dir().join(format!("izumi_lock_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        let registry = dir.join("ids.json");
        let guard = registry_lock(&registry).expect("first lock");
        let second = registry_lock(&registry).expect_err("second lock");
        assert!(
            second.message.contains("another bake"),
            "{}",
            second.message
        );
        drop(guard);
        let _ = registry_lock(&registry).expect("lock released");
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn write_registry_is_atomic_and_valid_json() {
        let dir = std::env::temp_dir().join(format!("izumi_write_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        let path = dir.join("nested").join("ids.json");
        let registry = Registry::new();
        write_registry(&registry, &path).expect("write");
        let text = fs::read_to_string(&path).expect("read");
        assert!(text.ends_with('\n'));
        let loaded = load_registry(&path).expect("load");
        assert_eq!(loaded, registry);
        assert!(fs::read_dir(path.parent().expect("parent")).is_ok());
        let leftovers: Vec<String> = fs::read_dir(path.parent().expect("parent"))
            .expect("dir")
            .filter_map(|entry| entry.ok())
            .map(|entry| entry.file_name().to_string_lossy().to_string())
            .filter(|name| name.ends_with(".tmp"))
            .collect();
        assert!(leftovers.is_empty(), "{leftovers:?}");

        let broken = dir.join("broken.json");
        fs::write(&broken, "{\"registry_format\": 2}").expect("write broken");
        assert!(load_registry(&broken).is_err());
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn damaged_registry_is_refused() {
        let dir = std::env::temp_dir().join(format!("izumi_damaged_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).expect("dir");
        for (index, content) in [
            "",
            "[]",
            "{}",
            "{\"registry_format\": 1, \"next\": {}, \"ids\": {\"x\": {}}}",
        ]
        .iter()
        .enumerate()
        {
            let path = dir.join(format!("ids_{index}.json"));
            fs::write(&path, content).expect("write");
            let error = load_registry(&path).expect_err("damaged");
            assert!(
                error.message.contains("not an ID registry"),
                "{}",
                error.message
            );
        }
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn references_checks_quote_codes_like_python() {
        let mut contracts = sample_lessons();
        contracts[0]["exercises"][0]["illustration"] = json!("9-99");
        let error = bake_book(&contracts, None, "", false).expect_err("refused");
        assert!(
            error
                .message
                .contains("exercises[0].illustration '9-99' is not in illustration_cues"),
            "{}",
            error.message
        );
    }
}
