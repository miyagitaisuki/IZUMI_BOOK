//! `izumi-book-rs`: CLI for the IZUMI BOOK Rust core (design tokens, OOXML QC gate, contract,
//! bake and preflight).
#![forbid(unsafe_code)]

use clap::{Parser, Subcommand};
use izumi_book_core::bake::{
    bake_book, load_baked_book, load_registry, prior_kanji_from_books, registry_lock,
    write_pretty_json_file, write_registry, BakeError,
};
use izumi_book_core::contract::{
    export_lesson_contract, export_qbank_chapter_scope, export_studio_manifest, load_contract_file,
};
use izumi_book_core::design::{dump_tokens, tokens_sha256, PageId, ThemeId};
use izumi_book_core::layout_ir::{compile_layout_ir, schema_text};
use izumi_book_core::preflight::{run_preflight, LessonStandard};
use izumi_book_core::publication::{
    check_book_id, export_lesson_targets, load_publication, Target,
};
use izumi_book_core::qc::{audit_docx, QcOptions, DEFAULT_KANJI_CEILING};
use izumi_book_core::series::{SeriesId, SeriesProfile};
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};

#[derive(Parser)]
#[command(
    name = "izumi-book-rs",
    version,
    about = "IZUMI BOOK Rust core CLI: locked design tokens, OOXML QC gate, contract, bake and preflight"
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
    /// Export Canonical Lesson Contract & Ecosystem manifests
    ExportContract {
        /// Path to an exported .json lesson contract
        lesson_source: PathBuf,
        /// Output directory
        #[arg(long)]
        out_dir: PathBuf,
        /// Series profile (default: izumi-jlpt-21)
        #[arg(long, default_value = "izumi-jlpt-21")]
        series: String,
    },
    /// Lesson contracts -> baked_book.json with permanent stable IDs
    Bake {
        /// All lessons of one booklet (.json contracts)
        #[arg(required = true, num_args = 1..)]
        lessons: Vec<PathBuf>,
        /// ID registry of the booklet; keep it with the private book data
        #[arg(long)]
        registry: PathBuf,
        /// Output directory
        #[arg(long)]
        out_dir: PathBuf,
        /// baked_book.json of earlier booklets, for cumulative kanji
        #[arg(long, num_args = 0..)]
        prior: Vec<PathBuf>,
        /// Create the registry (first bake of a booklet only)
        #[arg(long)]
        new_registry: bool,
        /// Confirm that look-alike items really are new items
        #[arg(long)]
        accept_new_ids: bool,
    },
    /// Release gate: print spec, alt text, raw ruby, stable IDs, 4 goals / kanji ceiling
    Preflight {
        /// baked_book.json
        baked_book: PathBuf,
        /// book_publication.yaml whose print_spec is checked
        #[arg(long)]
        publication: Option<PathBuf>,
        /// Built DOCX files to scan for raw ruby
        #[arg(long, num_args = 0..)]
        docx: Vec<PathBuf>,
        /// A lesson without 4 goals / the kanji ceiling is an error, not a warning
        #[arg(long)]
        strict: bool,
        /// Series profile whose per-level kanji ceilings apply (default: the flat 5-kanji standard)
        #[arg(long)]
        series: Option<String>,
        /// Output the report as JSON
        #[arg(long)]
        json: bool,
    },
    /// Compile a baked book into the semantic Layout IR v1 (no raw colours, fonts or widths)
    CompileIr {
        /// baked_book.json
        #[arg(long)]
        baked: PathBuf,
        /// Target edition name from book_publication.yaml (e.g. docx_student)
        #[arg(long)]
        target: String,
        /// Output layout_ir.v1.json
        #[arg(long)]
        out: PathBuf,
        /// book_publication.yaml (default: book_publication.yaml next to the baked book)
        #[arg(long)]
        publication: Option<PathBuf>,
        /// Theme pack id (default: izumi-style-v2)
        #[arg(long, default_value = "izumi-style-v2")]
        theme: String,
        /// Page spec id (a4 or b5)
        #[arg(long, default_value = "a4")]
        page: String,
        /// Series profile (default: izumi-jlpt-21)
        #[arg(long, default_value = "izumi-jlpt-21")]
        series: String,
    },
    /// Write schemas/layout_ir.v1.schema.json generated from the Rust structs
    DumpIrSchema {
        /// Output schema path
        #[arg(long)]
        out: PathBuf,
    },
    /// Publish one edition: Layout IR -> Python renderer -> Rust Strict Style v2 QC
    Publish {
        /// baked_book.json
        #[arg(long)]
        baked: PathBuf,
        /// Target edition name from book_publication.yaml (e.g. docx_student)
        #[arg(long)]
        target: String,
        /// Output .docx path
        #[arg(long)]
        out: PathBuf,
        /// book_publication.yaml (default: book_publication.yaml next to the baked book)
        #[arg(long)]
        publication: Option<PathBuf>,
        /// Theme pack id (default: izumi-style-v2)
        #[arg(long, default_value = "izumi-style-v2")]
        theme: String,
        /// Page spec id (a4 or b5)
        #[arg(long, default_value = "a4")]
        page: String,
        /// Series profile (default: izumi-jlpt-21)
        #[arg(long, default_value = "izumi-jlpt-21")]
        series: String,
        /// NetaYume assets root (default: $IZUMI_BOOK_EXTERNAL_ASSETS, then <repo>/assets)
        #[arg(long)]
        assets_dir: Option<PathBuf>,
        /// Fail when a cue/culture picture is missing instead of drawing a placeholder
        #[arg(long)]
        require_illustrations: bool,
        /// Allow the four legacy colours for old booklets (B7-B12)
        #[arg(long)]
        allow_legacy: bool,
        /// Maximum kanji cards per lesson (default 5; N3 uses 6)
        #[arg(long, default_value_t = DEFAULT_KANJI_CEILING)]
        kanji_ceiling: usize,
    },
}

