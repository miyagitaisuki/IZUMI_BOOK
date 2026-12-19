"""Codify a reference DOCX booklet into editable JSON data + IZUMI BOOK builder.

Extracts content only: Japanese text, <w:ruby> furigana (as 漢字{かんじ}), paragraph styles
(resolved by name), inline emphasis, images, table structure and column widths. The look is
not stored here: `izumi_book.compose` renders the blocks with the shared design system.
"""
from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from izumi_book.builder import STYLE_SPECS

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W_NS}
W = f"{{{W_NS}}}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

KNOWN_GT_STYLES = set(STYLE_SPECS.keys())


CODIFY_WARNINGS: list[str] = []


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
                    CODIFY_WARNINGS.append("ruby thiếu <w:rubyBase>: lấy reading thay base, có thể mất kanji")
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


def _style_names(zf: zipfile.ZipFile) -> dict[str, str]:
    """Map style ID -> style name.

    w:pStyle holds an *ID*. Word rewrites GT_Section to the ID "GTSection" when it saves a file,
    so IDs must be resolved through styles.xml or the whole hierarchy collapses to GT_Body.
    """
    out = {}
    for st in ET.fromstring(zf.read("word/styles.xml")).findall("w:style", NS):
        name = st.find("w:name", NS)
        if name is not None:
            out[st.attrib.get(f"{W}styleId", "")] = name.attrib.get(f"{W}val", "")
    return out


def _get_p_style(p: ET.Element, names: dict[str, str]) -> str:
    pStyle = p.find("./w:pPr/w:pStyle", NS)
    if pStyle is None:
        return "GT_Body"
    sid = pStyle.attrib.get(f"{W}val", "GT_Body")
    return names.get(sid, sid)


def _flag(rpr: ET.Element, tag: str) -> bool:
    el = rpr.find(f"w:{tag}", NS)
    return el is not None and el.attrib.get(f"{W}val", "1") not in ("0", "false", "none")


def _extract_runs(p: ET.Element) -> list | None:
    """Direct bold / italic / colour merged into [[text, {fmt}], ...]; None when there is none."""
    runs: list = []
    direct = [r for child in p for r in ([child] if child.tag == f"{W}r" else
                                         child.findall("w:r", NS) if child.tag == f"{W}hyperlink" else [])]
    for r in direct:
        text = _extract_run_text(r)
        if not text:
            continue
        rpr = r.find("w:rPr", NS)
        if rpr is None:
            rpr = r.find("./w:ruby/w:rubyBase/w:r/w:rPr", NS)
        fmt = {}
        if rpr is not None:
            if _flag(rpr, "b"):
                fmt["b"] = True
            if _flag(rpr, "i"):
                fmt["i"] = True
            color = rpr.find("w:color", NS)
            if color is not None and color.attrib.get(f"{W}val", "auto").upper() not in ("AUTO", "000000"):
                fmt["color"] = color.attrib[f"{W}val"].upper()
        if runs and runs[-1][1] == fmt:
            runs[-1][0] += text
        else:
            runs.append([text, fmt])
    return runs if any(f for _, f in runs) else None


def _para_block(p: ET.Element, names: dict[str, str], default: str) -> dict:
    st = _get_p_style(p, names)
    if st.replace("_", "").startswith("GT") and st not in KNOWN_GT_STYLES:
        CODIFY_WARNINGS.append(f"style lạ {st!r}: hạ về {default}, có thể mất phân cấp")
    out = {"style": st if st in KNOWN_GT_STYLES else default, "text": _extract_paragraph_text(p)}
    runs = _extract_runs(p)
    if runs:
        out["runs"] = runs
    return out


def _extract_images(p: ET.Element, zf: zipfile.ZipFile, rels: dict[str, str], media_dir: Path | None) -> list[dict]:
    out = []
    for blip in p.iter(f"{A}blip"):
        target = rels.get(blip.attrib.get(f"{R}embed", ""))
        if not target or media_dir is None:
            CODIFY_WARNINGS.append("có ảnh không trích được")
            continue
        media_dir.mkdir(parents=True, exist_ok=True)
        name = Path(target).name
        (media_dir / name).write_bytes(zf.read("word/" + target.removeprefix("/word/")))
        extent = p.find(f".//{WP}extent")
        doc_pr = p.find(f".//{WP}docPr")
        out.append({
            "type": "img",
            "src": f"{media_dir.name}/{name}",
            "w_cm": round(int(extent.attrib["cx"]) / 360000, 2) if extent is not None else None,
            "alt": doc_pr.attrib.get("descr", "") if doc_pr is not None else "",
        })
    return out


def _has_sect_break(p: ET.Element) -> bool:
    return p.find("./w:pPr/w:sectPr", NS) is not None


