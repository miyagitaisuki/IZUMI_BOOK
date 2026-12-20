"""N3 contract extension + 9-section Layout IR + renderer/publish tests.

Covers the N3 preflight foundation (REQ-01 / REQ-02):

* optional `lesson_contract` v1 N3 fields (`kb_refs`, `grammar_points[].register`, `n3`)
  keep b01-b12 (N5/N4) contracts valid and reject malformed N3 payloads;
* the Rust core compiles an N3 baked book into the nine N3 sections with the three register
  labels and the N3-only blocks (onomatopoeia, contrast table, drills, homophones, ...);
* `izumi-book-rs publish` + `qc --kanji-ceiling 6` pass with 0 errors / 0 warnings on the N3
  sample and the student target hides answers while the teacher target shows them.
"""
from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from izumi_book.contracts import validate_lesson_contract

N3_SAMPLE = ROOT / "tests" / "fixtures" / "n3_sample"
N5_SAMPLE = ROOT / "examples" / "sample_publication"
N3_TITLES = [
    "Văn bản ngữ cảnh & hội thoại",
    "Từ vựng, collocation & từ tượng thanh/tượng hình",
    "Ngữ pháp & nhãn văn phong",
    "Bảng đối chiếu cấu trúc dễ nhầm",
    "Bài tập thực hành (★ & ngữ pháp đoạn văn)",
    "Kanji, từ đồng âm & chiến thuật đọc hiểu",
    "Quét thông tin & thảo luận",
    "Văn hóa công sở & xã hội hiện đại",
    "Tự đánh giá 4 cột khớp Can-do",
]
N3_KANA = [
    "本文{ほんぶん}・かいわ",
    "語彙{ごい}・連語{れんご}",
    "文法{ぶんぽう}・使{つか}い分{わ}け",
    "使{つか}い分{わ}け・表現{ひょうげん}ノート",
    "実践{じっせん}れんしゅう",
    "よみかき",
    "まとめのれんしゅう",
    "ぶんか",
    "じこひょうか",
]
REGISTERS = ["【書き・話し両方】", "【硬い表現】", "【話し言葉】"]


def _target_dir() -> Path:
    configured = os.environ.get("CARGO_TARGET_DIR")
    return Path(configured) / "debug" if configured else ROOT / "target" / "debug"


@pytest.fixture(scope="session")
def rust_cli() -> Path:
    """Build `izumi-book-rs` once and return the binary path."""
    result = subprocess.run(
        ["cargo", "build", "--locked", "-p", "izumi-book-cli"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=900,
        check=False,
    )
    assert result.returncode == 0, f"cargo build failed:\n{result.stdout}\n{result.stderr}"
    name = "izumi-book-rs.exe" if os.name == "nt" else "izumi-book-rs"
    binary = _target_dir() / name
    assert binary.is_file(), f"CLI binary not found at {binary}"
    return binary


def _run_rust_raw(binary: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(binary), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
        check=False,
    )


def _run_rust(binary: Path, *args: str) -> subprocess.CompletedProcess:
    result = _run_rust_raw(binary, *args)
    assert result.returncode == 0, (
        f"izumi-book-rs {' '.join(args)} failed ({result.returncode}):\n{result.stdout}\n{result.stderr}"
    )
    return result


def _load_n3_contract() -> dict:
    return json.loads((N3_SAMPLE / "lesson_01.json").read_text(encoding="utf-8"))


def _docx_xml(path: Path) -> str:
    with zipfile.ZipFile(path) as zf:
        return zf.read("word/document.xml").decode("utf-8")


def _docx_text(xml: str) -> str:
    base_only = re.sub(r"<w:rt>.*?</w:rt>", "", xml, flags=re.DOTALL)
    return "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", base_only))


# --- 1. contract extension (Python validator + schema) -------------------------------------------


