"""Canonical Lesson Contract v1 & Ecosystem Exporters (IZUMI_STUDIO_RUST/textts & demix/QBank)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema

from .config import ALLOWED_AUDIO_ENGINE, STUDIO_HOSTS

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "lesson_contract.v1.schema.json"
N3_ALLOWED_REGISTERS = ("【硬い表現】", "【話し言葉】", "【書き・話し両方】")


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_lesson_contract(contract: dict[str, Any]) -> None:
    schema = load_schema()
    jsonschema.validate(instance=contract, schema=schema)
    if contract.get("audio_manifest", {}).get("engine") != ALLOWED_AUDIO_ENGINE:
        raise ValueError(f"audio_manifest.engine must be '{ALLOWED_AUDIO_ENGINE}'")
    # N3 extension (optional): register labels are validated by the schema enum + if/then;
    # kb_refs must not reference the same (slot_type, kb_id) twice.
    level = contract.get("jlpt_level")
    for index, point in enumerate(contract.get("grammar_points", [])):
        register = point.get("register")
        if register is not None and register not in N3_ALLOWED_REGISTERS:
            raise ValueError(
                f"grammar_points[{index}].register must be one of {', '.join(N3_ALLOWED_REGISTERS)}"
            )
        if level == "N3" and register is None:
            raise ValueError(f"grammar_points[{index}].register is required for N3 lessons")
    seen_refs: set[tuple[str, str]] = set()
    for index, ref in enumerate(contract.get("kb_refs") or []):
        key = (str(ref.get("slot_type", "")), str(ref.get("kb_id", "")))
        if key in seen_refs:
            raise ValueError(f"kb_refs[{index}]: duplicate kb_ref {key[0]}:{key[1]}")
        seen_refs.add(key)


def export_lesson_contract(contract: dict[str, Any], out_path: str | Path) -> Path:
    validate_lesson_contract(contract)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def export_studio_manifest(contract: dict[str, Any], out_path: str | Path) -> Path:
    """Export manifest for IZUMI_STUDIO_RUST & textts (AivisSpeech + IMEJI/Remotion)."""
    validate_lesson_contract(contract)
    manifest = {
        "schema_version": contract["schema_version"],
        "consumer": "IZUMI_STUDIO_RUST",
        "brand": contract["brand"],
        "booklet_no": contract["booklet_no"],
        "lesson_no": contract["lesson_no"],
        "jlpt_level": contract["jlpt_level"],
        "title_jp": contract["title_jp"],
        "title_vn": contract["title_vn"],
        "audio_engine": ALLOWED_AUDIO_ENGINE,
        "studio_hosts": list(STUDIO_HOSTS),
        "art_direction": "Lemo-Opuscar",
        # Optional in the contract since 2026-12, still always present for the consumer.
        "tracks": [{**t, "title": t.get("title", "")} for t in contract["audio_manifest"]["tracks"]],
        "illustration_cues": [{**c, "ratio": c.get("ratio", "")} for c in contract["illustration_cues"]],
        "dialogues": contract["dialogues"],
    }
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def export_qbank_chapter_scope(contract: dict[str, Any], out_path: str | Path) -> Path:
    """Export chapter scope & quiz seeds for demix / QBank."""
    validate_lesson_contract(contract)
    scope = {
        "schema_version": contract["schema_version"],
        "consumer": "demix_qbank",
        "textbook_name": contract["brand"],
        "course_code": f"IZUMI_{contract['jlpt_level']}_B{contract['booklet_no']:02d}",
        "booklet_no": contract["booklet_no"],
        "lesson_no": contract["lesson_no"],
        "jlpt_level": contract["jlpt_level"],
        "can_do_goals": contract["can_do_goals"],
        "vocab_items": contract["qbank_scope"]["vocab_items"],
        "grammar_points": contract["qbank_scope"]["grammar_points"],
        "kanji_list": contract["qbank_scope"]["kanji_list"],
        "audio_engine": ALLOWED_AUDIO_ENGINE,
    }
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(scope, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out
