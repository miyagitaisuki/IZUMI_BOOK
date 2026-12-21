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
import hashlib
import importlib.util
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

# N3 grammar extension: local, gitignored source list (Mimi + Shin Kanzen only).
N3_GRAMMAR_EXTRA_FILE = "n3_grammar_extra.json"
N3_GRAMMAR_EXTRA_SCHEMA = "izumi_book.n3_grammar_sources.v1"
N3_GRAMMAR_ENRICH_FILE = "n3_grammar_enrich.json"
N3_GRAMMAR_ENRICH_SCHEMA = "izumi_book.n3_grammar_enrich.v1"
N3_ALLOWED_GRAMMAR_SOURCES = frozenset({"mimi-n3-bunpou", "shin-kanzen-n3-bunpou"})

# Frozen-book artifact (e.g. Book 13 prototype) — locks consumed kb_ids read-only.
FROZEN_BOOK_SCHEMA = "izumi_book.frozen_book.v1"

ALLOCATION_FIELDNAMES = [
    "book",
    "lesson_no",
    "slot_type",
    "kb_id",
    "display",
    "reading",
    "role",
    "note",
    "furigana_kind",
    "ruby_required",
]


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


def normalize_meaning_key(meaning: str) -> str:
    """Lower-case, punctuation-free meaning slug used in the grammar dedupe key."""
    text = unicodedata.normalize("NFC", meaning or "").lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return WS_RE.sub(" ", text).strip()


def grammar_dedupe_key(pattern: str, slot: str, meaning: str) -> tuple[str, str, str]:
    """Dedupe key ``(pattern, slot, meaning)`` shared by N3 grammar ingestion."""
    return (
        normalize_grammar_key(pattern),
        (slot or "grammar").strip().lower(),
        normalize_meaning_key(meaning),
    )


def _grammar_core_tokens(pattern: str) -> set[str]:
    """Loose pattern signature (slash variants, no parenthetical notes) for overlap checks."""
    p = unicodedata.normalize("NFC", pattern or "").replace("~", "〜").replace("～", "〜")
    p = p.replace("（", "(").replace("）", ")")
    p = re.sub(r"\(.*?\)", "", p)
    tokens: set[str] = set()
    for part in re.split(r"\s*/\s*|・|、", p):
        token = part.strip().strip("〜").replace(" ", "")
        if token:
            tokens.add(token)
    return tokens


def _load_n3_grammar_extra(kb_root: Path) -> list[dict[str, Any]]:
    """Load curated N3 grammar entries (Mimi + Shin Kanzen only; Soumatome rejected)."""
    path = kb_root / N3_GRAMMAR_EXTRA_FILE
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != N3_GRAMMAR_EXTRA_SCHEMA:
        raise ValueError(f"Unsupported N3 grammar extra schema in {path}: {data.get('schema')!r}")
    source_ids = {str(s.get("source_id", "")) for s in data.get("sources", [])}
    forbidden = sorted(s for s in source_ids if "soumatome" in s.lower())
    if forbidden:
        raise ValueError(f"Soumatome is forbidden as an N3 grammar source: {forbidden}")
    entries = data.get("entries") or []
    if not isinstance(entries, list):
        raise TypeError(f"{path}: 'entries' must be a list")
    clean: list[dict[str, Any]] = []
    for index, entry in enumerate(entries, start=1):
        pattern = str(entry.get("pattern", "")).strip()
        meaning_en = str(entry.get("meaning_en", "")).strip()
        meaning_vi = str(entry.get("meaning_vi", "")).strip()
        romaji = str(entry.get("romaji", "")).strip()
        formation = str(entry.get("formation", "")).strip()
        slot = str(entry.get("slot", "grammar")).strip().lower() or "grammar"
        if not (pattern and meaning_en and meaning_vi and romaji and formation) or slot != "grammar":
            raise ValueError(f"{path}: entry #{index} is missing required fields: {entry!r}")
        sources = entry.get("sources") or []
        if not isinstance(sources, list) or not sources:
            raise ValueError(f"{path}: entry #{index} ({pattern!r}) has no sources")
        refs: list[dict[str, str]] = []
        for src in sources:
            sid = str(src.get("source_id", "")).strip()
            ref = str(src.get("ref", "")).strip()
            if sid not in N3_ALLOWED_GRAMMAR_SOURCES or not ref:
                raise ValueError(
                    f"{path}: entry #{index} ({pattern!r}) uses disallowed source {sid!r}; "
                    f"allowed sources: {sorted(N3_ALLOWED_GRAMMAR_SOURCES)}"
                )
            refs.append({"source_id": sid, "ref": ref})
        clean.append(
            {
                "pattern": pattern,
                "slot": slot,
                "romaji": romaji,
                "meaning_en": meaning_en,
                "meaning_vi": meaning_vi,
                "formation": formation,
                "sources": refs,
            }
        )
    return clean


