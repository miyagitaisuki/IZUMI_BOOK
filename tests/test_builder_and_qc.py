import json
import sys
from pathlib import Path

from izumi_book import builder as gb
from izumi_book.qc import audit_docx

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "examples" / "sample_lesson"
if str(SAMPLE_DIR) not in sys.path:
    sys.path.insert(0, str(SAMPLE_DIR))

from build_sample_lesson import build_sample


def test_sample_lesson_build_and_qc_pass(tmp_path):
    out_docx = tmp_path / "sample.docx"
    _, warnings = build_sample(out_docx)
    assert warnings == []
    report = audit_docx(out_docx, builder_warnings=warnings, require_brand="IZUMI BOOK")
    assert report.passed, f"Errors: {report.errors} | Warnings: {report.warnings}"
    assert report.stats["cant_split_rows"] == report.stats["table_rows"]
    assert report.stats["ruby_count"] > 0
    assert report.stats["thumb_tab_headers"] >= 2


def test_negative_bare_kanji_and_float_margins(tmp_path):
    gb.reset_state()
    doc = gb.setup_document()
    gb.start_section(doc, "第1課　テスト", lesson_no=1)
    gb.set_lesson(1, {1: {"kanji": "", "vocab": [], "extra": []}}, fade=False)
    gb.para(doc, "GT_Body", "日本語のテスト")  # bare kanji -> warning
    t = doc.add_table(rows=1, cols=1)
    gb.cell_margins(t.cell(0, 0), top=0.15)  # float cm bug -> warning
    assert any("thiếu furigana" in w for w in gb.WARNINGS)
    assert any("float < 5.0" in w for w in gb.WARNINGS)


def test_qc_cli_ingests_builder_warnings_sidecar(tmp_path, capsys):
    from izumi_book.cli import main

    out_docx = tmp_path / "sample.docx"
    _, warnings = build_sample(out_docx)
    assert warnings == []
    # No sidecar yet -> clean PASS.
    assert main(["qc", str(out_docx)]) == 0
    # Write a sidecar with one warning -> QC must ingest it and FAIL.
    (tmp_path / "build_warnings.json").write_text(
        __import__("json").dumps(["[Bài 1] cảnh báo thử"], ensure_ascii=False), encoding="utf-8"
    )
    assert main(["qc", str(out_docx)]) == 1
    out = capsys.readouterr().out
    assert "cảnh báo thử" in out


def test_qc_cli_is_a_deprecated_wrapper_forwarding_to_rust(tmp_path, capsys):
    from izumi_book.cli import main

    out_docx = tmp_path / "sample.docx"
    _, warnings = build_sample(out_docx)
    assert warnings == []
    assert main(["qc", str(out_docx), "--json"]) == 0
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert report["passed"] is True and report["errors"] == [] and report["warnings"] == []
    # The Rust Strict Style v2 report carries whitelist counters the Python gate never had.
    assert "color_violations" in report["stats"]
    assert "DEPRECATED" in captured.err and "izumi-book-cli -- qc" in captured.err
