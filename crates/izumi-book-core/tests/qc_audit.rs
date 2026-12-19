//! Integration tests for the OOXML QC gate.
//!
//! Every test writes a real minimal DOCX (zip with document.xml, styles.xml,
//! fontTable.xml, settings.xml, header1.xml, footer1.xml) and mutates one aspect at a
//! time to prove the gate catches it (or accepts it, for the clean baseline).

use izumi_book_core::design::{PageId, ThemeId};
use izumi_book_core::qc::{
    audit_docx, find_hygiene_violations, find_raw_ruby, AuditReport, QcOptions,
};
use std::fs::File;
use std::io::Write;
use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};
use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, ZipWriter};

const W_DECL: &str = r#"xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main""#;

#[derive(Clone)]
struct Fixture {
    run_props: String,
    extra_body: String,
    shd_fill: String,
    border_color: String,
    font_ascii: String,
    style_val: String,
    grid_widths: Vec<i32>,
    settings_xml: Option<String>,
    header_text: String,
    footer_text: String,
    kanji_cards: usize,
    omit_cant_split: bool,
    omit_cell_paragraph: bool,
}

impl Default for Fixture {
    fn default() -> Self {
        Self {
            run_props: String::new(),
            extra_body: String::new(),
            shd_fill: "EBF7EE".to_string(),
            border_color: "E2E8F0".to_string(),
            font_ascii: "Inter 18pt".to_string(),
            style_val: "GT_Section".to_string(),
            grid_widths: vec![3150, 6318],
            settings_xml: Some(
                r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:evenAndOddHeaders/><w:kinsoku/><w:compat/></w:settings>"#
                    .to_string(),
            ),
            header_text: "ThumbTab 1".to_string(),
            footer_text: "IZUMI BOOK".to_string(),
            kanji_cards: 0,
            omit_cant_split: false,
            omit_cell_paragraph: false,
        }
    }
}

