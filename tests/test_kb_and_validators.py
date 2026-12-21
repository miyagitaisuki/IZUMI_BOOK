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


def test_grammar_extra_loader_and_dedupe_key(tmp_path: Path) -> None:
    assert build_kb.grammar_dedupe_key("~うちに", "grammar", "While (before it changes)") == (
        "〜うちに",
        "grammar",
        "while before it changes",
    )
    kb_root = tmp_path / "kb"
    kb_root.mkdir()
    extra = {
        "schema": "izumi_book.n3_grammar_sources.v1",
        "sources": [{"source_id": "mimi-n3-bunpou"}, {"source_id": "shin-kanzen-n3-bunpou"}],
        "entries": [
            {
                "pattern": "〜ようになっている",
                "slot": "grammar",
                "romaji": "you ni natte iru",
                "meaning_en": "be designed so that",
                "meaning_vi": "được thiết kế để",
                "formation": "Verb-dict + ようになっている",
                "sources": [{"source_id": "mimi-n3-bunpou", "ref": "item:3"}],
            }
        ],
    }
    path = kb_root / "n3_grammar_extra.json"
    path.write_text(json.dumps(extra, ensure_ascii=False), encoding="utf-8")
    entries = build_kb._load_n3_grammar_extra(kb_root)
    assert entries[0]["pattern"] == "〜ようになっている"
    assert entries[0]["sources"] == [{"source_id": "mimi-n3-bunpou", "ref": "item:3"}]

    bad = json.loads(json.dumps(extra))
    bad["sources"] = [{"source_id": "soumatome-n3"}]
    path.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="Soumatome"):
        build_kb._load_n3_grammar_extra(kb_root)

    bad2 = json.loads(json.dumps(extra))
    bad2["sources"] = [{"source_id": "other-source"}]
    bad2["entries"][0]["sources"] = [{"source_id": "other-source", "ref": "item:1"}]
    path.write_text(json.dumps(bad2, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="disallowed source"):
        build_kb._load_n3_grammar_extra(kb_root)


def test_build_kb_merges_n3_grammar_sources_and_keeps_ids(tmp_path: Path) -> None:
    kb_root = tmp_path / "sources"
    out_dir = tmp_path / "out"
    _write_synthetic_sources(kb_root)
    extra = {
        "schema": "izumi_book.n3_grammar_sources.v1",
        "sources": [{"source_id": "mimi-n3-bunpou"}, {"source_id": "shin-kanzen-n3-bunpou"}],
        "entries": [
            {
                "pattern": "〜は",
                "slot": "grammar",
                "romaji": "wa",
                "meaning_en": "topic marker",
                "meaning_vi": "trợ từ chủ đề",
                "formation": "N + は",
                "sources": [{"source_id": "mimi-n3-bunpou", "ref": "item:1"}],
            },
            {
                "pattern": "〜ようになっている",
                "slot": "grammar",
                "romaji": "you ni natte iru",
                "meaning_en": "be designed so that",
                "meaning_vi": "được thiết kế để",
                "formation": "Verb-dict + ようになっている",
                "sources": [{"source_id": "shin-kanzen-n3-bunpou", "ref": "part1:1ka-9"}],
            },
        ],
    }
    (kb_root / "n3_grammar_extra.json").write_text(
        json.dumps(extra, ensure_ascii=False), encoding="utf-8"
    )

    p1 = build_kb.build_kb(kb_root, out_dir)
    by_pattern = {g["pattern"]: g for g in p1["grammar"]}
    assert len(p1["grammar"]) == 2
    assert by_pattern["〜は"]["kb_id"] == "GRM-0001"
    assert by_pattern["〜は"]["level"] == "N5"
    assert by_pattern["〜は"]["gloss_en"] == "topic marker"
    assert "mimi-n3-bunpou:item:1" in by_pattern["〜は"]["source_refs"]
    assert by_pattern["〜ようになっている"]["kb_id"] == "GRM-0002"
    assert by_pattern["〜ようになっている"]["level"] == "N3"
    assert by_pattern["〜ようになっている"]["vi_status"] == "draft"
    assert by_pattern["〜ようになっている"]["source_refs"] == ["shin-kanzen-n3-bunpou:part1:1ka-9"]

    p2 = build_kb.build_kb(kb_root, out_dir)
    assert {g["kb_id"]: g["pattern"] for g in p2["grammar"]} == {
        g["kb_id"]: g["pattern"] for g in p1["grammar"]
    }


def _n3_kanji(kb_id: str, ch: str) -> dict[str, Any]:
    return {
        "kb_id": kb_id,
        "key": ch,
        "character": ch,
        "level": "N3",
        "onyomi": ["コウ"],
        "kunyomi": [],
        "grade": 4,
        "strokes": 8,
        "freq": 100,
        "vi_status": "reviewed",
    }


def _n3_vocab(kb_id: str, word: str, reading: str = "かいぎ") -> dict[str, Any]:
    return {"kb_id": kb_id, "key": f"{word}|{reading}", "word": word, "reading": reading, "level": "N3"}


def _n3_grammar(kb_id: str, pattern: str) -> dict[str, Any]:
    return {"kb_id": kb_id, "key": pattern, "pattern": pattern, "romaji": "x", "level": "N3"}


def test_allocate_n3_with_frozen_rows_keeps_primary_unique() -> None:
    kanji = [_n3_kanji("KNJ-1001", "敗"), _n3_kanji("KNJ-1002", "議"), _n3_kanji("KNJ-1003", "防"), _n3_kanji("KNJ-1004", "災")]
    vocab = [_n3_vocab("VOC-10001", "会議"), _n3_vocab("VOC-10002", "災害")]
    grammar = [_n3_grammar("GRM-1001", "〜うちに"), _n3_grammar("GRM-1002", "〜おかげで")]
    frozen = [
        {"book": 13, "lesson_no": 1, "slot_type": "kanji", "kb_id": "KNJ-1001", "display": "敗", "reading": "ハイ", "role": "primary", "note": "vi=reviewed"},
        {"book": 13, "lesson_no": 1, "slot_type": "grammar", "kb_id": "GRM-1001", "display": "〜うちに", "reading": "uchi ni", "role": "primary", "note": ""},
        {"book": 13, "lesson_no": 1, "slot_type": "vocab", "kb_id": "VOC-10001", "display": "会議", "reading": "かいぎ", "role": "primary", "note": "needs_furigana:議"},
    ]
    rows = build_kb.allocate_n3(kanji, vocab, grammar, frozen_rows=frozen)

    frozen_out = [r for r in rows if r["book"] == 13]
    assert sorted(r["kb_id"] for r in frozen_out) == ["GRM-1001", "KNJ-1001", "VOC-10001"]
    assert all("consumed_by=b13" in r["note"] for r in frozen_out)
    assert {r["kb_id"] for r in rows if r["slot_type"] == "kanji" and r["book"] != 13} == {
        "KNJ-1002", "KNJ-1003", "KNJ-1004"
    }
    assert {r["kb_id"] for r in rows if r["slot_type"] == "grammar" and r["book"] != 13} == {"GRM-1002"}
    assert {r["kb_id"] for r in rows if r["slot_type"] == "vocab" and r["book"] != 13} == {"VOC-10002"}
    assert all(14 <= int(r["book"]) <= 21 for r in rows if int(r["book"]) != 13)
    prim = [r["kb_id"] for r in rows if r["role"] == "primary"]
    assert len(prim) == len(set(prim))

    with pytest.raises(ValueError, match="unknown"):
        build_kb.allocate_n3(kanji, vocab, grammar, frozen_rows=[dict(frozen[0], kb_id="KNJ-9999")])
    with pytest.raises(ValueError, match="Duplicate primary"):
        build_kb.allocate_n3(kanji, vocab, grammar, frozen_rows=[frozen[0], dict(frozen[0])])
    with pytest.raises(ValueError, match="exceeds ceiling"):
        chars7 = "敗議防災王育求"
        kanji7 = [_n3_kanji(f"KNJ-{2000+i}", ch) for i, ch in enumerate(chars7)]
        many = [
            {"book": 13, "lesson_no": 1, "slot_type": "kanji", "kb_id": k["kb_id"], "display": k["character"],
             "reading": "", "role": "primary", "note": ""}
            for k in kanji7
        ]
        build_kb.allocate_n3(kanji7, vocab, grammar, frozen_rows=many)


def test_classify_furigana_rows_forward_external_mixed() -> None:
    rows = [
        {"book": 13, "lesson_no": 2, "slot_type": "kanji", "kb_id": "K1", "display": "議", "role": "primary", "note": ""},
        {"book": 13, "lesson_no": 4, "slot_type": "kanji", "kb_id": "K2", "display": "優", "role": "primary", "note": ""},
        {"book": 13, "lesson_no": 1, "slot_type": "vocab", "kb_id": "V1", "display": "議員", "role": "primary", "note": "needs_furigana:議"},
        {"book": 13, "lesson_no": 3, "slot_type": "vocab", "kb_id": "V2", "display": "俳優", "role": "primary", "note": "needs_furigana:俳優"},
        {"book": 13, "lesson_no": 5, "slot_type": "vocab", "kb_id": "V3", "display": "悪魔", "role": "primary", "note": "needs_furigana:悪魔"},
        {"book": 13, "lesson_no": 1, "slot_type": "vocab", "kb_id": "V4", "display": "会議", "role": "primary", "note": ""},
    ]
    counts = build_kb.classify_furigana_rows(rows)
    assert counts == {"forward_ref": 1, "mixed": 1, "external_n2_n1": 1}
    assert rows[2]["furigana_kind"] == "forward_ref" and rows[2]["ruby_required"] == "true"
    assert rows[3]["furigana_kind"] == "mixed" and rows[3]["ruby_required"] == "true"
    assert rows[4]["furigana_kind"] == "external_n2_n1" and rows[4]["ruby_required"] == "true"
    assert rows[5]["furigana_kind"] == "" and rows[5]["ruby_required"] == "false"


def _write_alloc_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = ALLOC_FIELDNAMES + ["prerequisite", "preview_book"]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fields})


