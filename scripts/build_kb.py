"""Build Knowledge Base (KB v1) from local open CC sources (Pha 0).

Reads downloaded open data under ``sources/_kb/`` (gitignored), assigns
immutable KB IDs via a persistent ``kb_registry.json`` (idempotent like
``izumi_book.bake``), normalizes keys, deduplicates and merges ``source_refs``,
reports level/reading conflicts and legacy ``BOOK_TAUGHT_KANJI`` drift, and
generates a deterministic N5 demo allocation (Books 1-6, 48 lessons).

All output lives under ``--out-dir`` (default: ``sources/_kb/out``), which is
gitignored to preserve the public repo guardrail (R05).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LEVELS = ("N5", "N4", "N3")
LEVEL_RANK = {"N5": 1, "N4": 2, "N3": 3, "N2": 4, "N1": 5}
ID_PREFIX = {"kanji": ("KNJ", 4), "vocab": ("VOC", 5), "grammar": ("GRM", 4)}
WS_RE = re.compile(r"\s+")
TILDE_RE = re.compile(r"^[~〜～]+")


def normalize_text(text: str) -> str:
    """NFC-normalize and collapse whitespace."""
    return WS_RE.sub("", unicodedata.normalize("NFC", text or ""))


def normalize_kanji_key(ch: str) -> str:
    return normalize_text(ch)


def normalize_vocab_key(word: str, reading: str) -> str:
    return f"{normalize_text(word)}|{normalize_text(reading)}"


def normalize_grammar_key(pattern: str) -> str:
    p = normalize_text(pattern)
    p = TILDE_RE.sub("〜", p)
    return p


def _pick_lower_level(levels: list[str]) -> str:
    valid = [lv for lv in levels if lv in LEVEL_RANK]
    if not valid:
        return "UNKNOWN"
    return min(valid, key=lambda lv: LEVEL_RANK[lv])


class KBRegistry:
    """Persistent immutable ID registry (KNJ-0001, VOC-00001, GRM-0001)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("map", {}), dict):
                raise ValueError(f"Invalid kb_registry schema in {path}")
            self.counters: dict[str, int] = {
                k: int(v) for k, v in dict(data.get("counters", {})).items()
            }
            self.map: dict[str, dict[str, str]] = {
                k: dict(v) for k, v in dict(data.get("map", {})).items()
            }
            # Reconcile counters against max numeric suffix already present in map
            self._used_ids: dict[str, set[str]] = {}
            for kind, (prefix, _) in ID_PREFIX.items():
                bucket = self.map.setdefault(kind, {})
                used: set[str] = set()
                max_num = self.counters.get(kind, 0)
                for kb_id in bucket.values():
                    used.add(kb_id)
                    m = re.fullmatch(rf"{prefix}-(\d+)", str(kb_id))
                    if m:
                        max_num = max(max_num, int(m.group(1)))
                self.counters[kind] = max_num
                self._used_ids[kind] = used
        else:
            self.counters = {k: 0 for k in ID_PREFIX}
            self.map = {k: {} for k in ID_PREFIX}
            self._used_ids = {k: set() for k in ID_PREFIX}

    def assign(self, kind: str, key: str) -> str:
        bucket = self.map.setdefault(kind, {})
        if key in bucket:
            return bucket[key]
        prefix, width = ID_PREFIX[kind]
        used = self._used_ids.setdefault(kind, set())
        next_num = self.counters.get(kind, 0) + 1
        while f"{prefix}-{next_num:0{width}d}" in used:
            next_num += 1
        self.counters[kind] = next_num
        kb_id = f"{prefix}-{next_num:0{width}d}"
        bucket[key] = kb_id
        used.add(kb_id)
        return kb_id

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema": "izumi_book.kb_registry.v1",
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "counters": self.counters,
            "map": self.map,
        }
        tmp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, self.path)


