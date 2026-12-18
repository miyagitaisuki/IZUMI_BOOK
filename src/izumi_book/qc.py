"""14-Point Format Parity & Word XML Auditor for IZUMI BOOK."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

from .design import (
    BLUE,
    BLUE_DARK,
    BLUE_LIGHT,
    GREEN_WASH,
    LEGACY_BLUE,
    LEGACY_BLUE_LIGHT,
    LEGACY_RED,
    RED,
)

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = f"{{{W_NS}}}"
_BANNER_LEFT = {RED, LEGACY_RED}
_BANNER_RIGHT = {BLUE, BLUE_DARK, LEGACY_BLUE}
_HEADER_FILLS = {BLUE_LIGHT, GREEN_WASH, LEGACY_BLUE_LIGHT}

BANNED_LINGUISTIC_TERMS = (
    "主語",
    "目的語",
    "修飾語",
    "品詞",
    "活用形",
    "機能語",
    "受け手",
    "話し手",
)

# Any Japanese character followed by a brace: also catches kana{...}, empty and unclosed readings.
# The other branches: a kana reading after any other character (digit, letter, %, rare kanji), after a space,
# or in full-width braces. A choice such as {は・が} on its own is not a reading.
_JP = "ぁ-ヿ一-龯々〆ヶ"
_KANA = "ぁ-ゖァ-ヺ"
_UNPARSED_RUBY_RE = re.compile(
    rf"(?<![{_JP}])[{_JP}]+\{{[^}}\s]*\}}?"
    rf"|[^\s{{}}（(／/、・:：]\{{[^{{}}]*[{_KANA}][^{{}}]*\}}"
    rf"|[{_JP}\d]\s+\{{[^{{}}・]*[{_KANA}][^{{}}・]*\}}"
    r"|(?<![A-Za-z])[A-Z0-9Ａ-Ｚ０-９％℃]+\s+\{[^{}]*[ぁ-ゖァ-ヺ][^{}]*\}"
    rf"|[^\s{{}}（(／/、・:：]\s?｛[^｛｝・]*[{_KANA}][^｛｝・]*｝"
)
GOALS_PER_LESSON = 4
KANJI_PER_LESSON = 5
_BRACKET_SPEAKER_RE = re.compile(r"【[^】]{1,20}】")


@dataclass
class AuditReport:
    passed: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "errors": self.errors,
            "warnings": self.warnings,
            "stats": self.stats,
        }


def _style_names(zf: zipfile.ZipFile) -> dict[str, str]:
    """style ID -> style name (Word may rename the ID GT_Section to GTSection)."""
    if "word/styles.xml" not in zf.namelist():
        return {}
    out = {}
    for st in ET.fromstring(zf.read("word/styles.xml")).iter(f"{W}style"):
        name = st.find(f"{W}name")
        if name is not None:
            out[st.get(f"{W}styleId", "")] = name.get(f"{W}val", "")
    return out


def _fills(row: ET.Element) -> list[str | None]:
    out = []
    for tc in row.findall(f"{W}tc"):
        shd = tc.find(f"{W}tcPr/{W}shd")
        out.append(shd.get(f"{W}fill") if shd is not None else None)
    return out


def audit_structure(doc_root: ET.Element, names: dict[str, str], stats: dict[str, int]) -> tuple[list[str], list[str]]:
    """Publishing checks: will Word open it, is there a visible hierarchy, is the rhythm clean?"""
    errors: list[str] = []
    warnings: list[str] = []

    broken = 0
    for tc in doc_root.iter(f"{W}tc"):
        blocks = [c for c in tc if c.tag != f"{W}tcPr"]
        if not blocks or blocks[-1].tag != f"{W}p":
            broken += 1
    stats["cells_without_paragraph"] = broken
    if broken:
        errors.append(f"{broken} table cells do not end with a paragraph: Word reports the file as corrupted")

    body = doc_root.find(f"{W}body")
    blocks = list(body) if body is not None else []

    def style(p: ET.Element) -> str:
        ps = p.find(f"{W}pPr/{W}pStyle")
        return names.get(ps.get(f"{W}val", ""), ps.get(f"{W}val", "")) if ps is not None else "Normal"

    styles = [style(b) if b.tag == f"{W}p" else "" for b in blocks]
    stats["section_headings"] = styles.count("GT_Section")
    stats["lesson_titles"] = styles.count("GT_LessonTitle")

    banners = [
        i
        for i, b in enumerate(blocks)
        if b.tag == f"{W}tbl"
        and len(b.findall(f"{W}tr")) == 1
        and len(fl := _fills(b.find(f"{W}tr"))) == 2
        and fl[0] in _BANNER_LEFT
        and fl[1] in _BANNER_RIGHT
    ]
    stats["lesson_banners"] = len(banners)
    if banners and not stats["section_headings"]:
        errors.append("Flat hierarchy: lessons found but no GT_Section heading (style names lost?)")
    for i in banners:
        following = [k for k in range(i + 1, len(blocks)) if _collect_visible_text(blocks[k]).strip()][:1]
        if not following or styles[following[0]] != "GT_LessonTitle":
            errors.append("Lesson banner is not followed by its GT_LessonTitle")
        elif any(b.find(f"{W}pPr/{W}sectPr") is not None for b in blocks[i:following[0]]):
            errors.append("Lesson banner and its title are in different sections")

    touching = sum(1 for a, b in pairwise(blocks) if a.tag == b.tag == f"{W}tbl")
    stats["touching_tables"] = touching
    if touching:
        errors.append(f"{touching} pairs of tables touch: Word merges them into one grid")

    stray = 0
    for b, st in zip(blocks, styles):
        if b.tag != f"{W}p" or st == "GT_Spacer" or _collect_visible_text(b).strip():
            continue
        if not any(next(b.iter(f"{W}{t}"), None) is not None for t in ("drawing", "pict", "br", "sectPr", "object")):
            stray += 1
    stats["stray_empty_paragraphs"] = stray
    if stray:
        warnings.append(f"{stray} empty paragraphs used as spacing (save through postprocess.save_docx)")

    no_repeat = 0
    for tbl in doc_root.iter(f"{W}tbl"):
        rows = tbl.findall(f"{W}tr")
        cells = rows[0].findall(f"{W}tc") if rows else []
        labelled = [f for f, c in zip(_fills(rows[0]), cells) if _collect_visible_text(c).strip()] if rows else []
        if (len(rows) > 6 and len(cells) > 1 and labelled and all(f in _HEADER_FILLS for f in labelled)
                and rows[0].find(f"{W}trPr/{W}tblHeader") is None):
            no_repeat += 1
    if no_repeat:
        warnings.append(f"{no_repeat} long tables do not repeat their header row on the next page")
    return errors, warnings


def _collect_visible_text(root: ET.Element) -> str:
    return "".join(t.text or "" for t in root.iter(f"{W}t"))


def find_raw_ruby(text: str) -> list[str]:
    return _UNPARSED_RUBY_RE.findall(text)


def raw_ruby_in_docx(docx_path: str | Path) -> list[str]:
    """Raw ruby in the body, headers, footers and notes of a DOCX."""
    with zipfile.ZipFile(docx_path) as zf:
        zf.getinfo("word/document.xml")  # KeyError: not a Word document
        parts = [n for n in zf.namelist() if re.fullmatch(r"word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml", n)]
        return [m for n in sorted(parts) for m in find_raw_ruby(_collect_visible_text(ET.fromstring(zf.read(n))))]


def lesson_count_issues(contract: dict) -> list[str]:
    """The standard of 4 can-do goals and 5 kanji a lesson. The schema accepts other counts (books 2 and 4)."""
    return [f"lesson {contract['lesson_no']}: {len(contract[key])} {label}, the standard is {standard}"
            for key, label, standard in (("can_do_goals", "can-do goals", GOALS_PER_LESSON),
                                         ("kanji", "kanji", KANJI_PER_LESSON))
            if len(contract[key]) != standard]


def audit_docx(
    docx_path: str | Path,
    builder_warnings: list[str] | None = None,
    require_brand: str | None = "IZUMI BOOK",
    expect_thumb_tabs: bool = True,
) -> AuditReport:
    path = Path(docx_path)
    errors: list[str] = []
    warnings: list[str] = list(builder_warnings or [])
    stats: dict[str, int] = {}

    if not path.exists():
        return AuditReport(passed=False, errors=[f"File not found: {path}"], warnings=warnings, stats=stats)

    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        if "word/document.xml" not in names:
            return AuditReport(passed=False, errors=[f"Not a Word document: {path}"], warnings=warnings, stats=stats)

        # 1. fontTable.xml check
        if "word/fontTable.xml" not in names:
            errors.append("Missing word/fontTable.xml")
        else:
            ft_xml = zf.read("word/fontTable.xml").decode("utf-8", errors="replace")
            for font_name in ("UD Digi Kyokasho NP", "UD Digi Kyokasho NP-R", "UD Digi Kyokasho NP-B"):
                if f'w:name="{font_name}"' not in ft_xml:
                    errors.append(f"fontTable.xml missing font: {font_name}")

        # 2. settings.xml mirror/odd-even headers check
        if "word/settings.xml" in names:
            st_xml = zf.read("word/settings.xml").decode("utf-8", errors="replace")
            if "evenAndOddHeaders" not in st_xml:
                warnings.append("word/settings.xml missing evenAndOddHeaders (odd/even symmetry)")

        # 3. document.xml checks
        doc_root = ET.fromstring(zf.read("word/document.xml"))
        trs = list(doc_root.iter(f"{W}tr"))
        cant_split_ok = sum(
            1
            for tr in trs
            if (tr_pr := tr.find(f"{W}trPr")) is not None and tr_pr.find(f"{W}cantSplit") is not None
        )
        stats["table_rows"] = len(trs)
        stats["cant_split_rows"] = cant_split_ok
        if trs and cant_split_ok < len(trs):
            errors.append(f"w:cantSplit missing on {len(trs) - cant_split_ok}/{len(trs)} table rows")

        s_errors, s_warnings = audit_structure(doc_root, _style_names(zf), stats)
        errors += s_errors
        warnings += s_warnings

        rubies = list(doc_root.iter(f"{W}ruby"))
        stats["ruby_count"] = len(rubies)
        if len(rubies) == 0:
            warnings.append("No <w:ruby> furigana elements found in document.xml")

        full_text = _collect_visible_text(doc_root)
        unparsed = find_raw_ruby(full_text)
        if unparsed:
            errors.append(f"Unparsed {{ruby}} syntax in document text: {unparsed[:3]}")

        for term in BANNED_LINGUISTIC_TERMS:
            if term in full_text:
                errors.append(f"Banned linguistic meta-term found: {term}")

        # Check zero-padding regression (all 4 margins == 0 on non-kanji-box tables)
        zero_mar_cells = 0
        for tc in doc_root.iter(f"{W}tc"):
            tc_pr = tc.find(f"{W}tcPr")
            if tc_pr is None:
                continue
            tc_mar = tc_pr.find(f"{W}tcMar")
            if tc_mar is None:
                continue
            vals = [e.get(f"{W}w") for e in tc_mar]
            if vals and all(v == "0" for v in vals):
                # Kanji write boxes intentionally use (0,0,0,0) with empty text
                cell_txt = _collect_visible_text(tc).strip()
                if cell_txt:
                    zero_mar_cells += 1
        if zero_mar_cells > 0:
            errors.append(f"Detected {zero_mar_cells} non-empty table cells with 0 dxa margins (possible float cm bug)")

        # 4. Headers & Footers (thumb tabs + brand)
        header_files = sorted(n for n in names if n.startswith("word/header") and n.endswith(".xml"))
        footer_files = sorted(n for n in names if n.startswith("word/footer") and n.endswith(".xml"))
        thumb_tabs = 0
        for hf in header_files:
            h_xml = zf.read(hf).decode("utf-8", errors="replace")
            if "ThumbTab" in h_xml or "C8102E" in h_xml:
                thumb_tabs += 1
        stats["thumb_tab_headers"] = thumb_tabs
        if expect_thumb_tabs and thumb_tabs == 0:
            errors.append("No red ThumbTab headers found")

        footer_texts = [
            _collect_visible_text(ET.fromstring(zf.read(ff))) for ff in footer_files
        ]
        joined_footers = " | ".join(footer_texts)
        if require_brand and require_brand not in joined_footers:
            errors.append(f"Required brand {require_brand!r} not found in footers")

        # 5. Bracket dialogue anti-pattern
        if _BRACKET_SPEAKER_RE.search(full_text):
            # Only warn if used as dialogue line prefix like 【ミン】
            for m in _BRACKET_SPEAKER_RE.findall(full_text):
                if m in ("【ミン】", "【ゆい】", "【ジョン】", "【リー】"):
                    warnings.append(f"Possible bracket dialogue anti-pattern: {m}")

    passed = len(errors) == 0 and len(warnings) == 0
    return AuditReport(passed=passed, errors=errors, warnings=warnings, stats=stats)
