# -*- coding: utf-8 -*-
"""CLI for IZUMI BOOK."""
from __future__ import annotations

import argparse
import json
import runpy
import sys
from pathlib import Path
from typing import List, Optional

from .contracts import export_lesson_contract, export_qbank_chapter_scope, export_studio_manifest
from .qc import audit_docx


def _cmd_qc(args: argparse.Namespace) -> int:
    # Ingest builder warnings from the sidecar written next to the built DOCX
    # (or an explicit --warnings-file), so QC surfaces build-time furigana/kanji checks.
    builder_warnings: Optional[List[str]] = None
    warnings_path = (
        Path(args.warnings_file).resolve()
        if args.warnings_file
        else Path(args.docx_path).resolve().parent / "build_warnings.json"
    )
    if warnings_path.exists():
        builder_warnings = json.loads(warnings_path.read_text(encoding="utf-8"))
    report = audit_docx(
        args.docx_path,
        builder_warnings=builder_warnings,
        require_brand=None if args.no_brand_check else args.require_brand,
        expect_thumb_tabs=not args.no_thumb_tabs,
    )
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        status = "PASS" if report.passed else "FAIL"
        print(f"[IZUMI BOOK QC] {status} | {args.docx_path}")
        print(f"  Stats: {report.stats}")
        for e in report.errors:
            print(f"  ERROR: {e}")
        for w in report.warnings:
            print(f"  WARN : {w}")
    return 0 if report.passed else 1


def _cmd_export_contract(args: argparse.Namespace) -> int:
    src = Path(args.lesson_source).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if src.suffix == ".json":
        contract = json.loads(src.read_text(encoding="utf-8"))
    elif src.suffix == ".py":
        ns = runpy.run_path(str(src))
        if "LESSON_CONTRACT" not in ns:
            raise RuntimeError(f"{src} must define LESSON_CONTRACT dict")
        contract = ns["LESSON_CONTRACT"]
    else:
        raise ValueError(f"Unsupported lesson source: {src}")

    c_path = export_lesson_contract(contract, out_dir / "lesson_contract.json")
    s_path = export_studio_manifest(contract, out_dir / "studio_manifest.json")
    q_path = export_qbank_chapter_scope(contract, out_dir / "qbank_chapter_scope.json")
    print(f"Exported:\n  - {c_path}\n  - {s_path}\n  - {q_path}")
    return 0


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
        level = "N5" if i <= 5 else ("N4" if i <= 12 else "N3")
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

    p_rl = sub.add_parser("relayout", help="Repair structure/spacing of an existing DOCX into a new file")
    p_rl.add_argument("docx_path", help="Source .docx (never modified)")
    p_rl.add_argument("--out", required=True, help="Output .docx")
    p_rl.set_defaults(func=_cmd_relayout)

    p_st = sub.add_parser("status", help="Show 21-booklet local workspace status")
    p_st.add_argument("--root", default=".", help="Workspace root")
    p_st.set_defaults(func=_cmd_status)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