def test_curriculum_map_level_ceilings_and_teaching_order(tmp_path: Path) -> None:
    rows: list[dict[str, Any]] = []
    for i in range(6):  # N3 ceiling 6: allowed
        rows.append({"book": 13, "lesson_no": 1, "slot_type": "kanji", "kb_id": f"KNJ-{1000+i}",
                     "display": "字", "reading": "", "role": "primary", "note": ""})
    for i in range(7):  # N3 ceiling 6: exceeded
        rows.append({"book": 13, "lesson_no": 2, "slot_type": "kanji", "kb_id": f"KNJ-{1100+i}",
                     "display": "字", "reading": "", "role": "primary", "note": ""})
    for i in range(6):  # N4 ceiling 5: exceeded
        rows.append({"book": 7, "lesson_no": 1, "slot_type": "kanji", "kb_id": f"KNJ-{1200+i}",
                     "display": "字", "reading": "", "role": "primary", "note": ""})
    # review before primary (error) and review after primary (valid)
    rows.append({"book": 13, "lesson_no": 3, "slot_type": "grammar", "kb_id": "GRM-9001",
                 "display": "〜a", "reading": "", "role": "review", "note": ""})
    rows.append({"book": 13, "lesson_no": 4, "slot_type": "grammar", "kb_id": "GRM-9001",
                 "display": "〜a", "reading": "", "role": "primary", "note": ""})
    rows.append({"book": 13, "lesson_no": 5, "slot_type": "grammar", "kb_id": "GRM-9001",
                 "display": "〜a", "reading": "", "role": "review", "note": ""})
    # prerequisites: ok (KNJ-1000 primary in B13-L1), missing, self-reference
    rows.append({"book": 13, "lesson_no": 6, "slot_type": "grammar", "kb_id": "GRM-9002",
                 "display": "〜b", "reading": "", "role": "primary", "note": "",
                 "prerequisite": "KNJ-1000"})
    rows.append({"book": 13, "lesson_no": 6, "slot_type": "grammar", "kb_id": "GRM-9003",
                 "display": "〜c", "reading": "", "role": "primary", "note": "",
                 "prerequisite": "GRM-7777"})
    rows.append({"book": 13, "lesson_no": 7, "slot_type": "grammar", "kb_id": "GRM-9004",
                 "display": "〜d", "reading": "", "role": "primary", "note": "",
                 "prerequisite": "GRM-9004"})
    alloc = tmp_path / "alloc.csv"
    _write_alloc_rows(alloc, rows)

    errors, _ = validate_curriculum_map.validate_allocation_csv(alloc)
    assert any("B13-L2: 7 primary kanji exceeds ceiling (6) [level N3]" in e for e in errors)
    assert any("B07-L1: 6 primary kanji exceeds ceiling (5) [level N4]" in e for e in errors)
    assert not any("B13-L1: 6 primary kanji exceeds ceiling" in e for e in errors)
    assert any("review of kb_id 'GRM-9001' appears before its primary" in e for e in errors)
    assert sum(1 for e in errors if "GRM-9001" in e) == 1
    assert any("prerequisite kb_id 'GRM-7777' not taught before" in e for e in errors)
    assert any("lists itself as prerequisite" in e for e in errors)
    assert not any("KNJ-1000" in e for e in errors)


