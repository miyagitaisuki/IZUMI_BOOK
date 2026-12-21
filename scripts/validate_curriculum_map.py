"""Validate curriculum structure & cross-product invariants (`curriculum_map`).

Checks:
- Required CSV columns present (UTF-8 / UTF-8-SIG safe).
- Valid book/lesson coordinates (lesson_no in 1..8) and slot_type / role allowlists.
- Primary teaching uniqueness: each ``kb_id`` appears as ``primary`` at most once.
- Per-level kanji ceilings: N5/N4 books 1-12 <= 5 new kanji/lesson; N3 books 13-21
  <= 6 new kanji/lesson. Grammar ceiling stays <= 4 ``primary`` grammar/lesson.
- Teaching order: a ``review`` row must come after the ``primary`` of the same
  ``kb_id``; an optional ``prerequisite`` column (``;``/``|``/``,`` separated ``kb_id``
  list) must already be taught (``primary``) earlier in (book, lesson_no, line) order.
- Optional cross-check of ``kb_refs`` JSON against the allocation CSV (lesson-level,
  both directions: every ref must be a primary allocation row and every primary row
  of the covered lessons must be referenced) and optional cross-check of allocation
  rows against the KB (``--kb``: kb_id exists, bucket/level/display match).
- Optional cross-product check (textbook ``baked_book.json`` <-> workbook JSON):
  every workbook item references a valid textbook ``stable_id``, and student
  workbook items do not expose answers (checked recursively across nested dicts/lists).

Default mode is advisory (prints warnings, exits 0). Pass ``--strict`` to fail
with exit code 1 when any error is found.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

MAX_KANJI_PER_LESSON = 5
MAX_GRAMMAR_PER_LESSON = 4
KANJI_CEILING_BY_LEVEL = {"N5": 5, "N4": 5, "N3": 6}
LEVEL_RANGES = ((1, 6, "N5"), (7, 12, "N4"), (13, 21, "N3"))
LESSONS_PER_BOOK = 8
PREVIEW_BOOK_MIN = 100
PREVIEW_BOOK_MAX = 2100
PREVIEW_BOOK_STEP = 100
REQUIRED_CSV_COLUMNS = frozenset({"book", "lesson_no", "slot_type", "kb_id", "role"})
ALLOWED_SLOT_TYPES = frozenset({"kanji", "vocab", "grammar"})
ALLOWED_ROLES = frozenset({"primary", "secondary", "review", "preview", "reference"})
ANSWER_LEAK_KEYS = frozenset(
    {
        "answer",
        "answer_key",
        "correct_answer",
        "correct_index",
        "expected_answer",
        "solution",
        "explanation",
        "teacher_note",
        "teacher_notes",
        "is_correct",
    }
)
PREREQUISITE_SEPARATORS = re.compile(r"[;|,]")


def level_for_book(book: int) -> str | None:
    for first, last, level in LEVEL_RANGES:
        if first <= book <= last:
            return level
    return None


def _read_allocation_rows(allocation_path: Path) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Parse allocation CSV into typed rows, returning ``(rows, errors, warnings)``."""
    errors: list[str] = []
    warnings: list[str] = []
    with allocation_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = set(reader.fieldnames or [])
        missing = sorted(REQUIRED_CSV_COLUMNS - fieldnames)
        if missing:
            errors.append(f"Allocation CSV missing required column(s): {', '.join(missing)}")
            return [], errors, warnings
        raw_rows = list(reader)

    if not raw_rows:
        warnings.append(f"Allocation file is empty: {allocation_path}")
        return [], errors, warnings

    parsed: list[dict[str, Any]] = []
    for line_no, row in enumerate(raw_rows, start=2):
        try:
            book = int(row.get("book", ""))
            lesson_no = int(row.get("lesson_no", ""))
        except (TypeError, ValueError):
            errors.append(f"Line {line_no}: invalid book/lesson_no")
            continue

        if book < 1 or not (1 <= lesson_no <= LESSONS_PER_BOOK):
            errors.append(f"Line {line_no}: out-of-range book={book} lesson_no={lesson_no}")
            continue

        slot_type = (row.get("slot_type") or "").strip().lower()
        kb_id = (row.get("kb_id") or "").strip()
        role = (row.get("role") or "").strip().lower()
        note = (row.get("note") or "").strip()

        if slot_type not in ALLOWED_SLOT_TYPES:
            errors.append(f"Line {line_no}: invalid slot_type '{slot_type}'")
            continue
        if role not in ALLOWED_ROLES:
            errors.append(f"Line {line_no}: invalid role '{role}'")
            continue

        raw_preview_book = (row.get("preview_book") or "").strip()
        if raw_preview_book:
            try:
                pbook = int(raw_preview_book)
            except (TypeError, ValueError):
                errors.append(f"Line {line_no}: invalid preview_book '{raw_preview_book}'")
                continue
            if (
                pbook < PREVIEW_BOOK_MIN
                or pbook > PREVIEW_BOOK_MAX
                or pbook % PREVIEW_BOOK_STEP != 0
            ):
                errors.append(
                    f"Line {line_no}: preview_book={pbook} must be a multiple of "
                    f"{PREVIEW_BOOK_STEP} in [{PREVIEW_BOOK_MIN}, {PREVIEW_BOOK_MAX}]"
                )
            elif pbook <= book * PREVIEW_BOOK_STEP:
                errors.append(
                    f"Line {line_no}: preview_book={pbook} must be greater than current book code {book * PREVIEW_BOOK_STEP}"
                )
            if role != "preview":
                warnings.append(
                    f"Line {line_no}: preview_book={pbook} set on role='{role}' (expected 'preview')"
                )

        raw_prereq = (row.get("prerequisite") or row.get("prerequisites") or "").strip()
        prereqs = [part.strip() for part in PREREQUISITE_SEPARATORS.split(raw_prereq) if part.strip()]
        parsed.append(
            {
                "line_no": line_no,
                "book": book,
                "lesson_no": lesson_no,
                "slot_type": slot_type,
                "kb_id": kb_id,
                "display": row.get("display", ""),
                "role": role,
                "note": note,
                "prerequisites": prereqs,
                "level": level_for_book(book),
            }
        )
    return parsed, errors, warnings


