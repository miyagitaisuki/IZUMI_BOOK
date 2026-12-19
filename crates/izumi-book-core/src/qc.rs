//! OOXML QC gate: full port of `src/izumi_book/qc.py` plus the four ThemePack / PageSpec
//! whitelist gates (colour, font, paragraph style, table geometry + kinsoku).

use crate::design::{theme, PageId, PageSpec, ThemeId, ThemePack, DXA_PER_CM, HEADER_FILLS};
use fancy_regex::Regex;
use roxmltree::{Document, Node};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fs::File;
use std::io::Read;
use std::path::Path;
use std::sync::OnceLock;
use zip::ZipArchive;

pub const W_NS: &str = "http://schemas.openxmlformats.org/wordprocessingml/2006/main";
pub const DEFAULT_KANJI_CEILING: usize = 5;
pub const GOALS_PER_LESSON: usize = 4;
/// Rounding tolerance for python-docx cm -> dxa conversion (per-column rounding, <= 6 columns).
pub const GEOMETRY_TOLERANCE_DXA: f64 = 5.0;

pub const BANNED_LINGUISTIC_TERMS: [&str; 8] = [
    "主語",
    "目的語",
    "修飾語",
    "品詞",
    "活用形",
    "機能語",
    "受け手",
    "話し手",
];

/// Internal editorial notes that must never reach a student-facing DOCX.
pub const INTERNAL_NOTE_MARKERS: [&str; 2] = ["Cần giáo viên Nhật", "Cần bản ngữ duyệt"];
/// Raw HTML tags that belong to markup, never to the printed lesson text.
pub const RAW_HTML_TAGS: [&str; 4] = ["<b>", "</b>", "<i>", "</i>"];

const UNPARSED_RUBY_PATTERN: &str = r"(?<![ぁ-ヿ一-龯々〆ヶ])[ぁ-ヿ一-龯々〆ヶ]+\{[^}\s]*\}?|[^\s{}（(／/、・:：]\{[^{}]*[ぁ-ゖァ-ヺ][^{}]*\}|[ぁ-ヿ一-龯々〆ヶ\d]\s+\{[^{}・]*[ぁ-ゖァ-ヺ][^{}・]*\}|(?<![A-Za-z])[A-Z0-9Ａ-Ｚ０-９％℃]+\s+\{[^{}]*[ぁ-ゖァ-ヺ][^{}]*\}|[^\s{}（(／/、・:：]\s?｛[^｛｝・]*[ぁ-ゖァ-ヺ][^｛｝・]*｝";

const BRACKET_SPEAKER_PATTERN: &str = r"【[^】]{1,20}】";
const BRACKET_SPEAKER_NAMES: [&str; 8] = [
    "【ミン】",
    "【ゆい】",
    "【ジョン】",
    "【リー】",
    "【いずみ】",
    "【はな】",
    "【ふみ】",
    "【なぎ】",
];

const BANNER_LEFT: [&str; 2] = ["A50E0E", "C8102E"]; // RED, LEGACY_RED
const BANNER_RIGHT: [&str; 3] = ["1A73E8", "174EA6", "1F5FAD"]; // BLUE, BLUE_DARK, LEGACY_BLUE
const KANJI_FILLS: [&str; 5] = ["EBF7EE", "E6F4EA", "EEF4FE", "E8F0FE", "E3EEF9"];
const CONTENT_TAGS: [&str; 5] = ["drawing", "pict", "br", "sectPr", "object"];

#[derive(Debug, Clone)]
pub struct QcOptions {
    pub theme: ThemeId,
    pub page: PageId,
    pub allow_legacy: bool,
    pub kanji_ceiling: usize,
    pub require_brand: Option<String>,
    pub expect_thumb_tabs: bool,
    pub builder_warnings: Vec<String>,
}

impl Default for QcOptions {
    fn default() -> Self {
        Self {
            theme: ThemeId::IzumiStyleV2,
            page: PageId::A4,
            allow_legacy: false,
            kanji_ceiling: DEFAULT_KANJI_CEILING,
            require_brand: Some("IZUMI BOOK".to_string()),
            expect_thumb_tabs: true,
            builder_warnings: Vec::new(),
        }
    }
}