def test_curriculum_map_kb_refs_and_kb_crosscheck(tmp_path: Path) -> None:
    alloc = tmp_path / "alloc.csv"
    rows = [
        {"book": 13, "lesson_no": 1, "slot_type": "kanji", "kb_id": "KNJ-0001", "display": "敗",
         "reading": "ハイ", "role": "primary", "note": ""},
        {"book": 13, "lesson_no": 1, "slot_type": "grammar", "kb_id": "GRM-0001", "display": "〜うちに",
         "reading": "uchi ni", "role": "primary", "note": ""},
        {"book": 13, "lesson_no": 2, "slot_type": "vocab", "kb_id": "VOC-00001", "display": "会議",
         "reading": "かいぎ", "role": "primary", "note": ""},
    ]
    _write_alloc_rows(alloc, rows)

    kb_path = tmp_path / "kb_v1.json"
    kb_path.write_text(
        json.dumps(
            {
                "kanji": [{"kb_id": "KNJ-0001", "character": "敗", "level": "N3"}],
                "grammar": [{"kb_id": "GRM-0001", "pattern": "〜うちに", "level": "N3"}],
                "vocab": [{"kb_id": "VOC-00001", "word": "会議", "level": "N3"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    kb_errors, _ = validate_curriculum_map.validate_allocation_against_kb(alloc, kb_path)
    assert kb_errors == []

    bad_kb = tmp_path / "kb_bad.json"
    bad_kb.write_text(
        json.dumps(
            {"kanji": [{"kb_id": "KNJ-0001", "character": "日", "level": "N4"}], "grammar": [], "vocab": []},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    bad_errors, _ = validate_curriculum_map.validate_allocation_against_kb(alloc, bad_kb)
    assert any("with KB level 'N4'" in e for e in bad_errors)
    assert any("not found in KB" in e for e in bad_errors)

    refs_path = tmp_path / "kb_refs.json"
    refs_path.write_text(
        json.dumps(
            {
                "book": 13,
                "lessons": [
                    {"lesson_no": 1, "kb_refs": [
                        {"slot_type": "kanji", "kb_id": "KNJ-0001"},
                        {"slot_type": "grammar", "kb_id": "GRM-0001"},
                    ]},
                    {"lesson_no": 2, "kb_refs": [{"slot_type": "vocab", "kb_id": "VOC-00001"}]},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    ref_errors, _ = validate_curriculum_map.validate_kb_refs(alloc, refs_path)
    assert ref_errors == []

    bad_refs = json.loads(refs_path.read_text(encoding="utf-8"))
    bad_refs["lessons"][0]["kb_refs"] = [{"slot_type": "kanji", "kb_id": "KNJ-0001"}]
    bad_refs["lessons"][1]["kb_refs"].append({"slot_type": "grammar", "kb_id": "GRM-0001"})
    refs_path.write_text(json.dumps(bad_refs, ensure_ascii=False), encoding="utf-8")
    ref_errors, _ = validate_curriculum_map.validate_kb_refs(alloc, refs_path)
    assert any("allocation primary grammar kb_id 'GRM-0001' is missing from kb_refs" in e for e in ref_errors)
    assert any("grammar kb_id 'GRM-0001' is not a primary allocation row" in e for e in ref_errors)


