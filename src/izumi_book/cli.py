"""CLI for IZUMI BOOK."""
from __future__ import annotations

import argparse
import json
import os
import runpy
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import jsonschema

from .bake import BAKE_FORMAT, BakeDoubt, BakeError, bake_book, load_registry, registry_lock, write_json
from .contracts import (
    export_lesson_contract,
    export_qbank_chapter_scope,
    export_studio_manifest,
    validate_lesson_contract,
)
from .preflight import run_preflight
from .publication import load_publication, publish


def _rust_cli_command() -> tuple[list[str], Path | None]:
    """Locate the Rust gate: the `izumi-book-rs` binary, or `cargo run` in the workspace."""
    exe = "izumi-book-rs.exe" if os.name == "nt" else "izumi-book-rs"
    workspace: Path | None = None
    for parent in Path(__file__).resolve().parents:
        if (parent / "crates" / "izumi-book-cli" / "Cargo.toml").is_file():
            workspace = parent
            break
    candidates: list[Path] = []
    override = os.environ.get("IZUMI_BOOK_RS")
    if override:
        candidates.append(Path(override))
    target_dir = os.environ.get("CARGO_TARGET_DIR")
    if target_dir:
        candidates.append(Path(target_dir) / "debug" / exe)
    if workspace is not None:
        candidates.append(workspace / "target" / "debug" / exe)
    on_path = shutil.which("izumi-book-rs")
    if on_path:
        candidates.append(Path(on_path))
    for candidate in candidates:
        if candidate.is_file():
            return [str(candidate)], None
    if workspace is not None and shutil.which("cargo"):
        return ["cargo", "run", "--locked", "--quiet", "-p", "izumi-book-cli", "--"], workspace
    raise ValueError(
        "izumi-book-rs not found: build it (`cargo build --locked -p izumi-book-cli`) or set IZUMI_BOOK_RS"
    )


