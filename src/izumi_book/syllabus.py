# -*- coding: utf-8 -*-
"""Syllabus validation helpers for the 21-booklet IZUMI BOOK curriculum."""
from __future__ import annotations

from typing import Dict, List, Set


def merge_cumulative_kanji(syllabus: Dict[int, dict], up_to_lesson: int) -> Set[str]:
    learned: Set[str] = set()
    for lesson_no, entry in syllabus.items():
        if lesson_no <= up_to_lesson:
            learned.update(entry.get("kanji", ""))
    return learned


def validate_kanji_uniqueness(kanji_sequence: List[str]) -> List[str]:
    seen: Set[str] = set()
    dups: List[str] = []
    for ch in kanji_sequence:
        if ch in seen:
            dups.append(ch)
        seen.add(ch)
    return dups
