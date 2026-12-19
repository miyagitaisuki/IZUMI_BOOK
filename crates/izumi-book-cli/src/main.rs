//! `izumi-book-rs`: CLI for the IZUMI BOOK Rust core (design tokens + OOXML QC gate).
#![forbid(unsafe_code)]

use clap::{Parser, Subcommand};
use izumi_book_core::design::{dump_tokens, tokens_sha256, PageId, ThemeId};
use izumi_book_core::qc::{audit_docx, QcOptions, DEFAULT_KANJI_CEILING};
use std::path::{Path, PathBuf};
use std::process::ExitCode;

#[derive(Parser)]
#[command(
    name = "izumi-book-rs",
    version,
    about = "IZUMI BOOK Rust core CLI: locked design tokens and OOXML QC gate"
)]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand)]
enum Commands {
    /// Dump the locked ThemePack, PageSpec, SectionKind and TableKind tokens as JSON
    DumpTokens {
        /// Theme pack id (default: izumi-style-v2)
        #[arg(long, default_value = "izumi-style-v2")]
        theme: String,
        /// Page spec id (a4 or b5)
        #[arg(long, default_value = "a4")]
        page: String,
        /// Print only the SHA-256 of the canonical tokens JSON
        #[arg(long)]
        sha256: bool,
    },
    /// Run the 14-point XML audit + 4 Whitelist gates on a DOCX file
    Qc {
        /// Path to the .docx file
        docx_path: PathBuf,
        /// Theme pack id (default: izumi-style-v2)
        #[arg(long, default_value = "izumi-style-v2")]
        theme: String,
        /// Page spec id (a4 or b5)
        #[arg(long, default_value = "a4")]
        page: String,
        /// Allow the four legacy colours for old booklets (B7-B12)
        #[arg(long)]
        allow_legacy: bool,
        /// Maximum kanji cards per lesson (default 5; N3 uses 6)
        #[arg(long, default_value_t = DEFAULT_KANJI_CEILING)]
        kanji_ceiling: usize,
        /// Expected footer brand string (default: IZUMI BOOK)
        #[arg(long, default_value = "IZUMI BOOK")]
        require_brand: String,
        /// Skip the footer brand check
        #[arg(long)]
        no_brand_check: bool,
        /// Skip the ThumbTab header check
        #[arg(long)]
        no_thumb_tabs: bool,
        /// JSON list of builder warnings to ingest (default: build_warnings.json next to the DOCX)
        #[arg(long)]
        warnings_file: Option<PathBuf>,
        /// Output the audit report as JSON
        #[arg(long)]
        json: bool,
    },
}

fn main() -> ExitCode {
    let cli = Cli::parse();
    match run(cli) {
        Ok(code) => ExitCode::from(code),
        Err(message) => {
            eprintln!("ERROR: {message}");
            ExitCode::from(1)
        }
    }
}

fn run(cli: Cli) -> Result<u8, String> {
    match cli.command {
        Commands::DumpTokens {
            theme,
            page,
            sha256,
        } => {
            let theme_id = ThemeId::parse(&theme)?;
            let page_id = PageId::parse(&page)?;
            if sha256 {
                println!("{}", tokens_sha256(theme_id, page_id));
            } else {
                let payload = dump_tokens(theme_id, page_id);
                let text = serde_json::to_string_pretty(&payload).map_err(|e| e.to_string())?;
                println!("{text}");
            }
            Ok(0)
        }
        Commands::Qc {
            docx_path,
            theme,
            page,
            allow_legacy,
            kanji_ceiling,
            require_brand,
            no_brand_check,
            no_thumb_tabs,
            warnings_file,
            json,
        } => {
            let theme_id = ThemeId::parse(&theme)?;
            let page_id = PageId::parse(&page)?;
            let builder_warnings = load_builder_warnings(&docx_path, warnings_file.as_deref())?;
            let require_brand = if no_brand_check || require_brand.is_empty() {
                None
            } else {
                Some(require_brand)
            };
            let opts = QcOptions {
                theme: theme_id,
                page: page_id,
                allow_legacy,
                kanji_ceiling,
                require_brand,
                expect_thumb_tabs: !no_thumb_tabs,
                builder_warnings,
            };
            let report = audit_docx(&docx_path, &opts);
            if json {
                let text = serde_json::to_string_pretty(&report).map_err(|e| e.to_string())?;
                println!("{text}");
            } else {
                let status = if report.passed { "PASS" } else { "FAIL" };
                println!("[IZUMI BOOK QC] {status} | {}", docx_path.display());
                let stats = serde_json::to_string(&report.stats).map_err(|e| e.to_string())?;
                println!("  Stats: {stats}");
                for error in &report.errors {
                    println!("  ERROR: {error}");
                }
                for warning in &report.warnings {
                    println!("  WARN : {warning}");
                }
            }
            Ok(if report.passed { 0 } else { 1 })
        }
    }
}

fn load_builder_warnings(docx_path: &Path, explicit: Option<&Path>) -> Result<Vec<String>, String> {
    let path = match explicit {
        Some(path) => path.to_path_buf(),
        None => docx_path
            .parent()
            .map(|parent| parent.join("build_warnings.json"))
            .unwrap_or_else(|| PathBuf::from("build_warnings.json")),
    };
    if !path.exists() {
        return Ok(Vec::new());
    }
    let text = std::fs::read_to_string(&path)
        .map_err(|err| format!("Cannot read warnings file {}: {err}", path.display()))?;
    let value: serde_json::Value = serde_json::from_str(&text)
        .map_err(|err| format!("Invalid JSON in warnings file {}: {err}", path.display()))?;
    let items = value.as_array().ok_or_else(|| {
        format!(
            "Warnings file {} must contain a JSON array of strings",
            path.display()
        )
    })?;
    let mut warnings = Vec::new();
    for item in items {
        let warning = item
            .as_str()
            .ok_or_else(|| format!("Warnings file {} must contain only strings", path.display()))?;
        warnings.push(warning.to_string());
    }
    Ok(warnings)
}
