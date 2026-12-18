# -*- coding: utf-8 -*-
"""Codify a reference DOCX booklet into editable JSON data + IZUMI BOOK builder.

Preserves all Japanese text, <w:ruby> furigana (as 漢字{かんじ}), paragraph styles,
and tables, while rebuilding cleanly through `izumi_book.builder` and
`izumi_book.postprocess.save_docx` so output passes 14-point Format Parity QC.
"""
from __future__ import annotations

import argparse
import json
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from izumi_book.builder import STYLE_SPECS

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W_NS}
W = f"{{{W_NS}}}"

KNOWN_GT_STYLES = set(STYLE_SPECS.keys())


RUBY_WARNINGS: list[str] = []


def _extract_run_text(el: ET.Element) -> str:
    """Extract text from a <w:r> or <w:ruby> element, converting ruby to base{rt}."""
    parts: list[str] = []
    for child in el:
        tag = child.tag
        if tag == f"{W}ruby":
            rt_el = child.find("w:rt", NS)
            rb_el = child.find("w:rubyBase", NS)
            rt = "".join(t.text or "" for t in rt_el.findall(".//w:t", NS)) if rt_el is not None else ""
            rb = "".join(t.text or "" for t in rb_el.findall(".//w:t", NS)) if rb_el is not None else ""
            if rb and rt:
                parts.append(f"{rb}{{{rt}}}")
            else:
                if rt and not rb:
                    RUBY_WARNINGS.append("ruby thiếu <w:rubyBase>: lấy reading thay base, có thể mất kanji")
                parts.append(rb or rt)
        elif tag == f"{W}t":
            parts.append(child.text or "")
        elif tag == f"{W}tab":
            parts.append("\t")
        elif tag == f"{W}br":
            parts.append("\n")
    return "".join(parts)


def _extract_paragraph_text(p: ET.Element) -> str:
    parts: list[str] = []
    for child in p:
        if child.tag == f"{W}r":
            parts.append(_extract_run_text(child))
        elif child.tag == f"{W}hyperlink":
            for r in child.findall("w:r", NS):
                parts.append(_extract_run_text(r))
    return "".join(parts)


def _get_p_style(p: ET.Element) -> str:
    pStyle = p.find("./w:pPr/w:pStyle", NS)
    if pStyle is not None:
        return pStyle.attrib.get(f"{W}val", "GT_Body")
    return "GT_Body"


def _has_sect_break(p: ET.Element) -> bool:
    return p.find("./w:pPr/w:sectPr", NS) is not None


def _extract_table(tbl: ET.Element) -> dict:
    rows = []
    for tr in tbl.findall("w:tr", NS):
        cells = []
        for tc in tr.findall("w:tc", NS):
            shd = tc.find("./w:tcPr/w:shd", NS)
            fill = shd.attrib.get(f"{W}fill") if shd is not None else None
            if fill in ("auto", "FFFFFF", "ffffff", None):
                fill = None
            grid_span = tc.find("./w:tcPr/w:gridSpan", NS)
            span = int(grid_span.attrib.get(f"{W}val", "1")) if grid_span is not None else 1
            paras = []
            for p in tc.findall("w:p", NS):
                st = _get_p_style(p)
                txt = _extract_paragraph_text(p)
                paras.append({"style": st if st in KNOWN_GT_STYLES else "GT_TableText", "text": txt})
            cells.append({"fill": fill, "span": span, "paras": paras})
        if cells:
            rows.append(cells)
    return {"type": "table", "rows": rows}


def extract_docx_blocks(docx_path: Path) -> list[dict]:
    with zipfile.ZipFile(docx_path, "r") as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
    body = root.find("w:body", NS)
    blocks: list[dict] = []
    for el in body:
        tag = el.tag
        if tag == f"{W}p":
            st = _get_p_style(el)
            txt = _extract_paragraph_text(el)
            sect_break = _has_sect_break(el)
            if not txt.strip() and not sect_break:
                continue
            blocks.append({
                "type": "p",
                "style": st if st in KNOWN_GT_STYLES else "GT_Body",
                "text": txt,
                "sect_break": sect_break,
            })
        elif tag == f"{W}tbl":
            tbl_data = _extract_table(el)
            if tbl_data["rows"]:
                blocks.append(tbl_data)
    return blocks


