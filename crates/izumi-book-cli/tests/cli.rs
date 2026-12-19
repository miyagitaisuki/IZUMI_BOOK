//! CLI smoke tests for `izumi-book-rs`.

use std::process::Command;

fn bin() -> Command {
    Command::new(env!("CARGO_BIN_EXE_izumi-book-rs"))
}

#[test]
fn dump_tokens_emits_complete_json() {
    let output = bin()
        .args(["dump-tokens", "--page", "a4"])
        .output()
        .expect("run dump-tokens");
    assert!(
        output.status.success(),
        "stderr: {}",
        String::from_utf8_lossy(&output.stderr)
    );
    let payload: serde_json::Value =
        serde_json::from_slice(&output.stdout).expect("dump-tokens must be valid JSON");
    assert_eq!(payload["theme"]["id"], "izumi-style-v2");
    assert_eq!(payload["page"]["id"], "a4");
    assert_eq!(payload["theme"]["styles"].as_array().unwrap().len(), 22);
    assert_eq!(payload["theme"]["icons"].as_array().unwrap().len(), 14);
    assert_eq!(payload["theme"]["roles"].as_array().unwrap().len(), 5);
    assert_eq!(payload["sections"].as_array().unwrap().len(), 9);
    assert_eq!(payload["tables"].as_array().unwrap().len(), 11);
}

#[test]
fn dump_tokens_sha256_is_stable_and_matches_core() {
    use izumi_book_core::design::{tokens_sha256, PageId, ThemeId};
    let output = bin()
        .args(["dump-tokens", "--sha256"])
        .output()
        .expect("run dump-tokens --sha256");
    assert!(output.status.success());
    let hash = String::from_utf8(output.stdout)
        .expect("hash is utf-8")
        .trim()
        .to_string();
    assert_eq!(hash.len(), 64);
    assert_eq!(
        hash,
        tokens_sha256(ThemeId::IzumiStyleV2, PageId::A4),
        "CLI hash must match the locked core snapshot"
    );
}

#[test]
fn dump_tokens_b5_scales_table_widths() {
    let output = bin()
        .args(["dump-tokens", "--page", "b5"])
        .output()
        .expect("run dump-tokens");
    assert!(output.status.success());
    let payload: serde_json::Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(payload["page"]["content_width_cm"], 14.6);
    let table = &payload["tables"][0];
    let widths = table["widths_cm"].as_array().unwrap();
    let total: f64 = widths.iter().map(|w| w.as_f64().unwrap()).sum();
    assert!((total - 14.6).abs() < 1e-6);
}

#[test]
fn qc_missing_file_reports_fail_and_exit_code_1() {
    let missing = std::env::temp_dir().join("izumi_qc_cli_definitely_missing.docx");
    let output = bin()
        .args(["qc", missing.to_str().unwrap()])
        .output()
        .expect("run qc");
    assert_eq!(output.status.code(), Some(1));
    let stdout = String::from_utf8_lossy(&output.stdout);
    assert!(stdout.contains("[IZUMI BOOK QC] FAIL"), "stdout: {stdout}");
    assert!(stdout.contains("File not found"), "stdout: {stdout}");
}

#[test]
fn qc_invalid_theme_or_page_is_a_usage_error() {
    let output = bin()
        .args(["qc", "whatever.docx", "--page", "letter"])
        .output()
        .expect("run qc");
    assert!(!output.status.success());
    let stderr = String::from_utf8_lossy(&output.stderr);
    assert!(stderr.contains("Unknown page spec"), "stderr: {stderr}");
}

#[test]
fn publish_qbank_and_audio_export_json_manifests_not_docx() {
    let root = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("..")
        .join("..");
    let sample = root.join("examples").join("sample_publication");
    let work = std::env::temp_dir().join(format!("izumi_publish_data_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&work);
    std::fs::create_dir_all(&work).expect("work dir");

    let baked = work.join("baked");
    let output = bin()
        .arg("bake")
        .arg(sample.join("lesson_01.json"))
        .arg(sample.join("lesson_02.json"))
        .arg("--registry")
        .arg(work.join("registry.json"))
        .arg("--new-registry")
        .arg("--out-dir")
        .arg(&baked)
        .output()
        .expect("run bake");
    assert!(
        output.status.success(),
        "bake stderr: {}",
        String::from_utf8_lossy(&output.stderr)
    );

    let targets: [(&str, &[&str]); 2] = [
        (
            "qbank",
            &["qbank_chapter_scope.json", "qbank_questions.json"],
        ),
        ("audio", &["studio_manifest.json"]),
    ];
    for (target, expected) in targets {
        let out_dir = work.join(target);
        let output = bin()
            .arg("publish")
            .arg("--baked")
            .arg(baked.join("baked_book.json"))
            .arg("--publication")
            .arg(sample.join("book_publication.yaml"))
            .arg("--target")
            .arg(target)
            .arg("--out")
            .arg(&out_dir)
            .output()
            .expect("run publish");
        assert!(
            output.status.success(),
            "{target} stderr: {}",
            String::from_utf8_lossy(&output.stderr)
        );
        let stdout = String::from_utf8_lossy(&output.stdout);
        assert!(
            stdout.contains("[IZUMI BOOK PUBLISH] PASS"),
            "stdout: {stdout}"
        );
        for stable_id in ["B01_L01", "B01_L02"] {
            for name in expected {
                let file = out_dir.join(stable_id).join(name);
                let bytes = std::fs::read(&file)
                    .unwrap_or_else(|err| panic!("missing {}: {err}", file.display()));
                assert!(
                    !bytes.starts_with(b"PK"),
                    "{} must be a JSON manifest, not a DOCX/ZIP",
                    file.display()
                );
                let value: serde_json::Value =
                    serde_json::from_slice(&bytes).expect("manifest must be valid JSON");
                assert!(
                    value.is_object(),
                    "{} must be a JSON object",
                    file.display()
                );
            }
            assert!(
                !out_dir.join(stable_id).join("build_warnings.json").exists(),
                "{target} must not render a DOCX"
            );
        }
    }
    let _ = std::fs::remove_dir_all(&work);
}