def test_n3_contract_extension_validates_and_keeps_n5_compatible():
    contract = _load_n3_contract()
    validate_lesson_contract(contract)

    # N5 sample (no register / kb_refs / n3) stays valid: the N3 fields are optional.
    n5 = json.loads((N5_SAMPLE / "lesson_01.json").read_text(encoding="utf-8"))
    assert n5["jlpt_level"] == "N5"
    assert "kb_refs" not in n5 and "n3" not in n5
    validate_lesson_contract(n5)

    # register is required for N3 lessons
    missing = copy.deepcopy(contract)
    del missing["grammar_points"][0]["register"]
    with pytest.raises((jsonschema.ValidationError, ValueError)):
        validate_lesson_contract(missing)

    # register label must be one of the three allowed N3 labels
    bad_label = copy.deepcopy(contract)
    bad_label["grammar_points"][0]["register"] = "【Sai】"
    with pytest.raises((jsonschema.ValidationError, ValueError)):
        validate_lesson_contract(bad_label)

    # duplicate kb_refs are refused
    dup = copy.deepcopy(contract)
    dup["kb_refs"] = [dup["kb_refs"][0], copy.deepcopy(dup["kb_refs"][0])]
    with pytest.raises(ValueError, match="duplicate kb_ref"):
        validate_lesson_contract(dup)

    # unknown N3 payload keys and malformed pairs are refused by the schema
    unknown = copy.deepcopy(contract)
    unknown["n3"]["invented"] = "x"
    with pytest.raises(jsonschema.ValidationError):
        validate_lesson_contract(unknown)
    bad_pairs = copy.deepcopy(contract)
    bad_pairs["n3"]["onomatopoeia"] = [["only-one"]]
    with pytest.raises(jsonschema.ValidationError):
        validate_lesson_contract(bad_pairs)


# --- 2. Rust core: bake -> compile-ir -> N3 nine sections + register labels -----------------------


