"""Render DOCX files with Microsoft Word and check the printed pages (local tool, Windows only).

    python scripts/render_check.py dist/b04/*.docx --out <temp dir> [--sheet]

For each file: can Word open it, how many pages, and which pages are blank, nearly empty,
overflow the text area or end with a stranded heading. `--sheet` also writes contact sheets
(12 pages per PNG) so the book can be reviewed by eye.

Needs `pywin32` and `pymupdf`. PyMuPDF is AGPL: keep it in this local script, never import it
from src/izumi_book (docs/UPGRADE_ARCHITECTURE_PLAN.md, section 6).
"""
from __future__ import annotations

import argparse
import glob
import io
import sys
import zipfile
from pathlib import Path

CM = 72 / 2.54
INNER, OUTER, TOP, BOTTOM, PAGE_W, PAGE_H = (v * CM for v in (2.4, 1.9, 2.0, 2.0, 21.0, 29.7))
OVERFLOW_TOLERANCE = 6  # pt
HANGING_TOLERANCE = 20  # pt: Word hangs one closing mark past the right margin (Japanese line breaking)
HANGING_MARKS = ".,。、，．」』）］】？！"
HEADING_MIN_PT = 13.5


def export_pdfs(files: list[Path], out_dir: Path) -> dict[Path, Path | str]:
    import win32com.client

    result: dict[Path, Path | str] = {}
    word = win32com.client.DispatchEx("Word.Application")  # own instance: never touches open documents
    try:
        word.Visible = False
        word.DisplayAlerts = 0
        for f in files:
            pdf = out_dir / f"{f.stem}.pdf"
            pdf.unlink(missing_ok=True)  # never check a PDF left over from an earlier run
            try:
                doc = word.Documents.Open(str(f), ReadOnly=True, AddToRecentFiles=False)
                doc.ExportAsFixedFormat(str(pdf), 17)
                doc.Close(0)
                result[f] = pdf if pdf.exists() else "Word reported success but wrote no PDF"
            except Exception as exc:  # noqa: BLE001  (pywintypes.com_error; one bad file must not stop the rest)
                result[f] = str(exc)
    finally:
        word.Quit()
    return result


def has_mirror_margins(docx: Path) -> bool:
    with zipfile.ZipFile(docx) as zf:
        return b"<w:mirrorMargins" in zf.read("word/settings.xml")


def check_pages(pdf, mirror: bool = True) -> tuple[list[str], list[str]]:
    errors, notes = [], []
    last = len(pdf)
    for no, page in enumerate(pdf, 1):
        odd = no % 2 == 1 or not mirror
        left, right = (INNER, PAGE_W - OUTER) if odd else (OUTER, PAGE_W - INNER)
        lines = []
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                raw = "".join(s["text"] for s in line["spans"])
                text = raw.strip()
                x0, y0, x1, y1 = line["bbox"]
                x1 -= (len(raw) - len(raw.rstrip(" "))) * 0.25 * line["spans"][-1]["size"]  # trailing blanks
                if text and y0 > TOP - 20 and y1 < PAGE_H - BOTTOM + 6 and x1 > left - 60 and x0 < right:
                    in_tab = x1 < left - 4 or x0 > right + 4  # the lesson tab sits in the outer margin
                    if not in_tab:
                        lines.append((x0, y0, x1, y1, text, max(s["size"] for s in line["spans"])))
        drawn = [i["bbox"] for i in page.get_image_info()]
        if not lines and not drawn:
            notes.append(f"p{no}: blank")
            continue
        wide = [t for x0, _, x1, _, t, _ in lines if x0 < left - OVERFLOW_TOLERANCE
                or x1 > right + (HANGING_TOLERANCE if t[-1] in HANGING_MARKS else OVERFLOW_TOLERANCE)]
        if wide:
            errors.append(f"p{no}: text outside the margins: {wide[0][:30]!r}")
        bottom = max([ln[3] for ln in lines] + [b[3] for b in drawn])
        if bottom < PAGE_H * 0.3 and no != last:
            notes.append(f"p{no}: less than 30% used")
        if lines:
            tail = max(lines, key=lambda ln: ln[1])
            size_jump = tail[5] >= HEADING_MIN_PT and tail[4][:1].isdigit() and "　" in tail[4]
            if size_jump and tail[3] > PAGE_H * 0.8 and not any(b[3] > tail[3] for b in drawn):
                notes.append(f"p{no}: may end with a heading: {tail[4][:30]!r}")
    return errors, notes


def write_sheets(pdf, stem: str, out_dir: Path, per_sheet: int = 12, cols: int = 6, dpi: int = 60) -> None:
    from PIL import Image

    for start in range(0, len(pdf), per_sheet):
        pages = [Image.open(io.BytesIO(pdf[i].get_pixmap(dpi=dpi).tobytes("png")))
                 for i in range(start, min(start + per_sheet, len(pdf)))]
        w, h = pages[0].size
        sheet = Image.new("RGB", (cols * (w + 8), -(-len(pages) // cols) * (h + 8)), "#777777")
        for k, im in enumerate(pages):
            sheet.paste(im, ((k % cols) * (w + 8) + 4, (k // cols) * (h + 8) + 4))
        sheet.save(out_dir / f"{stem}_p{start + 1:03d}.png")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("docx", nargs="+", help="DOCX files (globs allowed)")
    ap.add_argument("--out", required=True, type=Path, help="Folder for PDFs and contact sheets (keep it outside the repo)")
    ap.add_argument("--sheet", action="store_true", help="Write contact sheets")
    args = ap.parse_args()
    import pymupdf

    sys.stdout.reconfigure(encoding="utf-8")
    files = [Path(f).resolve() for pattern in args.docx for f in (glob.glob(pattern) or [pattern])]
    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    failed = False
    for src, pdf_path in export_pdfs(files, out_dir).items():
        if isinstance(pdf_path, str):
            print(f"FAIL {src.name}: Word cannot open it ({pdf_path})")
            failed = True
            continue
        with pymupdf.open(pdf_path) as pdf:
            errors, notes = check_pages(pdf, has_mirror_margins(src))
            print(f"{'FAIL' if errors else 'OK'} {src.name}: {len(pdf)} pages")
            for msg in errors:
                print(f"  ERROR {msg}")
            for msg in notes:
                print(f"  note  {msg}")
            failed |= bool(errors)
            if args.sheet:
                write_sheets(pdf, src.stem, out_dir)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
