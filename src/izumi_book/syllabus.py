"""Syllabus validation helpers for the 21-booklet IZUMI BOOK curriculum."""
from __future__ import annotations


def merge_cumulative_kanji(syllabus: dict[int, dict], up_to_lesson: int) -> set[str]:
    learned: set[str] = set()
    for lesson_no, entry in syllabus.items():
        if lesson_no <= up_to_lesson:
            learned.update(entry.get("kanji", ""))
    return learned


def validate_kanji_uniqueness(kanji_sequence: list[str]) -> list[str]:
    seen: set[str] = set()
    dups: list[str] = []
    for ch in kanji_sequence:
        if ch in seen:
            dups.append(ch)
        seen.add(ch)
    return dups
