"""Configuration, branding defaults, and canonical IMEJI University cast for IZUMI BOOK."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

from .design import FONT_JP, FONT_VN

ALLOWED_AUDIO_ENGINE = "aivis"
IMEJI_UNIVERSITY_NAME = "Đại học IMEJI"
ILLUSTRATION_STYLE = "realistic"
ALLOW_CHIBI_ILLUSTRATIONS = False
SUPPORTING_CHARACTER_POLICY = (
    "Nhân vật phụ không có ảnh chân dung, không có LoRA và không liệt kê trên trang mở đầu Nhân vật; "
    "vẫn xuất hiện linh hoạt trong hội thoại, bài đọc và bài tập để tránh lặp nhân vật."
)


@dataclass(frozen=True)
class CharacterProfile:
    """Canonical profile for a main character in IZUMI BOOK."""

    id: str
    key: str
    display_name_vn: str
    name_jp: str
    speaker_jp: str
    role_vn: str
    specialty_vn: str
    personality_vn: str
    aivis_voice: str
    studio_host: str
    institution: str = IMEJI_UNIVERSITY_NAME
    has_lora: bool = True
    in_front_matter: bool = True


MAIN_CHARACTERS: tuple[CharacterProfile, ...] = (
    CharacterProfile(
        id="NV-01",
        key="izumi",
        display_name_vn="Izumi",
        name_jp="いずみ先生",
        speaker_jp="いずみ",
        role_vn="Giáo viên Đại học IMEJI",
        specialty_vn="Chuyên dạy ngữ pháp",
        personality_vn="Điềm đạm, kỹ lưỡng, chu đáo",
        aivis_voice="まい",
        studio_host="Izumi",
    ),
    CharacterProfile(
        id="NV-02",
        key="hana",
        display_name_vn="Hana",
        name_jp="はな",
        speaker_jp="はな",
        role_vn="Sinh viên năm 1 (mới vào trường Đại học IMEJI)",
        specialty_vn="Sinh viên năm nhất",
        personality_vn="Hiền hậu, dễ thương, hay tò mò",
        aivis_voice="花音",
        studio_host="Hana",
    ),
    CharacterProfile(
        id="NV-03",
        key="fumi",
        display_name_vn="Fumi",
        name_jp="ふみ",
        speaker_jp="ふみ",
        role_vn="Sinh viên năm 3 (đàn anh của Hana tại Đại học IMEJI)",
        specialty_vn="Sinh viên năm ba",
        personality_vn="Trầm tính, chu đáo, ấm áp",
        aivis_voice="fumifumi",
        studio_host="Fumi",
    ),
    CharacterProfile(
        id="NV-04",
        key="nagi",
        display_name_vn="Nagi",
        name_jp="なぎ先生",
        speaker_jp="なぎ",
        role_vn="Giảng viên thực tập Đại học IMEJI",
        specialty_vn="Chuyên dạy giao tiếp tiếng Nhật",
        personality_vn="Lạc quan, yêu đời",
        aivis_voice="Nagi",
        studio_host="Nagi",
    ),
)

STUDIO_HOSTS: tuple[str, ...] = tuple(c.studio_host for c in MAIN_CHARACTERS)


def get_main_character(identifier: str) -> CharacterProfile | None:
    """Resolve a main character by id, key, VN/JP name, speaker tag, or AivisSpeech voice."""
    needle = identifier.strip().casefold()
    if not needle:
        return None
    for character in MAIN_CHARACTERS:
        candidates = (
            character.id,
            character.key,
            character.display_name_vn,
            character.name_jp,
            character.speaker_jp,
            character.aivis_voice,
            character.studio_host,
        )
        if any(c.casefold() == needle for c in candidates):
            return character
    return None


def is_main_character(identifier: str) -> bool:
    """Return True iff identifier matches one of the 4 canonical IMEJI University main characters."""
    return get_main_character(identifier) is not None


@dataclass
class BookConfig:
    brand_name: str = "IZUMI BOOK"
    series_subtitle: str = "Giáo trình Tiếng Nhật Hiện đại"
    book_title: str = "IZUMI BOOK · Giáo trình Tiếng Nhật Hiện đại"
    font_jp: str = FONT_JP
    font_vn: str = FONT_VN
    audio_engine: str = ALLOWED_AUDIO_ENGINE
    illustration_style: str = ILLUSTRATION_STYLE
    allow_chibi_illustrations: bool = ALLOW_CHIBI_ILLUSTRATIONS
    external_assets_dir: str | None = None

    def __post_init__(self) -> None:
        if self.audio_engine != ALLOWED_AUDIO_ENGINE:
            raise ValueError(
                f"Invalid audio_engine={self.audio_engine!r}. Only '{ALLOWED_AUDIO_ENGINE}' (AivisSpeech) is allowed."
            )
        if self.illustration_style != ILLUSTRATION_STYLE or self.allow_chibi_illustrations:
            raise ValueError(
                "IZUMI BOOK illustrations must use realistic adult-proportion style "
                "(illustration_style='realistic', allow_chibi_illustrations=False)."
            )
        if self.external_assets_dir is None:
            self.external_assets_dir = os.environ.get("IZUMI_BOOK_EXTERNAL_ASSETS")


def load_config(path: Path | None = None) -> BookConfig:
    if path is None or not path.exists():
        return BookConfig()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return BookConfig(**{k: v for k, v in data.items() if hasattr(BookConfig, k)})