#[derive(Debug, Clone, Default, Serialize)]
pub struct QcStats {
    // Core stats mirrored 1-1 with qc.py (same names and order).
    pub table_rows: usize,
    pub cant_split_rows: usize,
    pub cells_without_paragraph: usize,
    pub section_headings: usize,
    pub lesson_titles: usize,
    pub lesson_banners: usize,
    pub touching_tables: usize,
    pub stray_empty_paragraphs: usize,
    pub ruby_count: usize,
    pub thumb_tab_headers: usize,
    // Rust whitelist gates (PR-1).
    pub kanji_cards: usize,
    pub color_violations: usize,
    pub font_violations: usize,
    pub style_violations: usize,
    pub geometry_violations: usize,
    pub kinsoku_explicit: usize,
    pub hygiene_violations: usize,
}

#[derive(Debug, Clone, Serialize)]
pub struct AuditReport {
    pub passed: bool,
    pub errors: Vec<String>,
    pub warnings: Vec<String>,
    pub stats: QcStats,
}

impl AuditReport {
    fn new(passed: bool, errors: Vec<String>, warnings: Vec<String>, stats: QcStats) -> Self {
        Self {
            passed,
            errors,
            warnings,
            stats,
        }
    }
}

// ---------------------------------------------------------------------------------------
// XML helpers
// ---------------------------------------------------------------------------------------

fn is_w(node: Node, name: &str) -> bool {
    node.is_element() && node.tag_name().name() == name && node.tag_name().namespace() == Some(W_NS)
}

fn attr_w(node: Node, name: &str) -> Option<String> {
    if let Some(value) = node.attribute((W_NS, name)) {
        return Some(value.to_string());
    }
    node.attributes()
        .find(|attr| attr.name() == name && attr.namespace().is_none())
        .map(|attr| attr.value().to_string())
}

fn children_w<'a, 'input>(node: Node<'a, 'input>, name: &str) -> Vec<Node<'a, 'input>> {
    node.children().filter(|child| is_w(*child, name)).collect()
}

fn visible_text(node: Node) -> String {
    let mut out = String::new();
    for text_node in node.descendants().filter(|n| is_w(*n, "t")) {
        if let Some(text) = text_node.text() {
            out.push_str(text);
        }
    }
    out
}

fn base_text(node: Node) -> String {
    fn walk(node: Node, out: &mut String) {
        for child in node.children() {
            if !child.is_element() || is_w(child, "rt") {
                continue;
            }
            if is_w(child, "t") {
                if let Some(text) = child.text() {
                    out.push_str(text);
                }
            }
            walk(child, out);
        }
    }
    let mut out = String::new();
    walk(node, &mut out);
    out
}

fn read_part(archive: &mut ZipArchive<File>, name: &str) -> Option<String> {
    let mut file = archive.by_name(name).ok()?;
    let mut buf = Vec::new();
    file.read_to_end(&mut buf).ok()?;
    Some(String::from_utf8_lossy(&buf).into_owned())
}

fn style_names(doc: &Document) -> HashMap<String, String> {
    let mut out = HashMap::new();
    for style in doc
        .root_element()
        .descendants()
        .filter(|n| is_w(*n, "style"))
    {
        let Some(style_id) = attr_w(style, "styleId") else {
            continue;
        };
        if let Some(name) = style.children().find(|c| is_w(*c, "name")) {
            if let Some(val) = attr_w(name, "val") {
                out.insert(style_id, val);
            }
        }
    }
    out
}

fn resolve_style_name(names: &HashMap<String, String>, style_id: &str) -> String {
    names
        .get(style_id)
        .cloned()
        .unwrap_or_else(|| style_id.to_string())
}

fn paragraph_style_name(p: Node, names: &HashMap<String, String>) -> String {
    if let Some(ppr) = p.children().find(|c| is_w(*c, "pPr")) {
        if let Some(ps) = ppr.children().find(|c| is_w(*c, "pStyle")) {
            let val = attr_w(ps, "val").unwrap_or_default();
            return resolve_style_name(names, &val);
        }
    }
    "Normal".to_string()
}

fn row_cell_fills(tr: Node) -> Vec<Option<String>> {
    tr.children()
        .filter(|c| is_w(*c, "tc"))
        .map(|tc| {
            tc.children()
                .find(|c| is_w(*c, "tcPr"))
                .and_then(|pr| pr.children().find(|c| is_w(*c, "shd")))
                .and_then(|shd| attr_w(shd, "fill"))
        })
        .collect()
}