def _extract_table(tbl: ET.Element, names: dict[str, str]) -> dict:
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
            if next(tc.iter(f"{A}blip"), None) is not None:
                CODIFY_WARNINGS.append("ảnh nằm trong ô bảng: chưa hỗ trợ, cần chèn lại tay")
            paras = [_para_block(p, names, "GT_TableText") for p in tc.findall("w:p", NS)]
            cells.append({"fill": fill, "span": span, "paras": paras})
        if cells:
            rows.append(cells)
    widths = [round(int(g.attrib.get(f"{W}w", "0")) / 567, 2) for g in tbl.findall("./w:tblGrid/w:gridCol", NS)]
    return {"type": "table", "widths_cm": widths, "rows": rows}


def extract_docx_blocks(docx_path: Path, media_dir: Path | None = None) -> list[dict]:
    with zipfile.ZipFile(docx_path, "r") as zf:
        return _extract_blocks(zf, media_dir)


def _extract_blocks(zf: zipfile.ZipFile, media_dir: Path | None) -> list[dict]:
    root = ET.fromstring(zf.read("word/document.xml"))
    names = _style_names(zf)
    rels = {r.attrib["Id"]: r.attrib["Target"] for r in ET.fromstring(zf.read("word/_rels/document.xml.rels"))}
    body = root.find("w:body", NS)
    blocks: list[dict] = []
    for el in body:
        tag = el.tag
        if tag == f"{W}p":
            blocks.extend(_extract_images(el, zf, rels, media_dir))
            blk = _para_block(el, names, "GT_Body")
            txt = blk["text"]
            sect_break = _has_sect_break(el)
            if not txt.strip() and not sect_break:
                continue
            blocks.append({"type": "p", **blk, "sect_break": sect_break})
        elif tag == f"{W}tbl":
            tbl_data = _extract_table(el, names)
            if tbl_data["rows"]:
                blocks.append(tbl_data)
    return blocks


BUILDER_TEMPLATE = '''# -*- coding: utf-8 -*-
"""IZUMI BOOK Cuốn {book_num} ({level}): content in booklet{book_num}_data.json, design in izumi_book.compose."""
from pathlib import Path

from izumi_book.compose import compose_booklet

HERE = Path(__file__).resolve().parent

if __name__ == "__main__":
    compose_booklet(
        HERE / "booklet{book_num}_data.json",
        HERE.parent.parent / "dist" / "b{book_pad}" / "Giao_trinh_Cuon{book_num}_Hoan_chinh.docx",
        book_title="IZUMI BOOK　Cuốn {book_num}",
        learned_kanji="{learned_kanji}",
    )
'''


BOOK_TAUGHT_KANJI: dict[int, str] = {
    1: "",
    2: "山田日月火水木土一二三四五六七八九十",
    3: "百千万円年上下中半分人子女男目口耳手足力父母先生学校友本毎何前後外左右東西南北名入切喫国多大好安寒履店急掃時暑服犬病痛着自茶行親買車転辞近遊達金長院除電静頭食高髪",
    4: "牛馬魚貝雨天気車門午歌大小高安新古長多少早行来食見入出立書言飲話読語間聞道週買休時乾予京今会作全写切刺刻助勉単味和員図報変夜好嫌季宿寺川帽店度弁強弾当得忘忙思意所持捨撮文料明映昨晴暇暑暖曇曜有服朝末杯枚正汁決泳洗海涼渡温濯物理画番白真眼着短社神空符箸節簡紅紙美肉苦茶菜葉試資賑起身転近返速遅運部都野金釣鏡降難電青面題願館験鮮",
    5: "今会社店駅花国白空電住所京都府県市区町村明暗遠近強弱重軽太細広短良悪正低変赤青黒",
    6: "丈無誰貼",
    7: "季節春夏秋冬暑寒暖涼体頭顔首心声病薬科内朝昼夜夕方晩計曜以度止歩走起持待借貸始終",
    8: "活回主色形品民服犬同米料理肉鳥野菜茶飯味代使作化信進送返洗注場建物院館堂室工図号",
    9: "漢字文教勉習英考研究問題試験質合答用紙意引開閉去死集知売説思交通動乗降運転帰発着",
    10: "特別同各自主真最急必",
    11: "",
    12: "敗成功賛反規則禁煙割領収冷届預決増減直治困眠苦恥怖祈祝贈戻迷慣喜驚泣踊選頼断許謝",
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

    blocks = extract_docx_blocks(docx_path, out_dir / "media")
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
    for w in CODIFY_WARNINGS:
        print(f"[codify warning] {w}")
    print(f"Codified B{args.book:02d}: {data_path} + {builder_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
