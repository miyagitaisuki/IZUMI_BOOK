# -*- coding: utf-8 -*-
"""N3 (Booklets 13-21) 9-section specification stub — implementation scheduled for Wave 3."""
from __future__ import annotations

from enum import Enum


class N3LessonSection(str, Enum):
    CONTEXT_AND_DIALOGUE = "1 本文・かいわ"
    VOCAB_AND_COLLOCATIONS = "2 語彙・連語"
    GRAMMAR_AND_REGISTER = "3 文法・使い分け"
    CONTRAST_NOTES = "4 使い分け・表現ノート"
    PRACTICAL_DRILLS = "5 実践れんしゅう"
    KANJI_AND_READING_STRATEGY = "6 よみかき"
    INFO_SEARCH_AND_DISCUSSION = "7 まとめのれんしゅう"
    SOCIETY_AND_CULTURE = "8 ぶんか"
    SELF_EVALUATION = "9 じこひょうか"