fn is_banner_table(node: Node) -> bool {
    if !is_w(node, "tbl") {
        return false;
    }
    let rows = children_w(node, "tr");
    if rows.len() != 1 {
        return false;
    }
    let fills = row_cell_fills(rows[0]);
    if fills.len() != 2 {
        return false;
    }
    let left_ok = fills[0]
        .as_deref()
        .is_some_and(|fill| BANNER_LEFT.contains(&fill));
    let right_ok = fills[1]
        .as_deref()
        .is_some_and(|fill| BANNER_RIGHT.contains(&fill));
    if left_ok && right_ok {
        return true;
    }
    rows[0].descendants().any(|node| {
        node.is_element()
            && node.tag_name().name() == "docPr"
            && node
                .attribute("name")
                .is_some_and(|name| name.starts_with("BannerBg "))
    })
}

// ---------------------------------------------------------------------------------------
// Ruby & textual patterns
// ---------------------------------------------------------------------------------------

fn unparsed_ruby_regex() -> Result<&'static Regex, String> {
    static RE: OnceLock<Result<Regex, String>> = OnceLock::new();
    RE.get_or_init(|| {
        Regex::new(UNPARSED_RUBY_PATTERN)
            .map_err(|err| format!("invalid built-in unparsed-ruby regex: {err}"))
    })
    .as_ref()
    .map_err(|err| err.to_owned())
}

fn bracket_speaker_regex() -> Result<&'static Regex, String> {
    static RE: OnceLock<Result<Regex, String>> = OnceLock::new();
    RE.get_or_init(|| {
        Regex::new(BRACKET_SPEAKER_PATTERN)
            .map_err(|err| format!("invalid built-in bracket-speaker regex: {err}"))
    })
    .as_ref()
    .map_err(|err| err.to_owned())
}

pub fn find_raw_ruby(text: &str) -> Result<Vec<String>, String> {
    let regex = unparsed_ruby_regex()?;
    let mut out = Vec::new();
    for found in regex.find_iter(text) {
        let matched = found.map_err(|err| format!("unparsed-ruby regex failed: {err}"))?;
        out.push(matched.as_str().to_string());
    }
    Ok(out)
}

/// Editorial-hygiene scan over the *visible* DOCX text (never raw XML: valid OOXML
/// itself contains `<w:ruby>` elements and `<w:cantSplit/>` row properties).
///
/// Fails on leaks found by pedagogy/contact-sheet review: literal `\n` escapes,
/// raw HTML tags, printed XML/technical tokens, internal review notes and the old
/// `Sakura` school name (legitimate cherry-blossom mentions stay allowed).
pub fn find_hygiene_violations(text: &str) -> Vec<String> {
    let mut out = Vec::new();
    if text.contains("\\n") {
        out.push("Hygiene: literal \\n escape printed in document text".to_string());
    }
    let lower = text.to_lowercase();
    for tag in RAW_HTML_TAGS {
        if lower.contains(tag) {
            out.push(format!(
                "Hygiene: raw HTML tag {tag:?} leaked into document text"
            ));
        }
    }
    if lower.contains("<w:ruby>") {
        out.push("Hygiene: XML/technical leak \"<w:ruby>\" in document text".to_string());
    }
    if text.contains("cantSplit") {
        out.push("Hygiene: XML/technical leak \"cantSplit\" in document text".to_string());
    }
    for marker in INTERNAL_NOTE_MARKERS {
        if text.contains(marker) {
            out.push(format!("Hygiene: internal editorial note leaked: {marker}"));
        }
    }
    let sakura_bad = lower.match_indices("sakura").any(|(idx, _)| {
        let prefix: String = lower[..idx]
            .chars()
            .rev()
            .take(24)
            .collect::<String>()
            .chars()
            .rev()
            .collect();
        let flower_context =
            prefix.contains("hoa") || prefix.contains("anh đào") || prefix.contains("anh dao");
        !flower_context
    });
    if sakura_bad {
        out.push("Hygiene: old school name \"Sakura\" leaked into document text".to_string());
    }
    out
}

