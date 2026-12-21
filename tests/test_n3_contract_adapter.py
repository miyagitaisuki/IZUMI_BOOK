"""ISS-B13-006: kb_refs on N3LessonData + b13 -> lesson_contract v1 adapter parity.

* adapter exports a schema-valid N3 contract (kb_refs, register, n3 payload);
* malformed kb_refs are rejected by the builder validator;
* the exported contract really flows through the Rust core: bake -> compile-ir
  (nine N3 sections + register labels) -> publish -> qc (0 errors / 0 warnings).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from izumi_book.contracts import validate_lesson_contract
from izumi_book.n3_builder import (
    N3_ALLOWED_REGISTERS,
    N3BookData,
    N3ContrastRow,
    N3GrammarPoint,
    N3KanjiCard,
    N3LessonData,
    N3VocabItem,
    validate_n3_book,
    validate_n3_lesson,
)
from izumi_book.n3_contract_adapter import book_to_contracts, lesson_to_contract

REG_FORMAL = N3_ALLOWED_REGISTERS[0]
REG_BOTH = N3_ALLOWED_REGISTERS[2]
N3_SAMPLE_PUBLICATION = ROOT / "tests" / "fixtures" / "n3_sample" / "book_publication.yaml"
N3_TITLES = [
    "Văn bản ngữ cảnh & hội thoại",
    "Từ vựng, collocation & từ tượng thanh/tượng hình",
    "Ngữ pháp & nhãn văn phong",
    "Bảng đối chiếu cấu trúc dễ nhầm",
    "Bài tập thực hành (★ & ngữ pháp đoạn văn)",
    "Kanji, từ đồng âm & chiến thuật đọc hiểu",
    "Quét thông tin & thảo luận",
    "Văn hóa công sở & xã hội hiện đại",
    "Tự đánh giá 4 cột khớp Can-do",
]
LEARNED_BEFORE = "来週大学暗始走直前次文入選最何忘切持料資"
KB_REFS = [
    {"slot_type": "kanji", "kb_id": "KNJ-0326"},
    {"slot_type": "vocab", "kb_id": "VOC-01789"},
    {"slot_type": "grammar", "kb_id": "GRM-0002"},
]


def _sample_lesson(book_no: int = 13, lesson_no: int = 1) -> N3LessonData:
    return N3LessonData(
        book_no=book_no,
        lesson_no=lesson_no,
        title_jp="会議{かいぎ}の準備{じゅんび}をしよう",
        title_vn="Chuẩn bị cuộc họp",
        goals=[
            "Hiểu thông báo ngắn về cuộc họp",
            "Dùng đúng từ vựng và collocation",
            "Dùng đúng hai mẫu ngữ pháp có nhãn văn phong",
            "Trao đổi trước cuộc họp",
        ],
        context_text=["来週{らいしゅう}、大学{だいがく}で大切{たいせつ}な会議{かいぎ}があります。"],
        dialogue_lines=[
            ("いずみ先生", "準備{じゅんび}はいいですか。"),
            ("はな", "はい、できています。"),
            ("ふみ", "資料{しりょう}を持{も}ちました。"),
            ("なぎ先生", "では、始{はじ}めましょう。"),
        ],
        audio_code="13-01",
        vocab_items=[
            N3VocabItem("Danh từ", "会議{かいぎ}", "cuộc họp", "会議{かいぎ}をする"),
            N3VocabItem("Danh từ", "準備{じゅんび}", "sự chuẩn bị", "準備{じゅんび}をする"),
        ],
        onomatopoeia=[("しっかり", "chắc chắn")],
        grammar_points=[
            N3GrammarPoint(
                "〜うちに",
                "trong lúc còn chưa đổi",
                REG_BOTH,
                [("暗{くら}くならないうちに始{はじ}める。", "Bắt đầu khi trời còn chưa tối.")],
                note="Dùng với trạng thái sắp thay đổi.",
            ),
            N3GrammarPoint(
                "〜ものではない",
                "không nên...",
                REG_FORMAL,
                [("ここで走{はし}るものではない。", "Không nên chạy ở đây.")],
            ),
        ],
        contrast_rows=[
            N3ContrastRow(
                "〜うちに / 〜あいだに",
                "暗{くら}くならないうちに始{はじ}める。",
                "暗{くら}くなってから始{はじ}める。",
                "〜うちに nhấn mạnh tranh thủ trước khi trạng thái đổi.",
            )
        ],
        star_drills=["＿　＿　★　＿　。\n　　① 暗{くら}く　② ならない　③ うちに　④ 始{はじ}める"],
        passage_drills=[
            (
                "次{つぎ}の文{ぶん}の（ 1 ）〜（ 2 ）に入{はい}る最{もっと}もよいものを選{えら}びなさい。\n"
                "会議{かいぎ}は来週{らいしゅう}（ 1 ）、資料{しりょう}を準備{じゅんび}する（ 2 ）。\n"
                "（ 1 ）1. までに　2. うちに\n（ 2 ）1. ものだ　2. ものではない"
            )
        ],
        kanji_cards=[
            N3KanjiCard(
                "議",
                ["ギ"],
                [],
                "NGHỊ (bàn bạc)",
                [("会議{かいぎ}", "かいぎ", "cuộc họp"), ("議論{ぎろん}", "ぎろん", "thảo luận")],
            )
        ],
        homophones=[
            ("会議{かいぎ}", "かいぎ", "Cuộc họp"),
            ("懐疑{かいぎ}", "かいぎ", "Sự hoài nghi"),
            ("対象{たいしょう}", "たいしょう", "Đối tượng"),
            ("対称{たいしょう}", "たいしょう", "Sự đối xứng"),
        ],
        reading_strategy=["Chú ý các mốc thời gian để xác định hạn hành động."],
        info_search_prompt="Tìm thời hạn và việc cần làm trong thông báo.",
        discussion_prompts=["準備{じゅんび}を忘{わす}れないために何{なに}をしますか。"],
        culture_title="Văn hóa chuẩn bị cuộc họp",
        culture_paragraphs=["Chuẩn bị tài liệu trước cuộc họp giúp tiết kiệm thời gian."],
        culture_pic_code="H-13.1",
        culture_pic_desc="Minh họa cuộc họp ở phòng học đại học.",
        star_answers=[("③", "暗{くら}くならないうちに始{はじ}める。")],
        passage_answers=[["までに", "ものだ"]],
        passage_answer_positions=[[1, 1]],
        kb_refs=[dict(ref) for ref in KB_REFS],
    )


def _sample_book() -> N3BookData:
    return N3BookData(
        book_no=13,
        title="日本語 N3 — Cuốn 13",
        lessons=[_sample_lesson()],
        learned_kanji_before=LEARNED_BEFORE,
    )


def test_kb_refs_pass_builder_gate_and_exported_contract_validates() -> None:
    book = _sample_book()
    assert validate_n3_book(book) == []
    contracts = book_to_contracts(book)
    assert len(contracts) == 1
    contract = contracts[0]
    validate_lesson_contract(contract)
    assert contract["jlpt_level"] == "N3"
    assert contract["kb_refs"] == KB_REFS
    assert [gp["register"] for gp in contract["grammar_points"]] == [REG_BOTH, REG_FORMAL]
    assert contract["n3"]["star_drills"] and contract["n3"]["passage_drills"]
    assert len(contract["n3"]["homophones"]) == 4
    assert contract["culture_note"]["blocks"][-1] == {"type": "illustration", "code": "H-13.1"}
    assert [c["name"] for c in contract["characters"]] == ["いずみ先生", "はな", "ふみ", "なぎ先生"]
    voice_profiles = {c["name"]: c["voice_profile"] for c in contract["characters"]}
    assert voice_profiles["ふみ"].startswith("Nam, ")
    assert voice_profiles["なぎ先生"].startswith("Nữ, ")
    assert contract["qbank_scope"]["kanji_list"] == ["議"]


def test_kb_refs_validation_rejects_malformed_refs() -> None:
    lesson = _sample_lesson()
    lesson.kb_refs = [
        {"slot_type": "kanji", "kb_id": "VOC-01789"},
        {"slot_type": "vocab", "kb_id": "not-an-id"},
        {"slot_type": "vocab", "kb_id": "VOC-01789"},
        {"slot_type": "vocab", "kb_id": "VOC-01789"},
    ]
    errors = validate_n3_lesson(lesson)
    joined = "\n".join(errors)
    assert "does not match kb_id" in joined
    assert "is not a valid KB id" in joined
    assert "duplicate kb_ref" in joined


def test_adapter_rejects_book_mismatch_and_unknown_speaker() -> None:
    book = _sample_book()
    other = _sample_lesson(book_no=14)
    with pytest.raises(ValueError, match="does not match book.book_no"):
        lesson_to_contract(book, other)
    bad = _sample_book()
    bad.lessons[0].dialogue_lines[0] = ("Người lạ", "テスト")
    with pytest.raises(ValueError, match="unknown speaker"):
        book_to_contracts(bad)


def _target_dir() -> Path:
    configured = os.environ.get("CARGO_TARGET_DIR")
    return Path(configured) / "debug" if configured else ROOT / "target" / "debug"


@pytest.fixture(scope="module")
def rust_cli() -> Path:
    result = subprocess.run(
        ["cargo", "build", "--locked", "-p", "izumi-book-cli"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=900,
        check=False,
    )
    assert result.returncode == 0, f"cargo build failed:\n{result.stdout}\n{result.stderr}"
    name = "izumi-book-rs.exe" if os.name == "nt" else "izumi-book-rs"
    binary = _target_dir() / name
    assert binary.is_file(), f"CLI binary not found at {binary}"
    return binary


def _run_rust(binary: Path, *args: str) -> subprocess.CompletedProcess:
    result = subprocess.run(
        [str(binary), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, (
        f"izumi-book-rs {' '.join(args)} failed ({result.returncode}):\n"
        f"{result.stdout}\n{result.stderr}"
    )
    return result


def test_adapter_contract_flows_through_rust_bake_ir_publish_qc(tmp_path, rust_cli) -> None:
    contract = lesson_to_contract(_sample_book(), _sample_book().lessons[0])
    contract_path = tmp_path / "lesson_01.json"
    contract_path.write_text(json.dumps(contract, ensure_ascii=False, indent=2), encoding="utf-8")

    baked_dir = tmp_path / "baked"
    _run_rust(
        rust_cli,
        "bake",
        str(contract_path),
        "--registry",
        str(tmp_path / "registry.json"),
        "--new-registry",
        "--out-dir",
        str(baked_dir),
    )
    baked_lesson = json.loads((baked_dir / "baked_book.json").read_text(encoding="utf-8"))["lessons"][0]
    assert baked_lesson["kb_refs"] == KB_REFS
    assert [gp["register"] for gp in baked_lesson["grammar_points"]] == [REG_BOTH, REG_FORMAL]

    ir_path = tmp_path / "ir.json"
    _run_rust(
        rust_cli,
        "compile-ir",
        "--baked",
        str(baked_dir / "baked_book.json"),
        "--publication",
        str(N3_SAMPLE_PUBLICATION),
        "--target",
        "docx_student",
        "--out",
        str(ir_path),
    )
    ir = json.loads(ir_path.read_text(encoding="utf-8"))
    assert ir["book_id"] == "IZUMI_N3_B13"
    lesson_sections = [
        s
        for s in ir["sections"]
        if s["kind"]
        in (
            "dialogue",
            "vocabulary",
            "grammar",
            "expression_notes",
            "practice",
            "reading_writing",
            "review_practice",
            "culture",
            "self_evaluation",
        )
    ]
    assert [s["title"] for s in lesson_sections] == N3_TITLES
    boxes = [
        b
        for s in lesson_sections
        for b in s["blocks"]
        if b["kind"] == "pattern_box"
    ]
    assert [b["register"] for b in boxes] == [REG_BOTH, REG_FORMAL]

    out_docx = tmp_path / "student.docx"
    _run_rust(
        rust_cli,
        "publish",
        "--baked",
        str(baked_dir / "baked_book.json"),
        "--publication",
        str(N3_SAMPLE_PUBLICATION),
        "--target",
        "docx_student",
        "--out",
        str(out_docx),
        "--kanji-ceiling",
        "6",
    )
    qc = _run_rust(
        rust_cli,
        "qc",
        str(out_docx),
        "--require-brand",
        "IZUMI BOOK",
        "--kanji-ceiling",
        "6",
        "--json",
    )
    report = json.loads(qc.stdout)
    assert report["passed"] is True, report
    assert report["errors"] == [] and report["warnings"] == [], report
    assert report["stats"]["kanji_cards"] == 1
    assert report["stats"]["section_headings"] == 14
