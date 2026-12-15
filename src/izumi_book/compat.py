# -*- coding: utf-8 -*-
"""Compatibility layer for running legacy booklet scripts against izumi_book."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path
from typing import Optional

from . import builder, kanji


def install_legacy_aliases() -> None:
    sys.modules["gt_builder"] = builder
    sys.modules["gt_kanji"] = kanji


def run_legacy_script(script_path: str | Path, extra_sys_path: Optional[str | Path] = None) -> None:
    install_legacy_aliases()
    sp = Path(script_path).resolve()
    parent = str(sp.parent)
    if parent not in sys.path:
        sys.path.insert(0, parent)
    if extra_sys_path:
        ep = str(Path(extra_sys_path).resolve())
        if ep not in sys.path:
            sys.path.insert(0, ep)
    runpy.run_path(str(sp), run_name="__main__")