/// Raw ruby in the body, headers, footers and notes of a DOCX (mirrors qc.py).
pub fn raw_ruby_in_docx(path: &Path) -> Result<Vec<String>, String> {
    let file = File::open(path).map_err(|e| format!("Cannot open {}: {e}", path.display()))?;
    let mut archive = ZipArchive::new(file)
        .map_err(|e| format!("Not a Word document: {} ({e})", path.display()))?;
    let names: BTreeSet<String> = archive.file_names().map(str::to_string).collect();
    if !names.contains("word/document.xml") {
        return Err(format!("Not a Word document: {}", path.display()));
    }
    let mut parts = Vec::new();
    for name in &names {
        let is_part = name == "word/document.xml"
            || name == "word/footnotes.xml"
            || name == "word/endnotes.xml"
            || (name.starts_with("word/header") && name.ends_with(".xml"))
            || (name.starts_with("word/footer") && name.ends_with(".xml"));
        if is_part {
            parts.push(name.clone());
        }
    }
    let mut out = Vec::new();
    for part in parts {
        if let Some(raw) = read_part(&mut archive, &part) {
            if let Ok(doc) = Document::parse(&raw) {
                let text = visible_text(doc.root_element());
                out.extend(find_raw_ruby(&text)?);
            }
        }
    }
    Ok(out)
}

// ---------------------------------------------------------------------------------------
// Python qc.py structure audit
// ---------------------------------------------------------------------------------------

fn audit_structure(
    doc: &Document,
    names: &HashMap<String, String>,
    stats: &mut QcStats,
    errors: &mut Vec<String>,
    warnings: &mut Vec<String>,
) {
    let root = doc.root_element();

    let mut broken = 0usize;
    for tc in root.descendants().filter(|n| is_w(*n, "tc")) {
        let blocks: Vec<Node> = tc
            .children()
            .filter(|c| c.is_element() && !is_w(*c, "tcPr"))
            .collect();
        if blocks.last().map(|b| !is_w(*b, "p")).unwrap_or(true) {
            broken += 1;
        }
    }
    stats.cells_without_paragraph = broken;
    if broken > 0 {
        errors.push(format!(
            "{broken} table cells do not end with a paragraph: Word reports the file as corrupted"
        ));
    }

    let body = root.children().find(|c| is_w(*c, "body"));
    let blocks: Vec<Node> = body
        .map(|b| b.children().filter(|c| c.is_element()).collect())
        .unwrap_or_default();
    let styles: Vec<String> = blocks
        .iter()
        .map(|b| {
            if is_w(*b, "p") {
                paragraph_style_name(*b, names)
            } else {
                String::new()
            }
        })
        .collect();
    stats.section_headings = styles.iter().filter(|s| *s == "GT_Section").count();
    stats.lesson_titles = styles.iter().filter(|s| *s == "GT_LessonTitle").count();

    let banners: Vec<usize> = blocks
        .iter()
        .enumerate()
        .filter(|(_, b)| is_banner_table(**b))
        .map(|(i, _)| i)
        .collect();
    stats.lesson_banners = banners.len();
    if !banners.is_empty() && stats.section_headings == 0 {
        errors.push(
            "Flat hierarchy: lessons found but no GT_Section heading (style names lost?)"
                .to_string(),
        );
    }
    for &i in &banners {
        let following = (i + 1..blocks.len()).find(|&k| !visible_text(blocks[k]).trim().is_empty());
        match following {
            None => errors.push("Lesson banner is not followed by its GT_LessonTitle".to_string()),
            Some(f) => {
                if styles[f] != "GT_LessonTitle" {
                    errors.push("Lesson banner is not followed by its GT_LessonTitle".to_string());
                } else {
                    let split = blocks[i..f].iter().any(|b| {
                        b.children()
                            .find(|c| is_w(*c, "pPr"))
                            .and_then(|pr| pr.children().find(|c| is_w(*c, "sectPr")))
                            .is_some()
                    });
                    if split {
                        errors.push(
                            "Lesson banner and its title are in different sections".to_string(),
                        );
                    }
                }
            }
        }
    }

    let touching = blocks
        .windows(2)
        .filter(|w| is_w(w[0], "tbl") && is_w(w[1], "tbl"))
        .count();
    stats.touching_tables = touching;
    if touching > 0 {
        errors.push(format!(
            "{touching} pairs of tables touch: Word merges them into one grid"
        ));
    }

    let mut stray = 0usize;
    for (block, style) in blocks.iter().zip(styles.iter()) {
        if !is_w(*block, "p") || style == "GT_Spacer" || !visible_text(*block).trim().is_empty() {
            continue;
        }
        let has_content = block
            .descendants()
            .any(|node| CONTENT_TAGS.iter().any(|tag| is_w(node, tag)));
        if !has_content {
            stray += 1;
        }
    }
    stats.stray_empty_paragraphs = stray;
    if stray > 0 {
        warnings.push(format!(
            "{stray} empty paragraphs used as spacing (save through postprocess.save_docx)"
        ));
    }

    let mut no_repeat = 0usize;
    for tbl in root.descendants().filter(|n| is_w(*n, "tbl")) {
        let rows = children_w(tbl, "tr");
        let Some(first_row) = rows.first().copied() else {
            continue;
        };
        let cells = children_w(first_row, "tc");
        let fills = row_cell_fills(first_row);
        let labelled: Vec<Option<String>> = fills
            .iter()
            .zip(cells.iter())
            .filter(|(_, cell)| !visible_text(**cell).trim().is_empty())
            .map(|(fill, _)| fill.clone())
            .collect();
        let header_repeat = first_row
            .children()
            .find(|c| is_w(*c, "trPr"))
            .and_then(|pr| pr.children().find(|c| is_w(*c, "tblHeader")))
            .is_some();
        if rows.len() > 6
            && cells.len() > 1
            && !labelled.is_empty()
            && labelled
                .iter()
                .all(|fill| fill.as_deref().is_some_and(|f| HEADER_FILLS.contains(&f)))
            && !header_repeat
        {
            no_repeat += 1;
        }
    }
    if no_repeat > 0 {
        warnings.push(format!(
            "{no_repeat} long tables do not repeat their header row on the next page"
        ));
    }
}

