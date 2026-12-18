# -*- coding: utf-8 -*-
import copy
import json
import re
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest
import yaml

from izumi_book.contracts import (
    export_lesson_contract,
    export_qbank_chapter_scope,
    export_studio_manifest,
    load_schema,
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


# --- v1 extension: every new field is optional ------------------------------------------------------

V1_ROOT_REQUIRED = {
    "schema_version", "brand", "booklet_no", "lesson_no", "jlpt_level", "title_jp", "title_vn", "can_do_goals",
    "characters", "dialogues", "vocabulary", "grammar_points", "kanji", "reading", "exercises", "audio_manifest",
    "illustration_cues", "qbank_scope",
}
STUDIO_KEYS = {
    "schema_version", "consumer", "brand", "booklet_no", "lesson_no", "jlpt_level", "title_jp", "title_vn",
    "audio_engine", "studio_hosts", "art_direction", "tracks", "illustration_cues", "dialogues",
}
QBANK_KEYS = {
    "schema_version", "consumer", "textbook_name", "course_code", "booklet_no", "lesson_no", "jlpt_level",
    "can_do_goals", "vocab_items", "grammar_points", "kanji_list", "audio_engine",
}


def _extended():
    """The public sample with every new field filled in (original text)."""
    c = copy.deepcopy(LESSON_CONTRACT)
    c["stable_id"] = "B01_L01"
    c["can_do_structured"] = [{
        "skill_type": "interaction", "condition": "khi đối phương nói chậm", "topic_setting": "buổi đầu ở trường",
        "object": "câu hỏi về tên", "action": "hỏi và trả lời",
    }]
    c["dialogues"][0]["stable_id"] = "B01_L01_DLG01"
    c["vocabulary"][0]["stable_id"] = "B01_L01_VOC01"
    c["grammar_points"][0].update(
        stable_id="B01_L01_GRM01",
        notes=[[{"text": "※ ", "tone": "alert"}, {"text": "は đọc là わ."}], "Ghi chú thường."],
    )
    c["kanji"][0]["stable_id"] = "KANJI_U65E5"
    c["kanji_intro"] = "Năm chữ dùng để viết tên và trường."
    c["kanji_words"] = [["日本{にほん}", "にほん", "Nhật Bản"]]
    c["expression_notes"] = [[{"text": "Chú giải phụ.", "tone": "muted"}]]
    c["reading"].update(
        stable_id="B01_L01_RDG01", title="わたし",
        question_items=[{"question": q, "answer": "ベトナム", "answer_lines": 1} for q in c["reading"]["questions"]],
    )
    c["exercises"][0].update(
        stable_id="B01_L01_EX01", section=5, code="A", group="Mẫu N は N です", example="ミン → ミンです。",
        passage={"title": "メモ", "text_ruby": "ミンです。"}, table={"header": ["Tên", "Nước"], "rows": [["ミン", ""]]},
        table_position="before_items", illustration="1-01", open_answer=False,
        items=[{
            "stable_id": "B01_L01_EX01_Q01", "question": "ゆい", "answer": "ゆいです。",
            "explanation": "Thay tên vào mẫu.", "audio_ref": "1-01", "answer_lines": 1,
        }],
    )
    c["writing"] = {"stable_id": "B01_L01_WRT01", "prompt": "Viết ba câu về lớp của bạn.", "lines": 3}
    c["illustration_cues"][1].update(
        stable_id="B01_L01_ILL02", alt_text="Hai người cúi chào nhau.", placement="culture")
    c["culture_note"] = {"stable_id": "B01_L01_CUL01", "title": "おじぎ", "blocks": [
        {"type": "paragraph", "text": "Người Nhật cúi chào khi gặp nhau."},
        {"type": "table", "table": {"header": ["Góc", "Khi nào"], "rows": [["15°", "gặp người quen"]]}},
        {"type": "illustration", "code": "1-03"},
    ]}
    return c


def test_extended_contract_is_valid_and_v1_requirements_did_not_grow(tmp_path):
    c = _extended()
    validate_lesson_contract(c)
    assert set(load_schema()["required"]) == V1_ROOT_REQUIRED
    for contract, name in ((LESSON_CONTRACT, "old"), (c, "new")):
        studio = json.loads(export_studio_manifest(contract, tmp_path / name / "s.json").read_text(encoding="utf-8"))
        qbank = json.loads(export_qbank_chapter_scope(contract, tmp_path / name / "q.json").read_text(encoding="utf-8"))
        assert set(studio) == STUDIO_KEYS
        assert set(qbank) == QBANK_KEYS


def test_counts_and_unfillable_fields_are_relaxed():
    c = copy.deepcopy(LESSON_CONTRACT)
    c["can_do_goals"] = c["can_do_goals"][:3]
    c["kanji"] = []
    del c["illustration_cues"][0]["ratio"]
    del c["characters"][0]["studio_host_bridge"]
    del c["audio_manifest"]["tracks"][1]["title"]
    validate_lesson_contract(c)
    c["can_do_goals"] = LESSON_CONTRACT["can_do_goals"] + ["Có thể viết tên mình bằng カタカナ."]
    validate_lesson_contract(c)
    c["can_do_goals"] = []
    with pytest.raises(jsonschema.ValidationError):
        validate_lesson_contract(c)


@pytest.mark.parametrize("blocks", [
    [{"type": "paragraph", "text": "Chỉ có đoạn văn."}],
    [{"type": "table", "table": {"rows": [["a", "b"], ["c", "d"]]}}],
    [{"type": "paragraph", "text": [{"text": "Quan trọng", "tone": "alert"}]}, {"type": "illustration", "code": "1-03"}],
])
def test_culture_note_takes_paragraphs_tables_and_pictures(blocks):
    c = copy.deepcopy(LESSON_CONTRACT)
    c["culture_note"] = {"blocks": blocks}
    validate_lesson_contract(c)


@pytest.mark.parametrize("note", [
    [{"text": "x", "color": "C8102E"}],
    [{"text": "x", "tone": "#C8102E"}],
    [{"text": "x", "tone": "red"}],
    [{"text": "<w:r><w:t>x</w:t></w:r>"}],
    "<w:b/>x",
])
def test_notes_reject_colours_and_word_xml(note):
    c = copy.deepcopy(LESSON_CONTRACT)
    c["expression_notes"] = [note]
    with pytest.raises(jsonschema.ValidationError):
        validate_lesson_contract(c)


@pytest.mark.parametrize("bad", ["", "B01", "b01_l01", "B01-L01", "B01_L01_", "B01 L01"])
def test_stable_id_format(bad):
    c = copy.deepcopy(LESSON_CONTRACT)
    c["vocabulary"][0]["stable_id"] = bad
    with pytest.raises(jsonschema.ValidationError):
        validate_lesson_contract(c)


def test_print_spec_sample_repeats_nothing_the_engine_owns():
    text = (Path(__file__).resolve().parents[1] / "docs" / "WORKFLOW_AND_QC.md").read_text(encoding="utf-8")
    publication, print_spec = (yaml.safe_load(m) for m in re.findall(r"```yaml\n(.*?)```", text, re.DOTALL))
    assert set(print_spec) == {"bleed_mm", "crop_marks", "binding", "color_mode", "page_count_multiple"}
    assert not set(print_spec) & set(publication)
    assert publication["targets"]["docx_student"]["show_answers"] is False
