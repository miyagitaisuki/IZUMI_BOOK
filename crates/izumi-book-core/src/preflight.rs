//! Release gate: print spec, alt text, leftover raw ruby and duplicate stable IDs, plus the
//! lesson standard. Port of `src/izumi_book/preflight.py`.
//!
//! Word XML and layout checks stay in `qc`; checks on the PDF stay in `scripts/render_check.py`.
//! The lesson-count standard reads the Python defaults (`4` can-do goals, `5` kanji ceiling)
//! unless a [`SeriesProfile`] is supplied, in which case the profile's per-level ceilings
//! apply (`N5/N4 -> 5`, `N3 -> 6`).

use crate::bake::iter_entities;
use crate::qc::raw_ruby_in_docx;
use crate::series::{SeriesProfile, GOALS_PER_LESSON, KANJI_CEILING_N5_N4};
use serde::Serialize;
use serde_json::Value;
use std::path::{Path, PathBuf};

pub const BINDINGS: [&str; 3] = ["perfect", "saddle_stitch", "spiral"];
pub const COLOR_MODES: [&str; 2] = ["cmyk", "grayscale"];
pub const PRINT_SPEC_KEYS: [&str; 5] = [
    "bleed_mm",
    "crop_marks",
    "binding",
    "color_mode",
    "page_count_multiple",
];

/// Problems of `print_spec.yaml`. Page size, margins and fonts belong to the engine, not to
/// this file.
pub fn check_print_spec(spec: Option<&Value>) -> Vec<String> {
    let Some(Value::Object(map)) = spec else {
        return vec!["print_spec: missing or not a mapping".to_string()];
    };
    let mut out: Vec<String> = Vec::new();
    for key in PRINT_SPEC_KEYS {
        if !map.contains_key(key) {
            out.push(format!("print_spec.{key} is required"));
        }
    }
    for key in map.keys() {
        if !PRINT_SPEC_KEYS.contains(&key.as_str()) {
            out.push(format!(
                "print_spec.{key} is not a print spec setting (docs/WORKFLOW_AND_QC.md says where it belongs)"
            ));
        }
    }
    let bleed_default = Value::from(3);
    let bleed = map.get("bleed_mm").unwrap_or(&bleed_default);
    let bleed_ok = match bleed {
        Value::Number(number) => number
            .as_f64()
            .map(|value| (0.0..=10.0).contains(&value))
            .unwrap_or(false),
        _ => false,
    };
    if !bleed_ok {
        out.push("print_spec.bleed_mm must be a number from 0 to 10".to_string());
    }
    if let Some(crop_marks) = map.get("crop_marks") {
        if !crop_marks.is_boolean() {
            out.push("print_spec.crop_marks must be true or false".to_string());
        }
    }
    let binding = match map.get("binding") {
        None => BINDINGS[0],
        Some(Value::String(value)) if BINDINGS.contains(&value.as_str()) => value.as_str(),
        Some(_) => {
            out.push(format!(
                "print_spec.binding must be one of {}",
                BINDINGS.join(", ")
            ));
            BINDINGS[0]
        }
    };
    let color_mode = map.get("color_mode");
    if let Some(value) = color_mode {
        let valid = value
            .as_str()
            .map(|text| COLOR_MODES.contains(&text))
            .unwrap_or(false);
        if !valid {
            out.push(format!(
                "print_spec.color_mode must be one of {}",
                COLOR_MODES.join(", ")
            ));
        }
    }
    let pages_default = Value::from(4);
    let pages = map.get("page_count_multiple").unwrap_or(&pages_default);
    // A YAML integer keeps an exact integer representation; a float such as 2.5 or 4.0 has no
    // i64 form and is rejected, exactly like `isinstance(pages, int)` in Python.
    let pages_int = match pages {
        Value::Number(number) => number.as_i64(),
        _ => None,
    };
    match pages_int {
        None => {
            out.push("print_spec.page_count_multiple must be a whole number from 1".to_string())
        }
        Some(value) if value < 1 => {
            out.push("print_spec.page_count_multiple must be a whole number from 1".to_string())
        }
        Some(value) if binding == "saddle_stitch" && value % 4 != 0 => out.push(
            "print_spec.page_count_multiple must be a multiple of 4 for saddle_stitch".to_string(),
        ),
        Some(_) => {}
    }
    out
}