// ---------------------------------------------------------------------------------------
// Whitelist & geometry & kanji gates
// ---------------------------------------------------------------------------------------

fn check_kinsoku(settings_xml: Option<&str>, stats: &mut QcStats, errors: &mut Vec<String>) {
    let Some(raw) = settings_xml else {
        errors.push("Kinsoku: missing word/settings.xml".to_string());
        return;
    };
    match Document::parse(raw) {
        Err(err) => errors.push(format!("Invalid XML in word/settings.xml: {err}")),
        Ok(doc) => {
            let mut found = 0usize;
            for node in doc
                .root_element()
                .descendants()
                .filter(|n| is_w(*n, "kinsoku"))
            {
                found += 1;
                if let Some(val) = attr_w(node, "val") {
                    if matches!(
                        val.trim().to_ascii_lowercase().as_str(),
                        "0" | "false" | "off"
                    ) {
                        errors.push(format!(
                            "Kinsoku: w:kinsoku is disabled in word/settings.xml (w:val=\"{val}\")"
                        ));
                    }
                }
            }
            stats.kinsoku_explicit = found;
            // ECMA-376: w:kinsoku is `CT_OnOff` whose omitted default is ON. The Python
            // renderer never writes the element (see sample DOCX settings.xml), so absence
            // must stay equivalent to `python -m izumi_book qc` (REQ-03 parity). An explicit
            // disable (`w:val="0/false/off"`) is always rejected.
        }
    }
}

fn check_kanji_ceiling(
    doc: &Document,
    ceiling: usize,
    stats: &mut QcStats,
    errors: &mut Vec<String>,
) {
    let root = doc.root_element();
    let Some(body) = root.children().find(|c| is_w(*c, "body")) else {
        return;
    };
    let blocks: Vec<Node> = body.children().filter(|c| c.is_element()).collect();
    let mut lesson_no = 0usize;
    let mut per_lesson: Vec<usize> = vec![0];
    for block in &blocks {
        if is_banner_table(*block) {
            lesson_no += 1;
            per_lesson.push(0);
        }
        let count = kanji_card_count(*block);
        if count > 0 {
            stats.kanji_cards += count;
            if let Some(slot) = per_lesson.get_mut(lesson_no) {
                *slot += count;
            }
        }
    }
    for (idx, count) in per_lesson.iter().enumerate() {
        if *count > ceiling {
            errors.push(format!(
                "lesson {idx}: {count} kanji, the ceiling is {ceiling}"
            ));
        }
    }
}

fn kanji_card_count(block: Node) -> usize {
    if !is_w(block, "tbl") {
        return 0;
    }
    let rows = children_w(block, "tr");
    if rows.len() != 1 {
        return 0;
    }
    let cells = children_w(rows[0], "tc");
    if cells.len() < 2 {
        return 0;
    }
    let fill = cells[0]
        .children()
        .find(|c| is_w(*c, "tcPr"))
        .and_then(|pr| pr.children().find(|c| is_w(*c, "shd")))
        .and_then(|shd| attr_w(shd, "fill"));
    let Some(fill) = fill else {
        return 0;
    };
    if !KANJI_FILLS.contains(&fill.as_str()) {
        return 0;
    }
    usize::from(base_text(cells[0]).trim().chars().count() == 1)
}