def validate_allocation_csv(allocation_path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    rows, parse_errors, parse_warnings = _read_allocation_rows(allocation_path)
    errors.extend(parse_errors)
    warnings.extend(parse_warnings)
    if not rows:
        return errors, warnings

    primary_seen: dict[str, tuple[int, int]] = {}
    kanji_per_lesson: dict[tuple[int, int], int] = defaultdict(int)
    grammar_per_lesson: dict[tuple[int, int], int] = defaultdict(int)

    for row in rows:
        line_no = row["line_no"]
        book = row["book"]
        lesson_no = row["lesson_no"]
        slot_type = row["slot_type"]
        kb_id = row["kb_id"]
        role = row["role"]
        note = row["note"]

        if role == "primary" and kb_id:
            if kb_id in primary_seen:
                prev_b, prev_l = primary_seen[kb_id]
                errors.append(
                    f"Line {line_no}: duplicate primary kb_id '{kb_id}' "
                    f"(first at B{prev_b:02d}-L{prev_l}, repeated at B{book:02d}-L{lesson_no})"
                )
            else:
                primary_seen[kb_id] = (book, lesson_no)

            if slot_type == "kanji":
                kanji_per_lesson[(book, lesson_no)] += 1
            elif slot_type == "grammar":
                grammar_per_lesson[(book, lesson_no)] += 1

        if note.startswith("needs_furigana:"):
            warnings.append(
                f"Line {line_no}: B{book:02d}-L{lesson_no} '{row.get('display', '')}' {note}"
            )

    for (book, lesson_no), count in sorted(kanji_per_lesson.items()):
        level = level_for_book(book)
        ceiling = KANJI_CEILING_BY_LEVEL.get(level or "", MAX_KANJI_PER_LESSON)
        if count > ceiling:
            errors.append(
                f"B{book:02d}-L{lesson_no}: {count} primary kanji exceeds ceiling ({ceiling})"
                + (f" [level {level}]" if level else "")
            )

    for (book, lesson_no), count in sorted(grammar_per_lesson.items()):
        if count > MAX_GRAMMAR_PER_LESSON:
            errors.append(
                f"B{book:02d}-L{lesson_no}: {count} primary grammar exceeds ceiling ({MAX_GRAMMAR_PER_LESSON})"
            )

    # Teaching-order checks: review must follow primary; prerequisites must precede use.
    ordered = sorted(rows, key=lambda r: (r["book"], r["lesson_no"], r["line_no"]))
    primary_positions: dict[str, tuple[int, int, int]] = {}
    for row in ordered:
        line_no = row["line_no"]
        book = row["book"]
        lesson_no = row["lesson_no"]
        kb_id = row["kb_id"]

        # Prerequisites are checked before recording this row's primary so a
        # self-reference cannot satisfy its own prerequisite.
        for prereq in row["prerequisites"]:
            if prereq == kb_id:
                errors.append(
                    f"Line {line_no}: kb_id '{kb_id}' lists itself as prerequisite (B{book:02d}-L{lesson_no})"
                )
            elif prereq not in primary_positions:
                errors.append(
                    f"Line {line_no}: prerequisite kb_id '{prereq}' not taught before "
                    f"B{book:02d}-L{lesson_no} ({kb_id})"
                )

        if row["role"] == "review" and kb_id and kb_id not in primary_positions:
            errors.append(
                f"Line {line_no}: review of kb_id '{kb_id}' appears before its primary "
                f"(B{book:02d}-L{lesson_no})"
            )

        if row["role"] == "primary" and kb_id and kb_id not in primary_positions:
            primary_positions[kb_id] = (book, lesson_no, line_no)

    return errors, warnings


def _load_kb_refs_entries(kb_refs_path: Path) -> list[dict[str, Any]]:
    data = json.loads(kb_refs_path.read_text(encoding="utf-8"))
    entries: list[dict[str, Any]] = []
    if isinstance(data, dict):
        if "lessons" in data:
            book = int(data.get("book", 0))
            for lesson in data.get("lessons", []):
                entries.append(
                    {
                        "book": int(lesson.get("book", book)),
                        "lesson_no": int(lesson.get("lesson_no", 0)),
                        "kb_refs": lesson.get("kb_refs", []),
                    }
                )
            return entries
        if "book" in data and "lesson_no" in data:
            return [
                {
                    "book": int(data["book"]),
                    "lesson_no": int(data["lesson_no"]),
                    "kb_refs": data.get("kb_refs", []),
                }
            ]
        raise ValueError(f"Unsupported kb_refs JSON shape in {kb_refs_path}")
    if isinstance(data, list):
        for entry in data:
            entries.append(
                {
                    "book": int(entry.get("book", 0)),
                    "lesson_no": int(entry.get("lesson_no", 0)),
                    "kb_refs": entry.get("kb_refs", []),
                }
            )
        return entries
    raise ValueError(f"Unsupported kb_refs JSON root in {kb_refs_path}")


def validate_kb_refs(allocation_path: Path, kb_refs_path: Path) -> tuple[list[str], list[str]]:
    """Cross-check lesson ``kb_refs`` JSON against the allocation CSV (both directions)."""
    errors: list[str] = []
    warnings: list[str] = []

    rows, parse_errors, _ = _read_allocation_rows(allocation_path)
    errors.extend(parse_errors)
    if not rows:
        errors.append(f"No allocation rows to cross-check against kb_refs: {allocation_path}")
        return errors, warnings

    alloc_primary: dict[tuple[int, int], set[tuple[str, str]]] = defaultdict(set)
    for row in rows:
        if row["role"] == "primary":
            alloc_primary[(row["book"], row["lesson_no"])].add((row["slot_type"], row["kb_id"]))

    entries = _load_kb_refs_entries(kb_refs_path)
    seen_lessons: set[tuple[int, int]] = set()
    for entry in entries:
        book = int(entry["book"])
        lesson_no = int(entry["lesson_no"])
        label = f"B{book:02d}-L{lesson_no}"
        if (book, lesson_no) in seen_lessons:
            errors.append(f"kb_refs {label}: duplicate lesson entry")
            continue
        seen_lessons.add((book, lesson_no))
        ref_set: set[tuple[str, str]] = set()
        refs = entry.get("kb_refs") or []
        if not isinstance(refs, list):
            errors.append(f"kb_refs {label}: 'kb_refs' must be a list")
            continue
        for ref in refs:
            if not isinstance(ref, dict):
                errors.append(f"kb_refs {label}: malformed ref {ref!r}")
                continue
            slot_type = str(ref.get("slot_type", "")).strip().lower()
            kb_id = str(ref.get("kb_id", "")).strip()
            if slot_type not in ALLOWED_SLOT_TYPES or not kb_id:
                errors.append(f"kb_refs {label}: malformed ref {ref!r}")
                continue
            if (slot_type, kb_id) in ref_set:
                errors.append(f"kb_refs {label}: duplicate ref {slot_type}:{kb_id}")
                continue
            ref_set.add((slot_type, kb_id))

        alloc_set = alloc_primary.get((book, lesson_no), set())
        for slot_type, kb_id in sorted(ref_set - alloc_set):
            errors.append(
                f"kb_refs {label}: {slot_type} kb_id '{kb_id}' is not a primary allocation row"
            )
        for slot_type, kb_id in sorted(alloc_set - ref_set):
            errors.append(
                f"kb_refs {label}: allocation primary {slot_type} kb_id '{kb_id}' is missing from kb_refs"
            )
    if not seen_lessons:
        warnings.append(f"kb_refs file contains no lessons: {kb_refs_path}")
    return errors, warnings


def validate_allocation_against_kb(allocation_path: Path, kb_path: Path) -> tuple[list[str], list[str]]:
    """Cross-check allocation rows against KB v1 records (existence, bucket, level, display)."""
    errors: list[str] = []
    warnings: list[str] = []
    kb_data = json.loads(kb_path.read_text(encoding="utf-8"))
    index: dict[str, tuple[str, dict[str, Any]]] = {}
    for bucket in ("kanji", "vocab", "grammar"):
        for item in kb_data.get(bucket, []):
            kb_id = str(item.get("kb_id", "")).strip()
            if kb_id:
                index[kb_id] = (bucket, item)

    rows, parse_errors, _ = _read_allocation_rows(allocation_path)
    errors.extend(parse_errors)
    for row in rows:
        line_no = row["line_no"]
        book = row["book"]
        slot_type = row["slot_type"]
        kb_id = row["kb_id"]
        hit = index.get(kb_id)
        if hit is None:
            errors.append(f"Line {line_no}: kb_id '{kb_id}' not found in KB")
            continue
        bucket, item = hit
        if bucket != slot_type:
            errors.append(f"Line {line_no}: kb_id '{kb_id}' is {bucket} in KB, not {slot_type}")
        level = row["level"]
        if level and item.get("level") != level:
            errors.append(
                f"Line {line_no}: B{book:02d} ({level}) uses {slot_type} '{kb_id}' "
                f"with KB level {item.get('level')!r}"
            )
        if slot_type == "kanji":
            expected = item.get("character")
        elif slot_type == "vocab":
            expected = item.get("word")
        else:
            expected = item.get("pattern")
        if expected and row["display"] != expected:
            warnings.append(
                f"Line {line_no}: display '{row['display']}' differs from KB '{expected}' ({kb_id})"
            )
    return errors, warnings


def _collect_stable_ids(obj: Any, out: set[str]) -> None:
    if isinstance(obj, dict):
        sid = obj.get("stable_id")
        if isinstance(sid, str) and sid.strip():
            out.add(sid.strip())
        for val in obj.values():
            _collect_stable_ids(val, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_stable_ids(item, out)


def _find_leaked_answer_keys(obj: Any, path: str = "") -> list[str]:
    leaks: list[str] = []
    if isinstance(obj, dict):
        for key, val in obj.items():
            cur = f"{path}.{key}" if path else str(key)
            if str(key).strip().lower() in ANSWER_LEAK_KEYS and val not in (None, "", [], {}):
                leaks.append(cur)
            leaks.extend(_find_leaked_answer_keys(val, cur))
    elif isinstance(obj, list):
        for i, elem in enumerate(obj):
            leaks.extend(_find_leaked_answer_keys(elem, f"{path}[{i}]"))
    return leaks


def validate_workbook_crosswalk(
    textbook_json: Path, workbook_json: Path, audience: str = "student"
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    tb_data = json.loads(textbook_json.read_text(encoding="utf-8"))
    wb_data = json.loads(workbook_json.read_text(encoding="utf-8"))

    if not isinstance(wb_data, dict):
        errors.append(f"Workbook JSON root must be an object: {workbook_json}")
        return errors, warnings

    valid_ids: set[str] = set()
    _collect_stable_ids(tb_data, valid_ids)

    items = wb_data.get("items")
    if not isinstance(items, list) or not items:
        warnings.append(f"Workbook has no items: {workbook_json}")
        return errors, warnings

    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            errors.append(f"Workbook item #{idx}: expected object, got {type(item).__name__}")
            continue
        raw_tid = item.get("target_stable_id")
        target_id = raw_tid.strip() if isinstance(raw_tid, str) else ""
        if not target_id:
            errors.append(f"Workbook item #{idx}: missing target_stable_id")
        elif target_id not in valid_ids:
            errors.append(f"Workbook item #{idx}: unknown target_stable_id '{target_id}'")

        if audience == "student":
            leaks = _find_leaked_answer_keys(item)
            for leak in leaks:
                errors.append(f"Workbook item #{idx}: student view exposes answer field '{leak}'")

    return errors, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate curriculum map & optional workbook crosswalk.")
    parser.add_argument("--allocation", type=Path, required=True, help="Path to allocation CSV")
    parser.add_argument("--textbook-json", type=Path, default=None, help="Optional baked textbook JSON")
    parser.add_argument("--workbook-json", type=Path, default=None, help="Optional workbook JSON")
    parser.add_argument("--audience", choices=("student", "teacher"), default="student")
    parser.add_argument(
        "--kb-refs",
        type=Path,
        default=None,
        help="Optional lesson kb_refs JSON to cross-check against the allocation CSV",
    )
    parser.add_argument(
        "--kb",
        type=Path,
        default=None,
        help="Optional KB v1 JSON to cross-check allocation rows (existence/bucket/level/display)",
    )
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on errors")
    args = parser.parse_args(argv)

    if bool(args.textbook_json) != bool(args.workbook_json):
        parser.error("--textbook-json and --workbook-json must be supplied together")

    errors, warnings = validate_allocation_csv(args.allocation)
    if args.kb_refs:
        ref_errors, ref_warnings = validate_kb_refs(args.allocation, args.kb_refs)
        errors.extend(ref_errors)
        warnings.extend(ref_warnings)
    if args.kb:
        kb_errors, kb_warnings = validate_allocation_against_kb(args.allocation, args.kb)
        errors.extend(kb_errors)
        warnings.extend(kb_warnings)
    if args.textbook_json and args.workbook_json:
        wb_err, wb_warn = validate_workbook_crosswalk(
            args.textbook_json, args.workbook_json, audience=args.audience
        )
        errors.extend(wb_err)
        warnings.extend(wb_warn)

    print(f"[curriculum_map] errors={len(errors)} warnings={len(warnings)}")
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