impl Fixture {
    fn document_xml(&self) -> String {
        let grid: String = self
            .grid_widths
            .iter()
            .map(|w| format!(r#"<w:gridCol w:w="{w}"/>"#))
            .collect();
        let total: i32 = self.grid_widths.iter().sum();
        let tr_pr = if self.omit_cant_split {
            ""
        } else {
            "<w:trPr><w:cantSplit/></w:trPr>"
        };
        let cell1_paragraph = if self.omit_cell_paragraph {
            String::new()
        } else {
            format!(
                r#"<w:p><w:pPr><w:pStyle w:val="GT_TableText"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="{}" w:hAnsi="Inter 18pt" w:eastAsia="UD Digi Kyokasho NP" w:cs="Inter 18pt"/>{}</w:rPr><w:t xml:space="preserve">ことば</w:t></w:r></w:p>"#,
                self.font_ascii, self.run_props
            )
        };
        let cell0 = format!(
            r#"<w:tc><w:tcPr><w:tcW w:w="3150" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="{}"/></w:tcPr><w:p><w:pPr><w:pStyle w:val="GT_TableText"/></w:pPr><w:r><w:t>日本語</w:t></w:r></w:p></w:tc>"#,
            self.shd_fill
        );
        let cell1 = format!(
            r#"<w:tc><w:tcPr><w:tcW w:w="6318" w:type="dxa"/><w:tcBorders><w:bottom w:val="single" w:sz="4" w:space="0" w:color="{}"/></w:tcBorders></w:tcPr>{cell1_paragraph}</w:tc>"#,
            self.border_color
        );
        let mut kanji_tables = String::new();
        let chars = ["日", "本", "語", "学", "生", "先"];
        for i in 0..self.kanji_cards {
            let ch = chars[i % chars.len()];
            kanji_tables.push_str(&format!(
                r#"<w:tbl><w:tblPr><w:tblW w:w="7000" w:type="dxa"/></w:tblPr><w:tblGrid><w:gridCol w:w="2000"/><w:gridCol w:w="5000"/></w:tblGrid><w:tr><w:trPr><w:cantSplit/></w:trPr><w:tc><w:tcPr><w:tcW w:w="2000" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="EBF7EE"/></w:tcPr><w:p><w:r><w:rPr><w:rFonts w:ascii="Inter 18pt" w:hAnsi="Inter 18pt" w:eastAsia="UD Digi Kyokasho NP" w:cs="Inter 18pt"/></w:rPr><w:t>{ch}</w:t></w:r></w:p></w:tc><w:tc><w:tcPr><w:tcW w:w="5000" w:type="dxa"/></w:tcPr><w:p><w:r><w:t>nghĩa</w:t></w:r></w:p></w:tc></w:tr></w:tbl><w:p><w:pPr><w:pStyle w:val="GT_Spacer"/></w:pPr></w:p>"#
            ));
        }
        format!(
            r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document {W_DECL}><w:body>
<w:p><w:pPr><w:pStyle w:val="{}"/></w:pPr><w:r><w:t xml:space="preserve">第1課 テスト</w:t></w:r></w:p>
<w:p><w:r><w:t>日本語</w:t></w:r><w:r><w:ruby><w:rubyPr><w:rubyAlign w:val="distributeSpace"/><w:hps w:val="12"/><w:hpsRaise w:val="22"/><w:hpsBaseText w:val="24"/><w:lid w:val="ja-JP"/></w:rubyPr><w:rt><w:r><w:t>にほんご</w:t></w:r></w:rt><w:rubyBase><w:r><w:t>日本語</w:t></w:r></w:rubyBase></w:ruby></w:r></w:p>
{kanji_tables}<w:tbl><w:tblPr><w:tblW w:w="{total}" w:type="dxa"/></w:tblPr><w:tblGrid>{grid}</w:tblGrid><w:tr>{tr_pr}{cell0}{cell1}</w:tr></w:tbl>
{extra}<w:sectPr/></w:body></w:document>"#,
            self.style_val,
            extra = self.extra_body,
        )
    }
}

const STYLES_XML: &str = r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:style w:type="paragraph" w:styleId="GT_Section"><w:name w:val="GT_Section"/></w:style><w:style w:type="paragraph" w:styleId="GT_TableText"><w:name w:val="GT_TableText"/></w:style></w:styles>"#;

const FONT_TABLE_XML: &str = r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:fonts xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:font w:name="UD Digi Kyokasho NP"/><w:font w:name="UD Digi Kyokasho NP-R"/><w:font w:name="UD Digi Kyokasho NP-B"/></w:fonts>"#;

fn write_docx(fixture: &Fixture) -> PathBuf {
    static COUNTER: AtomicUsize = AtomicUsize::new(0);
    let id = COUNTER.fetch_add(1, Ordering::SeqCst);
    let path =
        std::env::temp_dir().join(format!("izumi_qc_fixture_{}_{id}.docx", std::process::id()));
    let file = File::create(&path).expect("create fixture docx");
    let mut zip = ZipWriter::new(file);
    let mut parts: Vec<(String, String)> = vec![
        ("word/document.xml".to_string(), fixture.document_xml()),
        ("word/styles.xml".to_string(), STYLES_XML.to_string()),
        ("word/fontTable.xml".to_string(), FONT_TABLE_XML.to_string()),
        (
            "word/header1.xml".to_string(),
            format!(
                r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:hdr {W_DECL}><w:p><w:r><w:t xml:space="preserve">{}</w:t></w:r></w:p></w:hdr>"#,
                fixture.header_text
            ),
        ),
        (
            "word/footer1.xml".to_string(),
            format!(
                r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr {W_DECL}><w:p><w:r><w:t xml:space="preserve">{}</w:t></w:r></w:p></w:ftr>"#,
                fixture.footer_text
            ),
        ),
    ];
    if let Some(settings) = &fixture.settings_xml {
        parts.push(("word/settings.xml".to_string(), settings.clone()));
    }
    for (name, body) in parts {
        let options = SimpleFileOptions::default().compression_method(CompressionMethod::Deflated);
        zip.start_file(name, options)
            .expect("start zip entry in fixture");
        zip.write_all(body.as_bytes()).expect("write fixture part");
    }
    zip.finish().expect("finish fixture docx");
    path
}

fn run_with(fixture: &Fixture, opts: &QcOptions) -> AuditReport {
    let path = write_docx(fixture);
    let report = audit_docx(&path, opts);
    let _ = std::fs::remove_file(&path);
    report
}

fn run(fixture: &Fixture) -> AuditReport {
    run_with(fixture, &QcOptions::default())
}

fn assert_has_error(report: &AuditReport, needles: &[&str]) {
    assert!(!report.passed, "report unexpectedly passed: {report:?}");
    for needle in needles {
        assert!(
            report.errors.iter().any(|error| error.contains(needle)),
            "missing error containing {needle:?}; errors = {:#?}",
            report.errors
        );
    }
}

#[test]
fn valid_fixture_passes_strict_qc() {
    let report = run(&Fixture::default());
    assert!(report.passed, "expected PASS, got {report:?}");
    assert!(report.errors.is_empty());
    assert!(report.warnings.is_empty());
    assert_eq!(report.stats.table_rows, 1);
    assert_eq!(report.stats.cant_split_rows, 1);
    assert_eq!(report.stats.cells_without_paragraph, 0);
    assert_eq!(report.stats.section_headings, 1);
    assert_eq!(report.stats.ruby_count, 1);
    assert_eq!(report.stats.thumb_tab_headers, 1);
    assert_eq!(report.stats.color_violations, 0);
    assert_eq!(report.stats.font_violations, 0);
    assert_eq!(report.stats.style_violations, 0);
    assert_eq!(report.stats.geometry_violations, 0);
    assert_eq!(report.stats.kinsoku_explicit, 1);
}

#[test]
fn weird_text_color_is_rejected() {
    let fixture = Fixture {
        run_props: r#"<w:color w:val="ABCDEF"/>"#.to_string(),
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(&report, &["Color whitelist", "ABCDEF", "w:color/@w:val"]);
    assert_eq!(report.stats.color_violations, 1);
}

#[test]
fn weird_shading_fill_is_rejected() {
    let fixture = Fixture {
        shd_fill: "654321".to_string(),
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(&report, &["Color whitelist", "654321", "w:shd/@w:fill"]);
    assert_eq!(report.stats.color_violations, 1);
}

#[test]
fn weird_border_color_is_rejected() {
    let fixture = Fixture {
        border_color: "112233".to_string(),
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(&report, &["Color whitelist", "112233", "w:bdr/@w:color"]);
    assert_eq!(report.stats.color_violations, 1);
}

#[test]
fn weird_font_is_rejected() {
    let fixture = Fixture {
        font_ascii: "Comic Sans MS".to_string(),
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(&report, &["Font whitelist", "Comic Sans MS"]);
    assert_eq!(report.stats.font_violations, 1);
}

#[test]
fn weird_paragraph_style_is_rejected() {
    let fixture = Fixture {
        style_val: "GT_Rogue".to_string(),
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(&report, &["Style whitelist", "GT_Rogue"]);
    assert_eq!(report.stats.style_violations, 1);
}

#[test]
fn legacy_colors_require_allow_legacy_flag() {
    let fixture = Fixture {
        run_props: r#"<w:color w:val="C8102E"/>"#.to_string(),
        ..Fixture::default()
    };
    let strict = run(&fixture);
    assert_has_error(&strict, &["Color whitelist", "C8102E"]);
    let legacy = run_with(
        &fixture,
        &QcOptions {
            allow_legacy: true,
            ..QcOptions::default()
        },
    );
    assert!(
        legacy.passed,
        "expected PASS with --allow-legacy: {legacy:?}"
    );
}

#[test]
fn wide_table_is_rejected_on_a4() {
    let fixture = Fixture {
        grid_widths: vec![5000, 5000],
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(&report, &["Geometry:", "10000 dxa", "page a4"]);
    assert_eq!(report.stats.geometry_violations, 1);
}

#[test]
fn a4_width_table_is_rejected_on_b5() {
    let opts = QcOptions {
        page: PageId::B5,
        ..QcOptions::default()
    };
    let report = run_with(&Fixture::default(), &opts);
    assert_has_error(&report, &["Geometry:", "9468 dxa", "page b5", "14.60 cm"]);
}

#[test]
fn disabled_kinsoku_is_rejected() {
    let fixture = Fixture {
        settings_xml: Some(
            r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:evenAndOddHeaders/><w:kinsoku w:val="0"/><w:compat/></w:settings>"#
                .to_string(),
        ),
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(&report, &["Kinsoku", "disabled", "w:val=\"0\""]);
}

#[test]
fn absent_kinsoku_element_follows_ooxml_default_enabled() {
    // ECMA-376: w:kinsoku is CT_OnOff and defaults to ON when omitted. The real sample
    // DOCX built by src/izumi_book never writes the element, so REQ-03 parity requires
    // omission to pass while explicit disable (test above) fails.
    let fixture = Fixture {
        settings_xml: Some(
            r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:evenAndOddHeaders/><w:compat/></w:settings>"#
                .to_string(),
        ),
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert!(report.passed, "expected PASS, got {report:?}");
    assert_eq!(report.stats.kinsoku_explicit, 0);
}

#[test]
fn missing_settings_xml_is_rejected() {
    let fixture = Fixture {
        settings_xml: None,
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(&report, &["Kinsoku", "missing word/settings.xml"]);
}

#[test]
fn kanji_ceiling_defaults_to_five_and_n3_can_raise_it() {
    let fixture = Fixture {
        kanji_cards: 5,
        ..Fixture::default()
    };
    let default_report = run(&fixture);
    assert!(
        default_report.passed,
        "expected PASS at 5 kanji: {default_report:?}"
    );
    assert_eq!(default_report.stats.kanji_cards, 5);

    let over = run_with(
        &fixture,
        &QcOptions {
            kanji_ceiling: 4,
            ..QcOptions::default()
        },
    );
    assert_has_error(&over, &["lesson 0: 5 kanji, the ceiling is 4"]);

    let six = Fixture {
        kanji_cards: 6,
        ..Fixture::default()
    };
    let n3_report = run_with(
        &six,
        &QcOptions {
            kanji_ceiling: 6,
            ..QcOptions::default()
        },
    );
    assert!(
        n3_report.passed,
        "expected PASS at 6 kanji with N3 ceiling: {n3_report:?}"
    );
}

#[test]
fn thumb_tabs_and_brand_are_checked_and_can_be_disabled() {
    let fixture = Fixture {
        header_text: "plain header".to_string(),
        footer_text: "no brand here".to_string(),
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(
        &report,
        &["No ThumbTab headers found", "Required brand", "IZUMI BOOK"],
    );

    let relaxed = run_with(
        &fixture,
        &QcOptions {
            expect_thumb_tabs: false,
            require_brand: None,
            ..QcOptions::default()
        },
    );
    assert!(
        relaxed.passed,
        "expected PASS with checks disabled: {relaxed:?}"
    );
}

#[test]
fn missing_cant_split_is_rejected() {
    let fixture = Fixture {
        omit_cant_split: true,
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(&report, &["w:cantSplit missing on 1/1 table rows"]);
}

#[test]
fn cell_without_trailing_paragraph_is_rejected() {
    let fixture = Fixture {
        omit_cell_paragraph: true,
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(&report, &["1 table cells do not end with a paragraph"]);
}

#[test]
fn banned_linguistic_term_is_rejected() {
    let fixture = Fixture {
        extra_body: "<w:p><w:r><w:t>主語</w:t></w:r></w:p>".to_string(),
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(&report, &["Banned linguistic meta-term found: 主語"]);
}

#[test]
fn unparsed_ruby_syntax_is_rejected() {
    let fixture = Fixture {
        extra_body: "<w:p><w:r><w:t>学生{がくせい}</w:t></w:r></w:p>".to_string(),
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert_has_error(&report, &["Unparsed {ruby} syntax in document text"]);
}

#[test]
fn stray_empty_paragraph_warns_and_fails() {
    let fixture = Fixture {
        extra_body: "<w:p/>".to_string(),
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert!(!report.passed);
    assert_eq!(report.stats.stray_empty_paragraphs, 1);
    assert!(report
        .warnings
        .iter()
        .any(|warning| warning.contains("1 empty paragraphs used as spacing")));
}

#[test]
fn builder_warnings_are_ingested_and_fail_the_report() {
    let opts = QcOptions {
        builder_warnings: vec!["builder warning: furigana missing".to_string()],
        ..QcOptions::default()
    };
    let report = run_with(&Fixture::default(), &opts);
    assert!(!report.passed);
    assert_eq!(report.warnings, vec!["builder warning: furigana missing"]);
}

#[test]
fn raw_ruby_detector_matches_python_examples() {
    assert!(!find_raw_ruby("学生{がくせい}")
        .expect("ruby regex compiles")
        .is_empty());
    assert!(find_raw_ruby("日本語")
        .expect("ruby regex compiles")
        .is_empty());
    let path = write_docx(&Fixture::default());
    let found = izumi_book_core::qc::raw_ruby_in_docx(&path).expect("scan fixture");
    let _ = std::fs::remove_file(&path);
    assert!(
        found.is_empty(),
        "clean fixture must have no raw ruby: {found:?}"
    );
}

#[test]
fn theme_option_is_resolved_by_qc() {
    let opts = QcOptions {
        theme: ThemeId::IzumiStyleV2,
        ..QcOptions::default()
    };
    assert!(run_with(&Fixture::default(), &opts).passed);
}

#[test]
fn hygiene_gate_rejects_editorial_leaks() {
    let cases = [
        ("\\n", "literal \\n escape"),
        ("&lt;b&gt;", "<b>"),
        ("&lt;/b&gt;", "</b>"),
        ("&lt;i&gt;", "<i>"),
        ("&lt;w:ruby&gt;", "<w:ruby>"),
        ("cantSplit", "cantSplit"),
        ("Cần giáo viên Nhật rà soát", "Cần giáo viên Nhật"),
        ("Cần bản ngữ duyệt", "Cần bản ngữ duyệt"),
        ("Trường Sakura", "old school name"),
    ];
    for (needle, expected) in cases {
        let fixture = Fixture {
            extra_body: format!(
                r#"<w:p><w:r><w:t xml:space="preserve">{needle}</w:t></w:r></w:p>"#
            ),
            ..Fixture::default()
        };
        let report = run(&fixture);
        assert_has_error(&report, &["Hygiene", expected]);
        assert!(report.stats.hygiene_violations >= 1);
    }
}

#[test]
fn hygiene_gate_allows_cherry_blossom_sakura() {
    let fixture = Fixture {
        extra_body:
            r#"<w:p><w:r><w:t xml:space="preserve">mùa hoa anh đào Sakura</w:t></w:r></w:p>"#
                .to_string(),
        ..Fixture::default()
    };
    let report = run(&fixture);
    assert!(report.passed, "flower Sakura must stay allowed: {report:?}");
    assert_eq!(report.stats.hygiene_violations, 0);
}

#[test]
fn hygiene_detector_units() {
    assert!(find_hygiene_violations("sạch sẽ").is_empty());
    assert!(find_hygiene_violations("hoa anh đào Sakura").is_empty());
    assert!(!find_hygiene_violations("Sakura").is_empty());
    assert!(!find_hygiene_violations("Đại học Sakura").is_empty());
    assert!(!find_hygiene_violations("\\n").is_empty());
    assert!(!find_hygiene_violations("<b>").is_empty());
    assert!(find_hygiene_violations("hoa Sakura").is_empty());
}