struct WhitelistViolations {
    colors: BTreeMap<(String, String, String), usize>,
    fonts: BTreeMap<(String, String), usize>,
    styles: BTreeMap<String, usize>,
    geometry: Vec<String>,
}

impl WhitelistViolations {
    fn new() -> Self {
        Self {
            colors: BTreeMap::new(),
            fonts: BTreeMap::new(),
            styles: BTreeMap::new(),
            geometry: Vec::new(),
        }
    }
}

fn run_whitelist_checks(
    parts: &[(String, String)],
    style_names_map: &HashMap<String, String>,
    pack: &ThemePack,
    opts: &QcOptions,
    page: &PageSpec,
    stats: &mut QcStats,
    errors: &mut Vec<String>,
) {
    let mut violations = WhitelistViolations::new();
    let limit_dxa = page.content_width_dxa();
    for (part, raw) in parts {
        let doc = match Document::parse(raw) {
            Ok(doc) => doc,
            Err(err) => {
                errors.push(format!("Invalid XML in {part}: {err}"));
                continue;
            }
        };
        let root = doc.root_element();
        let is_document = part.as_str() == "word/document.xml";
        for node in root.descendants().filter(|n| n.is_element()) {
            if is_w(node, "shd") {
                if let Some(fill) = attr_w(node, "fill") {
                    if !pack.is_allowed_color(&fill, opts.allow_legacy) {
                        *violations
                            .colors
                            .entry((part.clone(), "w:shd/@w:fill".to_string(), fill))
                            .or_insert(0) += 1;
                    }
                }
            }
            if is_w(node, "color") {
                if let Some(val) = attr_w(node, "val") {
                    if !pack.is_allowed_color(&val, opts.allow_legacy) {
                        *violations
                            .colors
                            .entry((part.clone(), "w:color/@w:val".to_string(), val))
                            .or_insert(0) += 1;
                    }
                }
            }
            if let Some(color) = attr_w(node, "color") {
                if !pack.is_allowed_color(&color, opts.allow_legacy) {
                    *violations
                        .colors
                        .entry((part.clone(), "w:bdr/@w:color".to_string(), color))
                        .or_insert(0) += 1;
                }
            }
            if is_w(node, "rFonts") {
                for key in ["ascii", "hAnsi", "eastAsia", "cs"] {
                    if let Some(val) = attr_w(node, key) {
                        if !pack.is_allowed_font(&val) {
                            *violations.fonts.entry((part.clone(), val)).or_insert(0) += 1;
                        }
                    }
                }
            }
            if is_document && is_w(node, "pStyle") {
                let val = attr_w(node, "val").unwrap_or_default();
                let resolved = resolve_style_name(style_names_map, &val);
                if !pack.is_allowed_style(&resolved) {
                    *violations.styles.entry(resolved).or_insert(0) += 1;
                }
            }
        }
        if is_document {
            for tbl in root.descendants().filter(|n| is_w(*n, "tbl")) {
                let Some(grid) = tbl.children().find(|c| is_w(*c, "tblGrid")) else {
                    continue;
                };
                let widths: Vec<i64> = grid
                    .children()
                    .filter(|c| is_w(*c, "gridCol"))
                    .filter_map(|c| attr_w(c, "w"))
                    .filter_map(|w| w.trim().parse::<i64>().ok())
                    .collect();
                if widths.is_empty() {
                    continue;
                }
                let total: i64 = widths.iter().sum();
                let total_f = total as f64;
                if total_f > limit_dxa + GEOMETRY_TOLERANCE_DXA {
                    let cm = total_f / DXA_PER_CM;
                    violations.geometry.push(format!(
                        "Geometry: table width {total} dxa ({cm:.2} cm) exceeds page {} content width {:.2} cm ({limit_dxa:.1} dxa)",
                        page.id.id(),
                        page.content_width_cm
                    ));
                }
            }
        }
    }

    stats.color_violations = violations.colors.values().sum();
    stats.font_violations = violations.fonts.values().sum();
    stats.style_violations = violations.styles.values().sum();
    stats.geometry_violations = violations.geometry.len();

    for ((part, kind, value), count) in violations.colors {
        errors.push(format!(
            "Color whitelist: disallowed color \"{value}\" in {part} ({kind}, {count} occurrence(s))"
        ));
    }
    for ((part, value), count) in violations.fonts {
        errors.push(format!(
            "Font whitelist: disallowed font \"{value}\" in {part} ({count} occurrence(s))"
        ));
    }
    for (style, count) in violations.styles {
        errors.push(format!(
            "Style whitelist: disallowed paragraph style \"{style}\" ({count} occurrence(s)); only the 22 StyleId names are allowed"
        ));
    }
    for message in violations.geometry {
        errors.push(message);
    }
}

