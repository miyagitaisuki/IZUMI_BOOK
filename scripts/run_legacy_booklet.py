# -*- coding: utf-8 -*-
"""Compatibility runner to test legacy booklet scripts (b01, b09-b12) against izumi_book."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from izumi_book.compat import run_legacy_script


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("script", help="Path to legacy build_B1.py / build_bookletX.py")
    parser.add_argument("--cwd", default=None, help="Working directory for the script")
    args = parser.parse_args()

    sp = Path(args.script).resolve()
    if args.cwd:
        os.chdir(args.cwd)
    run_legacy_script(sp, extra_sys_path=sp.parent)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