/// An error that leaves the process with a specific exit code.
struct Failure {
    code: u8,
    prefix: &'static str,
    message: String,
}

impl Failure {
    fn error(message: impl Into<String>) -> Self {
        Self {
            code: 1,
            prefix: "ERROR",
            message: message.into(),
        }
    }

    fn decision(message: impl Into<String>) -> Self {
        Self {
            code: 3,
            prefix: "DECISION NEEDED",
            message: message.into(),
        }
    }

    fn from_bake(error: BakeError) -> Self {
        if error.doubt {
            Self::decision(error.message)
        } else {
            Self::error(error.message)
        }
    }
}

impl From<String> for Failure {
    fn from(message: String) -> Self {
        Self::error(message)
    }
}

fn main() -> ExitCode {
    let cli = Cli::parse();
    match run(cli) {
        Ok(code) => ExitCode::from(code),
        Err(failure) => {
            eprintln!("{}: {}", failure.prefix, failure.message);
            ExitCode::from(failure.code)
        }
    }
}

fn resolve_profile(name: &str) -> Result<SeriesProfile, Failure> {
    let id = SeriesId::parse(name).map_err(Failure::error)?;
    let profile = id.profile().map_err(Failure::error)?;
    let issues = profile.validate();
    if !issues.is_empty() {
        return Err(Failure::error(issues.join("; ")));
    }
    Ok(profile)
}

