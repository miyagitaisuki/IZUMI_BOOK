"""Thin DOCX renderer for `layout_ir.v1.json` + `design_tokens.v2.json` (PR-4).

The Rust core owns layout semantics (`layout_ir.rs`); this renderer only speaks the existing
Style v2 helpers from `builder.py`, `kanji.py`, `icons.py` and finishes with
`postprocess.save_docx`. No new colour, font, spacing or table XML is invented here: every
one of the 12 `IrBlock` kinds maps to an existing component helper and every colour comes
from `design.py` through those helpers.

NetaYume local illustrations (docs/RUST_CORE_MIGRATION_PLAN.md, section 2.5) are resolved by
`asset_key` + `aspect_hint`:

* roots searched in order: ``--assets-dir`` -> ``$IZUMI_BOOK_EXTERNAL_ASSETS`` -> ``<repo>/assets``;
* only ``.png`` and ``.jpg`` are accepted (never ``.webp``);
* single picture ``<asset_key>.png|.jpg`` is inserted with ``add_picture`` (aspect kept,
  width never above the page content width) and its ``alt_text`` goes into ``wp:docPr/@descr``;
* ``strip_3`` / ``strip_4`` panels ``<asset_key>_p01.._p0N`` are joined side by side in a
  borderless table whose column widths follow the page content width;
* when no picture exists the block falls back to the standard placeholder
  ``[HÌNH <code>]``, unless ``--require-illustrations`` is given: then the render fails with a
  clear error and a non-zero exit code.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm

from .. import builder as gb
from .. import kanji as gk
from ..config import MAIN_CHARACTERS, BookConfig
from ..design import (
    AMBER_ACCENT,
    AMBER_DARK,
    COLUMNS_CULTURE,
    COLUMNS_KANJI_WORDS,
    COLUMNS_SELF_EVAL,
    CONTENT_W,
    FONT_VN_SEMIBOLD,
    GREY,
    RED,
    TABLE_COLUMNS,
)
from ..postprocess import save_docx

IMAGE_EXTENSIONS = (".png", ".jpg")
STRIP_PANELS = {"strip_3": 3, "strip_4": 4}
SINGLE_IMAGE_MAX_CM = 12.0
CULTURE_PICTURE_PADDING_CM = 0.3
ASSET_KEY_RE = re.compile(r"^(illustrations/[a-z0-9_-]+/[a-z0-9_-]+)$")
DIALOGUE_RE = re.compile(r"^(\d+)\t([^：\t]+：)\t?(.*)$", re.DOTALL)

BLOCK_KINDS = (
    "lesson_banner",
    "audio_strip",
    "section_header",
    "paragraph",
    "pattern_box",
    "reading_passage",
    "kanji_card",
    "semantic_table",
    "culture_split",
    "illustration_cue",
    "callout_card",
    "form_grid",
)


class RenderError(ValueError):
    """layout_ir.v1.json cannot be rendered (missing illustration, bad tokens, ...)."""


@dataclass(frozen=True)
class ResolvedIllustration:
    """The picture(s) found for one `asset_key`."""

    kind: str  # "single" or "strip"
    paths: tuple[Path, ...]


@dataclass
class RenderContext:
    tokens: dict
    assets_roots: tuple[Path, ...]
    content_width_cm: float
    require_illustrations: bool = False

    def resolve(self, asset_key: str, aspect_hint: str) -> ResolvedIllustration | None:
        if not ASSET_KEY_RE.fullmatch(asset_key or ""):
            raise RenderError(
                f"Invalid asset_key {asset_key!r}: expected illustrations/<book_slug>/<cue_slug>"
            )
        single = self._find_single(asset_key)
        if single is not None:
            return ResolvedIllustration("single", (single,))
        panel_count = STRIP_PANELS.get(aspect_hint)
        if panel_count:
            panels = self._find_panels(asset_key, panel_count)
            if panels is not None:
                return ResolvedIllustration("strip", panels)
        return None

    def _find_single(self, asset_key: str) -> Path | None:
        for root in self.assets_roots:
            for ext in IMAGE_EXTENSIONS:
                candidate = root / f"{asset_key}{ext}"
                if candidate.is_file():
                    return candidate
        return None

    def _find_panels(self, asset_key: str, count: int) -> tuple[Path, ...] | None:
        for root in self.assets_roots:
            paths: list[Path] = []
            for number in range(1, count + 1):
                found = None
                for ext in IMAGE_EXTENSIONS:
                    candidate = root / f"{asset_key}_p{number:02d}{ext}"
                    if candidate.is_file():
                        found = candidate
                        break
                if found is None:
                    paths = []
                    break
                paths.append(found)
            if paths:
                return tuple(paths)
        return None


# --- loading & environment ---------------------------------------------------------------------


def load_ir(path: str | Path) -> dict:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RenderError(f"cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise RenderError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("sections"), list):
        raise RenderError(f"{path} is not a layout_ir.v1.json document")
    return data


def load_tokens(path: str | Path) -> dict:
    path = Path(path)
    try:
        tokens = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RenderError(f"cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise RenderError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(tokens, dict) or not isinstance(tokens.get("theme"), dict):
        raise RenderError(f"{path} is not a design_tokens.v2.json document (theme missing)")
    if not isinstance(tokens.get("page"), dict):
        raise RenderError(f"{path} is not a design_tokens.v2.json document (page missing)")
    return tokens


def assets_roots(assets_dir: str | Path | None) -> tuple[Path, ...]:
    """Roots searched for NetaYume pictures: CLI flag, then env var, then repo `assets/`."""
    roots: list[Path] = []
    if assets_dir:
        roots.append(Path(assets_dir))
    env_dir = os.environ.get("IZUMI_BOOK_EXTERNAL_ASSETS")
    if env_dir:
        roots.append(Path(env_dir))
    roots.append(Path(__file__).resolve().parents[3] / "assets")
    return tuple(roots)


def _iter_blocks(document: dict):
    for section in document.get("sections", []):
        for block in section.get("blocks", []):
            if isinstance(block, dict):
                yield block


def _check_document_contract(document: dict, tokens: dict) -> float:
    theme_id = tokens["theme"].get("id")
    page_id = tokens["page"].get("id")
    if document.get("theme") and theme_id and document["theme"] != theme_id:
        raise RenderError(
            f"IR theme {document['theme']!r} does not match design_tokens theme {theme_id!r}"
        )
    if document.get("page") and page_id and document["page"] != page_id:
        raise RenderError(
            f"IR page {document['page']!r} does not match design_tokens page {page_id!r}"
        )
    content_width = tokens["page"].get("content_width_cm", CONTENT_W)
    try:
        content_width_cm = float(content_width)
    except (TypeError, ValueError) as exc:
        raise RenderError(f"design_tokens page.content_width_cm is not a number: {content_width!r}") from exc
    if content_width_cm <= 0:
        raise RenderError("design_tokens page.content_width_cm must be positive")
    return content_width_cm


# --- text helpers ------------------------------------------------------------------------------


def _spans_text(spans) -> str:
    return "".join(str(span.get("text", "")) for span in spans or [] if isinstance(span, dict))


def _strip_ruby(text: str) -> str:
    return re.sub(r"\{[^}]*\}", "", text)


def _write_span(p, span: dict, default_color: str | None = None) -> None:
    text = str(span.get("text", ""))
    if not text:
        return
    tone = span.get("tone", "normal")
    if tone == "alert":
        gb.add_text(p, text, bold=True, color=RED)
    elif tone == "muted":
        gb.add_text(p, text, color=GREY)
    else:
        gb.add_text(p, text, color=default_color)


def _write_spans(p, spans, default_color: str | None = None) -> None:
    for span in spans or []:
        if isinstance(span, dict):
            _write_span(p, span, default_color=default_color)


def _subhead_icon(text: str) -> str | None:
    plain = _strip_ruby(text).strip()
    if plain.startswith("Mục tiêu bài học"):
        return "goal"
    if plain.startswith(("Ⅰ", "I ")) and "漢字" in plain:
        return "kanji"
    if plain.startswith(("Ⅱ", "II ")) and ("読みもの" in plain or "Bài đọc" in plain):
        return "read"
    if plain.startswith(("Ⅲ", "III ")) and ("書く" in plain or "Luyện viết" in plain):
        return "write"
    if "かいわ" in plain and not plain[:1].isdigit():
        return "dialogue"
    return None


def _toc_cell(text: str) -> str:
    """Restores the structural furigana of a contents row: 第1課 -> 第{だい}1課{か}."""
    match = re.fullmatch(r"第(\d+)課", text.strip())
    return f"第{{だい}}{match.group(1)}課{{か}}" if match else text


APPENDIX_RUBY = {"漢字リスト": "漢字{かんじ}リスト"}


def _split_jp_vn(text: str) -> tuple[str, str]:
    if "　" in text:
        jp, vn = text.rsplit("　", 1)
        return jp.strip(), vn.strip()
    return text.strip(), ""


# --- picture insertion (NetaYume, section 2.5) --------------------------------------------------


def _add_picture_run(paragraph, path: Path, width_cm: float, alt_text: str, name: str) -> object:
    picture = paragraph.add_run().add_picture(str(path), width=Cm(width_cm))
    doc_pr = picture._inline.docPr
    doc_pr.set("descr", alt_text or "")
    doc_pr.set("name", name)
    return picture


def _insert_single_picture(doc, code: str, path: Path, alt_text: str, width_cm: float) -> None:
    paragraph = gb.para(doc, "GT_Figure")
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _add_picture_run(paragraph, path, width_cm, alt_text, f"Illustration {code}")
    gb.gap(doc)


def _insert_strip_pictures(doc, code: str, paths: tuple[Path, ...], alt_text: str, total_width_cm: float) -> None:
    count = len(paths)
    col_width = total_width_cm / count
    usable = max(col_width - 0.1, 0.5)
    table = doc.add_table(rows=1, cols=count)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    gb.table_no_borders(table)
    gb.set_col_widths(table, [col_width] * count)
    for index, path in enumerate(paths):
        cell = table.cell(0, index)
        gb._clear(cell)
        gb.cell_margins(cell, 20, 20, 20, 20)
        paragraph = gb.para(cell, "GT_Figure")
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _add_picture_run(paragraph, path, usable, alt_text, f"Illustration {code} panel {index + 1}")
    gb.gap(doc)


def _fill_culture_picture_cell(cell, code: str, resolved: ResolvedIllustration, alt_text: str, width_cm: float) -> None:
    gb._clear(cell)
    if resolved.kind == "single":
        paragraph = gb.para(cell, "GT_Figure")
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _add_picture_run(paragraph, resolved.paths[0], width_cm, alt_text, f"Illustration {code}")
        return
    count = len(resolved.paths)
    col_width = width_cm / count
    nested = cell.add_table(rows=1, cols=count)
    nested.alignment = WD_TABLE_ALIGNMENT.CENTER
    gb.table_no_borders(nested)
    gb.set_col_widths(nested, [col_width] * count)
    for index, path in enumerate(resolved.paths):
        sub = nested.cell(0, index)
        gb._clear(sub)
        gb.cell_margins(sub, 20, 20, 20, 20)
        paragraph = gb.para(sub, "GT_Figure")
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _add_picture_run(paragraph, path, max(col_width - 0.1, 0.4), alt_text, f"Illustration {code} panel {index + 1}")
    gb.para(cell, "GT_Note")


# --- block renderers ---------------------------------------------------------------------------


def _render_lesson_banner(doc, block: dict, _ctx: RenderContext) -> None:
    gb.STATE["lesson"] = int(block.get("lesson_no", 0))
    goals = [_spans_text([span]) if isinstance(span, dict) else str(span) for span in block.get("goals", [])]
    gb.lesson_banner(
        doc,
        block.get("lesson_no", 0),
        block.get("title_jp", ""),
        block.get("title_vn", ""),
        goals,
    )


def _render_audio_strip(doc, block: dict, _ctx: RenderContext) -> None:
    first = str(block.get("track_first", ""))
    last = str(block.get("track_last", ""))
    if first and last and first != last:
        tracks = f"♪{first} – ♪{last}"
    elif first:
        tracks = f"♪{first}"
    else:
        tracks = f"♪{last}"
    gb.audio_qr(doc, block.get("lesson_no", 0), tracks)


def _render_section_header(doc, block: dict, _ctx: RenderContext) -> None:
    gb.section(
        doc,
        str(block.get("number", "")),
        str(block.get("jp_kana", "")),
        str(block.get("vn_label", "")),
    )


def _render_paragraph(doc, block: dict, _ctx: RenderContext):
    style = str(block.get("style") or "GT_Body")
    spans = block.get("spans", [])
    text = _spans_text(spans)
    if not text.strip():
        return None
    if style == "GT_LessonTitle":
        jp, vn = _split_jp_vn(text)
        return gb.lesson_title(doc, jp, vn)
    if style == "GT_Section":
        parts = text.split("　", 2)
        if len(parts) >= 2:
            jp = APPENDIX_RUBY.get(parts[1].strip(), parts[1])
            return gb.section(doc, parts[0].strip(), jp, parts[2] if len(parts) > 2 else "")
    if style == "GT_Dialogue":
        match = DIALOGUE_RE.match(text)
        if match:
            paragraph = gb.para(doc, style)
            gb.add_text(
                paragraph,
                f"{match.group(1)}\t",
                size=10,
                bold=True,
                color=AMBER_ACCENT,
                check=False,
                vn_font=FONT_VN_SEMIBOLD,
            )
            gb.add_text(paragraph, f"{match.group(2)}\t", bold=True, color=AMBER_DARK, check=False)
            gb.add_text(paragraph, match.group(3))
            return paragraph
    paragraph = gb.para(doc, style)
    active_dark = gb.current_role()["dark"]
    if style == "GT_Example" and _strip_ruby(text).lstrip().startswith("例"):
        for span in spans:
            if isinstance(span, dict):
                gb.add_text(paragraph, str(span.get("text", "")), color=active_dark)
    elif style == "GT_SubHead":
        _write_spans(paragraph, spans, default_color=active_dark)
    else:
        _write_spans(paragraph, spans)
    if style == "GT_SubHead":
        icon = _subhead_icon(text)
        if icon:
            gb.icon_run(paragraph, icon, height_mm=4.0, leading_space=True, trailing_space=False)
    return paragraph


def _render_pattern_box(doc, block: dict, _ctx: RenderContext) -> None:
    title = str(block.get("title", ""))
    if title:
        gb.para(doc, "GT_SubHead", title)
    cell = gb.box(doc, "pattern")
    paragraph = gb.para(cell, "GT_Pattern")
    gb.add_text(paragraph, str(block.get("pattern", "")))
    register = str(block.get("register") or "")
    if register:
        label = REGISTER_RUBY.get(register, register)
        gb.add_text(paragraph, f"　{label}", bold=True)
    explanation = block.get("explanation", [])
    if explanation:
        _write_spans(gb.para(doc, "GT_Body"), explanation)
    for example in block.get("examples", []):
        gb.para(doc, "GT_Example", str(example))
    notes = block.get("notes", [])
    if notes:
        _write_spans(gb.para(doc, "GT_Note"), notes)


def _render_reading_passage(doc, block: dict, _ctx: RenderContext) -> None:
    text = str(block.get("text", ""))
    paragraphs = [line for line in text.split("\n") if line.strip()] or [text]
    gb.reading_box(doc, paragraphs, title=block.get("title") or None)


def _render_kanji_card(doc, block: dict, _ctx: RenderContext) -> None:
    compounds = [[str(cell) for cell in row] for row in block.get("compounds", [])]
    gk.kanji_entry(
        doc,
        str(block.get("character", "")),
        str(block.get("meaning", "")),
        block.get("on") or "",
        block.get("kun") or "",
        compounds,
    )


def _pad_rows(rows: list[list[str]], ncols: int) -> list[list[str]]:
    return [(row + [""] * ncols)[:ncols] for row in rows]


def _render_semantic_table(doc, block: dict, ctx: RenderContext) -> None:
    table_kind = block.get("table_kind")
    header = [str(cell) for cell in block.get("header", [])]
    rows = [[str(cell) for cell in row] for row in block.get("rows", [])]
    if table_kind == "table_of_contents":
        rows = [[_toc_cell(cell), *rest] for cell, *rest in rows]
        gb.front_matter_toc(doc, rows)
        return
    if table_kind == "characters":
        gb.front_matter_characters(doc, MAIN_CHARACTERS)
        return
    if table_kind == "vocab_four_column":
        gb.vocab_table_4col(doc, rows)
        return
    if table_kind == "kanji_words":
        gb.grid_table(
            doc,
            header or ["Từ", "Cách đọc", "Nghĩa"],
            rows,
            COLUMNS_KANJI_WORDS,
            role_key="vocab",
        )
        return
    if table_kind == "self_evaluation":
        gb.grid_table(doc, header or None, rows, COLUMNS_SELF_EVAL, role_key="vocab")
        return
    ncols = max([len(header)] + [len(row) for row in rows] + [1])
    widths = list(TABLE_COLUMNS.get(tuple(header), ())) if header else []
    if len(widths) != ncols:
        widths = [ctx.content_width_cm / ncols] * ncols
    total = sum(widths)
    if total > 0:
        widths = [width * ctx.content_width_cm / total for width in widths]
    if header:
        header = (header + [""] * ncols)[:ncols]
        rows = _pad_rows(rows, ncols)
    if table_kind == "n3_contrast":
        ncols = max([len(header)] + [len(row) for row in rows] + [1])
        if header:
            header = (header + [""] * ncols)[:ncols]
            rows = _pad_rows(rows, ncols)
        widths = [ctx.content_width_cm / ncols] * ncols
        gb.grid_table(doc, header or None, rows, widths, role_key="alert")
        return
    role_key = "vocab" if header and header[0] in ("Nhóm", "Từ") else gb.current_role_key()
    if table_kind == "culture":
        role_key = "dialogue"
    gb.grid_table(doc, header or None, rows, widths, role_key=role_key)


def _render_culture_split(doc, block: dict, ctx: RenderContext) -> None:
    code = str(block.get("code", ""))
    alt_text = str(block.get("alt_text", ""))
    aspect_hint = str(block.get("aspect_hint", "single"))
    asset_key = str(block.get("asset_key", ""))
    title = str(block.get("title") or "")
    paragraphs = [str(text) for text in block.get("paragraphs", [])]
    resolved = ctx.resolve(asset_key, aspect_hint)
    if resolved is None:
        if ctx.require_illustrations:
            raise RenderError(
                f"Missing illustration for culture block {code!r} (asset_key {asset_key!r}, aspect_hint {aspect_hint!r})"
            )
        gb.culture_box(doc, title, paragraphs, code, alt_text)
        return
    table = gb.culture_box(doc, title, paragraphs, code, alt_text)
    cell = table.cell(0, 1)
    usable = max(COLUMNS_CULTURE[1] - CULTURE_PICTURE_PADDING_CM, 1.0)
    _fill_culture_picture_cell(cell, code, resolved, alt_text, usable)


def _render_illustration_cue(doc, block: dict, ctx: RenderContext) -> None:
    code = str(block.get("code", ""))
    alt_text = str(block.get("alt_text", ""))
    aspect_hint = str(block.get("aspect_hint", "single"))
    asset_key = str(block.get("asset_key", ""))
    description = str(block.get("description") or alt_text)
    resolved = ctx.resolve(asset_key, aspect_hint)
    if resolved is None:
        if ctx.require_illustrations:
            raise RenderError(
                f"Missing illustration for cue {code!r} (asset_key {asset_key!r}, aspect_hint {aspect_hint!r})"
            )
        gb.placeholder(doc, code, description, height_cm=4.0)
        return
    if resolved.kind == "strip":
        _insert_strip_pictures(doc, code, resolved.paths, alt_text, ctx.content_width_cm)
        return
    width = min(ctx.content_width_cm, SINGLE_IMAGE_MAX_CM) if aspect_hint == "single" else ctx.content_width_cm
    _insert_single_picture(doc, code, resolved.paths[0], alt_text, width)


def _render_callout_card(doc, block: dict, _ctx: RenderContext) -> None:
    role = str(block.get("role", "alert"))
    box_kind = {"grammar": "pattern", "vocab": "vocab", "dialogue": "culture"}.get(role, "note")
    cell = gb.box(doc, box_kind)
    icon = block.get("icon")
    title = str(block.get("title") or "")
    written = False
    if title:
        callout_dark = gb.ROLES.get(role, gb.ROLES["alert"])["dark"]
        paragraph = gb.para(cell, "GT_SubHead")
        gb.add_text(paragraph, title, color=callout_dark)
        if icon:
            gb.icon_run(paragraph, str(icon), height_mm=4.0, leading_space=True, trailing_space=False)
        written = True
    for span in block.get("lines", []):
        if not isinstance(span, dict):
            continue
        paragraph = gb.para(cell, "GT_Note")
        _write_span(paragraph, span)
        if not written and icon:
            gb.icon_run(paragraph, str(icon), height_mm=4.0, leading_space=True, trailing_space=False)
        written = True
    if not written:
        gb.para(cell, "GT_Note")


def _render_form_grid(doc, block: dict, ctx: RenderContext) -> None:
    weights = [max(0, int(weight)) for weight in block.get("column_weights", [])] or [1000]
    total = sum(weights) or 1
    ncols = len(weights)
    widths = [ctx.content_width_cm * weight / total for weight in weights]
    rows: list[list[str]] = []
    for row in block.get("rows", []):
        cells = [_spans_text(cell.get("spans", [])) for cell in row if isinstance(cell, dict)]
        rows.append((cells + [""] * ncols)[:ncols])
    header = None
    if rows and rows[0] and rows[0][0].startswith("Tôi có thể"):
        header = rows[0]
        rows = rows[1:]
    gb.grid_table(doc, header, rows, widths, role_key="vocab")


REGISTER_RUBY = {
    "【硬い表現】": "【硬{かた}い表現{ひょうげん}】",
    "【話し言葉】": "【話{はな}し言葉{ことば}】",
    "【書き・話し両方】": "【書{か}き・話{はな}し両方{りょうほう}】",
}

RENDERERS = {
    "lesson_banner": _render_lesson_banner,
    "audio_strip": _render_audio_strip,
    "section_header": _render_section_header,
    "paragraph": _render_paragraph,
    "pattern_box": _render_pattern_box,
    "reading_passage": _render_reading_passage,
    "kanji_card": _render_kanji_card,
    "semantic_table": _render_semantic_table,
    "culture_split": _render_culture_split,
    "illustration_cue": _render_illustration_cue,
    "callout_card": _render_callout_card,
    "form_grid": _render_form_grid,
}


# --- document orchestration --------------------------------------------------------------------


def _filtered_blocks(blocks: list[dict]) -> list[dict]:
    """Drops the IR title paragraph when its semantic table helper draws that title itself."""
    out: list[dict] = []
    for index, block in enumerate(blocks):
        nxt = blocks[index + 1] if index + 1 < len(blocks) else None
        if (
            block.get("kind") == "paragraph"
            and block.get("style") == "GT_LessonTitle"
            and isinstance(nxt, dict)
            and nxt.get("kind") == "semantic_table"
        ):
            text = _spans_text(block.get("spans", []))
            table_kind = nxt.get("table_kind")
            if (table_kind == "table_of_contents" and "目次" in text) or (
                table_kind == "characters" and "とうじょうじんぶつ" in text
            ):
                continue
        out.append(block)
    return out


def _lesson_kanji(blocks: list[dict]) -> str:
    return "".join(
        str(block.get("character", ""))
        for block in blocks
        if block.get("kind") == "kanji_card"
    )


def _kanji_by_lesson(document: dict) -> dict[int, str]:
    out: dict[int, str] = {}
    for section in document.get("sections", []):
        lesson_no = section.get("lesson_no")
        if lesson_no is not None:
            found = _lesson_kanji(section.get("blocks", []))
            out[int(lesson_no)] = out.get(int(lesson_no), "") + found
    return out


def _missing_illustrations(document: dict, ctx: RenderContext) -> list[str]:
    missing: list[str] = []
    for block in _iter_blocks(document):
        if block.get("kind") not in ("illustration_cue", "culture_split"):
            continue
        asset_key = str(block.get("asset_key", ""))
        aspect_hint = str(block.get("aspect_hint", "single"))
        if ctx.resolve(asset_key, aspect_hint) is None:
            missing.append(f"{block.get('code', '?')} -> {asset_key} ({aspect_hint})")
    return missing


def _render_section(doc, section: dict, ctx: RenderContext, taught: list[str]) -> None:
    kind = section.get("kind", "")
    blocks = section.get("blocks", [])
    gb.set_active_role("grammar")
    if kind == "lesson":
        gb.STATE["allowed"] = set()
        gb.STATE["fade"] = False
    for block in _filtered_blocks(blocks):
        renderer = RENDERERS.get(str(block.get("kind", "")))
        if renderer is None:
            raise RenderError(f"Unknown IrBlock kind {block.get('kind')!r}")
        renderer(doc, block, ctx)


def render_document(
    document: dict,
    tokens: dict,
    out_path: str | Path,
    *,
    assets_dir: str | Path | None = None,
    require_illustrations: bool = False,
    title: str | None = None,
    edition: str = "",
) -> Path:
    """Renders one compiled Layout IR document to DOCX through the Style v2 helpers."""
    content_width_cm = _check_document_contract(document, tokens)
    ctx = RenderContext(
        tokens=tokens,
        assets_roots=assets_roots(assets_dir),
        content_width_cm=content_width_cm,
        require_illustrations=require_illustrations,
    )
    if require_illustrations:
        missing = _missing_illustrations(document, ctx)
        if missing:
            raise RenderError(
                "--require-illustrations: no NetaYume picture found for "
                + ", ".join(missing)
                + " (searched --assets-dir, $IZUMI_BOOK_EXTERNAL_ASSETS and <repo>/assets)"
            )

    gb.reset_state()
    gb.set_book_title(title or BookConfig().book_title)
    doc = gb.setup_document()
    if edition:
        doc.core_properties.version = edition
    odd_page = document.get("medium") == "print"
    started = False
    kanji_by_lesson = _kanji_by_lesson(document)
    all_taught = "".join(kanji_by_lesson[key] for key in sorted(kanji_by_lesson))
    taught: list[str] = []
    for section in document.get("sections", []):
        kind = section.get("kind")
        if kind == "front_matter":
            gb.start_section(doc, "Mục lục · Nhân vật", first=not started, odd_page=odd_page)
            started = True
            gb.STATE["lesson"] = 0
        elif kind == "lesson":
            banner = next(
                (block for block in section.get("blocks", []) if block.get("kind") == "lesson_banner"),
                None,
            )
            if banner is not None:
                gb.start_section(
                    doc,
                    f"第{banner.get('lesson_no', 0)}課　{banner.get('title_jp', '')}",
                    lesson_no=banner.get("lesson_no"),
                    first=not started,
                    odd_page=odd_page,
                )
                started = True
        elif kind == "appendix":
            gb.start_section(doc, "付録　Phụ lục", first=not started, odd_page=odd_page)
            started = True
            gb.STATE["learned"] = set(all_taught)
        if kind == "lesson" and section.get("lesson_no") is not None:
            number = int(section["lesson_no"])
            earlier = "".join(
                kanji_by_lesson[key] for key in sorted(kanji_by_lesson) if key < number
            )
            gb.STATE["learned"] = set(earlier)
        _render_section(doc, section, ctx, taught)
        if kind == "lesson":
            taught.append(_lesson_kanji(section.get("blocks", [])))

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    saved = save_docx(doc, out)
    (saved.parent / "build_warnings.json").write_text(
        json.dumps(gb.WARNINGS, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return saved


def render_ir_file(
    ir_path: str | Path,
    tokens_path: str | Path,
    out_path: str | Path,
    *,
    assets_dir: str | Path | None = None,
    require_illustrations: bool = False,
    title: str | None = None,
    edition: str = "",
) -> Path:
    document = load_ir(ir_path)
    tokens = load_tokens(tokens_path)
    return render_document(
        document,
        tokens,
        out_path,
        assets_dir=assets_dir,
        require_illustrations=require_illustrations,
        title=title,
        edition=edition,
    )


def render_ir_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m izumi_book.renderer.render_ir",
        description="Render layout_ir.v1.json + design_tokens.v2.json to DOCX (Style v2 helpers).",
    )
    parser.add_argument("--ir", required=True, help="layout_ir.v1.json")
    parser.add_argument("--tokens", required=True, help="design_tokens.v2.json")
    parser.add_argument("--out", required=True, help="output .docx path")
    parser.add_argument("--assets-dir", default=None, help="NetaYume assets root (first priority)")
    parser.add_argument(
        "--require-illustrations",
        action="store_true",
        help="fail when a cue/culture picture is missing instead of drawing a placeholder",
    )
    parser.add_argument("--title", default=None, help="book title for footers (default: BookConfig)")
    parser.add_argument("--edition", default="", help="edition string for docx core properties")
    args = parser.parse_args(argv)
    try:
        saved = render_ir_file(
            args.ir,
            args.tokens,
            args.out,
            assets_dir=args.assets_dir,
            require_illustrations=args.require_illustrations,
            title=args.title,
            edition=args.edition,
        )
    except RenderError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Rendered {saved} (builder warnings: {len(gb.WARNINGS)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(render_ir_main())
