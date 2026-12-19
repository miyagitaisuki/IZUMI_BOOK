import importlib.util
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_public_guardrails.py"


def _load_guardrails():
    spec = importlib.util.spec_from_file_location("check_public_guardrails", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_public_guardrails_pass():
    res = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stdout + res.stderr


def test_python_hygiene_allows_canonical_paths():
    mod = _load_guardrails()
    valid = [
        "src/izumi_book/builder.py",
        "src/izumi_book/renderer/render_ir.py",
        "tests/test_public_guardrails.py",
        "tests/conftest.py",
        "scripts/check_public_guardrails.py",
        "examples/sample_lesson/build_sample_lesson.py",
        "crates/izumi-book-core/src/design.rs",
    ]
    for path in valid:
        assert mod.check_python_hygiene(path) == [], f"Unexpected rejection: {path}"


def test_python_hygiene_blocks_stray_and_throwaway_scripts():
    mod = _load_guardrails()
    invalid = [
        "fix_b04.py",
        "debug.py",
        "docs/helper.py",
        "crates/izumi-book-core/inspect.py",
        "scripts/fix_layout_once.py",
        "scripts/tmp_check.py",
        "tests/quick_probe.py",
        "src/izumi_book/builder_bak.py",
        "src/izumi_book/tmp_experiment.py",
        "examples/sample_lesson/scratch_run.py",
    ]
    for path in invalid:
        issues = mod.check_python_hygiene(path)
        assert issues, f"Expected violation for throwaway/stray script: {path}"
