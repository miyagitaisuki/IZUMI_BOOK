# -*- coding: utf-8 -*-
"""DOCX post-processing: w:cantSplit enforcement and idempotent UD Digi Kyokasho NP fontTable.xml patching."""
from __future__ import annotations

import os
import shutil
import tempfile
import zipfile
from pathlib import Path

from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from .layout import apply_layout


def _cant_split_table(table) -> None:
    for row in table.rows:
        tr_pr = row._tr.get_or_add_trPr()
        if tr_pr.find(qn("w:cantSplit")) is None:
            tr_pr.append(OxmlElement("w:cantSplit"))
        for cell in row.cells:
            for nested in cell.tables:
                _cant_split_table(nested)


def ensure_all_tables_cant_split(doc) -> None:
    """Apply <w:cantSplit/> to every row of every table (including nested tables)."""
    for tbl in doc.tables:
        _cant_split_table(tbl)


def patch_font_table(docx_path: str | Path) -> None:
    """Idempotently register UD Digi Kyokasho NP, NP-R, NP-B in word/fontTable.xml."""
    out_path = Path(docx_path)
    tmp_dir = Path(tempfile.mkdtemp())
    try:
        extract_dir = tmp_dir / "unpacked"
        with zipfile.ZipFile(out_path, "r") as zin:
            zin.extractall(extract_dir)
        ft_path = extract_dir / "word" / "fontTable.xml"
        ft_xml = ft_path.read_text(encoding="utf-8")

        f1 = (
            '<w:font w:name="UD Digi Kyokasho NP">'
            '<w:altName w:val="UD Digi Kyokasho NP-R"/>'
            '<w:panose1 w:val="02020600000000000000"/>'
            '<w:charset w:val="80"/><w:family w:val="roman"/>'
            '<w:pitch w:val="variable"/></w:font>'
        )
        f2 = (
            '<w:font w:name="UD Digi Kyokasho NP-R">'
            '<w:charset w:val="80"/><w:family w:val="roman"/>'
            '<w:pitch w:val="variable"/></w:font>'
        )
        f3 = (
            '<w:font w:name="UD Digi Kyokasho NP-B">'
            '<w:charset w:val="80"/><w:family w:val="roman"/>'
            '<w:pitch w:val="variable"/></w:font>'
        )

        extra = ""
        if 'w:name="UD Digi Kyokasho NP"' not in ft_xml:
            extra += f1
        elif '<w:altName w:val="UD Digi Kyokasho NP-R"/>' not in ft_xml:
            ft_xml = ft_xml.replace(
                '<w:font w:name="UD Digi Kyokasho NP">',
                '<w:font w:name="UD Digi Kyokasho NP"><w:altName w:val="UD Digi Kyokasho NP-R"/>',
                1,
            )
        if 'w:name="UD Digi Kyokasho NP-R"' not in ft_xml:
            extra += f2
        if 'w:name="UD Digi Kyokasho NP-B"' not in ft_xml:
            extra += f3
        if extra:
            ft_xml = ft_xml.replace("</w:fonts>", extra + "</w:fonts>")
        ft_path.write_text(ft_xml, encoding="utf-8")

        tmp_zip = tmp_dir / "patched.docx"
        with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as zout:
            for root_dir, _, files in os.walk(extract_dir):
                for fn in files:
                    full = Path(root_dir) / fn
                    rel = full.relative_to(extract_dir).as_posix()
                    zout.write(full, rel)
        shutil.move(str(tmp_zip), str(out_path))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def save_docx(doc, out_path: str | Path) -> Path:
    """Run the layout pass, enforce w:cantSplit, save DOCX, and patch fontTable.xml."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    apply_layout(doc)
    ensure_all_tables_cant_split(doc)
    doc.save(str(out))
    patch_font_table(out)
    return out