fn run(cli: Cli) -> Result<u8, Failure> {
    match cli.command {
        Commands::DumpTokens {
            theme,
            page,
            sha256,
        } => {
            let theme_id = ThemeId::parse(&theme).map_err(Failure::error)?;
            let page_id = PageId::parse(&page).map_err(Failure::error)?;
            if sha256 {
                println!("{}", tokens_sha256(theme_id, page_id));
            } else {
                let payload = dump_tokens(theme_id, page_id);
                let text = serde_json::to_string_pretty(&payload)
                    .map_err(|err| Failure::error(err.to_string()))?;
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
            let theme_id = ThemeId::parse(&theme).map_err(Failure::error)?;
            let page_id = PageId::parse(&page).map_err(Failure::error)?;
            let builder_warnings = load_builder_warnings(&docx_path, warnings_file.as_deref())
                .map_err(Failure::error)?;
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
                let text = serde_json::to_string_pretty(&report)
                    .map_err(|err| Failure::error(err.to_string()))?;
                println!("{text}");
            } else {
                let status = if report.passed { "PASS" } else { "FAIL" };
                println!("[IZUMI BOOK QC] {status} | {}", docx_path.display());
                let stats = serde_json::to_string(&report.stats)
                    .map_err(|err| Failure::error(err.to_string()))?;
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
        Commands::ExportContract {
            lesson_source,
            out_dir,
            series,
        } => {
            let profile = resolve_profile(&series)?;
            let contract = load_contract_file(&lesson_source).map_err(Failure::error)?;
            let contract_path =
                export_lesson_contract(&contract, &out_dir.join("lesson_contract.json"))
                    .map_err(Failure::error)?;
            let manifest_path =
                export_studio_manifest(&contract, &profile, &out_dir.join("studio_manifest.json"))
                    .map_err(Failure::error)?;
            let scope_path = export_qbank_chapter_scope(
                &contract,
                &profile,
                &out_dir.join("qbank_chapter_scope.json"),
            )
            .map_err(Failure::error)?;
            println!("Exported:");
            for path in [contract_path, manifest_path, scope_path] {
                println!("  - {}", path.display());
            }
            Ok(0)
        }
        Commands::Bake {
            lessons,
            registry,
            out_dir,
            prior,
            new_registry,
            accept_new_ids,
        } => {
            // A mistyped path would silently issue new IDs for the whole book.
            if !new_registry && !registry.exists() {
                return Err(Failure::error(format!(
                    "{} does not exist. First bake of this book: add --new-registry",
                    registry.display()
                )));
            }
            let _lock = registry_lock(&registry).map_err(Failure::from_bake)?;
            let existing = if registry.exists() {
                Some(load_registry(&registry).map_err(Failure::from_bake)?)
            } else {
                None
            };
            let mut prior_books = Vec::new();
            for path in &prior {
                prior_books.push(load_baked_book(path).map_err(Failure::from_bake)?);
            }
            let prior_text = prior_kanji_from_books(&prior_books);
            let mut contracts = Vec::new();
            for path in &lessons {
                contracts.push(load_contract_file(path).map_err(Failure::error)?);
            }
            let result = bake_book(&contracts, existing.as_ref(), &prior_text, accept_new_ids)
                .map_err(Failure::from_bake)?;
            // The registry goes first: baked files holding unregistered IDs would be worse than none.
            write_registry(&result.registry, &registry).map_err(Failure::error)?;
            let book_lessons = result
                .book
                .get("lessons")
                .and_then(serde_json::Value::as_array)
                .cloned()
                .unwrap_or_default();
            for lesson in &book_lessons {
                let stable_id = lesson
                    .get("stable_id")
                    .and_then(serde_json::Value::as_str)
                    .unwrap_or("lesson");
                write_pretty_json_file(lesson, &out_dir.join(stable_id).join("baked_lesson.json"))
                    .map_err(Failure::error)?;
            }
            let book_path = write_pretty_json_file(&result.book, &out_dir.join("baked_book.json"))
                .map_err(Failure::error)?;
            let kanji = result.book.get("kanji");
            let total = kanji
                .and_then(|value| value.get("total"))
                .and_then(serde_json::Value::as_u64)
                .unwrap_or(0);
            let target = kanji
                .and_then(|value| value.get("series_target"))
                .and_then(serde_json::Value::as_u64)
                .unwrap_or(0);
            println!(
                "[IZUMI BOOK BAKE] {} lesson(s) | kanji {total}/{target} | {}",
                book_lessons.len(),
                book_path.display()
            );
            for warning in &result.warnings {
                println!("  WARN : {warning}");
            }
            Ok(0)
        }
        Commands::Preflight {
            baked_book,
            publication,
            docx,
            strict,
            series,
            json,
        } => {
            let book = load_baked_book(&baked_book).map_err(Failure::from_bake)?;
            let lessons = book
                .get("lessons")
                .and_then(serde_json::Value::as_array)
                .cloned()
                .unwrap_or_default();
            let profile = match &series {
                Some(name) => Some(resolve_profile(name)?),
                None => None,
            };
            let print_spec = match &publication {
                Some(path) => {
                    let profile_ref = profile.clone().unwrap_or_else(SeriesProfile::izumi_jlpt21);
                    let loaded = load_publication(path, &profile_ref)
                        .map_err(|err| Failure::error(err.message))?;
                    loaded.print_spec
                }
                None => None,
            };
            let standard = match &profile {
                Some(profile) => LessonStandard::from_profile(profile),
                None => LessonStandard::default(),
            };
            let report = run_preflight(
                &lessons,
                print_spec.as_ref(),
                &docx,
                strict,
                standard,
                profile.as_ref(),
            );
            if json {
                let text = serde_json::to_string_pretty(&report)
                    .map_err(|err| Failure::error(err.to_string()))?;
                println!("{text}");
            } else {
                let status = if report.passed { "PASS" } else { "FAIL" };
                println!(
                    "[IZUMI BOOK PREFLIGHT] {status} | {{lessons: {}, docx_files: {}}}",
                    report.stats.lessons, report.stats.docx_files
                );
                if print_spec.is_none() {
                    println!(
                        "  NOTE : no print spec was checked (--publication with a print_spec)"
                    );
                }
                if docx.is_empty() {
                    println!("  NOTE : no DOCX was scanned for raw ruby (--docx)");
                }
                for error in &report.errors {
                    println!("  ERROR: {error}");
                }
                for warning in &report.warnings {
                    println!("  WARN : {warning}");
                }
            }
            Ok(if report.passed { 0 } else { 1 })
        }
        Commands::CompileIr {
            baked,
            target,
            out,
            publication,
            theme,
            page,
            series,
        } => {
            let profile = resolve_profile(&series)?;
            let theme_id = ThemeId::parse(&theme).map_err(Failure::error)?;
            let page_id = PageId::parse(&page).map_err(Failure::error)?;
            let book = load_baked_book(&baked).map_err(Failure::from_bake)?;
            let publication_path = match publication {
                Some(path) => path,
                None => baked
                    .parent()
                    .unwrap_or_else(|| Path::new("."))
                    .join("book_publication.yaml"),
            };
            if !publication_path.exists() {
                return Err(Failure::error(format!(
                    "{} not found; pass --publication <book_publication.yaml> to resolve target '{target}'",
                    publication_path.display()
                )));
            }
            let loaded = load_publication(&publication_path, &profile)
                .map_err(|err| Failure::error(err.message))?;
            let resolved = loaded.targets.get(&target).ok_or_else(|| {
                let names: Vec<&str> = loaded.targets.keys().map(String::as_str).collect();
                let available = if names.is_empty() {
                    "none".to_string()
                } else {
                    names.join(", ")
                };
                Failure::error(format!(
                    "unknown target '{target}' (available: {available})"
                ))
            })?;
            let document = compile_layout_ir(&book, resolved, &profile, theme_id, page_id)
                .map_err(Failure::error)?;
            let value =
                serde_json::to_value(&document).map_err(|err| Failure::error(err.to_string()))?;
            let text = serde_json::to_string_pretty(&value)
                .map_err(|err| Failure::error(err.to_string()))?;
            if let Some(parent) = out.parent() {
                if !parent.as_os_str().is_empty() {
                    std::fs::create_dir_all(parent).map_err(|err| {
                        Failure::error(format!("Cannot create {}: {err}", parent.display()))
                    })?;
                }
            }
            std::fs::write(&out, format!("{text}\n"))
                .map_err(|err| Failure::error(format!("Cannot write {}: {err}", out.display())))?;
            println!(
                "[IZUMI BOOK IR] {} -> {} ({} section(s))",
                document.book_id,
                out.display(),
                document.sections.len()
            );
            Ok(0)
        }
        Commands::DumpIrSchema { out } => {
            let text = schema_text().map_err(Failure::error)?;
            if let Some(parent) = out.parent() {
                if !parent.as_os_str().is_empty() {
                    std::fs::create_dir_all(parent).map_err(|err| {
                        Failure::error(format!("Cannot create {}: {err}", parent.display()))
                    })?;
                }
            }
            std::fs::write(&out, text)
                .map_err(|err| Failure::error(format!("Cannot write {}: {err}", out.display())))?;
            println!("{}", out.display());
            Ok(0)
        }
        Commands::Publish {
            baked,
            target,
            out,
            publication,
            theme,
            page,
            series,
            assets_dir,
            require_illustrations,
            allow_legacy,
            kanji_ceiling,
        } => {
            let profile = resolve_profile(&series)?;
            let theme_id = ThemeId::parse(&theme).map_err(Failure::error)?;
            let page_id = PageId::parse(&page).map_err(Failure::error)?;
            let book = load_baked_book(&baked).map_err(Failure::from_bake)?;
            let publication_path = publication_path_for(publication, &baked);
            if !publication_path.exists() {
                return Err(Failure::error(format!(
                    "{} not found; pass --publication <book_publication.yaml> to resolve target '{target}'",
                    publication_path.display()
                )));
            }
            let (loaded, resolved) =
                resolve_publication_target(&publication_path, &profile, &target)?;
            check_book_id(&book, &loaded, &profile).map_err(|err| Failure::error(err.message))?;
            match resolved.format.as_str() {
                "docx" => {}
                "qbank_json" | "studio_manifest" => {
                    if require_illustrations || assets_dir.is_some() {
                        return Err(Failure::error(format!(
                            "--assets-dir/--require-illustrations apply to docx targets only; target '{target}' is {}",
                            resolved.format
                        )));
                    }
                    return publish_data_target(&book, &resolved, &profile, &target, &out);
                }
                other => {
                    return Err(Failure::error(format!(
                        "target '{target}' has format '{other}' which `publish` cannot build"
                    )));
                }
            }
            let document = compile_layout_ir(&book, &resolved, &profile, theme_id, page_id)
                .map_err(Failure::error)?;
            let stamp = std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|duration| duration.as_nanos())
                .unwrap_or(0);
            let scratch = std::env::temp_dir()
                .join(format!("izumi-book-publish-{}-{stamp}", std::process::id()));
            let result = (|| -> Result<(), Failure> {
                std::fs::create_dir_all(&scratch).map_err(|err| {
                    Failure::error(format!("Cannot create {}: {err}", scratch.display()))
                })?;
                let ir_path = scratch.join("layout_ir.v1.json");
                let tokens_path = scratch.join("design_tokens.v2.json");
                let ir_value = serde_json::to_value(&document)
                    .map_err(|err| Failure::error(err.to_string()))?;
                let ir_text = serde_json::to_string_pretty(&ir_value)
                    .map_err(|err| Failure::error(err.to_string()))?;
                std::fs::write(&ir_path, format!("{ir_text}\n")).map_err(|err| {
                    Failure::error(format!("Cannot write {}: {err}", ir_path.display()))
                })?;
                let tokens_text = serde_json::to_string_pretty(&dump_tokens(theme_id, page_id))
                    .map_err(|err| Failure::error(err.to_string()))?;
                std::fs::write(&tokens_path, format!("{tokens_text}\n")).map_err(|err| {
                    Failure::error(format!("Cannot write {}: {err}", tokens_path.display()))
                })?;
                let python =
                    std::env::var("IZUMI_BOOK_PYTHON").unwrap_or_else(|_| "python".to_string());
                let mut command = Command::new(&python);
                command
                    .arg("-m")
                    .arg("izumi_book.renderer.render_ir")
                    .arg("--ir")
                    .arg(&ir_path)
                    .arg("--tokens")
                    .arg(&tokens_path)
                    .arg("--out")
                    .arg(&out)
                    .arg("--title")
                    .arg(&loaded.title)
                    .arg("--edition")
                    .arg(&loaded.edition);
                if let Some(dir) = &assets_dir {
                    command.arg("--assets-dir").arg(dir);
                }
                if require_illustrations {
                    command.arg("--require-illustrations");
                }
                let src = Path::new("src");
                if src.join("izumi_book").is_dir() {
                    let mut paths: Vec<PathBuf> = vec![src.to_path_buf()];
                    if let Some(existing) = std::env::var_os("PYTHONPATH") {
                        paths.extend(std::env::split_paths(&existing));
                    }
                    if let Ok(joined) = std::env::join_paths(paths) {
                        command.env("PYTHONPATH", joined);
                    }
                }
                let output = command.output().map_err(|err| {
                    Failure::error(format!(
                        "Cannot run {python} -m izumi_book.renderer.render_ir: {err}"
                    ))
                })?;
                let stdout = String::from_utf8_lossy(&output.stdout);
                let stderr = String::from_utf8_lossy(&output.stderr);
                if !output.status.success() {
                    let detail = if stderr.trim().is_empty() {
                        stdout.trim().to_string()
                    } else {
                        stderr.trim().to_string()
                    };
                    return Err(Failure::error(format!(
                        "render_ir failed ({}): {detail}",
                        output.status
                    )));
                }
                for line in stdout.lines() {
                    if !line.trim().is_empty() {
                        println!("{line}");
                    }
                }
                if !out.exists() {
                    return Err(Failure::error(format!(
                        "render_ir reported success but {} does not exist",
                        out.display()
                    )));
                }
                let builder_warnings = load_builder_warnings(&out, None).map_err(Failure::error)?;
                let opts = QcOptions {
                    theme: theme_id,
                    page: page_id,
                    allow_legacy,
                    kanji_ceiling,
                    require_brand: Some("IZUMI BOOK".to_string()),
                    expect_thumb_tabs: true,
                    builder_warnings,
                };
                let report = audit_docx(&out, &opts);
                for error in &report.errors {
                    println!("  ERROR: {error}");
                }
                for warning in &report.warnings {
                    println!("  WARN : {warning}");
                }
                if !report.passed || !report.errors.is_empty() || !report.warnings.is_empty() {
                    return Err(Failure::error(format!(
                        "QC FAIL for {} ({} error(s), {} warning(s))",
                        out.display(),
                        report.errors.len(),
                        report.warnings.len()
                    )));
                }
                println!(
                    "[IZUMI BOOK PUBLISH] PASS | target={target} | {}",
                    out.display()
                );
                Ok(())
            })();
            let _ = std::fs::remove_dir_all(&scratch);
            result.map(|()| 0)
        }
    }
}

/// Writes the data targets (`qbank_json`, `studio_manifest`) of one publication target: one folder
/// per lesson `stable_id`, mirroring `publication.export_lesson_targets`. Never writes a DOCX.
fn publish_data_target(
    book: &serde_json::Value,
    target_cfg: &Target,
    profile: &SeriesProfile,
    target: &str,
    out: &Path,
) -> Result<u8, Failure> {
    let lessons = book
        .get("lessons")
        .and_then(serde_json::Value::as_array)
        .ok_or_else(|| Failure::error("baked book has no lessons array".to_string()))?;
    if lessons.is_empty() {
        return Err(Failure::error(
            "baked book has no lesson to publish".to_string(),
        ));
    }
    std::fs::create_dir_all(out)
        .map_err(|err| Failure::error(format!("Cannot create {}: {err}", out.display())))?;
    let mut count = 0usize;
    for lesson in lessons {
        let stable_id = lesson
            .get("stable_id")
            .and_then(serde_json::Value::as_str)
            .ok_or_else(|| Failure::error("a baked lesson has no stable_id".to_string()))?;
        let folder = out.join(stable_id);
        std::fs::create_dir_all(&folder)
            .map_err(|err| Failure::error(format!("Cannot create {}: {err}", folder.display())))?;
        let files =
            export_lesson_targets(lesson, target_cfg, &folder, profile).map_err(Failure::error)?;
        count += files.len();
    }
    println!(
        "[IZUMI BOOK PUBLISH] PASS | target={target} | {} file(s) | {}",
        count,
        out.display()
    );
    Ok(0)
}

fn publication_path_for(publication: Option<PathBuf>, baked: &Path) -> PathBuf {
    match publication {
        Some(path) => path,
        None => baked
            .parent()
            .unwrap_or_else(|| Path::new("."))
            .join("book_publication.yaml"),
    }
}

fn resolve_publication_target(
    publication: &Path,
    profile: &SeriesProfile,
    target: &str,
) -> Result<
    (
        izumi_book_core::publication::Publication,
        izumi_book_core::publication::Target,
    ),
    Failure,
> {
    let loaded =
        load_publication(publication, profile).map_err(|err| Failure::error(err.message))?;
    let resolved = loaded.targets.get(target).cloned().ok_or_else(|| {
        let names: Vec<&str> = loaded.targets.keys().map(String::as_str).collect();
        let available = if names.is_empty() {
            "none".to_string()
        } else {
            names.join(", ")
        };
        Failure::error(format!(
            "unknown target '{target}' (available: {available})"
        ))
    })?;
    Ok((loaded, resolved))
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