/// Pictures without alt text.
pub fn check_alt_text(lessons: &[Value]) -> Vec<String> {
    let mut out = Vec::new();
    for lesson in lessons {
        let number = lesson.get("lesson_no").and_then(Value::as_u64).unwrap_or(0);
        let cues = lesson
            .get("illustration_cues")
            .and_then(Value::as_array)
            .map(Vec::as_slice)
            .unwrap_or(&[]);
        for cue in cues {
            let alt = cue.get("alt_text").and_then(Value::as_str).unwrap_or("");
            if alt.trim().is_empty() {
                let code = cue.get("code").and_then(Value::as_str).unwrap_or("");
                out.push(format!("lesson {number}: picture {code} has no alt_text"));
            }
        }
    }
    out
}

/// Every entity has an ID and no ID appears twice in the book.
pub fn check_stable_ids(lessons: &[Value]) -> Vec<String> {
    let mut first: std::collections::HashMap<String, String> = std::collections::HashMap::new();
    let mut out = Vec::new();
    for lesson in lessons {
        let number = lesson.get("lesson_no").and_then(Value::as_u64).unwrap_or(0);
        for (path, item) in iter_entities(lesson) {
            let where_ = format!("lesson {number}: {path}");
            let sid = item.get("stable_id").and_then(Value::as_str).unwrap_or("");
            if sid.is_empty() {
                out.push(format!("{where_} has no stable_id (run izumi-book bake)"));
            } else if let Some(existing) = first.get(sid) {
                out.push(format!(
                    "{where_}: stable_id {sid} is already used by {existing}"
                ));
            } else {
                first.insert(sid.to_string(), where_);
            }
        }
    }
    out
}

/// Standard: exactly `goals` can-do goals and at most `kanji_ceiling` kanji per lesson.
pub fn lesson_count_issues(lesson: &Value, goals: usize, kanji_ceiling: usize) -> Vec<String> {
    let mut issues = Vec::new();
    let number = lesson.get("lesson_no").and_then(Value::as_u64).unwrap_or(0);
    let goal_count = lesson
        .get("can_do_goals")
        .and_then(Value::as_array)
        .map(Vec::len)
        .unwrap_or(0);
    if goal_count != goals {
        issues.push(format!(
            "lesson {number}: {goal_count} can-do goals, the standard is {goals}"
        ));
    }
    let kanji_count = lesson
        .get("kanji")
        .and_then(Value::as_array)
        .map(Vec::len)
        .unwrap_or(0);
    if kanji_count > kanji_ceiling {
        issues.push(format!(
            "lesson {number}: {kanji_count} kanji, the ceiling is {kanji_ceiling}"
        ));
    }
    issues
}

/// Per-lesson ceilings of the preflight standard.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct LessonStandard {
    pub goals_per_lesson: usize,
    pub kanji_ceiling: usize,
    /// When set, the kanji ceiling follows the lesson's JLPT level (N5/N4 vs N3).
    pub per_level: bool,
}

impl Default for LessonStandard {
    fn default() -> Self {
        Self {
            goals_per_lesson: GOALS_PER_LESSON,
            kanji_ceiling: KANJI_CEILING_N5_N4,
            per_level: false,
        }
    }
}

