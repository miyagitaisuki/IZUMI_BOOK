"""Unit tests for KB v1 pipeline and source_map / curriculum_map validators."""

from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_script(name: str) -> Any:
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


build_kb = _load_script("build_kb")
validate_source_map = _load_script("validate_source_map")
validate_curriculum_map = _load_script("validate_curriculum_map")

ALLOC_FIELDNAMES = ["book", "lesson_no", "slot_type", "kb_id", "display", "reading", "role", "note"]


def _write_synthetic_sources(kb_root: Path) -> None:
    oj = kb_root / "openjlpt" / "data" / "json"
    (oj / "kanji").mkdir(parents=True, exist_ok=True)
    (oj / "vocab").mkdir(parents=True, exist_ok=True)
    (oj / "grammar").mkdir(parents=True, exist_ok=True)
    (kb_root / "orme-jp").mkdir(parents=True, exist_ok=True)

    (oj / "kanji" / "n5.json").write_text(
        json.dumps(
            [
                {
                    "character": "日",
                    "level": "N5",
                    "strokes": 4,
                    "grade": 1,
                    "freq": 1,
                    "radical": "日",
                    "radical_number": 72,
                    "onyomi": ["ニチ"],
                    "kunyomi": ["ひ"],
                    "meanings": ["day"],
                },
                {
                    "character": "本",
                    "level": "N5",
                    "strokes": 5,
                    "grade": 1,
                    "freq": 10,
                    "radical": "木",
                    "radical_number": 75,
                    "onyomi": ["ホン"],
                    "kunyomi": ["もと"],
                    "meanings": ["book"],
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (oj / "vocab" / "n5.json").write_text(
        json.dumps(
            [
                {
                    "id": "v1",
                    "word": "日本",
                    "reading": "にほん",
                    "romaji": "nihon",
                    "meanings": ["Japan"],
                    "level": "N5",
                    "pos": ["n"],
                    "jmdict_id": 1,
                },
                {
                    "id": "v2",
                    "word": "日本",
                    "reading": "にほん",
                    "romaji": "nihon",
                    "meanings": ["Japan"],
                    "level": "N4",
                    "pos": ["n"],
                    "jmdict_id": 1,
                },
                {
                    "id": "v3",
                    "word": "人々",
                    "reading": "ひとびと",
                    "romaji": "hitobito",
                    "meanings": ["people"],
                    "level": "N5",
                    "pos": ["n"],
                    "jmdict_id": 2,
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (oj / "grammar" / "n5.json").write_text(
        json.dumps(
            [
                {
                    "id": "g1",
                    "pattern": "〜は",
                    "romaji": "wa",
                    "level": "N5",
                    "meaning": "topic marker",
                    "formation": "N + は",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (kb_root / "orme-jp" / "jlpt-kanji.json").write_text(
        json.dumps(
            [
                {
                    "kanji": "日",
                    "jlpt": "N5",
                    "order": 1,
                    "onyomi": ["ニチ", "ジツ"],
                    "kunyomi": ["ひ"],
                    "meanings": {"en": "day", "vi": "ngày"},
                },
                {
                    "kanji": "本",
                    "jlpt": "N4",
                    "order": 5,
                    "onyomi": ["ホン"],
                    "kunyomi": ["もと"],
                    "meanings": {"en": "book", "vi": "sách"},
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def test_kb_build_registry_idempotency_and_conflicts(tmp_path: Path) -> None:
    kb_root = tmp_path / "sources"
    out_dir = tmp_path / "out"
    reg = tmp_path / "kb_registry.json"
    _write_synthetic_sources(kb_root)

    p1 = build_kb.build_kb(kb_root, out_dir, reg)
    ids_first = {k["key"]: k["kb_id"] for k in p1["kanji"]}

    assert p1["counts"]["canonical"] == {"kanji": 2, "vocab": 2, "grammar": 1, "total": 5}
    assert p1["counts"]["duplicates"] >= 2
    assert p1["counts"]["conflicts"] >= 2
    assert any(k["vi_status"] == "draft" and k["meaning_vi"] == "ngày" for k in p1["kanji"])
    # source_levels stores list per source_id without silent overwrite
    assert all(isinstance(v, list) for k in p1["kanji"] for v in k["source_levels"].values())

    # Re-run must preserve exact immutable IDs
    p2 = build_kb.build_kb(kb_root, out_dir, reg)
    ids_second = {k["key"]: k["kb_id"] for k in p2["kanji"]}
    assert ids_first == ids_second

    # Output artifacts exist & 々 is flagged in needs_furigana
    for fname in (
        "kb_v1.json",
        "duplicates.csv",
        "conflicts.csv",
        "n5_demo_allocation.csv",
        "coverage_report.md",
    ):
        assert (out_dir / fname).exists()
    alloc_text = (out_dir / "n5_demo_allocation.csv").read_text(encoding="utf-8")
    assert "needs_furigana:人々" in alloc_text

    # Empty source root fails closed
    empty_root = tmp_path / "empty"
    empty_root.mkdir()
    with pytest.raises(ValueError, match="No KB source records"):
        build_kb.build_kb(empty_root, tmp_path / "out_empty")


def test_kb_registry_reconciles_manual_counter_drift(tmp_path: Path) -> None:
    reg_path = tmp_path / "kb_registry.json"
    reg_path.write_text(
        json.dumps(
            {
                "schema": "izumi_book.kb_registry.v1",
                "counters": {"kanji": 1, "vocab": 0, "grammar": 0},
                "map": {"kanji": {"日": "KNJ-0005"}, "vocab": {}, "grammar": {}},
            }
        ),
        encoding="utf-8",
    )
    reg = build_kb.KBRegistry(reg_path)
    assert reg.assign("kanji", "日") == "KNJ-0005"
    assert reg.assign("kanji", "本") == "KNJ-0006"


def test_allocate_n5_demo_overflow_fails_closed() -> None:
    too_many_kanji = [
        {"kb_id": f"KNJ-{i:04d}", "key": chr(0x4E00 + i), "character": chr(0x4E00 + i),
         "level": "N5", "onyomi": [], "kunyomi": [], "vi_status": "missing"}
        for i in range(201)
    ]
    with pytest.raises(ValueError, match="kanji allocation overflow"):
        build_kb.allocate_n5_demo(too_many_kanji, [], [])

    too_many_grammar = [
        {"kb_id": f"GRM-{i:04d}", "pattern": f"〜p{i}", "romaji": f"p{i}", "level": "N5"}
        for i in range(193)
    ]
    with pytest.raises(ValueError, match="grammar allocation overflow"):
        build_kb.allocate_n5_demo([], [], too_many_grammar)


def test_source_map_validator_warn_strict_and_edge_cases(tmp_path: Path) -> None:
    kb_path = tmp_path / "kb_v1.json"
    alloc_path = tmp_path / "alloc.csv"
    kb_path.write_text(
        json.dumps(
            {
                "kanji": [
                    {"kb_id": "KNJ-0001", "source_refs": ["openjlpt:kanji:N5:日"], "vi_status": "draft"},
                    {"kb_id": "KNJ-0002", "source_refs": [""], "vi_status": "missing"},
                ],
                "vocab": [
                    {"kb_id": "KNJ-0001", "source_refs": ["dup:cross-bucket"], "vi_status": "missing"},
                ],
                "grammar": [],
            }
        ),
        encoding="utf-8",
    )
    # Write with UTF-8 BOM to ensure utf-8-sig handling works cleanly
    with alloc_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ALLOC_FIELDNAMES)
        w.writeheader()
        w.writerow(
            {"book": 2, "lesson_no": 1, "slot_type": "kanji", "kb_id": "KNJ-0001",
             "display": "日", "reading": "ニチ", "role": "primary", "note": ""}
        )
        w.writerow(
            {"book": 2, "lesson_no": 1, "slot_type": "kanji", "kb_id": "KNJ-0002",
             "display": "本", "reading": "ホン", "role": "primary", "note": ""}
        )
        w.writerow(
            {"book": 2, "lesson_no": 1, "slot_type": "kanji", "kb_id": "KNJ-9999",
             "display": "？", "reading": "", "role": "primary", "note": ""}
        )

    errors, warnings = validate_source_map.validate_source_map(kb_path, alloc_path)
    assert any("Duplicate kb_id" in e for e in errors)
    assert any("empty/invalid source_refs" in e for e in errors)
    assert any("unknown kb_id" in e for e in errors)
    assert len(warnings) == 1

    assert validate_source_map.main(["--kb", str(kb_path), "--allocation", str(alloc_path)]) == 0
    assert validate_source_map.main(["--kb", str(kb_path), "--allocation", str(alloc_path), "--strict"]) == 1

    # Missing required CSV column fails cleanly
    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text("book,lesson_no\n1,1\n", encoding="utf-8")
    col_errors, _ = validate_source_map.validate_source_map(kb_path, bad_csv)
    assert any("missing required column" in e for e in col_errors)


def test_curriculum_map_validator_and_workbook_crosswalk(tmp_path: Path) -> None:
    alloc_path = tmp_path / "alloc.csv"
    with alloc_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ALLOC_FIELDNAMES)
        w.writeheader()
        for i in range(6):
            w.writerow(
                {"book": 2, "lesson_no": 1, "slot_type": "kanji", "kb_id": f"KNJ-{i:04d}",
                 "display": "字", "reading": "", "role": "primary", "note": ""}
            )
        w.writerow(
            {"book": 2, "lesson_no": 2, "slot_type": "kanji", "kb_id": "KNJ-0000",
             "display": "字", "reading": "", "role": "primary", "note": ""}
        )
        for i in range(5):
            w.writerow(
                {"book": 2, "lesson_no": 1, "slot_type": "grammar", "kb_id": f"GRM-{i:04d}",
                 "display": "〜は", "reading": "wa", "role": "primary", "note": ""}
            )
        w.writerow(
            {"book": 2, "lesson_no": 1, "slot_type": "kaji", "kb_id": "KNJ-9000",
             "display": "誤", "reading": "", "role": "primary", "note": ""}
        )
        w.writerow(
            {"book": 2, "lesson_no": 1, "slot_type": "kanji", "kb_id": "KNJ-9001",
             "display": "誤", "reading": "", "role": "primry", "note": ""}
        )

    errors, _ = validate_curriculum_map.validate_allocation_csv(alloc_path)
    assert any("duplicate primary" in e for e in errors)
    assert any("exceeds ceiling (5)" in e for e in errors)
    assert any("exceeds ceiling (4)" in e for e in errors)
    assert any("invalid slot_type" in e for e in errors)
    assert any("invalid role" in e for e in errors)

    tb_json = tmp_path / "baked_book.json"
    wb_json = tmp_path / "workbook.json"
    tb_json.write_text(json.dumps({"lessons": [{"stable_id": "L01-CD01"}]}), encoding="utf-8")
    wb_json.write_text(
        json.dumps(
            {
                "items": [
                    {
                        "target_stable_id": "L01-CD01",
                        "choices": [{"text": "A", "is_correct": True}],
                        "meta": {"explanation": "because"},
                    },
                    {"target_stable_id": "MISSING-ID", "answer": None},
                ]
            }
        ),
        encoding="utf-8",
    )

    wb_err_student, _ = validate_curriculum_map.validate_workbook_crosswalk(
        tb_json, wb_json, audience="student"
    )
    assert any("is_correct" in e for e in wb_err_student)
    assert any("explanation" in e for e in wb_err_student)
    assert any("unknown target_stable_id" in e for e in wb_err_student)

    wb_err_teacher, _ = validate_curriculum_map.validate_workbook_crosswalk(
        tb_json, wb_json, audience="teacher"
    )
    assert not any("exposes answer" in e for e in wb_err_teacher)

    assert validate_curriculum_map.main(["--allocation", str(alloc_path)]) == 0
    assert validate_curriculum_map.main(["--allocation", str(alloc_path), "--strict"]) == 1

    with pytest.raises(SystemExit):
        validate_curriculum_map.main(["--allocation", str(alloc_path), "--workbook-json", str(wb_json)])


def test_build_kb_applies_vi_overrides(tmp_path: Path) -> None:
    kb_root = tmp_path / "kb"
    out_dir = tmp_path / "out"
    _write_synthetic_sources(kb_root)
    (kb_root / "vi_overrides.json").write_text(
        json.dumps(
            {"kanji": {"日": "ngày, mặt trời (đã duyệt)", "本": "sách, gốc (đã duyệt)"}},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    payload = build_kb.build_kb(kb_root, out_dir)
    by_char = {k["character"]: k for k in payload["kanji"]}
    assert by_char["日"]["vi_status"] == "reviewed"
    assert by_char["日"]["meaning_vi"] == "ngày, mặt trời (đã duyệt)"
    assert by_char["本"]["vi_status"] == "reviewed"
    assert by_char["本"]["meaning_vi"] == "sách, gốc (đã duyệt)"

    errors, warnings = validate_source_map.validate_source_map(
        out_dir / "kb_v1.json", out_dir / "n5_demo_allocation.csv"
    )
    assert errors == []
    assert warnings == []