BUILDER_TEMPLATE = '''# -*- coding: utf-8 -*-
"""Auto-codified IZUMI BOOK builder for Booklet {book_num} ({level})."""
from __future__ import annotations

import json
import re
from pathlib import Path

from izumi_book.builder import (
    BLUE_DARK,
    CONTENT_W,
    RUBY_RE,
    WARNINGS,
    _clear,
    cell_borders,
    cell_margins,
    para,
    reset_state,
    set_book_title,
    set_col_widths,
    set_lesson,
    setup_document,
    shade,
    start_section,
)
from izumi_book.postprocess import save_docx

BOOK_NUM = {book_num}
BOOK_TITLE = "IZUMI BOOK　Cuốn {book_num}"
HERE = Path(__file__).resolve().parent
DATA_PATH = HERE / "booklet{book_num}_data.json"
OUT_PATH = (HERE.parent.parent / "dist" / "b{book_pad}" / "Giao_trinh_Cuon{book_num}_Hoan_chinh.docx").resolve()

LINE = (4, "9DB7D9")


def _collect_ruby_words(blocks: list[dict]) -> list[str]:
    words: set[str] = set()
    for blk in blocks:
        if blk["type"] == "p":
            for m in RUBY_RE.finditer(blk["text"]):
                words.add(m.group(1))
        elif blk["type"] == "table":
            for r in blk["rows"]:
                for c in r:
                    for p_data in c.get("paras", []):
                        for m in RUBY_RE.finditer(p_data.get("text", "")):
                            words.add(m.group(1))
    return sorted(words)


def _detect_lesson_section(text: str, current_lesson: int, is_title: bool, max_lesson: int) -> tuple[bool, int | None, int]:
    """Return (should_start_section, lesson_no_or_none, updated_lesson_idx)."""
    m = re.search(r"第\\s*(\\d{{1,2}})\\s*課", text)
    if m and len(text.strip()) < 80:
        n = int(m.group(1))
        if n > current_lesson:
            return True, n, n
        return False, None, current_lesson
    if ("付録" in text or "ふろく" in text) and len(text.strip()) < 50 and "：" not in text:
        if current_lesson >= max_lesson:
            return True, None, current_lesson + 1
    if is_title:
        if "目次" not in text and "もくじ" not in text and "nhân vật" not in text.lower() and "人物" not in text:
            nxt = current_lesson + 1
            sec_no = nxt if 1 <= nxt <= max_lesson else None
            return True, sec_no, nxt
    return False, None, current_lesson


def build() -> Path:
    reset_state()
    set_book_title(BOOK_TITLE)
    doc = setup_document()
    blocks = json.loads(DATA_PATH.read_text(encoding="utf-8"))

    # Keep furigana/bare-kanji checking active (check=True) while allowing ruby-annotated terms from source.
    extra_words = _collect_ruby_words(blocks)
    max_lesson = max(
        (int(m) for blk in blocks if blk["type"] == "p" for m in re.findall(r"第\\s*(\\d{{1,2}})\\s*課", blk["text"])),
        default=8,
    )
    learned_kanji = "{learned_kanji}"
    # fade=False: rebuild must re-draw every ruby present in the source DOCX faithfully.
    set_lesson(2, {{
        1: {{"kanji": learned_kanji, "vocab": [], "extra": []}},
        2: {{"kanji": "", "vocab": [], "extra": extra_words}},
    }}, fade=False)

    started_first = False
    lesson_idx = 0

    def _open_section(sec_no: int | None) -> None:
        nonlocal started_first
        if not started_first:
            start_section(doc, BOOK_TITLE, lesson_no=sec_no, first=True)
            started_first = True
        else:
            start_section(doc, BOOK_TITLE, lesson_no=sec_no, odd_page=False)

    for blk in blocks:
        if blk["type"] == "p":
            txt = blk["text"]
            st = blk["style"]
            should_start, sec_no, lesson_idx = _detect_lesson_section(
                txt, lesson_idx, is_title=(st == "GT_LessonTitle"), max_lesson=max_lesson
            )
            if should_start:
                _open_section(sec_no)
            elif not started_first:
                _open_section(None)
            if txt.strip():
                is_ph = (st == "GT_Placeholder" or txt.strip().startswith("[HÌNH"))
                para(doc, st, txt, check=not is_ph)
        elif blk["type"] == "table":
            rows = blk["rows"]
            banner_txt = " ".join(p.get("text", "") for r in rows for c in r for p in c.get("paras", [])).strip()
            should_start, sec_no, lesson_idx = _detect_lesson_section(banner_txt, lesson_idx, is_title=False, max_lesson=max_lesson)
            if should_start:
                _open_section(sec_no)
            elif not started_first:
                _open_section(None)
            ncols = max(sum(c.get("span", 1) for c in r) for r in rows)
            if ncols <= 0:
                continue
            # Column widths weighted by content length so narrow columns (e.g. "Bài")
            # don't waste space; each column keeps at least 12% of the content width.
            col_len = [0] * ncols
            for r_data in rows:
                cur = 0
                for cell_data in r_data:
                    if cur >= ncols:
                        break
                    txt = max((len(p.get("text", "")) for p in cell_data.get("paras", [])), default=0)
                    col_len[cur] = max(col_len[cur], txt)
                    cur += min(cell_data.get("span", 1), ncols - cur)
            total = sum(col_len) or ncols
            widths = [max(CONTENT_W * (l / total), CONTENT_W * 0.12) for l in col_len]
            scale = CONTENT_W / sum(widths)
            widths = [w * scale for w in widths]
            tbl = doc.add_table(rows=len(rows), cols=ncols)
            set_col_widths(tbl, widths)
            for r_idx, r_data in enumerate(rows):
                c_cursor = 0
                for cell_data in r_data:
                    if c_cursor >= ncols:
                        break
                    span = min(cell_data.get("span", 1), ncols - c_cursor)
                    cell = tbl.cell(r_idx, c_cursor)
                    if span > 1:
                        cell.merge(tbl.cell(r_idx, c_cursor + span - 1))
                    cell_margins(cell, top=60, bottom=60, left=100, right=100)
                    cell_borders(cell, top=LINE, bottom=LINE, left=LINE, right=LINE)
                    if cell_data.get("fill"):
                        shade(cell, cell_data["fill"])
                    _clear(cell)
                    paras = cell_data.get("paras") or [{{"style": "GT_TableText", "text": ""}}]
                    wrote = False
                    for p_data in paras:
                        ptxt = p_data.get("text", "")
                        if not ptxt.strip():
                            continue  # skip empty spacer paragraphs (thừa hàng)
                        pst = p_data.get("style", "GT_TableText")
                        is_ph = (pst == "GT_Placeholder" or ptxt.strip().startswith("[HÌNH"))
                        kw = {{}}
                        # Emphasize grammar-pattern cells: first column of a multi-column
                        # table whose text looks like a conjugation/pattern formula.
                        if (
                            c_cursor == 0
                            and ncols >= 3
                            and not cell_data.get("fill")
                            and len(ptxt.strip()) <= 60
                            and any(ch in ptxt for ch in "＋／→〜~［[")
                        ):
                            kw = {{"bold": True, "color": BLUE_DARK}}
                        para(cell, pst, ptxt, check=not is_ph, **kw)
                        wrote = True
                    if not wrote:
                        para(cell, "GT_TableText", "")
                    c_cursor += span

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    save_docx(doc, OUT_PATH)
    (OUT_PATH.parent / "build_warnings.json").write_text(
        json.dumps(WARNINGS, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Đã lưu {{OUT_PATH}} (builder warnings: {{len(WARNINGS)}})")
    return OUT_PATH


if __name__ == "__main__":
    build()
'''


