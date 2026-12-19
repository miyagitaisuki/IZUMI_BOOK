"""PR-4 tests: thin DOCX renderer for layout_ir.v1.json + NetaYume illustration resolution.

All pictures are generated inside ``tmp_path`` (never committed); every scenario uses the
12-variant Layout IR fixture below so the renderer must cover every IrBlock kind.
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from izumi_book.renderer.render_ir import (
    BLOCK_KINDS,
    RENDERERS,
    RenderError,
    render_ir_file,
    render_ir_main,
)

ALT_SINGLE = "Hai bạn chào nhau ở sảnh."
ALT_CULTURE = "Người cúi chào nhau."
ALT_STRIP3 = "Băng rôn hoạt động câu lạc bộ."
ALT_STRIP4 = "Áp phích bốn khung."


def _tokens() -> dict:
    return {
        "theme": {"id": "izumi-style-v2"},
        "page": {"id": "a4", "content_width_cm": 16.7},
    }


def _spans(text: str, tone: str = "normal") -> list[dict]:
    return [{"text": text, "tone": tone}]


def _fixture_ir() -> dict:
    return {
        "schema_version": "1.0.0",
        "book_id": "IZUMI_N5_B01",
        "series_code": "IZUMI",
        "locale": "vi",
        "theme": "izumi-style-v2",
        "page": "a4",
        "target": "docx_student",
        "audience": "student",
        "medium": "screen",
        "furigana_mode": "progressive",
        "booklet_no": 1,
        "jlpt_level": "N5",
        "sections": [
            {
                "kind": "front_matter",
                "blocks": [
                    {"kind": "paragraph", "style": "GT_LessonTitle", "spans": _spans("目次{もくじ}　Mục lục")},
                    {
                        "kind": "semantic_table",
                        "table_kind": "table_of_contents",
                        "header": [],
                        "rows": [["第1課", "あたらしいともだち", "Bạn mới"]],
                    },
                    {"kind": "paragraph", "style": "GT_LessonTitle", "spans": _spans("とうじょうじんぶつ　Nhân vật")},
                    {"kind": "semantic_table", "table_kind": "characters", "header": [], "rows": []},
                ],
            },
            {
                "kind": "lesson",
                "lesson_no": 1,
                "title": "第1課",
                "blocks": [
                    {
                        "kind": "lesson_banner",
                        "lesson_no": 1,
                        "lesson_id": "B01_L01",
                        "title_jp": "あたらしいともだち",
                        "title_vn": "Bạn mới",
                        "goals": _spans("Có thể chào hỏi và tự giới thiệu."),
                    },
                    {
                        "kind": "audio_strip",
                        "lesson_no": 1,
                        "track_first": "1-01",
                        "track_last": "1-02",
                    },
                    {
                        "kind": "illustration_cue",
                        "code": "1-01",
                        "alt_text": ALT_SINGLE,
                        "aspect_hint": "single",
                        "asset_key": "illustrations/b01/1-01",
                        "description": "Hai bạn chào nhau tại sảnh trường.",
                        "placement": "opening",
                    },
                    {
                        "kind": "illustration_cue",
                        "code": "2-01",
                        "alt_text": ALT_STRIP3,
                        "aspect_hint": "strip_3",
                        "asset_key": "illustrations/b01/2-01",
                        "description": "Băng rôn hoạt động câu lạc bộ.",
                        "placement": "opening",
                    },
                    {
                        "kind": "illustration_cue",
                        "code": "1-04",
                        "alt_text": ALT_STRIP4,
                        "aspect_hint": "strip_4",
                        "asset_key": "illustrations/b01/1-04",
                        "description": "Áp phích bốn khung.",
                        "placement": "opening",
                    },
                ],
            },
            {
                "kind": "dialogue",
                "number": 1,
                "lesson_no": 1,
                "title": "Hội thoại",
                "blocks": [
                    {
                        "kind": "section_header",
                        "section": "dialogue",
                        "number": 1,
                        "jp_kana": "かいわ",
                        "vn_label": "Hội thoại",
                    },
                    {"kind": "paragraph", "style": "GT_SubHead", "spans": _spans("Ⅰ　はじめまして")},
                    {"kind": "paragraph", "style": "GT_Dialogue", "spans": _spans("1\tミン：\tはじめまして。")},
                ],
            },
            {
                "kind": "vocabulary",
                "number": 2,
                "lesson_no": 1,
                "title": "Từ vựng",
                "blocks": [
                    {
                        "kind": "section_header",
                        "section": "vocabulary",
                        "number": 2,
                        "jp_kana": "ことば",
                        "vn_label": "Từ vựng",
                    },
                    {
                        "kind": "semantic_table",
                        "table_kind": "vocab_four_column",
                        "header": ["Nhóm", "ことば", "Nghĩa", "＊"],
                        "rows": [["Danh từ", "日本語{にほんご}", "tiếng Nhật", ""]],
                    },
                ],
            },
            {
                "kind": "grammar",
                "number": 3,
                "lesson_no": 1,
                "title": "Ngữ pháp",
                "blocks": [
                    {
                        "kind": "section_header",
                        "section": "grammar",
                        "number": 3,
                        "jp_kana": "ぶんぽう",
                        "vn_label": "Ngữ pháp",
                    },
                    {
                        "kind": "pattern_box",
                        "title": "1.　N₁ は N₂ です",
                        "pattern": "N₁ は N₂ です。",
                        "explanation": _spans("Dùng để giới thiệu tên và nghề nghiệp."),
                        "examples": ["ミンさんは学生{がくせい}です。"],
                        "notes": _spans("※ Ghi chú thêm.", "alert"),
                    },
                ],
            },
            {
                "kind": "expression_notes",
                "number": 4,
                "lesson_no": 1,
                "title": "Ghi chú cách nói",
                "blocks": [
                    {
                        "kind": "section_header",
                        "section": "expression_notes",
                        "number": 4,
                        "jp_kana": "ひょうげんノート",
                        "vn_label": "Ghi chú cách nói",
                    },
                    {
                        "kind": "callout_card",
                        "role": "alert",
                        "icon": "alert",
                        "lines": [
                            {"text": "はじめまして: dùng trong lần gặp đầu tiên.", "tone": "normal"},
                            {"text": "どうぞよろしく: đứng cuối lời giới thiệu.", "tone": "muted"},
                        ],
                    },
                ],
            },
            {
                "kind": "practice",
                "number": 5,
                "lesson_no": 1,
                "title": "Luyện tập",
                "blocks": [
                    {
                        "kind": "section_header",
                        "section": "practice",
                        "number": 5,
                        "jp_kana": "れんしゅう",
                        "vn_label": "Luyện tập",
                    },
                    {
                        "kind": "paragraph",
                        "style": "GT_Instruction",
                        "spans": _spans("A.　Nói theo mẫu.  ① Cơ bản"),
                    },
                    {
                        "kind": "paragraph",
                        "style": "GT_Exercise",
                        "spans": _spans("(1)\tゆい ／ 学生{がくせい}"),
                    },
                ],
            },
            {
                "kind": "reading_writing",
                "number": 6,
                "lesson_no": 1,
                "title": "Đọc – Viết",
                "blocks": [
                    {
                        "kind": "section_header",
                        "section": "reading_writing",
                        "number": 6,
                        "jp_kana": "よみかき",
                        "vn_label": "Đọc – Viết",
                    },
                    {"kind": "paragraph", "style": "GT_SubHead", "spans": _spans("Ⅰ　漢字{かんじ}　Chữ Hán")},
                    {
                        "kind": "kanji_card",
                        "stable_id": "KANJI_U65E5",
                        "character": "日",
                        "meaning": "NHẬT",
                        "on": "ニチ",
                        "kun": "ひ",
                        "compounds": [["日本{にほん}", "にほん", "Nhật Bản"]],
                    },
                    {
                        "kind": "reading_passage",
                        "title": "じこしょうかい",
                        "text": "私{わたし}は学生{がくせい}です。",
                    },
                    {
                        "kind": "paragraph",
                        "style": "GT_Exercise",
                        "spans": _spans("(1)\tどこの国{くに}ですか。"),
                    },
                ],
            },
            {
                "kind": "culture",
                "number": 8,
                "lesson_no": 1,
                "title": "Văn hóa",
                "blocks": [
                    {
                        "kind": "section_header",
                        "section": "culture",
                        "number": 8,
                        "jp_kana": "ぶんか",
                        "vn_label": "Văn hóa",
                    },
                    {
                        "kind": "culture_split",
                        "code": "1-03",
                        "alt_text": ALT_CULTURE,
                        "aspect_hint": "single",
                        "asset_key": "illustrations/b01/1-03",
                        "title": "おじぎ",
                        "paragraphs": ["Người Nhật cúi chào khi gặp nhau."],
                    },
                ],
            },
            {
                "kind": "self_evaluation",
                "number": 9,
                "lesson_no": 1,
                "title": "Tự đánh giá",
                "blocks": [
                    {
                        "kind": "section_header",
                        "section": "self_evaluation",
                        "number": 9,
                        "jp_kana": "じこひょうか",
                        "vn_label": "Tự đánh giá",
                    },
                    {
                        "kind": "form_grid",
                        "column_weights": [658, 114, 114, 114],
                        "rows": [
                            [{"spans": _spans("Tôi có thể…")}, {"spans": _spans("◎ Tốt")}, {"spans": _spans("○ Được")}, {"spans": _spans("△ Chưa")}],
                            [{"spans": _spans("Có thể chào hỏi.")}, {"spans": []}, {"spans": []}, {"spans": []}],
                        ],
                    },
                ],
            },
            {
                "kind": "appendix",
                "blocks": [
                    {"kind": "paragraph", "style": "GT_LessonTitle", "spans": _spans("付録{ふろく}　Phụ lục cuối sách")},
                    {"kind": "paragraph", "style": "GT_Section", "spans": _spans("A　ことばリスト　Danh sách từ vựng")},
                    {
                        "kind": "semantic_table",
                        "table_kind": "appendix_a",
                        "header": ["ことば", "Nghĩa", "Bài"],
                        "rows": [["日本語{にほんご}", "tiếng Nhật", "1"]],
                    },
                ],
            },
        ],
    }


def _write_png(path: Path, size: tuple[int, int] = (90, 45), color=(210, 225, 240)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


def _document_xml(docx_path: Path) -> str:
    with zipfile.ZipFile(docx_path) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def _render(tmp_path: Path, ir: dict | None = None, tokens: dict | None = None, **kwargs) -> Path:
    ir_path = kwargs.pop("ir_path", None) or (tmp_path / "layout_ir.v1.json")
    tokens_path = kwargs.pop("tokens_path", None) or (tmp_path / "design_tokens.v2.json")
    ir_path.write_text(json.dumps(ir or _fixture_ir(), ensure_ascii=False), encoding="utf-8")
    tokens_path.write_text(json.dumps(tokens or _tokens(), ensure_ascii=False), encoding="utf-8")
    out = kwargs.pop("out", tmp_path / "book.docx")
    return render_ir_file(ir_path, tokens_path, out, **kwargs)


def test_fixture_covers_all_twelve_block_kinds():
    assert set(RENDERERS) == set(BLOCK_KINDS)
    fixture_kinds = {
        block["kind"]
        for section in _fixture_ir()["sections"]
        for block in section["blocks"]
    }
    assert fixture_kinds == set(BLOCK_KINDS)


def test_render_without_assets_falls_back_to_placeholders(tmp_path):
    out = _render(tmp_path, assets_dir=tmp_path / "missing-assets")
    assert out.is_file()
    xml = _document_xml(out)
    assert 'name="Illustration ' not in xml
    assert "descr=" not in xml
    for code in ("1-01", "2-01", "1-04", "1-03"):
        assert f"[HÌNH {code}]" in xml
    warnings = json.loads((out.parent / "build_warnings.json").read_text(encoding="utf-8"))
    assert warnings == []


def test_single_image_is_inserted_with_alt_text(tmp_path):
    assets = tmp_path / "assets"
    _write_png(assets / "illustrations/b01/1-01.png")
    _write_png(assets / "illustrations/b01/1-03.jpg")
    out = _render(tmp_path, assets_dir=assets)
    xml = _document_xml(out)
    assert "<a:blip" in xml
    assert f'descr="{ALT_SINGLE}"' in xml
    assert f'descr="{ALT_CULTURE}"' in xml
    assert 'name="Illustration 1-01"' in xml
    assert "[HÌNH 1-01]" not in xml
    assert "[HÌNH 1-03]" not in xml
    # Cues without a picture still fall back to their placeholder.
    assert "[HÌNH 2-01]" in xml
    assert "[HÌNH 1-04]" in xml


def test_strip_3_joins_three_panels_horizontally(tmp_path):
    assets = tmp_path / "assets"
    for number in range(1, 4):
        _write_png(assets / f"illustrations/b01/2-01_p0{number}.png", size=(60, 60))
    out = _render(tmp_path, assets_dir=assets)
    xml = _document_xml(out)
    for number in range(1, 4):
        assert f'name="Illustration 2-01 panel {number}"' in xml
    assert xml.count(f'descr="{ALT_STRIP3}"') == 3
    assert "[HÌNH 2-01]" not in xml


def test_strip_4_joins_four_panels_and_ignores_webp(tmp_path):
    assets = tmp_path / "assets"
    for number in range(1, 5):
        _write_png(assets / f"illustrations/b01/1-04_p0{number}.png", size=(60, 60))
    _write_png(assets / "illustrations/b01/1-01.webp")
    out = _render(tmp_path, assets_dir=assets)
    xml = _document_xml(out)
    for number in range(1, 5):
        assert f'name="Illustration 1-04 panel {number}"' in xml
    assert "[HÌNH 1-04]" not in xml
    # .webp is refused: only .png and .jpg count as NetaYume pictures.
    assert "[HÌNH 1-01]" in xml
    assert f'descr="{ALT_SINGLE}"' not in xml


def test_require_illustrations_fails_with_clear_error(tmp_path, capsys):
    ir_path = tmp_path / "layout_ir.v1.json"
    tokens_path = tmp_path / "design_tokens.v2.json"
    out = tmp_path / "must_not_exist.docx"
    ir_path.write_text(json.dumps(_fixture_ir(), ensure_ascii=False), encoding="utf-8")
    tokens_path.write_text(json.dumps(_tokens(), ensure_ascii=False), encoding="utf-8")
    with pytest.raises(RenderError) as excinfo:
        render_ir_file(
            ir_path,
            tokens_path,
            out,
            assets_dir=tmp_path / "empty-assets",
            require_illustrations=True,
        )
    message = str(excinfo.value)
    assert "--require-illustrations" in message
    assert "illustrations/b01/1-01" in message
    assert "illustrations/b01/1-03" in message
    assert not out.exists()

    code = render_ir_main(
        [
            "--ir",
            str(ir_path),
            "--tokens",
            str(tokens_path),
            "--out",
            str(out),
            "--assets-dir",
            str(tmp_path / "empty-assets"),
            "--require-illustrations",
        ]
    )
    captured = capsys.readouterr()
    assert code == 1
    assert "Missing illustration" in captured.err or "no NetaYume picture found" in captured.err
    assert not out.exists()


def test_assets_dir_precedes_env_and_env_is_used(tmp_path, monkeypatch):
    env_root = tmp_path / "env-assets"
    _write_png(env_root / "illustrations/b01/1-01.png")
    monkeypatch.setenv("IZUMI_BOOK_EXTERNAL_ASSETS", str(env_root))
    out = _render(tmp_path, assets_dir=tmp_path / "no-such-dir")
    xml = _document_xml(out)
    assert f'descr="{ALT_SINGLE}"' in xml
    assert "[HÌNH 1-01]" not in xml

    cli_root = tmp_path / "cli-assets"
    _write_png(cli_root / "illustrations/b01/1-03.png")
    out2 = _render(tmp_path, out=tmp_path / "book2.docx", assets_dir=cli_root)
    xml2 = _document_xml(out2)
    assert f'descr="{ALT_CULTURE}"' in xml2


def test_tokens_must_match_ir_theme_and_page(tmp_path):
    tokens = _tokens()
    tokens["theme"]["id"] = "another-theme"
    with pytest.raises(RenderError):
        _render(tmp_path, tokens=tokens)
    tokens = _tokens()
    tokens["page"]["id"] = "b5"
    with pytest.raises(RenderError):
        _render(tmp_path, tokens=tokens)


def test_invalid_asset_key_is_refused(tmp_path):
    ir = _fixture_ir()
    ir["sections"][1]["blocks"][2]["asset_key"] = "C:\\Users\\someone\\assets\\1-01.png"
    with pytest.raises(RenderError):
        _render(tmp_path, ir=ir, assets_dir=tmp_path)