def _load_openjlpt_raw(kb_root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    oj_dir = kb_root / "openjlpt" / "data" / "json"
    raw_kanji: list[dict[str, Any]] = []
    raw_vocab: list[dict[str, Any]] = []
    raw_grammar: list[dict[str, Any]] = []

    for lv in LEVELS:
        lv_low = lv.lower()
        k_path = oj_dir / "kanji" / f"{lv_low}.json"
        if k_path.exists():
            for row in json.loads(k_path.read_text(encoding="utf-8")):
                raw_kanji.append(
                    {
                        "source_id": "openjlpt",
                        "source_ref": f"openjlpt:kanji:{lv}:{row.get('character', '')}",
                        "raw_key": row.get("character", ""),
                        "level": row.get("level", lv),
                        "onyomi": list(row.get("onyomi") or []),
                        "kunyomi": list(row.get("kunyomi") or []),
                        "gloss_en": list(row.get("meanings") or []),
                        "meaning_vi": "",
                        "vi_status": "missing",
                        "strokes": row.get("strokes"),
                        "grade": row.get("grade"),
                        "freq": row.get("freq"),
                        "radical": row.get("radical"),
                        "radical_number": row.get("radical_number"),
                    }
                )
        v_path = oj_dir / "vocab" / f"{lv_low}.json"
        if v_path.exists():
            for row in json.loads(v_path.read_text(encoding="utf-8")):
                raw_vocab.append(
                    {
                        "source_id": "openjlpt",
                        "source_ref": f"openjlpt:vocab:{row.get('id', '')}",
                        "word": row.get("word", ""),
                        "reading": row.get("reading", ""),
                        "romaji": row.get("romaji", ""),
                        "level": row.get("level", lv),
                        "gloss_en": list(row.get("meanings") or []),
                        "pos": list(row.get("pos") or []),
                        "jmdict_id": row.get("jmdict_id"),
                    }
                )
        g_path = oj_dir / "grammar" / f"{lv_low}.json"
        if g_path.exists():
            for row in json.loads(g_path.read_text(encoding="utf-8")):
                raw_grammar.append(
                    {
                        "source_id": "openjlpt",
                        "source_ref": f"openjlpt:grammar:{row.get('id', '')}",
                        "pattern": row.get("pattern", ""),
                        "romaji": row.get("romaji", ""),
                        "level": row.get("level", lv),
                        "gloss_en": row.get("meaning", ""),
                        "formation": row.get("formation", ""),
                    }
                )
    return raw_kanji, raw_vocab, raw_grammar


def _load_ormejp_kanji(kb_root: Path) -> list[dict[str, Any]]:
    path = kb_root / "orme-jp" / "jlpt-kanji.json"
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    for row in json.loads(path.read_text(encoding="utf-8")):
        lv = str(row.get("jlpt", "")).upper()
        if lv not in LEVELS:
            continue
        meanings = row.get("meanings") or {}
        vi = meanings.get("vi", "") if isinstance(meanings, dict) else ""
        en = meanings.get("en", "") if isinstance(meanings, dict) else ""
        out.append(
            {
                "source_id": "orme-jp-jlpt-kanji",
                "source_ref": f"orme-jp:kanji:{lv}:{row.get('kanji', '')}",
                "raw_key": row.get("kanji", ""),
                "level": lv,
                "onyomi": list(row.get("onyomi") or []),
                "kunyomi": list(row.get("kunyomi") or []),
                "gloss_en": [en] if en else [],
                "meaning_vi": vi,
                "vi_status": "draft" if vi else "missing",
                "strokes": None,
                "grade": None,
                "freq": row.get("order"),
                "radical": None,
                "radical_number": None,
            }
        )
    return out


def _reconcile_legacy_book_kanji(kanji_by_char: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Compare legacy scripts/codify_docx.py BOOK_TAUGHT_KANJI against KB."""
    try:
        from scripts.codify_docx import BOOK_TAUGHT_KANJI
    except ImportError:
        try:
            from codify_docx import BOOK_TAUGHT_KANJI  # type: ignore[no-redef]
        except ImportError:
            print(
                "[WARN] scripts.codify_docx.BOOK_TAUGHT_KANJI not importable; skipping reconciliation.",
                file=sys.stderr,
            )
            return {"available": False}

    seen: dict[str, int] = {}
    cross_book_dups: list[dict[str, Any]] = []
    per_book_counts: dict[int, int] = {}
    raw_total = 0

    for book_num in sorted(BOOK_TAUGHT_KANJI):
        chars = BOOK_TAUGHT_KANJI[book_num]
        per_book_counts[book_num] = len(chars)
        raw_total += len(chars)
        for ch in chars:
            if ch in seen:
                cross_book_dups.append({"kanji": ch, "first_book": seen[ch], "repeat_book": book_num})
            else:
                seen[ch] = book_num

    unique_chars = sorted(seen)
    level_breakdown: dict[str, int] = defaultdict(int)
    b6_levels: dict[str, list[str]] = defaultdict(list)
    for ch in unique_chars:
        lv = kanji_by_char[ch]["level"] if ch in kanji_by_char else "OUTSIDE_N5_N3"
        level_breakdown[lv] += 1
    for ch in BOOK_TAUGHT_KANJI.get(6, ""):
        lv = kanji_by_char[ch]["level"] if ch in kanji_by_char else "OUTSIDE_N5_N3"
        b6_levels[lv].append(ch)

    return {
        "available": True,
        "per_book_counts": per_book_counts,
        "raw_total": raw_total,
        "unique_total": len(unique_chars),
        "duplicate_count": len(cross_book_dups),
        "duplicates_sample": cross_book_dups[:25],
        "unique_level_breakdown": dict(sorted(level_breakdown.items())),
        "book6_count": len(BOOK_TAUGHT_KANJI.get(6, "")),
        "book6_level_breakdown": {k: sorted(v) for k, v in sorted(b6_levels.items())},
    }


def _is_kanji_char(ch: str) -> bool:
    code = ord(ch)
    return (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0xF900 <= code <= 0xFAFF
        or 0x20000 <= code <= 0x2A6DF
    )


def _norm_reading(reading: str) -> str:
    text = normalize_text(reading)
    text = re.sub(r"[・.\-〜～]", "", text)
    # Normalize katakana to hiragana for reading comparison
    out = []
    for ch in text:
        code = ord(ch)
        if 0x30A1 <= code <= 0x30F6:
            out.append(chr(code - 0x60))
        else:
            out.append(ch)
    return "".join(out)


def _group_source_levels(rows: list[dict[str, Any]]) -> dict[str, list[str]]:
    grouped: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        grouped[r["source_id"]].add(r["level"])
    return {
        src: sorted(lvs, key=lambda x: LEVEL_RANK.get(x, 99))
        for src, lvs in sorted(grouped.items())
    }


def _safe_int(val: Any, default: int) -> int:
    if val is None or isinstance(val, bool):
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _load_vi_overrides(path: Path | None) -> dict[str, dict[str, str]]:
    if path is None or not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise TypeError(f"Invalid vi_overrides schema in {path}")
    out: dict[str, dict[str, str]] = {}
    for kind in ("kanji", "vocab", "grammar"):
        bucket = raw.get(kind, {})
        if isinstance(bucket, dict):
            out[kind] = {
                str(k).strip(): str(v).strip()
                for k, v in bucket.items()
                if str(k).strip() and str(v).strip()
            }
    return out


def build_kb(
    kb_root: Path,
    out_dir: Path,
    registry_path: Path | None = None,
    allow_empty: bool = False,
    vi_overrides_path: Path | None = None,
) -> dict[str, Any]:
    """Run K0-K5 (extract, registry IDs, dedupe, conflict report, N5 demo allocation)."""
    oj_kanji, oj_vocab, oj_grammar = _load_openjlpt_raw(kb_root)
    orm_kanji = _load_ormejp_kanji(kb_root)
    overrides_file = vi_overrides_path if vi_overrides_path is not None else (kb_root / "vi_overrides.json")
    vi_overrides = _load_vi_overrides(overrides_file)
    kanji_vi_overrides = vi_overrides.get("kanji", {})

    if not allow_empty and not (oj_kanji or oj_vocab or oj_grammar or orm_kanji):
        raise ValueError(f"No KB source records found under {kb_root}")

    out_dir.mkdir(parents=True, exist_ok=True)
    reg_file = registry_path or (out_dir / "kb_registry.json")
    registry = KBRegistry(reg_file)

    duplicates: list[dict[str, str]] = []
    conflicts: list[dict[str, str]] = []

    # --- KANJI ---
    kanji_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in oj_kanji + orm_kanji:
        key = normalize_kanji_key(row["raw_key"])
        if key:
            kanji_groups[key].append(row)

    kanji_items: list[dict[str, Any]] = []
    kanji_by_char: dict[str, dict[str, Any]] = {}
    for key in sorted(kanji_groups):
        rows = kanji_groups[key]
        kb_id = registry.assign("kanji", key)
        levels = sorted({r["level"] for r in rows}, key=lambda x: LEVEL_RANK.get(x, 99))
        oj_rows = [r for r in rows if r["source_id"] == "openjlpt"]
        primary = oj_rows[0] if oj_rows else rows[0]
        vi_row = next((r for r in rows if r.get("meaning_vi")), None)
        sources = sorted({r["source_id"] for r in rows})

        if len(rows) > 1:
            duplicates.append(
                {
                    "kind": "kanji",
                    "kb_id": kb_id,
                    "key": key,
                    "sources": ";".join(r["source_ref"] for r in rows),
                    "levels": ";".join(sorted({f"{r['source_id']}={r['level']}" for r in rows})),
                    "note": "merged_exact",
                }
            )
        if len(levels) > 1:
            conflicts.append(
                {
                    "kind": "kanji",
                    "kb_id": kb_id,
                    "key": key,
                    "conflict_type": "level_mismatch",
                    "details": ";".join(f"{r['source_id']}={r['level']}" for r in rows),
                    "resolution": f"prefer_openjlpt_else_lower ({primary['level']})",
                }
            )
        on_sets = {frozenset(_norm_reading(x) for x in r["onyomi"]) for r in rows if r["onyomi"]}
        kun_sets = {frozenset(_norm_reading(x) for x in r["kunyomi"]) for r in rows if r["kunyomi"]}
        if len(on_sets) > 1 or len(kun_sets) > 1:
            diff_parts = []
            for r in rows:
                diff_parts.append(f"{r['source_id']}:on={r['onyomi']}/kun={r['kunyomi']}")
            conflicts.append(
                {
                    "kind": "kanji",
                    "kb_id": kb_id,
                    "key": key,
                    "conflict_type": "reading_diff",
                    "details": " | ".join(diff_parts),
                    "resolution": "keep_primary_openjlpt",
                }
            )

        vi_override = kanji_vi_overrides.get(kb_id) or kanji_vi_overrides.get(key)
        meaning_vi = vi_override if vi_override else (vi_row["meaning_vi"] if vi_row else "")
        vi_status = "reviewed" if vi_override else (vi_row["vi_status"] if vi_row else "missing")

        rec = {
            "kb_id": kb_id,
            "key": key,
            "character": key,
            "level": primary["level"],
            "source_levels": _group_source_levels(rows),
            "onyomi": primary["onyomi"],
            "kunyomi": primary["kunyomi"],
            "gloss_en": primary["gloss_en"],
            "meaning_vi": meaning_vi,
            "vi_status": vi_status,
            "strokes": primary.get("strokes"),
            "grade": primary.get("grade"),
            "freq": primary.get("freq"),
            "radical": primary.get("radical"),
            "radical_number": primary.get("radical_number"),
            "source_refs": [r["source_ref"] for r in rows],
            "sources": sources,
        }
        kanji_items.append(rec)
        kanji_by_char[key] = rec

    # --- VOCAB ---
    vocab_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in oj_vocab:
        key = normalize_vocab_key(row["word"], row["reading"])
        if key != "|":
            vocab_groups[key].append(row)

    vocab_items: list[dict[str, Any]] = []
    for key in sorted(vocab_groups):
        rows = vocab_groups[key]
        kb_id = registry.assign("vocab", key)
        levels = sorted({r["level"] for r in rows}, key=lambda x: LEVEL_RANK.get(x, 99))
        primary = min(rows, key=lambda r: LEVEL_RANK.get(r["level"], 99))
        if len(rows) > 1:
            duplicates.append(
                {
                    "kind": "vocab",
                    "kb_id": kb_id,
                    "key": key,
                    "sources": ";".join(r["source_ref"] for r in rows),
                    "levels": ";".join(sorted({f"{r['source_id']}={r['level']}" for r in rows})),
                    "note": "merged_exact",
                }
            )
        if len(levels) > 1:
            conflicts.append(
                {
                    "kind": "vocab",
                    "kb_id": kb_id,
                    "key": key,
                    "conflict_type": "level_mismatch",
                    "details": ";".join(r["level"] for r in rows),
                    "resolution": f"pick_lower ({_pick_lower_level(levels)})",
                }
            )
        vocab_items.append(
            {
                "kb_id": kb_id,
                "key": key,
                "word": primary["word"],
                "reading": primary["reading"],
                "romaji": primary["romaji"],
                "level": primary["level"],
                "gloss_en": primary["gloss_en"],
                "meaning_vi": "",
                "vi_status": "missing",
                "pos": primary["pos"],
                "jmdict_id": primary["jmdict_id"],
                "source_refs": [r["source_ref"] for r in rows],
            }
        )

    # --- GRAMMAR ---
    grammar_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in oj_grammar:
        key = normalize_grammar_key(row["pattern"])
        if key:
            grammar_groups[key].append(row)

    grammar_items: list[dict[str, Any]] = []
    for key in sorted(grammar_groups):
        rows = grammar_groups[key]
        kb_id = registry.assign("grammar", key)
        levels = sorted({r["level"] for r in rows}, key=lambda x: LEVEL_RANK.get(x, 99))
        primary = min(rows, key=lambda r: LEVEL_RANK.get(r["level"], 99))
        if len(rows) > 1:
            duplicates.append(
                {
                    "kind": "grammar",
                    "kb_id": kb_id,
                    "key": key,
                    "sources": ";".join(r["source_ref"] for r in rows),
                    "levels": ";".join(sorted({f"{r['source_id']}={r['level']}" for r in rows})),
                    "note": "merged_exact",
                }
            )
        if len(levels) > 1:
            conflicts.append(
                {
                    "kind": "grammar",
                    "kb_id": kb_id,
                    "key": key,
                    "conflict_type": "level_mismatch",
                    "details": ";".join(r["level"] for r in rows),
                    "resolution": f"pick_lower ({_pick_lower_level(levels)})",
                }
            )
        grammar_items.append(
            {
                "kb_id": kb_id,
                "key": key,
                "pattern": primary["pattern"],
                "romaji": primary["romaji"],
                "level": primary["level"],
                "gloss_en": primary["gloss_en"],
                "meaning_vi": "",
                "vi_status": "missing",
                "formation": primary["formation"],
                "source_refs": [r["source_ref"] for r in rows],
            }
        )

    registry.save()

    legacy_report = _reconcile_legacy_book_kanji(kanji_by_char)

    # --- N5 DEMO ALLOCATION (Books 1-6, 48 lessons) ---
    allocation_rows = allocate_n5_demo(kanji_items, vocab_items, grammar_items)

    # --- N4 ALLOCATION (Books 7-12, 48 lessons) ---
    n4_allocation_rows = allocate_n4(kanji_items, vocab_items, grammar_items)

    # --- N3 ALLOCATION (Books 13-21, 72 lessons) ---
    n3_allocation_rows = allocate_n3(kanji_items, vocab_items, grammar_items)

    # Write outputs
    kb_payload = {
        "schema": "izumi_book.kb.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts": {
            "raw": {
                "openjlpt_kanji": len(oj_kanji),
                "openjlpt_vocab": len(oj_vocab),
                "openjlpt_grammar": len(oj_grammar),
                "ormejp_kanji": len(orm_kanji),
                "total": len(oj_kanji) + len(oj_vocab) + len(oj_grammar) + len(orm_kanji),
            },
            "canonical": {
                "kanji": len(kanji_items),
                "vocab": len(vocab_items),
                "grammar": len(grammar_items),
                "total": len(kanji_items) + len(vocab_items) + len(grammar_items),
            },
            "duplicates": len(duplicates),
            "conflicts": len(conflicts),
        },
        "legacy_book_taught_kanji": legacy_report,
        "kanji": kanji_items,
        "vocab": vocab_items,
        "grammar": grammar_items,
    }
    (out_dir / "kb_v1.json").write_text(
        json.dumps(kb_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    _write_csv(
        out_dir / "duplicates.csv",
        ["kind", "kb_id", "key", "sources", "levels", "note"],
        duplicates,
    )
    _write_csv(
        out_dir / "conflicts.csv",
        ["kind", "kb_id", "key", "conflict_type", "details", "resolution"],
        conflicts,
    )
    _write_csv(
        out_dir / "n5_demo_allocation.csv",
        ["book", "lesson_no", "slot_type", "kb_id", "display", "reading", "role", "note"],
        allocation_rows,
    )
    _write_csv(
        out_dir / "n4_allocation.csv",
        ["book", "lesson_no", "slot_type", "kb_id", "display", "reading", "role", "note"],
        n4_allocation_rows,
    )
    _write_csv(
        out_dir / "n3_allocation.csv",
        ["book", "lesson_no", "slot_type", "kb_id", "display", "reading", "role", "note"],
        n3_allocation_rows,
    )

    _write_coverage_report(
        out_dir / "coverage_report.md",
        kb_payload,
        allocation_rows,
        n4_allocation_rows=n4_allocation_rows,
        n3_allocation_rows=n3_allocation_rows,
    )
    return kb_payload


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fieldnames})


def allocate_n5_demo(
    kanji_items: list[dict[str, Any]],
    vocab_items: list[dict[str, Any]],
    grammar_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Allocate N5 items deterministically across Books 1-6 (48 lessons).

    Constraints:
    - Book 1 (lessons 1-8): Kana & survival intro (0 new kanji).
    - Books 2-6 (40 lessons): ceiling of 5 new kanji/lesson.
    - All 48 lessons: <= 4 grammar items/lesson.
    - Vocab evenly distributed; marked ``needs_furigana`` if a word contains
      a kanji not yet introduced by that lesson.
    """
    rows: list[dict[str, Any]] = []
    n5_kanji_seen: set[str] = set()
    n5_kanji: list[dict[str, Any]] = []
    for k in sorted(
        (x for x in kanji_items if x["level"] == "N5"),
        key=lambda x: (
            _safe_int(x.get("grade"), 99),
            _safe_int(x.get("strokes"), 99),
            _safe_int(x.get("freq"), 99999),
            x["key"],
        ),
    ):
        ch = k["character"]
        if ch not in n5_kanji_seen:
            n5_kanji_seen.add(ch)
            n5_kanji.append(k)
    n5_grammar = [g for g in grammar_items if g["level"] == "N5"]
    n5_vocab = [v for v in vocab_items if v["level"] == "N5"]

    # Distribute kanji across Books 2-6 (lessons 9..48 => 40 lessons), max 5/lesson
    kanji_slots: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    k_lesson_pairs = [(b, l_no) for b in range(2, 7) for l_no in range(1, 9)]
    for idx, k in enumerate(n5_kanji):
        slot = k_lesson_pairs[idx % len(k_lesson_pairs)]
        placed = False
        if len(kanji_slots[slot]) < 5:
            kanji_slots[slot].append(k)
            placed = True
        else:
            for alt in k_lesson_pairs:
                if len(kanji_slots[alt]) < 5:
                    kanji_slots[alt].append(k)
                    placed = True
                    break
        if not placed:
            raise ValueError(
                f"N5 kanji allocation overflow: cannot place '{k['character']}' "
                f"(capacity={len(k_lesson_pairs) * 5})"
            )

    all_slots = [(b, l_no) for b in range(1, 7) for l_no in range(1, 9)]

    # Grammar: <=4 per lesson, round-robin with fallback scan and fail-closed overflow check
    g_slots: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for idx, g in enumerate(n5_grammar):
        slot = all_slots[idx % len(all_slots)]
        placed = False
        if len(g_slots[slot]) < 4:
            g_slots[slot].append(g)
            placed = True
        else:
            for alt in all_slots:
                if len(g_slots[alt]) < 4:
                    g_slots[alt].append(g)
                    placed = True
                    break
        if not placed:
            raise ValueError(
                f"N5 grammar allocation overflow: cannot place '{g['pattern']}' "
                f"(capacity={len(all_slots) * 4})"
            )

    # Vocab: even spread across 48 lessons
    v_slots: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for idx, v in enumerate(n5_vocab):
        v_slots[all_slots[idx % len(all_slots)]].append(v)

    learned_kanji: set[str] = set()
    for book, lesson_no in all_slots:
        for k in kanji_slots[(book, lesson_no)]:
            learned_kanji.add(k["character"])
            rows.append(
                {
                    "book": book,
                    "lesson_no": lesson_no,
                    "slot_type": "kanji",
                    "kb_id": k["kb_id"],
                    "display": k["character"],
                    "reading": ",".join(k["onyomi"][:2] + k["kunyomi"][:2]),
                    "role": "primary",
                    "note": f"vi={k['vi_status']}",
                }
            )
        for g in g_slots[(book, lesson_no)]:
            rows.append(
                {
                    "book": book,
                    "lesson_no": lesson_no,
                    "slot_type": "grammar",
                    "kb_id": g["kb_id"],
                    "display": g["pattern"],
                    "reading": g["romaji"],
                    "role": "primary",
                    "note": "",
                }
            )
        for v in v_slots[(book, lesson_no)]:
            unlearned: list[str] = []
            prev_ch = ""
            for ch in v["word"]:
                if (_is_kanji_char(ch) and ch not in learned_kanji) or (
                    ch == "々" and prev_ch and _is_kanji_char(prev_ch) and prev_ch not in learned_kanji
                ):
                    unlearned.append(ch)
                prev_ch = ch
            note = f"needs_furigana:{''.join(dict.fromkeys(unlearned))}" if unlearned else ""
            rows.append(
                {
                    "book": book,
                    "lesson_no": lesson_no,
                    "slot_type": "vocab",
                    "kb_id": v["kb_id"],
                    "display": v["word"],
                    "reading": v["reading"],
                    "role": "primary",
                    "note": note,
                }
            )
    return rows


def allocate_n4(
    kanji_items: list[dict[str, Any]],
    vocab_items: list[dict[str, Any]],
    grammar_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Allocate N4 items deterministically across Books 7-12 (48 lessons).

    Constraints:
    - Starts with all OpenJLPT N5 kanji as ``prior_kanji``.
    - Books 7-12 (48 lessons): ceiling of 5 new kanji/lesson.
    - All 48 lessons: <= 4 grammar items/lesson.
    - Vocab evenly distributed; marked ``needs_furigana`` if a word contains
      a kanji not yet introduced by that lesson.
    - Flags N4 kanji that previously appeared in legacy ``BOOK_TAUGHT_KANJI[1..6]``
      so editors can reconcile moved kanji from Books 3-6 into Books 7-12.
    """
    legacy_b1_b6: set[str] = set()
    try:
        from scripts.codify_docx import BOOK_TAUGHT_KANJI
    except ImportError:
        try:
            from codify_docx import BOOK_TAUGHT_KANJI  # type: ignore[no-redef]
        except ImportError:
            BOOK_TAUGHT_KANJI = {}
    for b in range(1, 7):
        legacy_b1_b6.update(BOOK_TAUGHT_KANJI.get(b, ""))

    rows: list[dict[str, Any]] = []
    n4_kanji_seen: set[str] = set()
    n4_kanji: list[dict[str, Any]] = []
    for k in sorted(
        (x for x in kanji_items if x["level"] == "N4"),
        key=lambda x: (
            _safe_int(x.get("grade"), 99),
            _safe_int(x.get("strokes"), 99),
            _safe_int(x.get("freq"), 99999),
            x["key"],
        ),
    ):
        ch = k["character"]
        if ch not in n4_kanji_seen:
            n4_kanji_seen.add(ch)
            n4_kanji.append(k)

    n4_grammar = [g for g in grammar_items if g["level"] == "N4"]
    n4_vocab = [v for v in vocab_items if v["level"] == "N4"]

    all_slots = [(b, l_no) for b in range(7, 13) for l_no in range(1, 9)]

    kanji_slots: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for idx, k in enumerate(n4_kanji):
        slot = all_slots[idx % len(all_slots)]
        placed = False
        if len(kanji_slots[slot]) < 5:
            kanji_slots[slot].append(k)
            placed = True
        else:
            for alt in all_slots:
                if len(kanji_slots[alt]) < 5:
                    kanji_slots[alt].append(k)
                    placed = True
                    break
        if not placed:
            raise ValueError(
                f"N4 kanji allocation overflow: cannot place '{k['character']}' "
                f"(capacity={len(all_slots) * 5})"
            )

    g_slots: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for idx, g in enumerate(n4_grammar):
        slot = all_slots[idx % len(all_slots)]
        placed = False
        if len(g_slots[slot]) < 4:
            g_slots[slot].append(g)
            placed = True
        else:
            for alt in all_slots:
                if len(g_slots[alt]) < 4:
                    g_slots[alt].append(g)
                    placed = True
                    break
        if not placed:
            raise ValueError(
                f"N4 grammar allocation overflow: cannot place '{g['pattern']}' "
                f"(capacity={len(all_slots) * 4})"
            )

    v_slots: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for idx, v in enumerate(n4_vocab):
        v_slots[all_slots[idx % len(all_slots)]].append(v)

    learned_kanji: set[str] = {k["character"] for k in kanji_items if k["level"] == "N5"}
    for book, lesson_no in all_slots:
        for k in kanji_slots[(book, lesson_no)]:
            ch = k["character"]
            learned_kanji.add(ch)
            note_parts = [f"vi={k['vi_status']}"]
            if ch in legacy_b1_b6:
                note_parts.append("legacy_b1_b6")
            rows.append(
                {
                    "book": book,
                    "lesson_no": lesson_no,
                    "slot_type": "kanji",
                    "kb_id": k["kb_id"],
                    "display": ch,
                    "reading": ",".join(k["onyomi"][:2] + k["kunyomi"][:2]),
                    "role": "primary",
                    "note": ";".join(note_parts),
                }
            )
        for g in g_slots[(book, lesson_no)]:
            rows.append(
                {
                    "book": book,
                    "lesson_no": lesson_no,
                    "slot_type": "grammar",
                    "kb_id": g["kb_id"],
                    "display": g["pattern"],
                    "reading": g["romaji"],
                    "role": "primary",
                    "note": "",
                }
            )
        for v in v_slots[(book, lesson_no)]:
            unlearned: list[str] = []
            prev_ch = ""
            for ch in v["word"]:
                if (_is_kanji_char(ch) and ch not in learned_kanji) or (
                    ch == "々" and prev_ch and _is_kanji_char(prev_ch) and prev_ch not in learned_kanji
                ):
                    unlearned.append(ch)
                prev_ch = ch
            note = f"needs_furigana:{''.join(dict.fromkeys(unlearned))}" if unlearned else ""
            rows.append(
                {
                    "book": book,
                    "lesson_no": lesson_no,
                    "slot_type": "vocab",
                    "kb_id": v["kb_id"],
                    "display": v["word"],
                    "reading": v["reading"],
                    "role": "primary",
                    "note": note,
                }
            )
    return rows


def allocate_n3(
    kanji_items: list[dict[str, Any]],
    vocab_items: list[dict[str, Any]],
    grammar_items: list[dict[str, Any]],
    *,
    kanji_ceiling: int = 6,
) -> list[dict[str, Any]]:
    """Allocate N3 items deterministically across Books 13-21 (72 lessons).

    Constraints:
    - Starts with all OpenJLPT N5 + N4 kanji (253 chars) as ``prior_kanji``.
    - Books 13-21 (72 lessons): balanced 43 kanji/book (3 lessons x 6 + 5 lessons x 5)
      so all 387 N3 kanji fit inside the 9 books matching ``CURRICULUM_21_BOOKS.md``
      (cumulative 253 -> 296 -> 339 -> ... -> 640). Note: N5/N4 ceiling is 5/lesson;
      N3 requires ``kanji_ceiling=6`` on 27 lessons unless 27 kanji move to an appendix.
    - All 72 lessons: <= 4 grammar items/lesson.
    - Vocab evenly distributed; marked ``needs_furigana`` if a word contains
      a kanji not yet introduced by that lesson (including ``々``).
    - Flags N3 kanji that previously appeared in legacy ``BOOK_TAUGHT_KANJI[1..12]``
      so editors can reconcile earlier-book overlap.
    """
    legacy_b1_b12: set[str] = set()
    try:
        from scripts.codify_docx import BOOK_TAUGHT_KANJI
    except ImportError:
        try:
            from codify_docx import BOOK_TAUGHT_KANJI  # type: ignore[no-redef]
        except ImportError:
            BOOK_TAUGHT_KANJI = {}
    for b in range(1, 13):
        legacy_b1_b12.update(BOOK_TAUGHT_KANJI.get(b, ""))

    rows: list[dict[str, Any]] = []
    n3_kanji_seen: set[str] = set()
    n3_kanji: list[dict[str, Any]] = []
    for k in sorted(
        (x for x in kanji_items if x["level"] == "N3"),
        key=lambda x: (
            _safe_int(x.get("grade"), 99),
            _safe_int(x.get("strokes"), 99),
            _safe_int(x.get("freq"), 99999),
            x["key"],
        ),
    ):
        ch = k["character"]
        if ch not in n3_kanji_seen:
            n3_kanji_seen.add(ch)
            n3_kanji.append(k)

    n3_grammar = [g for g in grammar_items if g["level"] == "N3"]
    n3_vocab = [v for v in vocab_items if v["level"] == "N3"]

    all_slots = [(b, l_no) for b in range(13, 22) for l_no in range(1, 9)]
    # Interleave by lesson number first so every book gets 43 kanji (3x6 + 5x5)
    # while still keeping easy-to-hard kanji spread evenly across the 9 books.
    balanced_slots = [(b, l_no) for l_no in range(1, 9) for b in range(13, 22)]

    kanji_slots: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for idx, k in enumerate(n3_kanji):
        slot = balanced_slots[idx % len(balanced_slots)]
        placed = False
        if len(kanji_slots[slot]) < kanji_ceiling:
            kanji_slots[slot].append(k)
            placed = True
        else:
            for alt in balanced_slots:
                if len(kanji_slots[alt]) < kanji_ceiling:
                    kanji_slots[alt].append(k)
                    placed = True
                    break
        if not placed:
            raise ValueError(
                f"N3 kanji allocation overflow: cannot place '{k['character']}' "
                f"(capacity={len(balanced_slots) * kanji_ceiling})"
            )

    g_slots: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for idx, g in enumerate(n3_grammar):
        slot = all_slots[idx % len(all_slots)]
        placed = False
        if len(g_slots[slot]) < 4:
            g_slots[slot].append(g)
            placed = True
        else:
            for alt in all_slots:
                if len(g_slots[alt]) < 4:
                    g_slots[alt].append(g)
                    placed = True
                    break
        if not placed:
            raise ValueError(
                f"N3 grammar allocation overflow: cannot place '{g['pattern']}' "
                f"(capacity={len(all_slots) * 4})"
            )

    v_slots: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for idx, v in enumerate(n3_vocab):
        v_slots[all_slots[idx % len(all_slots)]].append(v)

    learned_kanji: set[str] = {
        k["character"] for k in kanji_items if k["level"] in ("N5", "N4")
    }
    for book, lesson_no in all_slots:
        for k in kanji_slots[(book, lesson_no)]:
            ch = k["character"]
            learned_kanji.add(ch)
            note_parts = [f"vi={k['vi_status']}"]
            if ch in legacy_b1_b12:
                note_parts.append("legacy_b1_b12")
            rows.append(
                {
                    "book": book,
                    "lesson_no": lesson_no,
                    "slot_type": "kanji",
                    "kb_id": k["kb_id"],
                    "display": ch,
                    "reading": ",".join(k["onyomi"][:2] + k["kunyomi"][:2]),
                    "role": "primary",
                    "note": ";".join(note_parts),
                }
            )
        for g in g_slots[(book, lesson_no)]:
            rows.append(
                {
                    "book": book,
                    "lesson_no": lesson_no,
                    "slot_type": "grammar",
                    "kb_id": g["kb_id"],
                    "display": g["pattern"],
                    "reading": g["romaji"],
                    "role": "primary",
                    "note": "",
                }
            )
        for v in v_slots[(book, lesson_no)]:
            unlearned: list[str] = []
            prev_ch = ""
            for ch in v["word"]:
                if (_is_kanji_char(ch) and ch not in learned_kanji) or (
                    ch == "々" and prev_ch and _is_kanji_char(prev_ch) and prev_ch not in learned_kanji
                ):
                    unlearned.append(ch)
                prev_ch = ch
            note = f"needs_furigana:{''.join(dict.fromkeys(unlearned))}" if unlearned else ""
            rows.append(
                {
                    "book": book,
                    "lesson_no": lesson_no,
                    "slot_type": "vocab",
                    "kb_id": v["kb_id"],
                    "display": v["word"],
                    "reading": v["reading"],
                    "role": "primary",
                    "note": note,
                }
            )
    return rows


def _write_coverage_report(
    path: Path,
    payload: dict[str, Any],
    allocation_rows: list[dict[str, Any]],
    n4_allocation_rows: list[dict[str, Any]] | None = None,
    n3_allocation_rows: list[dict[str, Any]] | None = None,
) -> None:
    raw = payload["counts"]["raw"]
    can = payload["counts"]["canonical"]
    leg = payload["legacy_book_taught_kanji"]

    by_level: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for kind in ("kanji", "vocab", "grammar"):
        for item in payload[kind]:
            by_level[kind][item["level"]] += 1

    alloc_counts: dict[str, int] = defaultdict(int)
    needs_furi = 0
    for r in allocation_rows:
        alloc_counts[r["slot_type"]] += 1
        if r["note"].startswith("needs_furigana:"):
            needs_furi += 1

    lines = [
        "# KB v1 Coverage Report (Pha 0)",
        "",
        f"Generated: `{payload['generated_at']}`",
        "",
        "## 1. Raw vs Canonical Counts",
        "",
        "| Bucket | Count |",
        "| :--- | ---: |",
        f"| OpenJLPT Kanji (N5–N3 raw) | {raw['openjlpt_kanji']} |",
        f"| OpenJLPT Vocab (N5–N3 raw) | {raw['openjlpt_vocab']} |",
        f"| OpenJLPT Grammar (N5–N3 raw) | {raw['openjlpt_grammar']} |",
        f"| orme-jp Kanji (N5–N3 raw) | {raw['ormejp_kanji']} |",
        f"| **Total raw** | **{raw['total']}** |",
        f"| Canonical Kanji | {can['kanji']} |",
        f"| Canonical Vocab | {can['vocab']} |",
        f"| Canonical Grammar | {can['grammar']} |",
        f"| **Total canonical** | **{can['total']}** |",
        f"| Merged duplicates | {payload['counts']['duplicates']} |",
        f"| Conflicts flagged | {payload['counts']['conflicts']} |",
        "",
        "## 2. Canonical Breakdown by Level",
        "",
        "| Kind | N5 | N4 | N3 |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for kind in ("kanji", "vocab", "grammar"):
        c = by_level[kind]
        lines.append(f"| {kind} | {c.get('N5', 0)} | {c.get('N4', 0)} | {c.get('N3', 0)} |")

    lines.extend(["", "## 3. Legacy `BOOK_TAUGHT_KANJI` Reconciliation", ""])
    if leg.get("available"):
        lines.extend(
            [
                f"- Per book counts: `{leg['per_book_counts']}`",
                f"- Raw total: **{leg['raw_total']}** | Unique total: **{leg['unique_total']}** | Cross-book duplicates: **{leg['duplicate_count']}**",
                f"- Unique level breakdown vs OpenJLPT: `{leg['unique_level_breakdown']}`",
                f"- Book 6 count: **{leg['book6_count']}** | Book 6 by level: `{leg['book6_level_breakdown']}`",
            ]
        )
    else:
        lines.append("- `scripts.codify_docx.BOOK_TAUGHT_KANJI` not importable.")

    lines.extend(
        [
            "",
            "## 4. N5 Demo Allocation (Books 1–6, 48 lessons)",
            "",
            f"- Kanji allocated: **{alloc_counts['kanji']}** (ceiling: 5/lesson, Book 1 = 0 kanji)",
            f"- Grammar allocated: **{alloc_counts['grammar']}** (ceiling: 4/lesson)",
            f"- Vocab allocated: **{alloc_counts['vocab']}** (`needs_furigana`: {needs_furi})",
            "",
            "> Note: This is a deterministic **demo baseline** for Pha 0 review. Final ordering must align with Can-do themes and Genki/Irodori/Marugoto crosswalk.",
            "",
        ]
    )
    if n4_allocation_rows is not None:
        n4_counts: dict[str, int] = defaultdict(int)
        n4_needs_furi = 0
        n4_legacy_overlap = 0
        for r in n4_allocation_rows:
            n4_counts[r["slot_type"]] += 1
            if r["note"].startswith("needs_furigana:"):
                n4_needs_furi += 1
            if "legacy_b1_b6" in r["note"]:
                n4_legacy_overlap += 1
        lines.extend(
            [
                "## 5. N4 Allocation (Books 7–12, 48 lessons)",
                "",
                f"- Kanji allocated: **{n4_counts['kanji']}** (ceiling: 5/lesson; legacy B1–B6 overlap flagged: {n4_legacy_overlap})",
                f"- Grammar allocated: **{n4_counts['grammar']}** (ceiling: 4/lesson)",
                f"- Vocab allocated: **{n4_counts['vocab']}** (`needs_furigana`: {n4_needs_furi})",
                "",
            ]
        )
    if n3_allocation_rows is not None:
        n3_counts: dict[str, int] = defaultdict(int)
        n3_needs_furi = 0
        n3_legacy_overlap = 0
        n3_per_book: dict[int, int] = defaultdict(int)
        for r in n3_allocation_rows:
            n3_counts[r["slot_type"]] += 1
            if r["slot_type"] == "kanji":
                n3_per_book[int(r["book"])] += 1
            if r["note"].startswith("needs_furigana:"):
                n3_needs_furi += 1
            if "legacy_b1_b12" in r["note"]:
                n3_legacy_overlap += 1
        per_book_str = dict(sorted(n3_per_book.items()))
        lines.extend(
            [
                "## 6. N3 Allocation (Books 13–21, 72 lessons)",
                "",
                f"- Kanji allocated: **{n3_counts['kanji']}** (ceiling: 6/lesson for 43/book; per-book: `{per_book_str}`; legacy B1–B12 overlap flagged: {n3_legacy_overlap})",
                f"- Grammar allocated: **{n3_counts['grammar']}** (ceiling: 4/lesson)",
                f"- Vocab allocated: **{n3_counts['vocab']}** (`needs_furigana`: {n3_needs_furi})",
                "",
            ]
        )
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build IZUMI_BOOK KB v1 from local open CC sources.")
    parser.add_argument("--kb-root", type=Path, default=Path("sources/_kb"), help="Input KB source folder")
    parser.add_argument("--out-dir", type=Path, default=Path("sources/_kb/out"), help="Output folder (gitignored)")
    parser.add_argument("--registry", type=Path, default=None, help="Persistent kb_registry.json path")
    parser.add_argument(
        "--vi-overrides",
        type=Path,
        default=None,
        help="Optional reviewed Vietnamese gloss overrides JSON (default: <kb-root>/vi_overrides.json)",
    )
    args = parser.parse_args(argv)

    payload = build_kb(args.kb_root, args.out_dir, args.registry, vi_overrides_path=args.vi_overrides)
    can = payload["counts"]["canonical"]
    print(
        f"[KB v1 OK] kanji={can['kanji']} vocab={can['vocab']} grammar={can['grammar']} "
        f"duplicates={payload['counts']['duplicates']} conflicts={payload['counts']['conflicts']} "
        f"-> {args.out_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
