# -*- coding: utf-8 -*-
"""Configuration and branding defaults for IZUMI BOOK."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import yaml

ALLOWED_AUDIO_ENGINE = "aivis"


@dataclass
class BookConfig:
    brand_name: str = "IZUMI BOOK"
    series_subtitle: str = "Giáo trình Tiếng Nhật Hiện đại"
    book_title: str = "IZUMI BOOK · Giáo trình Tiếng Nhật Hiện đại"
    font_jp: str = "UD Digi Kyokasho NP"
    font_vn: str = "Times New Roman"
    audio_engine: str = ALLOWED_AUDIO_ENGINE
    external_assets_dir: Optional[str] = None

    def __post_init__(self) -> None:
        if self.audio_engine != ALLOWED_AUDIO_ENGINE:
            raise ValueError(
                f"Invalid audio_engine={self.audio_engine!r}. Only '{ALLOWED_AUDIO_ENGINE}' (AivisSpeech) is allowed."
            )
        if self.external_assets_dir is None:
            self.external_assets_dir = os.environ.get("IZUMI_BOOK_EXTERNAL_ASSETS")


def load_config(path: Optional[Path] = None) -> BookConfig:
    if path is None or not path.exists():
        return BookConfig()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return BookConfig(**{k: v for k, v in data.items() if hasattr(BookConfig, k)})
