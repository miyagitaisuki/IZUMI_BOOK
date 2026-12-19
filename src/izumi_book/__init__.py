"""IZUMI BOOK — Unified Textbook Engine, QC Auditor & Ecosystem Contracts."""

from .config import (
    ALLOW_CHIBI_ILLUSTRATIONS,
    ILLUSTRATION_STYLE,
    IMEJI_UNIVERSITY_NAME,
    MAIN_CHARACTERS,
    STUDIO_HOSTS,
    BookConfig,
    CharacterProfile,
    get_main_character,
    is_main_character,
    load_config,
)
from .postprocess import ensure_all_tables_cant_split, patch_font_table, save_docx
from .qc import AuditReport, audit_docx

__version__ = "0.1.0"

__all__ = [
    "ALLOW_CHIBI_ILLUSTRATIONS",
    "ILLUSTRATION_STYLE",
    "IMEJI_UNIVERSITY_NAME",
    "MAIN_CHARACTERS",
    "STUDIO_HOSTS",
    "AuditReport",
    "BookConfig",
    "CharacterProfile",
    "__version__",
    "audit_docx",
    "ensure_all_tables_cant_split",
    "get_main_character",
    "is_main_character",
    "load_config",
    "patch_font_table",
    "save_docx",
]
