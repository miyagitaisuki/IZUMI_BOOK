"""Public Repo Guardrail & Anti-Throwaway-Script Checker for IZUMI_BOOK (R05 / R08)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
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

# Anti-throwaway Python hygiene (R08):
# 1. Every .py file must live inside one of these canonical directories (blocks root-level & stray .py).
ALLOWED_PY_PREFIXES = (
    "src/izumi_book/",
    "tests/",
    "scripts/",
    "examples/sample_lesson/",
)

# 2. Permanent tools in scripts/ must be explicitly registered here so AI cannot leave one-off scripts behind.
ALLOWED_SCRIPTS = frozenset({
    "scripts/build_kb.py",
    "scripts/check_public_guardrails.py",
    "scripts/codify_docx.py",
    "scripts/render_check.py",
    "scripts/run_legacy_booklet.py",
    "scripts/validate_curriculum_map.py",
    "scripts/validate_source_map.py",
})

# 3. Any .py file in tests/ must follow pytest naming conventions.
ALLOWED_TEST_SPECIAL_NAMES = frozenset({"conftest.py", "__init__.py"})

# 4. Block obvious throwaway/scratch Python filenames anywhere in the repo.
THROWAWAY_PY_STEM_RE = re.compile(
    r"^(?:"
    r"(?:tmp|temp|scratch|debug|adhoc|ad_hoc|oneoff|one_off|quick|hotfix|hack|patch|experiment|sandbox)_.*"
    r"|(?:tmp|temp|scratch|debug|sandbox|playground|wip|untitled|test\d+)"
    r"|.*_(?:tmp|temp|scratch|debug|bak|backup|old|copy|wip|oneoff|one_off)"
    r")$",
    re.IGNORECASE,
)


def check_python_hygiene(rel: str) -> list[str]:
    """Validate that a tracked/untracked .py path is not a stray or throwaway AI script."""
    if not rel.lower().endswith(".py"):
        return []

    issues: list[str] = []
    name = Path(rel).name
    stem = Path(rel).stem

    if not any(rel.startswith(pref) for pref in ALLOWED_PY_PREFIXES):
        issues.append(
            f"Stray Python file outside allowed directories: {rel} "
            "(place scratch scripts in tmp/ or scratch/)"
        )
    elif rel.startswith("scripts/") and rel not in ALLOWED_SCRIPTS:
        issues.append(
            f"Unregistered script in scripts/: {rel} "
            "(throwaway scripts belong in tmp/ or scratch/; register permanent tools in ALLOWED_SCRIPTS)"
        )
    elif rel.startswith("tests/") and not name.startswith("test_") and name not in ALLOWED_TEST_SPECIAL_NAMES:
        issues.append(
            f"Non-test Python file in tests/: {rel} "
            "(must be test_*.py, conftest.py, or __init__.py)"
        )

    if THROWAWAY_PY_STEM_RE.match(stem):
        issues.append(f"Throwaway Python filename pattern detected: {rel}")

    return issues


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
        violations.extend(check_python_hygiene(rel))

    if violations:
        print(f"[GUARDRAIL FAIL] {len(violations)} violation(s):")
        for v in violations:
            print(" -", v)
        return 1
    print(f"[GUARDRAIL PASS] Checked {len(files)} public file(s), 0 violations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