BOOK_TAUGHT_KANJI: dict[int, str] = {
    1: "",
    2: "山田日月火水木土一二三四五六七八九十",
    3: "百千万円年上下中半分人子女男目口耳手足力父母先生学校友本毎何前後外左右東西南北名入切喫国多大好安寒履店急掃時暑服犬病痛着自茶行親買車転辞近遊達金長院除電静頭食高髪",
    4: "牛馬魚貝雨天気車門午歌大小高安新古長多少早行来食見入出立書言飲話読語間聞道週買休時乾予京今会作全写切刺刻助勉単味和員図報変夜好嫌季宿寺川帽店度弁強弾当得忘忙思意所持捨撮文料明映昨晴暇暑暖曇曜有服朝末杯枚正汁決泳洗海涼渡温濯物理画番白真眼着短社神空符箸節簡紅紙美肉苦茶菜葉試資賑起身転近返速遅運部都野金釣鏡降難電青面題願館験鮮",
    5: "今会社店駅花国白空電住所京都府県市区町村明暗遠近強弱重軽太細広短良悪正低変赤青黒",
    6: "特別有便利不切元好急映画音楽歌写真旅世界人仕事銀員医花者働屋産業林森地池海洋雪光台風",
}
STRUCT_KANJI = "第課例付録漢字音訓読書目次"


def _learned_kanji_for_book(book_num: int) -> str:
    chars = list(STRUCT_KANJI)
    for k in range(1, book_num + 1):
        for ch in BOOK_TAUGHT_KANJI.get(k, ""):
            if ch not in chars:
                chars.append(ch)
    return "".join(chars)


def codify(docx_path: Path, book_num: int, level: str = "N5") -> tuple[Path, Path]:
    book_pad = f"{book_num:02d}"
    out_dir = Path("booklets") / f"b{book_pad}"
    out_dir.mkdir(parents=True, exist_ok=True)

    blocks = extract_docx_blocks(docx_path)
    data_path = out_dir / f"booklet{book_num}_data.json"
    data_path.write_text(json.dumps(blocks, ensure_ascii=False, indent=2), encoding="utf-8")

    builder_path = out_dir / f"build_booklet{book_num}.py"
    builder_path.write_text(
        BUILDER_TEMPLATE.format(
            book_num=book_num,
            book_pad=book_pad,
            level=level,
            learned_kanji=_learned_kanji_for_book(book_num),
        ),
        encoding="utf-8",
    )
    return data_path, builder_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Codify a DOCX booklet into IZUMI BOOK data + builder")
    parser.add_argument("docx_path", type=Path, help="Source reference DOCX file")
    parser.add_argument("--book", type=int, required=True, help="Booklet number (e.g. 2)")
    parser.add_argument("--level", default="N5", help="JLPT level (default: N5)")
    args = parser.parse_args()
    data_path, builder_path = codify(args.docx_path, args.book, args.level)
    for w in RUBY_WARNINGS:
        print(f"[codify warning] {w}")
    print(f"Codified B{args.book:02d}: {data_path} + {builder_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
