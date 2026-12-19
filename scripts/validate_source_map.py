"""Validate source provenance mapping (`source_map`) against KB v1.

Checks that every item in an allocation CSV links to a known immutable
``kb_id`` in ``kb_v1.json`` and that every referenced KB record carries
non-empty ``source_refs``.

Default mode is advisory (prints warnings, exits 0). Pass ``--strict`` to fail
with exit code 1 when any error is found (used starting in Pha A release gates).
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

REQUIRED_CSV_COLUMNS = frozenset({"kb_id"})


def _index_kb(kb_data: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    index: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for kind in ("kanji", "vocab", "grammar"):
        for item in kb_data.get(kind, []):
            kb_id = str(item.get("kb_id", "")).strip()
            if not kb_id:
                continue
            if kb_id in index:
                errors.append(f"Duplicate kb_id definition in KB: '{kb_id}' (bucket={kind})")
                continue
            index[kb_id] = item
    return index, errors


def validate_source_map(kb_path: Path, allocation_path: Path) -> tuple[list[str], list[str]]:
    """Return ``(errors, warnings)`` for provenance integrity."""
    errors: list[str] = []
    warnings: list[str] = []

    kb_data = json.loads(kb_path.read_text(encoding="utf-8"))
    kb_index, idx_errors = _index_kb(kb_data)
    errors.extend(idx_errors)

    if not kb_index:
        errors.append(f"KB file contains no indexed items: {kb_path}")
        return errors, warnings

    with allocation_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = set(reader.fieldnames or [])
        missing = sorted(REQUIRED_CSV_COLUMNS - fieldnames)
        if missing:
            errors.append(f"Allocation CSV missing required column(s): {', '.join(missing)}")
            return errors, warnings
        rows = list(reader)

    if not rows:
        warnings.append(f"Allocation file is empty: {allocation_path}")
        return errors, warnings

    for line_no, row in enumerate(rows, start=2):
        kb_id = (row.get("kb_id") or "").strip()
        if not kb_id:
            errors.append(f"Line {line_no}: missing kb_id for display='{row.get('display', '')}'")
            continue
        rec = kb_index.get(kb_id)
        if rec is None:
            errors.append(f"Line {line_no}: unknown kb_id '{kb_id}' (floating item)")
            continue
        refs = rec.get("source_refs")
        if not (isinstance(refs, list) and any(isinstance(r, str) and r.strip() for r in refs)):
            errors.append(f"Line {line_no}: kb_id '{kb_id}' has empty/invalid source_refs in KB")

        if rec.get("vi_status") == "draft":
            warnings.append(f"Line {line_no}: kb_id '{kb_id}' uses unreviewed draft Vietnamese gloss")

    return errors, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate source provenance map against KB v1.")
    parser.add_argument("--kb", type=Path, required=True, help="Path to kb_v1.json")
    parser.add_argument("--allocation", type=Path, required=True, help="Path to allocation CSV")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on errors")
    args = parser.parse_args(argv)

    errors, warnings = validate_source_map(args.kb, args.allocation)
    print(f"[source_map] errors={len(errors)} warnings={len(warnings)}")
    for msg in errors[:20]:
        print(f"  ERROR: {msg}")
    if len(errors) > 20:
        print(f"  ... ({len(errors) - 20} more errors)")
    for msg in warnings[:10]:
        print(f"  WARN:  {msg}")
    if len(warnings) > 10:
        print(f"  ... ({len(warnings) - 10} more warnings)")

    if args.strict and errors:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