def test_n3_ir_and_publish_e2e(tmp_path, rust_cli):
    baked = tmp_path / "baked"
    _run_rust(
        rust_cli,
        "bake",
        str(N3_SAMPLE / "lesson_01.json"),
        "--registry",
        str(tmp_path / "registry.json"),
        "--new-registry",
        "--out-dir",
        str(baked),
    )
    baked_lesson = json.loads((baked / "baked_book.json").read_text(encoding="utf-8"))["lessons"][0]
    assert baked_lesson["n3"]["onomatopoeia"] == [["うっかり", "lỡ quên"], ["さっさと", "nhanh chóng"]]
    assert [gp["register"] for gp in baked_lesson["grammar_points"]] == REGISTERS
    assert baked_lesson["kb_refs"][0] == {"slot_type": "kanji", "kb_id": "KNJ-0398"}

    ir_path = tmp_path / "ir_student.json"
    _run_rust(
        rust_cli,
        "compile-ir",
        "--baked",
        str(baked / "baked_book.json"),
        "--publication",
        str(N3_SAMPLE / "book_publication.yaml"),
        "--target",
        "docx_student",
        "--out",
        str(ir_path),
    )
    ir = json.loads(ir_path.read_text(encoding="utf-8"))
    assert ir["book_id"] == "IZUMI_N3_B13"
    assert ir["jlpt_level"] == "N3"
    lesson_sections = [
        s
        for s in ir["sections"]
        if s["kind"]
        in (
            "dialogue",
            "vocabulary",
            "grammar",
            "expression_notes",
            "practice",
            "reading_writing",
            "review_practice",
            "culture",
            "self_evaluation",
        )
    ]
    assert [s["title"] for s in lesson_sections] == N3_TITLES
    headers = [
        next(b for b in s["blocks"] if b["kind"] == "section_header")
        for s in lesson_sections
    ]
    assert [h["number"] for h in headers] == list(range(1, 10))
    assert [h["jp_kana"] for h in headers] == N3_KANA
    assert [h["vn_label"] for h in headers] == N3_TITLES

    all_blocks = [b for s in lesson_sections for b in s["blocks"]]
    pattern_boxes = [b for b in all_blocks if b["kind"] == "pattern_box"]
    assert [b["register"] for b in pattern_boxes] == REGISTERS
    callouts = [b for b in all_blocks if b["kind"] == "callout_card"]
    assert any((c.get("title") or "") == "オノマトペ" for c in callouts)
    assert any((c.get("title") or "") == "読解{どっかい}のポイント" for c in callouts)
    tables = [b for b in all_blocks if b["kind"] == "semantic_table"]
    assert any(t.get("table_kind") == "n3_contrast" for t in tables)
    contrast = next(t for t in tables if t.get("table_kind") == "n3_contrast")
    assert contrast["header"] == ["Cặp cấu trúc", "◯ Dùng đúng", "× Dùng sai", "Giải thích"]
    assert contrast["rows"][0][1].startswith("◯ ") and contrast["rows"][0][2].startswith("× ")

    # publish student + teacher with the N3 kanji ceiling (6)
    for target in ("docx_student", "docx_teacher"):
        folder = tmp_path / target
        out = folder / f"{target}.docx"
        _run_rust(
            rust_cli,
            "publish",
            "--baked",
            str(baked / "baked_book.json"),
            "--publication",
            str(N3_SAMPLE / "book_publication.yaml"),
            "--target",
            target,
            "--out",
            str(out),
            "--kanji-ceiling",
            "6",
        )
        assert out.is_file() and out.stat().st_size > 10_000, target
        warnings = json.loads((folder / "build_warnings.json").read_text(encoding="utf-8"))
        assert warnings == [], warnings
        qc = _run_rust_raw(
            rust_cli,
            "qc",
            str(out),
            "--require-brand",
            "IZUMI BOOK",
            "--kanji-ceiling",
            "6",
            "--json",
        )
        report = json.loads(qc.stdout)
        assert qc.returncode == 0 and report["passed"] is True, report
        assert report["errors"] == [] and report["warnings"] == [], report
        assert report["stats"]["kanji_cards"] == 6
        assert report["stats"]["ruby_count"] > 100
        assert report["stats"]["style_violations"] == 0
        assert report["stats"]["color_violations"] == 0

    student_xml = _docx_xml(tmp_path / "docx_student" / "docx_student.docx")
    teacher_xml = _docx_xml(tmp_path / "docx_teacher" / "docx_teacher.docx")
    student_text = _docx_text(student_xml)
    teacher_text = _docx_text(teacher_xml)

    # register labels are rendered (with ruby on their kanji)
    for kanji_text in ("【硬い表現】", "【話し言葉】", "【書き・話し両方】"):
        assert kanji_text in student_text and kanji_text in teacher_text, kanji_text
    ruby_blocks = re.findall(r"<w:ruby>.*?</w:ruby>", student_xml, re.DOTALL)
    assert any(
        "<w:t>硬</w:t>" in block and "<w:t>かた</w:t>" in block for block in ruby_blocks
    ), "register label must be wrapped in ruby"
    assert "オノマトペ" in student_text
    assert "同音異義語" in student_text
    assert "◯" in student_text and "×" in student_text

    # student target hides answers/explanations; teacher target shows them
    assert "→ ①" not in student_text
    assert "diễn tả việc làm trước khi trạng thái thay đổi" not in student_text
    assert "→ ①" in teacher_text
    assert "diễn tả việc làm trước khi trạng thái thay đổi" in teacher_text


def test_n5_ir_has_no_register_field(tmp_path, rust_cli):
    """N5/N4 IR stays byte-shaped as before: empty register is skipped from PatternBox."""
    baked = tmp_path / "baked"
    _run_rust(
        rust_cli,
        "bake",
        str(N5_SAMPLE / "lesson_01.json"),
        "--registry",
        str(tmp_path / "registry.json"),
        "--new-registry",
        "--out-dir",
        str(baked),
    )
    ir_path = tmp_path / "ir.json"
    _run_rust(
        rust_cli,
        "compile-ir",
        "--baked",
        str(baked / "baked_book.json"),
        "--publication",
        str(N5_SAMPLE / "book_publication.yaml"),
        "--target",
        "docx_student",
        "--out",
        str(ir_path),
    )
    ir = json.loads(ir_path.read_text(encoding="utf-8"))
    assert ir["jlpt_level"] == "N5"
    pattern_boxes = [
        b
        for s in ir["sections"]
        for b in s["blocks"]
        if b["kind"] == "pattern_box"
    ]
    assert pattern_boxes, "N5 sample must still contain grammar pattern boxes"
    assert all("register" not in block for block in pattern_boxes)
