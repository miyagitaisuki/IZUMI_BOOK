"""IZUMI BOOK — Unified Textbook Engine, QC Auditor & Ecosystem Contracts."""

from .config import BookConfig, load_config
from .postprocess import ensure_all_tables_cant_split, patch_font_table, save_docx
from .qc import AuditReport, audit_docx

__version__ = "0.1.0"

__all__ = [
    "AuditReport",
    "BookConfig",
    "__version__",
    "audit_docx",
    "ensure_all_tables_cant_split",
    "load_config",
    "patch_font_table",
    "save_docx",
]
