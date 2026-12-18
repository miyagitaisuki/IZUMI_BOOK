"""Release gate: print spec, alt text, leftover raw ruby and duplicate stable IDs, plus the lesson standard.

Word XML and layout checks stay in `qc`, checks on the PDF in scripts/render_check.py.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterable
from pathlib import Path

from .bake import iter_entities
from .qc import AuditReport, lesson_count_issues, raw_ruby_in_docx

BINDINGS = ("perfect", "saddle_stitch", "spiral")
COLOR_MODES = ("cmyk", "grayscale")
PRINT_SPEC_KEYS = ("bleed_mm", "crop_marks", "binding", "color_mode", "page_count_multiple")


def check_print_spec(spec: dict | None) -> list[str]:
    """Problems of print_spec.yaml. Page size, margins and fonts belong to the engine, not to this file."""
    if not isinstance(spec, dict):
        return ["print_spec: missing or not a mapping"]
    out = [f"print_spec.{k} is required" for k in PRINT_SPEC_KEYS if k not in spec]
    out += [f"print_spec.{k} is not a print spec setting (docs/WORKFLOW_AND_QC.md says where it belongs)"
            for k in spec if k not in PRINT_SPEC_KEYS]
    bleed, pages = spec.get("bleed_mm", 3), spec.get("page_count_multiple", 4)
    if isinstance(bleed, bool) or not isinstance(bleed, (int, float)) or not 0 <= bleed <= 10:
        out.append("print_spec.bleed_mm must be a number from 0 to 10")
    if not isinstance(spec.get("crop_marks", True), bool):
        out.append("print_spec.crop_marks must be true or false")
    if spec.get("binding", BINDINGS[0]) not in BINDINGS:
        out.append(f"print_spec.binding must be one of {', '.join(BINDINGS)}")
    if spec.get("color_mode", COLOR_MODES[0]) not in COLOR_MODES:
        out.append(f"print_spec.color_mode must be one of {', '.join(COLOR_MODES)}")
    if isinstance(pages, bool) or not isinstance(pages, int) or pages < 1:
        out.append("print_spec.page_count_multiple must be a whole number from 1")
    elif spec.get("binding") == "saddle_stitch" and pages % 4:
        out.append("print_spec.page_count_multiple must be a multiple of 4 for saddle_stitch")
    return out


def check_alt_text(lessons: Iterable[dict]) -> list[str]:
    return [f"lesson {c['lesson_no']}: picture {cue['code']} has no alt_text"
            for c in lessons for cue in c["illustration_cues"] if not (cue.get("alt_text") or "").strip()]


def check_stable_ids(lessons: Iterable[dict]) -> list[str]:
    """Every entity has an ID and no ID appears twice in the book."""
    first: dict[str, str] = {}
    out = []
    for c in lessons:
        for path, item in iter_entities(c):
            where, sid = f"lesson {c['lesson_no']}: {path}", item.get("stable_id")
            if not sid:
                out.append(f"{where} has no stable_id (run izumi-book bake)")
            elif sid in first:
                out.append(f"{where}: stable_id {sid} is already used by {first[sid]}")
            else:
                first[sid] = where
    return out


def run_preflight(
    lessons: Iterable[dict],
    *,
    print_spec: dict | None = None,
    docx_paths: Iterable[str | Path] = (),
    strict: bool = False,
) -> AuditReport:
    """`print_spec=None` skips that check. Only errors block a release; `strict` turns the 4 goals /
    5 kanji standard from a warning into an error."""
    lessons, docx_paths, warnings = list(lessons), [Path(p) for p in docx_paths], []
    errors = check_print_spec(print_spec) if print_spec is not None else []
    if not lessons:
        errors.append("the book has no lesson")
    errors += check_alt_text(lessons) + check_stable_ids(lessons)
    for p in docx_paths:
        try:
            raw = raw_ruby_in_docx(p)
        except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError) as exc:
            errors.append(f"{p}: cannot be read as a DOCX, so it was not checked ({exc})")
            continue
        if raw:
            errors.append(f"{p.name}: {len(raw)} raw ruby left in the text: {raw[:3]}")
    (errors if strict else warnings).extend(issue for c in lessons for issue in lesson_count_issues(c))
    return AuditReport(
        passed=not errors,
        errors=errors,
        warnings=warnings,
        stats={"lessons": len(lessons), "docx_files": len(docx_paths)},
    )
