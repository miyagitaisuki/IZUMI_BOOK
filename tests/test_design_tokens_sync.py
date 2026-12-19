"""PR-5: 1-to-1 sync between `design_tokens.v2.json`, `design.py` and `icons.py`.

The Rust core (`crates/izumi-book-core/src/design.rs`) owns the Style v2 palette, roles,
sections, icons and table geometry. `schemas/design_tokens.v2.json` is its locked snapshot;
`design.py` must load every value from it and `icons.py` must match the 14 icon tokens.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from izumi_book import design, icons

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schemas" / "design_tokens.v2.json"
LOCKED_SHA256 = "826452614b026b1192b479b4a7bf8382f1688306dc425aa968783dd741c24c02"
LF = chr(10)


def _cargo_dump(*args: str) -> str:
    result = subprocess.run(
        ["cargo", "run", "--locked", "-q", "-p", "izumi-book-cli", "--", "dump-tokens", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=900,
        check=False,
    )
    assert result.returncode == 0, (
        f"cargo dump-tokens {' '.join(args)} failed ({result.returncode}):{LF}"
        f"{result.stdout}{LF}{result.stderr}"
    )
    return result.stdout


def _canonical_sha256(payload: dict) -> str:
    compact = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(compact.encode("utf-8")).hexdigest()


@pytest.fixture(scope="module")
def tokens() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def test_schema_file_matches_live_dump_tokens_and_sha256_lock(tokens) -> None:
    file_text = SCHEMA.read_text(encoding="utf-8")
    assert file_text == _cargo_dump(), "schemas/design_tokens.v2.json drifted from dump-tokens"
    assert _cargo_dump("--sha256").strip() == LOCKED_SHA256
    assert _canonical_sha256(tokens) == LOCKED_SHA256
    assert tokens["counts"] == {"icons": 14, "roles": 5, "sections": 9, "styles": 22, "tables": 11}


def test_design_loads_the_repo_schema_file(tokens) -> None:
    assert design.DESIGN_TOKENS_PATH.resolve() == SCHEMA.resolve()
    assert design.DESIGN_TOKENS == tokens


def test_colors_fonts_google4_gradients_and_legacy_match_tokens(tokens) -> None:
    theme = tokens["theme"]
    for key, value in theme["colors"].items():
        assert getattr(design, key.upper()) == value, f"design.{key.upper()} != theme.colors.{key}"
    assert design.GOOGLE_4 == tuple(theme["google_4"])
    assert design.FONT_JP == theme["fonts"]["jp"]
    assert design.FONT_VN == theme["fonts"]["vn"]
    assert design.FONT_VN_LIGHT == theme["fonts"]["vn_light"]
    assert design.FONT_VN_SEMIBOLD == theme["fonts"]["vn_semibold"]
    assert design.GRADIENT_GEMINI == tuple(theme["gradients"]["gemini"])
    assert design.GRADIENT_BLUE_WHITE == tuple(theme["gradients"]["blue_white"])
    assert design.BANNER_GRADIENT_STOPS == tuple(theme["gradients"]["banner_stops"])
    assert design.LEGACY_RED == theme["legacy_colors"]["legacy_red"]
    assert design.LEGACY_BLUE == theme["legacy_colors"]["legacy_blue"]
    assert design.LEGACY_BLUE_LIGHT == theme["legacy_colors"]["legacy_blue_light"]
    assert design.LEGACY_PLACEHOLDER_FILL == theme["legacy_colors"]["legacy_placeholder_fill"]
    assert set(theme["pastel_washes"]).issubset(design.ROLE_PASTELS)
    assert design.LEGACY_BLUE_LIGHT in design.ROLE_PASTELS
    assert len(design.ROLE_PASTELS) == 10


def test_roles_match_tokens(tokens) -> None:
    expected = {
        entry["role"]: {
            "accent": entry["tone"]["accent"],
            "pastel": entry["tone"]["pastel"],
            "dark": entry["tone"]["dark"],
        }
        for entry in tokens["theme"]["roles"]
    }
    assert len(expected) == 5
    assert design.ROLES == expected
    assert list(design.ROLES) == [entry["role"] for entry in tokens["theme"]["roles"]]


def test_sections_match_tokens(tokens) -> None:
    sections = tokens["sections"]
    assert len(sections) == 9
    assert list(design.SECTION_ROLE) == [str(entry["number"]) for entry in sections]
    assert list(design.SECTION_ICON) == [str(entry["number"]) for entry in sections]
    for entry in sections:
        key = str(entry["number"])
        assert design.SECTION_ROLE[key] == entry["role"]
        assert design.SECTION_ICON[key] == entry["icon"]


def test_icons_match_theme_icons_one_to_one(tokens) -> None:
    token_icons = tokens["theme"]["icons"]
    assert len(token_icons) == 14
    assert len(icons.ICON_META) == 14
    assert len(icons._DRAWERS) == 14
    assert list(icons.ICON_META) == [entry["id"] for entry in token_icons]
    assert set(icons._DRAWERS) == set(icons.ICON_META)
    for entry in token_icons:
        icon_id = entry["id"]
        label, gradient_key = icons.ICON_META[icon_id]
        assert label == entry["label"], f"icon {icon_id} label drifted"
        assert gradient_key in design.ICON_GRADIENTS
        assert design.ICON_GRADIENTS[gradient_key] == (
            entry["gradient"]["top"],
            entry["gradient"]["bottom"],
        ), f"icon {icon_id} gradient drifted"
        assert callable(icons._DRAWERS[icon_id])


def test_style_specs_match_twenty_two_token_styles(tokens) -> None:
    style_names = tokens["theme"]["styles"]
    assert len(style_names) == 22
    assert list(design.STYLE_SPECS) == style_names
    theme_colors = set(tokens["theme"]["colors"].values()) | set(tokens["theme"]["google_4"])
    for name, spec in design.STYLE_SPECS.items():
        assert len(spec) == 7, f"{name} must keep the (size, bold, color, align, sb, sa, extra) tuple"
        size, bold, color, align, _sb, _sa, extra = spec
        assert isinstance(size, (int, float)) and not isinstance(size, bool)
        assert isinstance(bold, bool)
        assert color is None or color in theme_colors, f"{name} colour {color!r} not in tokens"
        assert align in (None, "center", "right")
        assert isinstance(extra, dict)
    assert design.HEADING_STYLES == frozenset(
        {"GT_LessonTitle", "GT_Section", "GT_SubHead", "GT_Instruction", "GT_GuideHead"}
    )
    assert design.HEADING_STYLES.issubset(design.STYLE_SPECS)
    assert design.STYLE_SPECS["GT_LessonTitle"][2] == design.BLUE_DARK
    assert design.STYLE_SPECS["GT_GuideHead"][2] == design.RED


def test_content_width_and_column_geometry_match_tokens(tokens) -> None:
    assert isinstance(design.CONTENT_W, float)
    assert design.CONTENT_W == pytest.approx(tokens["page"]["content_width_cm"])
    by_id = {entry["id"]: entry for entry in tokens["tables"]}
    for entry in tokens["tables"]:
        assert sum(entry["weights"]) == 1000
        assert sum(entry["ratios"]) == pytest.approx(1.0)
        assert entry["widths_cm"] == pytest.approx(
            [ratio * tokens["page"]["content_width_cm"] for ratio in entry["ratios"]]
        )

    expected_columns = {
        "vocab_four_column": design.COLUMNS_VOCAB,
        "kanji_words": design.COLUMNS_KANJI_WORDS,
        "self_evaluation": design.COLUMNS_SELF_EVAL,
        "kanji_card": design.COLUMNS_KANJI_CARD,
        "lesson_banner": design.COLUMNS_BANNER,
        "audio": design.COLUMNS_AUDIO,
        "culture": design.COLUMNS_CULTURE,
        "table_of_contents": design.COLUMNS_TOC,
        "characters": design.COLUMNS_CHARACTERS,
    }
    for table_id, columns in expected_columns.items():
        assert isinstance(columns, tuple)
        expected = tuple(round(width, 1) for width in by_id[table_id]["widths_cm"])
        assert columns == expected, f"COLUMNS for {table_id} drifted"
        assert sum(columns) == pytest.approx(design.CONTENT_W)

    assert design.TABLE_COLUMNS[("Mục tiêu Can-do", "Đánh giá")] == tuple(
        round(width, 1) for width in by_id["goal_evaluation"]["widths_cm"]
    )
    assert design.TABLE_COLUMNS[
        ("Chữ Hán", "Furigana", "Romaji", "Từ loại", "Nghĩa tiếng Việt", "Ví dụ thực tế")
    ] == tuple(round(width, 1) for width in by_id["kanji_detail"]["widths_cm"])
    assert len(by_id) == 11
    assert len(design.TABLE_COLUMNS) == 8


def test_locked_hash_is_locked_and_matches_schema_file() -> None:
    assert len(LOCKED_SHA256) == 64
    assert LOCKED_SHA256 == _canonical_sha256(json.loads(SCHEMA.read_text(encoding="utf-8")))