def _cmd_qc(args: argparse.Namespace) -> int:
    """Deprecated wrapper: the official gate is `izumi-book-rs qc` (Strict Style v2)."""
    prefix, cwd = _rust_cli_command()
    command = [*prefix, "qc", str(args.docx_path)]
    if args.no_brand_check:
        command.append("--no-brand-check")
    else:
        command.extend(["--require-brand", args.require_brand])
    if args.no_thumb_tabs:
        command.append("--no-thumb-tabs")
    if args.warnings_file:
        command.extend(["--warnings-file", str(args.warnings_file)])
    if args.json:
        command.append("--json")
    proc = subprocess.run(
        command,
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    sys.stdout.write(proc.stdout)
    if proc.returncode != 0:
        # Keep the legacy CLI contract: a failed QC prints an "ERROR: ..." line on stderr.
        detail = next(
            (line.strip() for line in proc.stdout.splitlines() if line.strip().startswith("ERROR: ")),
            f"ERROR: izumi-book-rs qc failed (exit {proc.returncode})",
        )
        print(detail, file=sys.stderr)
    if proc.stderr:
        sys.stderr.write(proc.stderr)
    print(
        "[IZUMI BOOK QC] DEPRECATED: `python -m izumi_book qc` now forwards to the Rust gate; "
        'use `cargo run --locked -p izumi-book-cli -- qc <file.docx> --require-brand "IZUMI BOOK" --json`.',
        file=sys.stderr,
    )
    return proc.returncode


def _load_contract(source: str | Path) -> dict:
    src = Path(source).resolve()
    if src.suffix == ".json":
        return json.loads(src.read_text(encoding="utf-8"))
    if src.suffix == ".py":
        ns = runpy.run_path(str(src))
        if "LESSON_CONTRACT" not in ns:
            raise ValueError(f"{src} must define LESSON_CONTRACT dict")
        return ns["LESSON_CONTRACT"]
    raise ValueError(f"Unsupported lesson source: {src}")


def _cmd_export_contract(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    contract = _load_contract(args.lesson_source)
    c_path = export_lesson_contract(contract, out_dir / "lesson_contract.json")
    s_path = export_studio_manifest(contract, out_dir / "studio_manifest.json")
    q_path = export_qbank_chapter_scope(contract, out_dir / "qbank_chapter_scope.json")
    print(f"Exported:\n  - {c_path}\n  - {s_path}\n  - {q_path}")
    return 0


def _load_baked(path: str | Path) -> dict:
    book = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(book, dict) or book.get("bake_format") != BAKE_FORMAT or not {"lessons", "kanji", "appendix"} <= set(book):
        raise BakeError(f"{path} is not a baked book of format {BAKE_FORMAT} (run izumi-book bake)")
    parts = (book, {"booklet_no", "jlpt_level"}), (book["kanji"], {"prior", "taught", "total"}), (book["appendix"], set("ABCDEF"))
    if not all(isinstance(x, dict) and keys <= set(x) for x, keys in parts) or not isinstance(book["lessons"], list):
        raise BakeError(f"{path} is damaged: bake the book again")
    if not book["lessons"]:
        raise BakeError(f"{path} has no lesson")
    for i, lesson in enumerate(book["lessons"], 1):
        try:
            validate_lesson_contract(lesson)
        except jsonschema.ValidationError as exc:
            raise BakeError(f"{path}: lesson {i}: {exc.json_path}: {exc.message[:200]}") from exc
        if "question_items" not in lesson["reading"]:
            raise BakeError(f"{path}: lesson {i} was not baked")
    return book


def _cmd_bake(args: argparse.Namespace) -> int:
    if not args.new_registry and not Path(args.registry).exists():
        # A mistyped path would silently issue new IDs for the whole book.
        raise BakeError(f"{args.registry} does not exist. First bake of this book: add --new-registry")
    with registry_lock(args.registry):
        return _bake(args)


def _bake(args: argparse.Namespace) -> int:
    registry_path, out_dir = Path(args.registry), Path(args.out_dir)
    registry = load_registry(registry_path) if registry_path.exists() else None
    prior = "".join(k["char"] for p in args.prior for k in _load_baked(p)["kanji"]["taught"])
    result = bake_book([_load_contract(s) for s in args.lessons], registry, prior_kanji=prior,
                       accept_new_ids=args.accept_new_ids)
    # The registry goes first: baked files holding unregistered IDs would be worse than none.
    write_json(result.registry, registry_path)
    for lesson in result.book["lessons"]:
        write_json(lesson, out_dir / lesson["stable_id"] / "baked_lesson.json")
    book_path = write_json(result.book, out_dir / "baked_book.json")
    kanji = result.book["kanji"]
    print(f"[IZUMI BOOK BAKE] {len(result.book['lessons'])} lesson(s) | kanji {kanji['total']}/{kanji['series_target']} | {book_path}")
    for w in result.warnings:
        print(f"  WARN : {w}")
    return 0


def _cmd_publish(args: argparse.Namespace) -> int:
    built = publish(_load_baked(args.baked_book), load_publication(args.publication), args.out_dir, args.target)
    for name, files in built.items():
        for f in files:
            print(f"[IZUMI BOOK PUBLISH] {name} | {f}")
    return 0


def _cmd_preflight(args: argparse.Namespace) -> int:
    spec = load_publication(args.publication).print_spec if args.publication else None
    report = run_preflight(_load_baked(args.baked_book)["lessons"], print_spec=spec, docx_paths=args.docx, strict=args.strict)
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"[IZUMI BOOK PREFLIGHT] {'PASS' if report.passed else 'FAIL'} | {report.stats}")
        if spec is None:
            print("  NOTE : no print spec was checked (--publication with a print_spec)")
        if not args.docx:
            print("  NOTE : no DOCX was scanned for raw ruby (--docx)")
        for e in report.errors:
            print(f"  ERROR: {e}")
        for w in report.warnings:
            print(f"  WARN : {w}")
    return 0 if report.passed else 1


def _cmd_relayout(args: argparse.Namespace) -> int:
    """Run the layout pass on an existing DOCX (content untouched) and write a new file."""
    from docx import Document

    from .postprocess import save_docx

    src, out = Path(args.docx_path).resolve(), Path(args.out).resolve()
    if src == out:
        raise SystemExit("--out must differ from the source file")
    print(f"Relayout: {save_docx(Document(str(src)), out)}")
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    print(f"IZUMI BOOK Workspace Status ({root})")
    print("Booklet | Script (.py) | Dist Output | Notes")
    print("------- | ------------ | ----------- | -----")
    for i in range(1, 22):
        bdir = root / "booklets" / f"b{i:02d}"
        ddir = root / "dist" / f"b{i:02d}"
        py_files = list(bdir.glob("*.py")) if bdir.exists() else []
        dist_files = [p for p in ddir.glob("*") if p.is_file()] if ddir.exists() else []
        py_s = f"{len(py_files)} py" if py_files else "-"
        dist_s = f"{len(dist_files)} file(s)" if dist_files else "-"
        level = "N5" if i <= 6 else ("N4" if i <= 12 else "N3")
        print(f"B{i:02d} ({level}) | {py_s:12s} | {dist_s:11s} | {'ready' if py_files or dist_files else 'planned'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="izumi-book", description="IZUMI BOOK CLI")
    sub = p.add_subparsers(dest="command", required=True)

    p_qc = sub.add_parser("qc", help="Run 14-point Format Parity & XML audit on a DOCX file")
    p_qc.add_argument("docx_path", help="Path to .docx file")
    p_qc.add_argument("--json", action="store_true", help="Output JSON")
    p_qc.add_argument("--require-brand", default="IZUMI BOOK", help="Expected footer brand")
    p_qc.add_argument("--no-brand-check", action="store_true")
    p_qc.add_argument("--no-thumb-tabs", action="store_true")
    p_qc.add_argument("--warnings-file", help="JSON list of builder warnings to ingest (default: build_warnings.json next to the DOCX)")
    p_qc.set_defaults(func=_cmd_qc)

    p_exp = sub.add_parser("export-contract", help="Export Canonical Lesson Contract & Ecosystem manifests")
    p_exp.add_argument("lesson_source", help="Path to .py (with LESSON_CONTRACT) or .json")
    p_exp.add_argument("--out-dir", required=True, help="Output directory")
    p_exp.set_defaults(func=_cmd_export_contract)

    p_bk = sub.add_parser("bake", help="Lesson contracts -> baked_book.json with permanent stable IDs")
    p_bk.add_argument("lessons", nargs="+", help="All lessons of one booklet (.json, or .py with LESSON_CONTRACT)")
    p_bk.add_argument("--registry", required=True, help="ID registry of the booklet; keep it with the private book data")
    p_bk.add_argument("--out-dir", required=True, help="Output directory")
    p_bk.add_argument("--prior", nargs="*", default=[], help="baked_book.json of earlier booklets, for cumulative kanji")
    p_bk.add_argument("--new-registry", action="store_true", help="Create the registry (first bake of a booklet only)")
    p_bk.add_argument("--accept-new-ids", action="store_true", help="Confirm that look-alike items really are new items")
    p_bk.set_defaults(func=_cmd_bake)

    p_pb = sub.add_parser("publish", help="Build the editions of book_publication.yaml from a baked book")
    p_pb.add_argument("publication", help="Path to book_publication.yaml")
    p_pb.add_argument("--baked-book", required=True, help="baked_book.json")
    p_pb.add_argument("--out-dir", required=True, help="Output directory, one folder per target")
    p_pb.add_argument("--target", action="append", help="Build only this target (repeatable)")
    p_pb.set_defaults(func=_cmd_publish)

    p_pf = sub.add_parser("preflight", help="Release gate: print spec, alt text, raw ruby, stable IDs, 4 goals / 5 kanji")
    p_pf.add_argument("baked_book", help="baked_book.json")
    p_pf.add_argument("--publication", help="book_publication.yaml whose print_spec is checked")
    p_pf.add_argument("--docx", nargs="*", default=[], help="Built DOCX files to scan for raw ruby")
    p_pf.add_argument("--strict", action="store_true", help="A lesson without 4 goals / 5 kanji is an error, not a warning")
    p_pf.add_argument("--json", action="store_true", help="Output JSON")
    p_pf.set_defaults(func=_cmd_preflight)

    p_rl = sub.add_parser("relayout", help="Repair structure/spacing of an existing DOCX into a new file")
    p_rl.add_argument("docx_path", help="Source .docx (never modified)")
    p_rl.add_argument("--out", required=True, help="Output .docx")
    p_rl.set_defaults(func=_cmd_relayout)

    p_st = sub.add_parser("status", help="Show 21-booklet local workspace status")
    p_st.add_argument("--root", default=".", help="Workspace root")
    p_st.set_defaults(func=_cmd_status)
    return p


def main(argv: list[str] | None = None) -> int:
    """Exit codes: 0 done, 1 failed, 2 wrong arguments, 3 bake needs the author's decision (nothing saved)."""
    for stream in (sys.stdout, sys.stderr):  # a legacy code page cannot print kanji: the command would die half-way
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except BakeDoubt as exc:
        print(f"DECISION NEEDED: {exc}", file=sys.stderr)
        return 3
    except jsonschema.ValidationError as exc:
        print(f"ERROR: lesson contract: {exc.json_path}: {exc.message[:200]}", file=sys.stderr)
        return 1
    except (OSError, ValueError, SyntaxError, zipfile.BadZipFile) as exc:
        # ValueError: BakeError, PublicationError, broken JSON or encoding. SyntaxError: a broken .py lesson or XML part.
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