def _load_n3_grammar_enrich(kb_root: Path) -> list[dict[str, Any]]:
    """Load curated source/gloss enrichments for legacy N3 GRM records (IDs untouched)."""
    path = kb_root / N3_GRAMMAR_ENRICH_FILE
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != N3_GRAMMAR_ENRICH_SCHEMA:
        raise ValueError(f"Unsupported N3 grammar enrich schema in {path}: {data.get('schema')!r}")
    source_ids = {str(s.get("source_id", "")) for s in data.get("sources", [])}
    forbidden = sorted(s for s in source_ids if "soumatome" in s.lower())
    if forbidden:
        raise ValueError(f"Soumatome is forbidden as an N3 grammar source: {forbidden}")
    entries = data.get("entries") or []
    if not isinstance(entries, list):
        raise TypeError(f"{path}: 'entries' must be a list")
    clean: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, entry in enumerate(entries, start=1):
        kb_id = str(entry.get("kb_id", "")).strip()
        pattern = str(entry.get("pattern", "")).strip()
        meaning_vi = str(entry.get("meaning_vi", "")).strip()
        if not kb_id or not pattern or not meaning_vi:
            raise ValueError(f"{path}: entry #{index} is missing required fields: {entry!r}")
        if kb_id in seen:
            raise ValueError(f"{path}: duplicate kb_id {kb_id!r} in enrich entries")
        seen.add(kb_id)
        sources = entry.get("sources") or []
        if not isinstance(sources, list) or not sources:
            raise ValueError(f"{path}: entry #{index} ({kb_id}) has no sources")
        refs: list[tuple[str, str]] = []
        for src in sources:
            sid = str(src.get("source_id", "")).strip()
            ref = str(src.get("ref", "")).strip()
            if sid not in N3_ALLOWED_GRAMMAR_SOURCES or not ref:
                raise ValueError(
                    f"{path}: entry #{index} ({kb_id}) uses disallowed source {sid!r}; "
                    f"allowed sources: {sorted(N3_ALLOWED_GRAMMAR_SOURCES)}"
                )
            pair = (sid, ref)
            if pair not in refs:
                refs.append(pair)
        clean.append({"kb_id": kb_id, "pattern": pattern, "meaning_vi": meaning_vi, "sources": refs})
    return clean