impl LessonStandard {
    /// The standard of a series profile: 4 goals, and the profile's ceiling per JLPT level.
    pub fn from_profile(profile: &SeriesProfile) -> Self {
        Self {
            goals_per_lesson: profile.goals_per_lesson,
            kanji_ceiling: profile.kanji_ceiling_n5_n4,
            per_level: true,
        }
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct PreflightStats {
    pub lessons: usize,
    pub docx_files: usize,
}

#[derive(Debug, Clone, Serialize)]
pub struct PreflightReport {
    pub passed: bool,
    pub errors: Vec<String>,
    pub warnings: Vec<String>,
    pub stats: PreflightStats,
}

impl PreflightReport {
    pub fn to_dict(&self) -> Value {
        serde_json::to_value(self).unwrap_or(Value::Null)
    }
}

/// Python `repr(list[str])` for the first three raw-ruby matches in a message.
fn python_repr_list(items: &[&str]) -> String {
    let rendered: Vec<String> = items
        .iter()
        .map(|item| format!("'{}'", item.replace('\\', "\\\\").replace('\'', "\\'")))
        .collect();
    format!("[{}]", rendered.join(", "))
}

/// `print_spec = None` skips that check. Only errors block a release; `strict` turns the
/// goals / kanji standard from a warning into an error.
pub fn run_preflight(
    lessons: &[Value],
    print_spec: Option<&Value>,
    docx_paths: &[PathBuf],
    strict: bool,
    standard: LessonStandard,
    profile: Option<&SeriesProfile>,
) -> PreflightReport {
    let mut errors: Vec<String> = Vec::new();
    let mut warnings: Vec<String> = Vec::new();
    if print_spec.is_some() {
        errors.extend(check_print_spec(print_spec));
    }
    if lessons.is_empty() {
        errors.push("the book has no lesson".to_string());
    }
    errors.extend(check_alt_text(lessons));
    errors.extend(check_stable_ids(lessons));
    for path in docx_paths {
        match raw_ruby_in_docx(path) {
            Err(err) => errors.push(format!(
                "{}: cannot be read as a DOCX, so it was not checked ({err})",
                path.display()
            )),
            Ok(raw) => {
                if !raw.is_empty() {
                    let sample: Vec<&str> = raw.iter().take(3).map(String::as_str).collect();
                    let name = path
                        .file_name()
                        .map(|value| value.to_string_lossy().to_string())
                        .unwrap_or_else(|| path.display().to_string());
                    errors.push(format!(
                        "{name}: {} raw ruby left in the text: {}",
                        raw.len(),
                        python_repr_list(&sample)
                    ));
                }
            }
        }
    }
    for lesson in lessons {
        let ceiling = match (standard.per_level, profile) {
            (true, Some(profile)) => lesson
                .get("jlpt_level")
                .and_then(Value::as_str)
                .and_then(|text| crate::series::JlptLevel::parse(text).ok())
                .map(|level| profile.kanji_ceiling_for(level))
                .unwrap_or(standard.kanji_ceiling),
            _ => standard.kanji_ceiling,
        };
        let issues = lesson_count_issues(lesson, standard.goals_per_lesson, ceiling);
        if strict {
            errors.extend(issues);
        } else {
            warnings.extend(issues);
        }
    }
    PreflightReport {
        passed: errors.is_empty(),
        errors,
        warnings,
        stats: PreflightStats {
            lessons: lessons.len(),
            docx_files: docx_paths.len(),
        },
    }
}

/// Convenience wrapper: preflight without a print spec or a DOCX scan.
pub fn preflight_lessons(lessons: &[Value]) -> PreflightReport {
    run_preflight(lessons, None, &[], false, LessonStandard::default(), None)
}

/// Loads a baked book's lessons (`baked_book.json`) for [`run_preflight`].
pub fn load_lessons(path: &Path) -> Result<Vec<Value>, String> {
    let book = crate::contract::read_json_file(path)?;
    match book.get("lessons").and_then(Value::as_array) {
        Some(lessons) if !lessons.is_empty() => Ok(lessons.clone()),
        Some(_) => Err(format!("{} has no lesson", path.display())),
        None => Err(format!(
            "{} is not a baked book of format 1.0 (run izumi-book bake)",
            path.display()
        )),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::bake::bake_book;
    use crate::contract::read_json_file;
    use std::fs;
    use std::io::Write;

    fn sample_dir() -> PathBuf {
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../examples/sample_publication")
    }

    fn lessons() -> Vec<Value> {
        vec![
            read_json_file(&sample_dir().join("lesson_01.json")).expect("lesson_01"),
            read_json_file(&sample_dir().join("lesson_02.json")).expect("lesson_02"),
        ]
    }

    fn baked() -> Vec<Value> {
        bake_book(&lessons(), None, "", false)
            .expect("bake")
            .book
            .get("lessons")
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_default()
    }

    fn parse_spec(text: &str) -> Value {
        crate::publication::parse_yaml_mapping(text).unwrap_or(Value::Null)
    }

    #[test]
    fn preflight_passes_the_sample() {
        let spec = parse_spec(
            &fs::read_to_string(sample_dir().join("print_spec.yaml")).expect("read print spec"),
        );
        assert_eq!(check_print_spec(Some(&spec)), Vec::<String>::new());
        let report = run_preflight(
            &baked(),
            Some(&spec),
            &[],
            true,
            LessonStandard::default(),
            None,
        );
        assert!(report.passed);
        assert!(report.errors.is_empty());
        assert!(report.warnings.is_empty());
        assert_eq!(report.stats.lessons, 2);
    }

    #[test]
    fn goal_and_kanji_counts_warn_by_default_and_fail_when_strict() {
        let mut data = baked();
        if let Some(goals) = data[0]["can_do_goals"].as_array_mut() {
            goals.pop();
        }
        let mut extra = data[1]["kanji"][0].clone();
        extra["stable_id"] = serde_json::json!("KANJI_U5C71");
        extra["char"] = serde_json::json!("山");
        data[1]["kanji"].as_array_mut().expect("kanji").push(extra);
        let relaxed = run_preflight(&data, None, &[], false, LessonStandard::default(), None);
        let strict = run_preflight(&data, None, &[], true, LessonStandard::default(), None);
        assert!(relaxed.passed);
        assert!(relaxed.errors.is_empty());
        assert_eq!(relaxed.warnings.len(), 2);
        assert!(!strict.passed);
        assert_eq!(strict.errors, relaxed.warnings);
        assert!(strict.warnings.is_empty());
    }

    #[test]
    fn the_series_profile_allows_six_kanji_on_n3() {
        let mut data = baked();
        data[0]["jlpt_level"] = serde_json::json!("N3");
        let mut extra = data[0]["kanji"][0].clone();
        extra["stable_id"] = serde_json::json!("KANJI_U5C71");
        extra["char"] = serde_json::json!("山");
        data[0]["kanji"].as_array_mut().expect("kanji").push(extra);
        let profile = SeriesProfile::izumi_jlpt21();
        let standard = LessonStandard::from_profile(&profile);
        let report = run_preflight(&data, None, &[], true, standard, Some(&profile));
        assert!(
            !report.errors.iter().any(|e| e.contains("kanji")),
            "{:?}",
            report.errors
        );
        let flat = run_preflight(&data, None, &[], false, LessonStandard::default(), None);
        assert!(flat.warnings.iter().any(|w| w.contains("ceiling is 5")));
    }

    #[test]
    fn preflight_finds_missing_alt_text_and_id_problems() {
        let mut data = baked();
        data[0]["illustration_cues"][0]
            .as_object_mut()
            .expect("cue")
            .remove("alt_text");
        data[0]["illustration_cues"][1]["alt_text"] = serde_json::json!(" ");
        data[1]["vocabulary"][0]["stable_id"] = data[0]["vocabulary"][0]["stable_id"].clone();
        data[1]["exercises"][0]["items"][0]["stable_id"] =
            data[1]["reading"]["question_items"][0]["stable_id"].clone();
        data[1]["dialogues"][0]
            .as_object_mut()
            .expect("dialogue")
            .remove("stable_id");
        let report = run_preflight(&data, None, &[], false, LessonStandard::default(), None);
        let errors = report.errors;
        assert_eq!(errors.iter().filter(|e| e.contains("alt_text")).count(), 2);
        assert_eq!(
            errors.iter().filter(|e| e.contains("already used")).count(),
            2
        );
        assert_eq!(
            errors
                .iter()
                .filter(|e| e.contains("has no stable_id"))
                .count(),
            1
        );
    }

    #[test]
    fn print_spec_errors_match_python_rules() {
        let good = parse_spec(
            &fs::read_to_string(sample_dir().join("print_spec.yaml")).expect("read print spec"),
        );
        assert_eq!(check_print_spec(Some(&good)), Vec::<String>::new());
        let changes: Vec<Value> = vec![
            serde_json::json!({"bleed_mm": "3"}),
            serde_json::json!({"bleed_mm": true}),
            serde_json::json!({"bleed_mm": -1}),
            serde_json::json!({"crop_marks": "yes"}),
            serde_json::json!({"binding": "glue"}),
            serde_json::json!({"binding": ["perfect"]}),
            serde_json::json!({"color_mode": "rgb"}),
            serde_json::json!({"page_count_multiple": 0}),
            serde_json::json!({"page_count_multiple": 2.5}),
            serde_json::json!({"page_size": "A4"}),
            serde_json::json!({"binding": "saddle_stitch", "page_count_multiple": 2}),
        ];
        for change in changes {
            let mut spec = good.clone();
            let base = spec.as_object_mut().expect("object");
            for (key, value) in change.as_object().expect("change") {
                base.insert(key.clone(), value.clone());
            }
            let errors = check_print_spec(Some(&spec));
            assert_eq!(errors.len(), 1, "change {change}: {errors:?}");
        }
        for key in PRINT_SPEC_KEYS {
            let mut spec = good.clone();
            spec.as_object_mut().expect("object").remove(key);
            let errors = check_print_spec(Some(&spec));
            assert_eq!(
                errors,
                vec![format!("print_spec.{key} is required")],
                "missing {key}"
            );
        }
        assert_eq!(
            check_print_spec(None),
            vec!["print_spec: missing or not a mapping".to_string()]
        );
    }

    fn write_docx(path: &Path, document_xml: &str, extra_parts: &[(&str, &str)]) {
        let file = fs::File::create(path).expect("create docx");
        let mut zip = zip::ZipWriter::new(file);
        let options = zip::write::SimpleFileOptions::default();
        zip.start_file("word/document.xml", options).expect("start");
        zip.write_all(document_xml.as_bytes()).expect("write");
        for (name, xml) in extra_parts {
            zip.start_file(*name, options).expect("start part");
            zip.write_all(xml.as_bytes()).expect("write part");
        }
        zip.finish().expect("finish zip");
    }

    #[test]
    fn raw_ruby_is_found_in_body_and_footer() {
        let dir = std::env::temp_dir().join(format!("izumi_preflight_{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).expect("dir");
        let w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main";
        let document = format!(
            "<w:document xmlns:w=\"{w}\"><w:body><w:p><w:r><w:t>這是漢</w:t></w:r><w:r><w:t>字{{かんじ}}です</w:t></w:r></w:p></w:body></w:document>"
        );
        let footer =
            format!("<w:ftr xmlns:w=\"{w}\"><w:p><w:r><w:t>駅{{えき}}</w:t></w:r></w:p></w:ftr>");
        let path = dir.join("x.docx");
        write_docx(&path, &document, &[("word/footer1.xml", &footer)]);
        let report = run_preflight(
            &baked(),
            None,
            std::slice::from_ref(&path),
            false,
            LessonStandard::default(),
            None,
        );
        let joined = report.errors.join("\n");
        assert!(joined.contains("漢字{かんじ}"), "{joined}");
        assert!(joined.contains("駅{えき}"), "{joined}");
        assert!(
            joined.contains("x.docx: 2 raw ruby left in the text"),
            "{joined}"
        );

        let missing = dir.join("none.docx");
        let report = run_preflight(
            &baked(),
            None,
            &[missing],
            false,
            LessonStandard::default(),
            None,
        );
        assert!(report.errors[0].contains("cannot be read as a DOCX"));
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn preflight_does_not_pass_what_it_could_not_check() {
        let report = run_preflight(&[], None, &[], false, LessonStandard::default(), None);
        assert!(!report.passed);
        assert!(report.errors.iter().any(|e| e.contains("no lesson")));
        let mut data = baked();
        data[0]["illustration_cues"][0]["alt_text"] = Value::Null;
        let report = run_preflight(&data, None, &[], false, LessonStandard::default(), None);
        assert!(!report.passed);
    }
}