// ---------------------------------------------------------------------------------------
// Main audit
// ---------------------------------------------------------------------------------------

pub fn audit_docx(path: &Path, opts: &QcOptions) -> AuditReport {
    let mut errors: Vec<String> = Vec::new();
    let mut warnings: Vec<String> = opts.builder_warnings.clone();
    let mut stats = QcStats::default();
    let pack = theme(opts.theme);
    let page = opts.page.spec();

    if !path.exists() {
        return AuditReport::new(
            false,
            vec![format!("File not found: {}", path.display())],
            warnings,
            stats,
        );
    }
    let file = match File::open(path) {
        Ok(file) => file,
        Err(err) => {
            return AuditReport::new(
                false,
                vec![format!("Cannot open {}: {err}", path.display())],
                warnings,
                stats,
            );
        }
    };
    let mut archive = match ZipArchive::new(file) {
        Ok(archive) => archive,
        Err(_) => {
            return AuditReport::new(
                false,
                vec![format!("Not a Word document: {}", path.display())],
                warnings,
                stats,
            );
        }
    };
    let names: BTreeSet<String> = archive.file_names().map(str::to_string).collect();
    if !names.contains("word/document.xml") {
        return AuditReport::new(
            false,
            vec![format!("Not a Word document: {}", path.display())],
            warnings,
            stats,
        );
    }

    // 1. fontTable.xml check (same substring semantics as qc.py).
    match read_part(&mut archive, "word/fontTable.xml") {
        None => errors.push("Missing word/fontTable.xml".to_string()),
        Some(font_table) => {
            for font_name in [
                "UD Digi Kyokasho NP",
                "UD Digi Kyokasho NP-R",
                "UD Digi Kyokasho NP-B",
            ] {
                let needle = format!("w:name=\"{font_name}\"");
                if !font_table.contains(&needle) {
                    errors.push(format!("fontTable.xml missing font: {font_name}"));
                }
            }
        }
    }

    // 2. settings.xml mirror/odd-even headers check + kinsoku gate.
    let settings_xml = read_part(&mut archive, "word/settings.xml");
    if let Some(raw) = &settings_xml {
        if !raw.contains("evenAndOddHeaders") {
            warnings.push(
                "word/settings.xml missing evenAndOddHeaders (odd/even symmetry)".to_string(),
            );
        }
    }

    // 3. document.xml checks.
    let document_xml = read_part(&mut archive, "word/document.xml").unwrap_or_default();
    let document = match Document::parse(&document_xml) {
        Ok(doc) => doc,
        Err(err) => {
            errors.push(format!("Invalid XML in word/document.xml: {err}"));
            return AuditReport::new(false, errors, warnings, stats);
        }
    };
    let doc_root = document.root_element();

    let rows: Vec<Node> = doc_root.descendants().filter(|n| is_w(*n, "tr")).collect();
    let cant_split_ok = rows
        .iter()
        .filter(|tr| {
            tr.children()
                .find(|c| is_w(*c, "trPr"))
                .and_then(|pr| pr.children().find(|c| is_w(*c, "cantSplit")))
                .is_some()
        })
        .count();
    stats.table_rows = rows.len();
    stats.cant_split_rows = cant_split_ok;
    if !rows.is_empty() && cant_split_ok < rows.len() {
        errors.push(format!(
            "w:cantSplit missing on {}/{} table rows",
            rows.len() - cant_split_ok,
            rows.len()
        ));
    }

    let style_map = match read_part(&mut archive, "word/styles.xml") {
        Some(raw) => match Document::parse(&raw) {
            Ok(doc) => style_names(&doc),
            Err(_) => HashMap::new(),
        },
        None => HashMap::new(),
    };
    audit_structure(
        &document,
        &style_map,
        &mut stats,
        &mut errors,
        &mut warnings,
    );

    let rubies = doc_root.descendants().filter(|n| is_w(*n, "ruby")).count();
    stats.ruby_count = rubies;
    if rubies == 0 {
        warnings.push("No <w:ruby> furigana elements found in document.xml".to_string());
    }

    let full_text = visible_text(doc_root);
    let unparsed = match find_raw_ruby(&full_text) {
        Ok(list) => list,
        Err(err) => {
            errors.push(err);
            Vec::new()
        }
    };
    if !unparsed.is_empty() {
        let sample: Vec<&str> = unparsed.iter().take(3).map(String::as_str).collect();
        errors.push(format!(
            "Unparsed {{ruby}} syntax in document text: {sample:?}"
        ));
    }
    for term in BANNED_LINGUISTIC_TERMS {
        if full_text.contains(term) {
            errors.push(format!("Banned linguistic meta-term found: {term}"));
        }
    }
    let hygiene = find_hygiene_violations(&full_text);
    stats.hygiene_violations = hygiene.len();
    errors.extend(hygiene);

    let mut zero_mar_cells = 0usize;
    for tc in doc_root.descendants().filter(|n| is_w(*n, "tc")) {
        let Some(tc_pr) = tc.children().find(|c| is_w(*c, "tcPr")) else {
            continue;
        };
        let Some(tc_mar) = tc_pr.children().find(|c| is_w(*c, "tcMar")) else {
            continue;
        };
        let vals: Vec<Option<String>> = tc_mar
            .children()
            .filter(|c| c.is_element())
            .map(|e| attr_w(e, "w"))
            .collect();
        if !vals.is_empty()
            && vals.iter().all(|v| v.as_deref() == Some("0"))
            && !visible_text(tc).trim().is_empty()
        {
            zero_mar_cells += 1;
        }
    }
    if zero_mar_cells > 0 {
        errors.push(format!(
            "Detected {zero_mar_cells} non-empty table cells with 0 dxa margins (possible float cm bug)"
        ));
    }

    // 4. Headers & footers (thumb tabs + brand).
    let header_files: Vec<String> = names
        .iter()
        .filter(|n| n.starts_with("word/header") && n.ends_with(".xml"))
        .cloned()
        .collect();
    let footer_files: Vec<String> = names
        .iter()
        .filter(|n| n.starts_with("word/footer") && n.ends_with(".xml"))
        .cloned()
        .collect();

    let mut whitelist_parts: Vec<(String, String)> =
        vec![("word/document.xml".to_string(), document_xml.clone())];

    let mut thumb_tabs = 0usize;
    for header in &header_files {
        let Some(raw) = read_part(&mut archive, header) else {
            continue;
        };
        if raw.contains("ThumbTab") || raw.contains("C8102E") {
            thumb_tabs += 1;
        }
        whitelist_parts.push((header.clone(), raw));
    }
    stats.thumb_tab_headers = thumb_tabs;
    if opts.expect_thumb_tabs && thumb_tabs == 0 {
        errors.push("No ThumbTab headers found".to_string());
    }

    let mut footer_texts = Vec::new();
    for footer in &footer_files {
        let Some(raw) = read_part(&mut archive, footer) else {
            continue;
        };
        match Document::parse(&raw) {
            Ok(doc) => footer_texts.push(visible_text(doc.root_element())),
            Err(err) => errors.push(format!("Invalid XML in {footer}: {err}")),
        }
        whitelist_parts.push((footer.clone(), raw));
    }
    let joined_footers = footer_texts.join(" | ");
    if let Some(brand) = &opts.require_brand {
        if !brand.is_empty() && !joined_footers.contains(brand) {
            errors.push(format!("Required brand {brand:?} not found in footers"));
        }
    }

    // 5. Bracket dialogue anti-pattern.
    match bracket_speaker_regex() {
        Ok(regex) => {
            for found in regex.find_iter(&full_text) {
                match found {
                    Ok(found) => {
                        let matched = found.as_str();
                        if BRACKET_SPEAKER_NAMES.contains(&matched) {
                            warnings
                                .push(format!("Possible bracket dialogue anti-pattern: {matched}"));
                        }
                    }
                    Err(err) => {
                        errors.push(format!("bracket-speaker regex failed: {err}"));
                        break;
                    }
                }
            }
        }
        Err(err) => errors.push(err),
    }

    // 6. Four PR-1 whitelist gates + geometry + kinsoku + kanji ceiling.
    run_whitelist_checks(
        &whitelist_parts,
        &style_map,
        pack,
        opts,
        &page,
        &mut stats,
        &mut errors,
    );
    check_kinsoku(settings_xml.as_deref(), &mut stats, &mut errors);
    check_kanji_ceiling(&document, opts.kanji_ceiling, &mut stats, &mut errors);

    let passed = errors.is_empty() && warnings.is_empty();
    AuditReport::new(passed, errors, warnings, stats)
}
