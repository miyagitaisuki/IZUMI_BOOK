"""Golden parity test: the Rust core must match the Python pipeline byte for byte.

REQ-04 of HD-20261219-izumi-book-rust-pr2: JSON output of the Rust commands
(`baked_book.json`, `studio_manifest.json`, `qbank_chapter_scope.json`, `preflight --json`)
must equal what `src/izumi_book` produces for the same sample lessons.

The test builds `izumi-book-rs` through cargo (honouring `CARGO_TARGET_DIR`) and runs the
same inputs through both implementations. Line endings are normalised because Python's text
mode writes CRLF on Windows while Rust always writes LF.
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

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
SAMPLE = ROOT / "examples" / "sample_publication"
SAMPLE_LESSON_DIR = ROOT / "examples" / "sample_lesson"
if str(SAMPLE_LESSON_DIR) not in sys.path:
    sys.path.insert(0, str(SAMPLE_LESSON_DIR))

from izumi_book.bake import bake_book
from izumi_book.bake import write_json as py_write_json
from izumi_book.cli import main as cli_main
from izumi_book.contracts import (
    export_lesson_contract,
    export_qbank_chapter_scope,
    export_studio_manifest,
)
from izumi_book.preflight import run_preflight
from izumi_book.publication import load_publication

CR, LF = chr(13), chr(10)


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
    assert result.returncode == 0, f"cargo build failed:{LF}{result.stdout}{LF}{result.stderr}"
    name = "izumi-book-rs.exe" if os.name == "nt" else "izumi-book-rs"
    binary = _target_dir() / name
    assert binary.is_file(), f"CLI binary not found at {binary}"
    return binary


def run_rust_raw(binary: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(binary), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )


def run_rust(binary: Path, *args: str) -> subprocess.CompletedProcess:
    result = run_rust_raw(binary, *args)
    assert result.returncode == 0, (
        f"izumi-book-rs {' '.join(args)} failed ({result.returncode}):{LF}"
        f"{result.stdout}{LF}{result.stderr}"
    )
    return result


def normalized(path: Path) -> str:
    """File text with platform newline translation removed (Python writes CRLF on Windows)."""
    return path.read_text(encoding="utf-8").replace(CR + LF, LF)


def same_text(left: Path, right: Path) -> bool:
    return normalized(left) == normalized(right)


def sample_lessons() -> list[dict]:
    return [
        json.loads((SAMPLE / f"lesson_{n}.json").read_text(encoding="utf-8"))
        for n in ("01", "02")
    ]


def write_json(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + LF, encoding="utf-8")
    return path


def build_docx(path: Path, body_text: str, footer_text: str | None = None) -> Path:
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{w}"><w:body><w:p><w:r><w:t>{body_text}</w:t></w:r></w:p></w:body></w:document>',
        )
        if footer_text is not None:
            zf.writestr(
                "word/footer1.xml",
                f'<w:ftr xmlns:w="{w}"><w:p><w:r><w:t>{footer_text}</w:t></w:r></w:p></w:ftr>',
            )
    return path


# --- 1. contract exporters -------------------------------------------------------------------------


def test_export_contract_parity(tmp_path, rust_cli):
    from sample_lesson_data import LESSON_CONTRACT

    source = write_json(tmp_path / "contract.json", LESSON_CONTRACT)
    py_dir, rust_dir = tmp_path / "py", tmp_path / "rs"
    export_lesson_contract(LESSON_CONTRACT, py_dir / "lesson_contract.json")
    export_studio_manifest(LESSON_CONTRACT, py_dir / "studio_manifest.json")
    export_qbank_chapter_scope(LESSON_CONTRACT, py_dir / "qbank_chapter_scope.json")
    run_rust(rust_cli, "export-contract", str(source), "--out-dir", str(rust_dir))
    for name in ("lesson_contract.json", "studio_manifest.json", "qbank_chapter_scope.json"):
        assert same_text(py_dir / name, rust_dir / name), (
            f"{name} differs{LF}--- python ---{LF}{normalized(py_dir / name)}"
            f"{LF}--- rust ---{LF}{normalized(rust_dir / name)}"
        )


# --- 2. bake ---------------------------------------------------------------------------------------


def _compare_dirs(py_out: Path, rust_out: Path, names: list[str]) -> None:
    for name in names:
        assert same_text(py_out / name, rust_out / name), (
            f"{name} differs between Python and Rust{LF}--- python ---{LF}{normalized(py_out / name)}"
            f"{LF}--- rust ---{LF}{normalized(rust_out / name)}"
        )


def test_bake_parity_first_and_second_pass(tmp_path, rust_cli):
    lessons = [str(SAMPLE / f"lesson_{n}.json") for n in ("01", "02")]
    py_registry, py_out = tmp_path / "py_ids.json", tmp_path / "py_out"
    rust_registry, rust_out = tmp_path / "rs_ids.json", tmp_path / "rs_out"

    assert cli_main(["bake", *lessons, "--registry", str(py_registry), "--out-dir", str(py_out), "--new-registry"]) == 0
    run_rust(
        rust_cli, "bake", *lessons,
        "--registry", str(rust_registry), "--out-dir", str(rust_out), "--new-registry",
    )
    names = ["baked_book.json", "B01_L01/baked_lesson.json", "B01_L02/baked_lesson.json"]
    _compare_dirs(py_out, rust_out, names)
    assert same_text(py_registry, rust_registry), "registry differs after the first bake"

    # Second bake on the same registry: nothing may move, the registry must stay identical.
    registry_before = normalized(rust_registry)
    assert cli_main(["bake", *lessons, "--registry", str(py_registry), "--out-dir", str(py_out)]) == 0
    run_rust(rust_cli, "bake", *lessons, "--registry", str(rust_registry), "--out-dir", str(rust_out))
    assert normalized(rust_registry) == registry_before
    _compare_dirs(py_out, rust_out, names)


def test_bake_parity_after_edits(tmp_path, rust_cli):
    """Insert a word, reorder a list, fix a reading and an answer: both sides must agree."""
    first_registry = tmp_path / "first_ids.json"
    assert cli_main([
        "bake", str(SAMPLE / "lesson_01.json"), str(SAMPLE / "lesson_02.json"),
        "--registry", str(first_registry), "--out-dir", str(tmp_path / "first_out"), "--new-registry",
    ]) == 0

    def edited() -> list[dict]:
        lessons = sample_lessons()
        word = {"group": "Danh từ", "word_ruby": "駅{えき}", "meaning": "nhà ga", "note": ""}
        vocab = lessons[0]["vocabulary"]
        removed = vocab.pop(1)
        lessons[0]["vocabulary"] = [word, *reversed(vocab)]
        lessons[0]["exercises"][0]["items"].insert(
            0, {"question": "ジョン ／ 会社員{かいしゃいん}", "answer": "ジョンさんは会社員{かいしゃいん}です。"}
        )
        lessons[0]["exercises"][0]["items"][1]["answer"] = "はい、ゆいさんは学生{がくせい}です。"
        lessons[0]["vocabulary"][1]["word_ruby"] = "日本語{ニホンゴ}"
        assert removed["word_ruby"] == "学生{がくせい}"
        return lessons

    edited_dir = tmp_path / "edited"
    edited_dir.mkdir()
    files = [
        str(write_json(edited_dir / f"lesson_{index:02d}.json", lesson))
        for index, lesson in enumerate(edited(), 1)
    ]

    py_registry, rust_registry = tmp_path / "py_ids.json", tmp_path / "rs_ids.json"
    py_registry.write_bytes(first_registry.read_bytes())
    rust_registry.write_bytes(first_registry.read_bytes())
    py_out, rust_out = tmp_path / "py_out", tmp_path / "rs_out"
    assert cli_main(["bake", *files, "--registry", str(py_registry), "--out-dir", str(py_out)]) == 0
    run_rust(rust_cli, "bake", *files, "--registry", str(rust_registry), "--out-dir", str(rust_out))
    _compare_dirs(py_out, rust_out, ["baked_book.json", "B01_L01/baked_lesson.json", "B01_L02/baked_lesson.json"])
    assert same_text(py_registry, rust_registry), "registry differs after edits"


def test_bake_cli_doubt_exit_code(tmp_path, rust_cli):
    """A wording change that may be an edit or a replacement is a doubt: exit code 3, nothing saved."""
    lessons = tmp_path / "lessons"
    lessons.mkdir()
    source = sample_lessons()
    source[1]["writing"]["prompt"] = "Viết lịch cuối tuần của gia đình bạn."
    files = [
        str(write_json(lessons / f"lesson_{index:02d}.json", lesson))
        for index, lesson in enumerate(source, 1)
    ]
    py_registry, rust_registry = tmp_path / "py_ids.json", tmp_path / "rs_ids.json"
    assert cli_main([
        "bake", str(SAMPLE / "lesson_01.json"), str(SAMPLE / "lesson_02.json"),
        "--registry", str(py_registry), "--out-dir", str(tmp_path / "first"), "--new-registry",
    ]) == 0
    run_rust(
        rust_cli, "bake", str(SAMPLE / "lesson_01.json"), str(SAMPLE / "lesson_02.json"),
        "--registry", str(rust_registry), "--out-dir", str(tmp_path / "rust_first"), "--new-registry",
    )

    py_code = cli_main(["bake", *files, "--registry", str(py_registry), "--out-dir", str(tmp_path / "py_out")])
    result = run_rust_raw(
        rust_cli, "bake", *files, "--registry", str(rust_registry), "--out-dir", str(tmp_path / "rs_out")
    )
    assert py_code == 3
    assert result.returncode == 3, result.stderr
    assert "DECISION NEEDED" in result.stderr
    assert "B01_L02_WRT01" in result.stderr
    assert "--accept-new-ids" in result.stderr
    assert same_text(py_registry, rust_registry), "a doubt must leave the registry untouched"
    assert not (tmp_path / "rs_out").exists()



def test_bake_parity_accept_new_ids_and_prior_books(tmp_path, rust_cli):
    """Accepting a doubt and chaining earlier booklets must agree on both sides."""
    changed_dir = tmp_path / "changed"
    changed_dir.mkdir()
    source = sample_lessons()
    source[1]["writing"]["prompt"] = "Viết lịch cuối tuần của gia đình bạn."
    files = [
        str(write_json(changed_dir / f"lesson_{index:02d}.json", lesson))
        for index, lesson in enumerate(source, 1)
    ]
    py_registry, rust_registry = tmp_path / "py_ids.json", tmp_path / "rs_ids.json"
    assert cli_main([
        "bake", str(SAMPLE / "lesson_01.json"), str(SAMPLE / "lesson_02.json"),
        "--registry", str(py_registry), "--out-dir", str(tmp_path / "py_first"), "--new-registry",
    ]) == 0
    run_rust(
        rust_cli, "bake", str(SAMPLE / "lesson_01.json"), str(SAMPLE / "lesson_02.json"),
        "--registry", str(rust_registry), "--out-dir", str(tmp_path / "rs_first"), "--new-registry",
    )
    py_out, rust_out = tmp_path / "py_out", tmp_path / "rs_out"
    assert cli_main([
        "bake", *files, "--registry", str(py_registry), "--out-dir", str(py_out), "--accept-new-ids",
    ]) == 0
    run_rust(
        rust_cli, "bake", *files, "--registry", str(rust_registry), "--out-dir", str(rust_out),
        "--accept-new-ids",
    )
    _compare_dirs(py_out, rust_out, ["baked_book.json", "B01_L01/baked_lesson.json", "B01_L02/baked_lesson.json"])
    assert same_text(py_registry, rust_registry), "registry differs after accepting new IDs"

    # --prior chains the kanji of an earlier baked book (cumulative numbering).
    py_prior_registry, rust_prior_registry = tmp_path / "py_prior_ids.json", tmp_path / "rs_prior_ids.json"
    py_prior_out, rust_prior_out = tmp_path / "py_prior", tmp_path / "rs_prior"
    assert cli_main([
        "bake", str(SAMPLE / "lesson_02.json"), "--registry", str(py_prior_registry),
        "--out-dir", str(py_prior_out), "--new-registry", "--prior", str(tmp_path / "py_first" / "baked_book.json"),
    ]) == 0
    run_rust(
        rust_cli, "bake", str(SAMPLE / "lesson_02.json"), "--registry", str(rust_prior_registry),
        "--out-dir", str(rust_prior_out), "--new-registry", "--prior", str(tmp_path / "rs_first" / "baked_book.json"),
    )
    _compare_dirs(py_prior_out, rust_prior_out, ["baked_book.json", "B01_L02/baked_lesson.json"])
    assert same_text(py_prior_registry, rust_prior_registry), "registry differs with --prior"


def test_preflight_parity_with_broken_print_spec_and_content_errors(tmp_path, rust_cli):
    """Every preflight error type must carry the same text on both sides."""
    baked_path = tmp_path / "baked_book.json"
    result = bake_book(sample_lessons())
    modified = copy.deepcopy(result.book["lessons"])
    modified[0]["illustration_cues"][0].pop("alt_text")
    modified[1]["vocabulary"][0]["stable_id"] = modified[0]["vocabulary"][0]["stable_id"]
    modified[1]["dialogues"][0].pop("stable_id")
    write_json(baked_path, {**result.book, "lessons": modified})

    publication_dir = tmp_path / "publication"
    publication_dir.mkdir()
    (publication_dir / "print_spec.yaml").write_text(
        LF.join([
            "bleed_mm: -1",
            "crop_marks: \"yes\"",
            "binding: glue",
            "color_mode: rgb",
            "page_count_multiple: 2",
            "page_size: A4",
        ]) + LF,
        encoding="utf-8",
    )
    (publication_dir / "book_publication.yaml").write_text(
        (SAMPLE / "book_publication.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    publication = publication_dir / "book_publication.yaml"
    spec = load_publication(publication).print_spec
    raw = build_docx(tmp_path / "raw.docx", "漢字{かんじ}です。", footer_text="駅{えき}")
    expected = run_preflight(modified, print_spec=spec, docx_paths=[raw], strict=True).to_dict()
    run = run_rust_raw(
        rust_cli, "preflight", str(baked_path), "--publication", str(publication),
        "--docx", str(raw), "--strict", "--json",
    )
    assert run.returncode == 1, run.stderr
    actual = json.loads(run.stdout)
    assert actual == expected, (
        f"preflight JSON differs{LF}--- python ---{LF}{json.dumps(expected, ensure_ascii=False, indent=2)}"
        f"{LF}--- rust ---{LF}{json.dumps(actual, ensure_ascii=False, indent=2)}"
    )


# --- 3. preflight ----------------------------------------------------------------------------------


def test_preflight_parity(tmp_path, rust_cli):
    baked_path = tmp_path / "baked_book.json"
    result = bake_book(sample_lessons())
    py_write_json(result.book, baked_path)
    publication = SAMPLE / "book_publication.yaml"
    spec = load_publication(publication).print_spec
    clean = build_docx(tmp_path / "clean.docx", "きれいな本文です。")
    raw = build_docx(tmp_path / "raw.docx", "漢字{かんじ}です。", footer_text="駅{えき}")

    for strict in (False, True):
        expected = run_preflight(result.book["lessons"], print_spec=spec, docx_paths=[clean, raw], strict=strict).to_dict()
        args = ["preflight", str(baked_path), "--publication", str(publication), "--docx", str(clean), str(raw), "--json"]
        if strict:
            args.append("--strict")
        run = run_rust_raw(rust_cli, *args)
        assert run.returncode in (0, 1), run.stderr
        actual = json.loads(run.stdout)
        assert actual == expected, (
            f"preflight JSON differs (strict={strict}){LF}--- python ---{LF}"
            f"{json.dumps(expected, ensure_ascii=False, indent=2)}{LF}--- rust ---{LF}"
            f"{json.dumps(actual, ensure_ascii=False, indent=2)}"
        )


def test_preflight_parity_with_standard_violations(tmp_path, rust_cli):
    """Lessons outside the 4-goal / 5-kanji standard raise the same warnings and errors."""
    baked_path = tmp_path / "baked_book.json"
    result = bake_book(sample_lessons())
    py_write_json(result.book, baked_path)
    modified = copy.deepcopy(result.book["lessons"])
    modified[0]["can_do_goals"].pop()
    extra = {**modified[1]["kanji"][0], "stable_id": "KANJI_U5C71", "char": "山"}
    modified[1]["kanji"].append(extra)  # 6 kanji exceeds the <= 5 ceiling
    write_json(baked_path, {**result.book, "lessons": modified})

    for strict in (False, True):
        expected = run_preflight(modified, strict=strict).to_dict()
        args = ["preflight", str(baked_path), "--json"] + (["--strict"] if strict else [])
        run = run_rust_raw(rust_cli, *args)
        assert run.returncode in (0, 1), run.stderr
        actual = json.loads(run.stdout)
        assert actual == expected, f"preflight JSON differs (strict={strict}): {actual} != {expected}"


# --- 4. QC gate parity, whitelist strength & publish end-to-end -----------------------------------


def _sample_docx(tmp_path: Path) -> Path:
    """Build the public sample lesson through the Python builder (0 warnings)."""
    import build_sample_lesson

    out, warnings = build_sample_lesson.build_sample(tmp_path / "sample.docx")
    assert warnings == [], warnings
    return out


def _py_qc_json(docx: Path) -> tuple[int, dict]:
    proc = subprocess.run(
        [sys.executable, "-m", "izumi_book", "qc", str(docx), "--require-brand", "IZUMI BOOK", "--json"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    return proc.returncode, json.loads(proc.stdout)


def _rs_qc_json(binary: Path, docx: Path) -> tuple[int, dict]:
    proc = run_rust_raw(binary, "qc", str(docx), "--require-brand", "IZUMI BOOK", "--json")
    return proc.returncode, json.loads(proc.stdout)


def test_qc_parity_on_sample_document(tmp_path, rust_cli):
    """Both gates must agree on pass/fail, errors and warnings; Rust adds the whitelist counters."""
    docx = _sample_docx(tmp_path)
    py_code, py = _py_qc_json(docx)
    rs_code, rs = _rs_qc_json(rust_cli, docx)
    assert (py_code, rs_code) == (0, 0)
    for key in ("passed", "errors", "warnings"):
        assert rs[key] == py[key], f"QC {key} differs: py={py[key]} rs={rs[key]}"
    for key, value in py["stats"].items():
        assert rs["stats"].get(key) == value, f"QC stat {key}: py={value} rs={rs['stats'].get(key)}"
    for extra in ("color_violations", "font_violations", "style_violations", "geometry_violations"):
        assert extra in rs["stats"]


def test_injected_color_and_font_are_rejected_by_rust_and_python_wrapper(tmp_path, rust_cli):
    """Strict Style v2 whitelists must fail on a forged color/font; `python -m izumi_book qc` forwards."""
    source = _sample_docx(tmp_path)
    forged = tmp_path / "forged.docx"
    with zipfile.ZipFile(source) as zin, zipfile.ZipFile(forged, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/document.xml":
                xml = data.decode("utf-8")
                color = re.search(r'w:color w:val="[0-9A-Fa-f]{6}"', xml)
                assert color is not None, "sample document has no colored run to forge"
                xml = xml[: color.start()] + 'w:color w:val="123456"' + xml[color.end() :]
                font = re.search(r'w:rFonts\b[^>]*\bw:ascii="[^"]+"', xml)
                assert font is not None, "sample document has no rFonts to forge"
                xml = re.sub(
                    r'(w:rFonts\b[^>]*\bw:ascii=")[^"]+(")', r"\1Comic Sans MS\2", xml, count=1
                )
                data = xml.encode("utf-8")
            zout.writestr(item, data)

    rs_code, rs = _rs_qc_json(rust_cli, forged)
    assert rs_code == 1 and rs["passed"] is False
    assert any("Color whitelist" in e and "123456" in e for e in rs["errors"]), rs["errors"]
    assert any("Font whitelist" in e and "Comic Sans MS" in e for e in rs["errors"]), rs["errors"]

    # `python -m izumi_book qc` is a deprecated wrapper forwarding to the Rust gate: same verdict.
    py_code, py = _py_qc_json(forged)
    assert py_code == rs_code == 1
    assert py["passed"] is False
    assert py["errors"] == rs["errors"] and py["warnings"] == rs["warnings"]


def test_publish_end_to_end_docx_targets(tmp_path, rust_cli):
    """bake -> publish (student & teacher) -> build_warnings empty -> Rust Strict Style v2 QC PASS."""
    baked = tmp_path / "baked"
    run_rust(
        rust_cli,
        "bake",
        str(SAMPLE / "lesson_01.json"),
        str(SAMPLE / "lesson_02.json"),
        "--registry",
        str(tmp_path / "registry.json"),
        "--new-registry",
        "--out-dir",
        str(baked),
    )
    for target in ("docx_student", "docx_teacher"):
        folder = tmp_path / target
        out = folder / f"{target}.docx"
        run_rust(
            rust_cli,
            "publish",
            "--baked",
            str(baked / "baked_book.json"),
            "--publication",
            str(SAMPLE / "book_publication.yaml"),
            "--target",
            target,
            "--out",
            str(out),
        )
        assert out.is_file() and out.stat().st_size > 10_000, target
        warnings = json.loads((folder / "build_warnings.json").read_text(encoding="utf-8"))
        assert warnings == [], warnings
        code, report = _rs_qc_json(rust_cli, out)
        assert code == 0 and report["passed"] is True, report
        assert report["errors"] == [] and report["warnings"] == [], report


def test_publish_data_targets_match_python_qbank_and_audio(tmp_path, rust_cli):
    """`publish --target qbank|audio` must write the same JSON manifests as the Python publisher."""
    baked = tmp_path / "baked"
    run_rust(
        rust_cli,
        "bake",
        str(SAMPLE / "lesson_01.json"),
        str(SAMPLE / "lesson_02.json"),
        "--registry",
        str(tmp_path / "registry.json"),
        "--new-registry",
        "--out-dir",
        str(baked),
    )
    out_py = tmp_path / "py"
    assert cli_main([
        "publish",
        str(SAMPLE / "book_publication.yaml"),
        "--baked-book",
        str(baked / "baked_book.json"),
        "--out-dir",
        str(out_py),
        "--target",
        "qbank",
        "--target",
        "audio",
    ]) == 0
    for target in ("qbank", "audio"):
        out_rs = tmp_path / "rs" / target
        run_rust(
            rust_cli,
            "publish",
            "--baked",
            str(baked / "baked_book.json"),
            "--publication",
            str(SAMPLE / "book_publication.yaml"),
            "--target",
            target,
            "--out",
            str(out_rs),
        )
        py_files = sorted(
            p.relative_to(out_py / target) for p in (out_py / target).rglob("*") if p.is_file()
        )
        rs_files = sorted(p.relative_to(out_rs) for p in out_rs.rglob("*") if p.is_file())
        assert py_files, f"{target} produced no manifest"
        assert rs_files == py_files, f"{target}: {rs_files} != {py_files}"
        for rel in py_files:
            rs_file = out_rs / rel
            assert same_text(out_py / target / rel, rs_file), f"{target}/{rel} differs"
            assert not rs_file.read_bytes().startswith(b"PK"), f"{target}/{rel} is a DOCX/ZIP"
