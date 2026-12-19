"""Validate curriculum structure & cross-product invariants (`curriculum_map`).

Checks:
- Required CSV columns present (UTF-8 / UTF-8-SIG safe).
- Valid book/lesson coordinates (lesson_no in 1..8).
- Valid ``slot_type`` and ``role`` allowlists (prevent typo bypasses).
- Primary teaching uniqueness: each ``kb_id`` appears as ``primary`` at most once.
- Per-lesson ceilings: <= 5 new (``primary``) kanji, <= 4 ``primary`` grammar.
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
from collections import defaultdict
from pathlib import Path
from typing import Any

MAX_KANJI_PER_LESSON = 5
MAX_GRAMMAR_PER_LESSON = 4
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


def validate_allocation_csv(allocation_path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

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

    primary_seen: dict[str, tuple[int, int]] = {}
    kanji_per_lesson: dict[tuple[int, int], int] = defaultdict(int)
    grammar_per_lesson: dict[tuple[int, int], int] = defaultdict(int)

    for line_no, row in enumerate(rows, start=2):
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
        if count > MAX_KANJI_PER_LESSON:
            errors.append(
                f"B{book:02d}-L{lesson_no}: {count} primary kanji exceeds ceiling ({MAX_KANJI_PER_LESSON})"
            )

    for (book, lesson_no), count in sorted(grammar_per_lesson.items()):
        if count > MAX_GRAMMAR_PER_LESSON:
            errors.append(
                f"B{book:02d}-L{lesson_no}: {count} primary grammar exceeds ceiling ({MAX_GRAMMAR_PER_LESSON})"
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
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on errors")
    args = parser.parse_args(argv)

    if bool(args.textbook_json) != bool(args.workbook_json):
        parser.error("--textbook-json and --workbook-json must be supplied together")

    errors, warnings = validate_allocation_csv(args.allocation)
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
