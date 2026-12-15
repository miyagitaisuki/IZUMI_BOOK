# -*- coding: utf-8 -*-
import json
import subprocess
import sys
from pathlib import Path

from izumi_book.contracts import (
    export_lesson_contract,
    export_qbank_chapter_scope,
    export_studio_manifest,
    validate_lesson_contract,
)

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "examples" / "sample_lesson"
if str(SAMPLE_DIR) not in sys.path:
    sys.path.insert(0, str(SAMPLE_DIR))

from sample_lesson_data import LESSON_CONTRACT  # noqa: E402


def test_contracts_export_and_schema(tmp_path):
    validate_lesson_contract(LESSON_CONTRACT)
    c_path = export_lesson_contract(LESSON_CONTRACT, tmp_path / "lesson_contract.json")
    s_path = export_studio_manifest(LESSON_CONTRACT, tmp_path / "studio_manifest.json")
    q_path = export_qbank_chapter_scope(LESSON_CONTRACT, tmp_path / "qbank_chapter_scope.json")

    studio = json.loads(s_path.read_text(encoding="utf-8"))
    assert studio["audio_engine"] == "aivis"
    assert studio["studio_hosts"] == ["Izumi", "Hana", "Fumi"]

    qbank = json.loads(q_path.read_text(encoding="utf-8"))
    assert qbank["textbook_name"] == "IZUMI BOOK"
    assert qbank["course_code"] == "IZUMI_N5_B01"
    assert c_path.exists()


def test_cli_export_contract(tmp_path):
    import os

    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    res = subprocess.run(
        [
            sys.executable, "-m", "izumi_book", "export-contract",
            str(SAMPLE_DIR / "sample_lesson_data.py"),
            "--out-dir", str(tmp_path),
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert "studio_manifest.json" in res.stdout