def classify_furigana_rows(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Classify ``needs_furigana`` rows: forward_ref vs external_n2_n1 (+mixed) and set ruby_required."""
    kanji_pos: dict[str, tuple[int, int]] = {}
    for row in rows:
        if row.get("slot_type") == "kanji" and row.get("role") == "primary":
            kanji_pos[str(row["display"])] = (int(row["book"]), int(row["lesson_no"]))
    counts: dict[str, int] = defaultdict(int)
    for row in rows:
        note = str(row.get("note", ""))
        kind = ""
        ruby_required = "false"
        if note.startswith("needs_furigana:"):
            chars = note.split(":", 1)[1]
            pos = (int(row["book"]), int(row["lesson_no"]))
            forward: list[str] = []
            external: list[str] = []
            for ch in chars:
                later = kanji_pos.get(ch)
                if later is not None and later > pos:
                    forward.append(ch)
                else:
                    external.append(ch)
            if forward and external:
                kind = "mixed"
            elif forward:
                kind = "forward_ref"
            else:
                kind = "external_n2_n1"
            ruby_required = "true"
            counts[kind] += 1
        row["furigana_kind"] = kind
        row["ruby_required"] = ruby_required
    return dict(counts)


def _load_frozen_books(out_dir: Path) -> dict[int, dict[str, Any]]:
    frozen: dict[int, dict[str, Any]] = {}
    for path in sorted(out_dir.glob("*_frozen.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("schema") != FROZEN_BOOK_SCHEMA:
            raise ValueError(f"Unsupported frozen-book schema in {path}: {data.get('schema')!r}")
        book = int(data.get("book", 0))
        if not (1 <= book <= 21) or book in frozen:
            raise ValueError(f"Invalid or duplicate frozen book {book} in {path}")
        frozen[book] = data
    return frozen


def _mark_consumed_by(
    kanji_items: list[dict[str, Any]],
    vocab_items: list[dict[str, Any]],
    grammar_items: list[dict[str, Any]],
    frozen_books: dict[int, dict[str, Any]],
) -> None:
    """Backfill read-only ``consumed_by`` tags on KB records locked by a frozen book."""
    lookups = {
        "kanji": {k["kb_id"]: k for k in kanji_items},
        "vocab": {v["kb_id"]: v for v in vocab_items},
        "grammar": {g["kb_id"]: g for g in grammar_items},
    }
    for book, frozen in sorted(frozen_books.items()):
        tag = f"b{book}"
        for row in frozen.get("rows", []):
            slot_type = str(row.get("slot_type", ""))
            kb_id = str(row.get("kb_id", "")).strip()
            record = lookups.get(slot_type, {}).get(kb_id)
            if record is None:
                raise ValueError(f"Frozen book {book}: unknown {slot_type} kb_id {kb_id!r}")
            consumed = record.setdefault("consumed_by", [])
            if tag not in consumed:
                consumed.append(tag)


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

    # --- N3 GRAMMAR EXTENSION (Mimi + Shin Kanzen; dedupe key pattern/slot/meaning) ---
    extra_grammar = _load_n3_grammar_extra(kb_root)
    if extra_grammar:
        grammar_index: dict[tuple[str, str, str], dict[str, Any]] = {}
        for item in grammar_items:
            dk = grammar_dedupe_key(item["pattern"], "grammar", item.get("gloss_en", ""))
            grammar_index.setdefault(dk, item)
        for entry in extra_grammar:
            dk = grammar_dedupe_key(entry["pattern"], entry["slot"], entry["meaning_en"])
            refs = [f"{s['source_id']}:{s['ref']}" for s in entry["sources"]]
            origin_ids = sorted({s["source_id"] for s in entry["sources"]})
            existing_item = grammar_index.get(dk)
            if existing_item is not None:
                merged_refs = existing_item.setdefault("source_refs", [])
                for ref in refs:
                    if ref not in merged_refs:
                        merged_refs.append(ref)
                duplicates.append(
                    {
                        "kind": "grammar",
                        "kb_id": existing_item["kb_id"],
                        "key": existing_item["key"],
                        "sources": ";".join(refs),
                        "levels": str(existing_item["level"]),
                        "note": "merged_source_refs(pattern,slot,meaning)",
                    }
                )
                continue
            registry_key = (
                f"{normalize_grammar_key(entry['pattern'])}|{entry['slot']}|"
                f"{normalize_meaning_key(entry['meaning_en'])}"
            )
            new_kb_id = registry.assign("grammar", registry_key)
            record = {
                "kb_id": new_kb_id,
                "key": normalize_grammar_key(entry["pattern"]),
                "pattern": entry["pattern"],
                "romaji": entry["romaji"],
                "level": "N3",
                "gloss_en": entry["meaning_en"],
                "meaning_vi": entry["meaning_vi"],
                "vi_status": "draft",
                "formation": entry["formation"],
                "source_refs": refs,
                "sources": origin_ids,
                "slot": entry["slot"],
                "meaning_key": normalize_meaning_key(entry["meaning_en"]),
            }
            grammar_items.append(record)
            grammar_index[dk] = record

    # --- N3 GRAMMAR ENRICHMENT (legacy GRM ids: source cross-refs + Vietnamese gloss) ---
    enrich_entries = _load_n3_grammar_enrich(kb_root)
    if enrich_entries:
        grammar_by_id = {item["kb_id"]: item for item in grammar_items}
        for entry in enrich_entries:
            target = grammar_by_id.get(entry["kb_id"])
            if target is None:
                raise ValueError(
                    f"N3 grammar enrich references unknown kb_id {entry['kb_id']!r}"
                )
            if target.get("pattern") != entry["pattern"]:
                raise ValueError(
                    f"N3 grammar enrich pattern mismatch for {entry['kb_id']}: "
                    f"KB has {target.get('pattern')!r}, enrich says {entry['pattern']!r}"
                )
            refs = target.setdefault("source_refs", [])
            for sid, ref in entry["sources"]:
                full_ref = f"{sid}:{ref}"
                if full_ref not in refs:
                    refs.append(full_ref)
            target["meaning_vi"] = entry["meaning_vi"]
            target["vi_status"] = "draft"

    registry.save()

    legacy_report = _reconcile_legacy_book_kanji(kanji_by_char)

    # --- FROZEN BOOKS (e.g. b13 prototype): read-only kb_id backfill / consumed_by ---
    frozen_books = _load_frozen_books(out_dir)
    if frozen_books:
        _mark_consumed_by(kanji_items, vocab_items, grammar_items, frozen_books)
    frozen_rows = [
        row for book in sorted(frozen_books) for row in frozen_books[book].get("rows", [])
    ]

    # --- N5 DEMO ALLOCATION (Books 1-6, 48 lessons) ---
    allocation_rows = allocate_n5_demo(kanji_items, vocab_items, grammar_items)

    # --- N4 ALLOCATION (Books 7-12, 48 lessons) ---
    n4_allocation_rows = allocate_n4(kanji_items, vocab_items, grammar_items)

    # --- N3 ALLOCATION (Books 13-21, 72 lessons) ---
    n3_allocation_rows = allocate_n3(
        kanji_items,
        vocab_items,
        grammar_items,
        frozen_rows=frozen_rows or None,
    )

    # Furigana classification (REQ-05): forward_ref vs external_n2_n1 + ruby_required
    classify_furigana_rows(allocation_rows)
    classify_furigana_rows(n4_allocation_rows)
    classify_furigana_rows(n3_allocation_rows)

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
        ALLOCATION_FIELDNAMES,
        allocation_rows,
    )
    _write_csv(
        out_dir / "n4_allocation.csv",
        ALLOCATION_FIELDNAMES,
        n4_allocation_rows,
    )
    _write_csv(
        out_dir / "n3_allocation.csv",
        ALLOCATION_FIELDNAMES,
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
    frozen_rows: list[dict[str, Any]] | None = None,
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
    - Optional ``frozen_rows`` lock already-consumed slots (e.g. frozen Book 13
      prototype). Frozen rows are emitted verbatim (with ``consumed_by=bNN`` note),
      their kb_ids are excluded from the remaining pools, and the remaining items are
      allocated across the non-frozen N3 books so primary ``kb_id`` stays unique.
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

    def _make_row(
        book: int,
        lesson_no: int,
        slot_type: str,
        kb_id: str,
        display: str,
        reading: str,
        role: str,
        note: str,
    ) -> dict[str, Any]:
        return {
            "book": book,
            "lesson_no": lesson_no,
            "slot_type": slot_type,
            "kb_id": kb_id,
            "display": display,
            "reading": reading,
            "role": role,
            "note": note,
        }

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

    # --- frozen rows (read-only consumed slots, e.g. Book 13 prototype) ---
    frozen_by_slot: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    frozen_books: set[int] = set()
    frozen_kb_ids: set[str] = set()
    frozen_kanji_chars: set[str] = set()
    if frozen_rows:
        lookups = {
            "kanji": {k["kb_id"]: k for k in kanji_items},
            "vocab": {v["kb_id"]: v for v in vocab_items},
            "grammar": {g["kb_id"]: g for g in grammar_items},
        }
        frozen_primary_ids: set[str] = set()
        lesson_kanji: dict[tuple[int, int], int] = defaultdict(int)
        lesson_grammar: dict[tuple[int, int], int] = defaultdict(int)
        for raw in frozen_rows:
            try:
                book = int(raw["book"])
                lesson_no = int(raw["lesson_no"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Invalid frozen row coordinates: {raw!r}") from exc
            if not (13 <= book <= 21 and 1 <= lesson_no <= 8):
                raise ValueError(f"Frozen row out of N3 range: book={book} lesson={lesson_no}")
            slot_type = str(raw.get("slot_type", "")).strip()
            kb_id = str(raw.get("kb_id", "")).strip()
            if slot_type not in lookups or not kb_id or kb_id not in lookups[slot_type]:
                raise ValueError(f"Frozen row references unknown {slot_type!r} kb_id {kb_id!r}")
            role = str(raw.get("role") or "primary").strip() or "primary"
            row = _make_row(
                book,
                lesson_no,
                slot_type,
                kb_id,
                str(raw.get("display") or ""),
                str(raw.get("reading") or ""),
                role,
                str(raw.get("note") or ""),
            )
            if role == "primary":
                if kb_id in frozen_primary_ids:
                    raise ValueError(f"Duplicate primary kb_id in frozen rows: {kb_id}")
                frozen_primary_ids.add(kb_id)
                if slot_type == "kanji":
                    lesson_kanji[(book, lesson_no)] += 1
                elif slot_type == "grammar":
                    lesson_grammar[(book, lesson_no)] += 1
            frozen_kb_ids.add(kb_id)
            if slot_type == "kanji" and row["display"]:
                frozen_kanji_chars.add(row["display"])
            frozen_books.add(book)
            frozen_by_slot[(book, lesson_no)].append(row)
        for (book, lesson_no), count in sorted(lesson_kanji.items()):
            if count > kanji_ceiling:
                raise ValueError(
                    f"Frozen B{book:02d}-L{lesson_no}: {count} kanji exceeds ceiling ({kanji_ceiling})"
                )
        for (book, lesson_no), count in sorted(lesson_grammar.items()):
            if count > 4:
                raise ValueError(
                    f"Frozen B{book:02d}-L{lesson_no}: {count} grammar exceeds ceiling (4)"
                )

    free_books = [b for b in range(13, 22) if b not in frozen_books]
    all_slots = [(b, l_no) for b in free_books for l_no in range(1, 9)]
    balanced_slots = [(b, l_no) for l_no in range(1, 9) for b in free_books]
    # Legacy (no frozen rows) keeps the original book-major grammar order.
    grammar_slots = balanced_slots if frozen_rows else all_slots
    vocab_slots = balanced_slots if frozen_rows else all_slots

    kanji_pool = [
        k
        for k in n3_kanji
        if k["kb_id"] not in frozen_kb_ids and k["character"] not in frozen_kanji_chars
    ]
    grammar_pool = [g for g in n3_grammar if g["kb_id"] not in frozen_kb_ids]
    vocab_pool = [v for v in n3_vocab if v["kb_id"] not in frozen_kb_ids]

    kanji_slots: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    if kanji_pool and not balanced_slots:
        raise ValueError(
            f"N3 kanji allocation overflow: cannot place '{kanji_pool[0]['character']}' (capacity=0)"
        )
    for idx, k in enumerate(kanji_pool):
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
    if grammar_pool and not grammar_slots:
        raise ValueError(
            f"N3 grammar allocation overflow: cannot place '{grammar_pool[0]['pattern']}' (capacity=0)"
        )
    for idx, g in enumerate(grammar_pool):
        slot = grammar_slots[idx % len(grammar_slots)]
        placed = False
        if len(g_slots[slot]) < 4:
            g_slots[slot].append(g)
            placed = True
        else:
            for alt in grammar_slots:
                if len(g_slots[alt]) < 4:
                    g_slots[alt].append(g)
                    placed = True
                    break
        if not placed:
            raise ValueError(
                f"N3 grammar allocation overflow: cannot place '{g['pattern']}' "
                f"(capacity={len(grammar_slots) * 4})"
            )

    v_slots: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    if vocab_pool and not vocab_slots:
        raise ValueError(
            f"N3 vocab allocation overflow: cannot place '{vocab_pool[0]['word']}' (capacity=0)"
        )
    for idx, v in enumerate(vocab_pool):
        v_slots[vocab_slots[idx % len(vocab_slots)]].append(v)

    rows: list[dict[str, Any]] = []
    learned_kanji: set[str] = {
        k["character"] for k in kanji_items if k["level"] in ("N5", "N4")
    }
    for book in range(13, 22):
        for lesson_no in range(1, 9):
            slot = (book, lesson_no)
            if slot in frozen_by_slot:
                tag = f"consumed_by=b{book}"
                for frozen_row in frozen_by_slot[slot]:
                    row = dict(frozen_row)
                    if tag not in row["note"]:
                        row["note"] = f"{row['note']};{tag}" if row["note"] else tag
                    rows.append(row)
                    if row["slot_type"] == "kanji" and row["role"] == "primary" and row["display"]:
                        learned_kanji.add(row["display"])
                continue
            for k in kanji_slots[slot]:
                ch = k["character"]
                learned_kanji.add(ch)
                note_parts = [f"vi={k['vi_status']}"]
                if ch in legacy_b1_b12:
                    note_parts.append("legacy_b1_b12")
                rows.append(
                    _make_row(
                        book,
                        lesson_no,
                        "kanji",
                        k["kb_id"],
                        ch,
                        ",".join(k["onyomi"][:2] + k["kunyomi"][:2]),
                        "primary",
                        ";".join(note_parts),
                    )
                )
            for g in g_slots[slot]:
                rows.append(
                    _make_row(
                        book,
                        lesson_no,
                        "grammar",
                        g["kb_id"],
                        g["pattern"],
                        g["romaji"],
                        "primary",
                        "",
                    )
                )
            for v in v_slots[slot]:
                unlearned: list[str] = []
                prev_ch = ""
                for ch in v["word"]:
                    if (_is_kanji_char(ch) and ch not in learned_kanji) or (
                        ch == "々"
                        and prev_ch
                        and _is_kanji_char(prev_ch)
                        and prev_ch not in learned_kanji
                    ):
                        unlearned.append(ch)
                    prev_ch = ch
                note = f"needs_furigana:{''.join(dict.fromkeys(unlearned))}" if unlearned else ""
                rows.append(
                    _make_row(
                        book,
                        lesson_no,
                        "vocab",
                        v["kb_id"],
                        v["word"],
                        v["reading"],
                        "primary",
                        note,
                    )
                )
    primary_ids = [str(r["kb_id"]) for r in rows if r.get("role") == "primary"]
    if len(primary_ids) != len(set(primary_ids)):
        raise ValueError("N3 allocation has duplicate primary kb_id")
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
        n3_grammar_per_book: dict[int, int] = defaultdict(int)
        n3_furi_kinds: dict[str, int] = defaultdict(int)
        for r in n3_allocation_rows:
            n3_counts[r["slot_type"]] += 1
            if r["slot_type"] == "kanji":
                n3_per_book[int(r["book"])] += 1
            if r["slot_type"] == "grammar":
                n3_grammar_per_book[int(r["book"])] += 1
            if r["note"].startswith("needs_furigana:"):
                n3_needs_furi += 1
                n3_furi_kinds[str(r.get("furigana_kind") or "unclassified")] += 1
            if "legacy_b1_b12" in r["note"]:
                n3_legacy_overlap += 1
        per_book_str = dict(sorted(n3_per_book.items()))
        grammar_per_book_str = dict(sorted(n3_grammar_per_book.items()))
        n3_grammar_total = sum(1 for g in payload.get("grammar", []) if g.get("level") == "N3")
        lines.extend(
            [
                "## 6. N3 Allocation (Books 13–21, 72 lessons)",
                "",
                f"- Kanji allocated: **{n3_counts['kanji']}** (ceiling: 6/lesson for 43/book; per-book: `{per_book_str}`; legacy B1–B12 overlap flagged: {n3_legacy_overlap})",
                f"- Grammar allocated: **{n3_counts['grammar']}** (KB N3 grammar total: **{n3_grammar_total}**; ceiling 4/lesson; per-book: `{grammar_per_book_str}`)",
                f"- Vocab allocated: **{n3_counts['vocab']}** (`needs_furigana`: {n3_needs_furi})",
                (
                    f"- Furigana classification (`needs_furigana` {n3_needs_furi}): "
                    f"forward_ref={n3_furi_kinds.get('forward_ref', 0)}, "
                    f"external_n2_n1={n3_furi_kinds.get('external_n2_n1', 0)}, "
                    f"mixed={n3_furi_kinds.get('mixed', 0)} — `ruby_required=true` for all"
                ),
                "",
            ]
        )
    path.write_text("\n".join(lines), encoding="utf-8")


def _booklet_items_for_freeze(book_dir: Path, book_no: int = 13) -> dict[str, list[dict[str, Any]]]:
    """Extract kanji/vocab/grammar items from the frozen book's local builder."""
    src_dir = Path(__file__).resolve().parents[1] / "src"
    for entry in (str(src_dir), str(book_dir)):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    build_file = book_dir / f"build_booklet{book_no}.py"
    if not build_file.exists():
        raise ValueError(f"Missing book builder for freeze: {build_file}")
    spec = importlib.util.spec_from_file_location(f"_freeze_book{book_no}_builder", build_file)
    if spec is None or spec.loader is None:
        raise ValueError(f"Cannot load book builder: {build_file}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    build_fn = getattr(module, f"build_booklet{book_no}", None)
    if not callable(build_fn):
        raise TypeError(f"{build_file} has no build_booklet{book_no}()")
    book = build_fn()
    if int(getattr(book, "book_no", 0)) != book_no:
        raise ValueError(
            f"{build_file}: expected book_no={book_no}, got {getattr(book, 'book_no', None)!r}"
        )
    items: dict[str, list[dict[str, Any]]] = {"kanji": [], "vocab": [], "grammar": []}
    for lesson in book.lessons:
        lesson_no = int(lesson.lesson_no)
        for card in lesson.kanji_cards:
            items["kanji"].append({"lesson_no": lesson_no, "display": card.char})
        for vocab in lesson.vocab_items:
            plain = re.sub(r"\{[^}]*\}", "", vocab.word)
            items["vocab"].append({"lesson_no": lesson_no, "display": plain})
        for grammar in lesson.grammar_points:
            items["grammar"].append({"lesson_no": lesson_no, "display": grammar.pattern})
    return items


def freeze_book_from_booklets(out_dir: Path, book_dir: Path, book_no: int = 13) -> dict[str, Any]:
    """Freeze an existing N3 book allocation: verify vs booklets, backfill kb_ids, emit *_frozen.json."""
    out_dir = Path(out_dir)
    payload_path = out_dir / "kb_v1.json"
    alloc_path = out_dir / "n3_allocation.csv"
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    kb_index: dict[str, tuple[str, dict[str, Any]]] = {}
    for bucket in ("kanji", "vocab", "grammar"):
        for item in payload.get(bucket, []):
            kb_index[str(item.get("kb_id", ""))] = (bucket, item)
    with alloc_path.open("r", encoding="utf-8-sig", newline="") as f:
        all_rows = list(csv.DictReader(f))
    book_rows = [r for r in all_rows if int(r["book"]) == book_no]
    if not book_rows:
        raise ValueError(f"No allocation rows for book {book_no} in {alloc_path}")
    items = _booklet_items_for_freeze(book_dir, book_no)

    by_slot: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in book_rows:
        slot_type = row["slot_type"]
        kb_id = row["kb_id"]
        hit = kb_index.get(kb_id)
        if hit is None or hit[0] != slot_type:
            raise ValueError(f"Book {book_no} row references unknown {slot_type} kb_id {kb_id!r}")
        kb_item = hit[1]
        if kb_item.get("level") != "N3":
            raise ValueError(
                f"Book {book_no} row uses non-N3 {slot_type} kb_id {kb_id!r} "
                f"(level={kb_item.get('level')!r})"
            )
        if slot_type == "kanji":
            expected = kb_item.get("character")
        elif slot_type == "vocab":
            expected = kb_item.get("word")
        else:
            expected = kb_item.get("pattern")
        if expected and row.get("display") != expected:
            raise ValueError(
                f"Book {book_no} row {kb_id!r}: display {row.get('display')!r} != KB {expected!r}"
            )
        by_slot[slot_type].append(row)

    alloc_kanji = sorted((int(r["lesson_no"]), r["display"]) for r in by_slot["kanji"])
    book_kanji = sorted((i["lesson_no"], i["display"]) for i in items["kanji"])
    if alloc_kanji != book_kanji:
        raise ValueError(
            f"Book {book_no} kanji mismatch: allocation={len(alloc_kanji)} booklets={len(book_kanji)}"
        )

    alloc_vocab = sorted((int(r["lesson_no"]), r["display"]) for r in by_slot["vocab"])
    book_vocab = sorted((i["lesson_no"], i["display"]) for i in items["vocab"])
    if alloc_vocab != book_vocab:
        raise ValueError(
            f"Book {book_no} vocab mismatch: allocation={len(alloc_vocab)} booklets={len(book_vocab)}"
        )

    alloc_grammar = [(int(r["lesson_no"]), r) for r in by_slot["grammar"]]
    used: set[int] = set()
    for item in items["grammar"]:
        tokens = _grammar_core_tokens(item["display"])
        match_idx = None
        for idx, (lesson_no, row) in enumerate(alloc_grammar):
            if idx in used or lesson_no != item["lesson_no"]:
                continue
            if tokens & _grammar_core_tokens(row["display"]):
                match_idx = idx
                break
        if match_idx is None:
            raise ValueError(
                f"Book {book_no} grammar missing from allocation: lesson {item['lesson_no']} "
                f"{item['display']!r}"
            )
        used.add(match_idx)
    if len(used) != len(alloc_grammar):
        raise ValueError(
            f"Book {book_no} allocation has {len(alloc_grammar) - len(used)} grammar rows not in booklets"
        )

    fingerprint = {
        "book": book_no,
        "kanji": sorted((int(r["lesson_no"]), r["kb_id"], r["display"]) for r in by_slot["kanji"]),
        "vocab": sorted((int(r["lesson_no"]), r["kb_id"], r["display"]) for r in by_slot["vocab"]),
        "grammar": sorted((int(r["lesson_no"]), r["kb_id"], r["display"]) for r in by_slot["grammar"]),
    }
    content_sha = hashlib.sha256(
        json.dumps(fingerprint, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()

    frozen_rows = [
        {
            "book": int(r["book"]),
            "lesson_no": int(r["lesson_no"]),
            "slot_type": r["slot_type"],
            "kb_id": r["kb_id"],
            "display": r["display"],
            "reading": r.get("reading", ""),
            "role": r["role"],
            "note": r.get("note", ""),
            "consumed_by": f"b{book_no}",
        }
        for r in book_rows
    ]
    frozen = {
        "schema": FROZEN_BOOK_SCHEMA,
        "book": book_no,
        "frozen_at": datetime.now(timezone.utc).isoformat(),
        "source_booklets": str(book_dir),
        "content_sha256": content_sha,
        "counts": {slot: len(by_slot[slot]) for slot in ("kanji", "vocab", "grammar")},
        "rows": frozen_rows,
    }
    frozen_path = out_dir / f"b{book_no:02d}_frozen.json"
    tmp_path = frozen_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(frozen, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, frozen_path)
    return frozen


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
    parser.add_argument(
        "--freeze-b13",
        action="store_true",
        help="Freeze Book 13 allocation (reads existing out/kb_v1.json + n3_allocation.csv + booklets/b13) and exit",
    )
    parser.add_argument(
        "--b13-dir",
        type=Path,
        default=Path("booklets/b13"),
        help="Book 13 booklet builder directory used by --freeze-b13",
    )
    args = parser.parse_args(argv)

    if args.freeze_b13:
        frozen = freeze_book_from_booklets(args.out_dir, args.b13_dir, 13)
        print(
            f"[frozen b13 OK] counts={frozen['counts']} sha256={frozen['content_sha256'][:16]} "
            f"-> {args.out_dir / 'b13_frozen.json'}"
        )
        return 0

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
