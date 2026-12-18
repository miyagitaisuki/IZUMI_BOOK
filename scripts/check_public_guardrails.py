# -*- coding: utf-8 -*-
"""Public Repo Guardrail Checker for IZUMI_BOOK (R2)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 5 * 1024 * 1024  # 5 MB


def _git_exe() -> str:
    """Resolve a git executable that Python's subprocess can actually spawn.

    On this Windows host, PATH may resolve `git` to an MSYS/WindowsApps binary
    that CreateProcess rejects with WinError 5; prefer the native Git for
    Windows install when present, then fall back to PATH lookup.
    """
    candidates = [
        os.environ.get("GIT_EXE"),
        r"C:\Program Files\Git\cmd\git.exe",
        shutil.which("git"),
    ]
    for cand in candidates:
        if cand and Path(cand).is_file():
            return cand
    raise SystemExit("[GUARDRAIL] no usable git executable found")

FORBIDDEN_PREFIXES = (
    "booklets/",
    "sources/",
    "dist/",
    "assets/",
    "archive/",
    "local_docs/",
)
FORBIDDEN_EXTS = {
    ".docx", ".pdf", ".mp3", ".wav", ".zip", ".7z", ".rar",
    ".crdownload", ".webp", ".psd", ".blend", ".db", ".sqlite",
}
FORBIDDEN_NAME_MARKERS = (
    "genki", "mimikara", "soumatome", "speed_master", "tanki_master",
    "try_n3", "giao_trinh_cuon", "booklet9_data", "booklet10_data",
    "booklet11_data", "booklet12_data",
)


def _iter_candidate_files() -> list[Path]:
    git_dir = ROOT / ".git"
    if git_dir.exists():
        res = subprocess.run(
            [_git_exe(), "-c", "core.quotepath=false", "ls-files", "-co", "--exclude-standard"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return [ROOT / line for line in res.stdout.splitlines() if line.strip()]
    files = []
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith((".git/", "__pycache__/", ".pytest_cache/")):
            continue
        if any(rel.startswith(pref) for pref in FORBIDDEN_PREFIXES):
            continue
        files.append(p)
    return files


def main() -> int:
    violations: list[str] = []
    files = _iter_candidate_files()
    for p in files:
        if not p.exists():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if any(rel.startswith(pref) for pref in FORBIDDEN_PREFIXES):
            violations.append(f"Forbidden directory tracked: {rel}")
        if p.suffix.lower() in FORBIDDEN_EXTS:
            violations.append(f"Forbidden binary/doc extension: {rel}")
        size = p.stat().st_size
        if size > MAX_BYTES:
            violations.append(f"File exceeds 5 MB ({size} bytes): {rel}")
        low = p.name.lower()
        for marker in FORBIDDEN_NAME_MARKERS:
            if marker in low:
                violations.append(f"Forbidden copyrighted/private marker '{marker}': {rel}")

    if violations:
        print(f"[GUARDRAIL FAIL] {len(violations)} violation(s):")
        for v in violations:
            print(" -", v)
        return 1
    print(f"[GUARDRAIL PASS] Checked {len(files)} public file(s), 0 violations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
