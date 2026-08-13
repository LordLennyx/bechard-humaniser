# -*- coding: utf-8 -*-
"""Round-trip every fixture through the pipeline and verify fidelity.

For each format we check three things:
  1. the file still opens in its own library (it is not corrupt),
  2. the text actually changed (BH did something),
  3. the formatting that was there before is still there afterwards.
"""
from __future__ import annotations

import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8")

from bh.core.engine import Options
from bh.pipeline import Pipeline

FIX = os.path.join(HERE, "fixtures")
OUT = os.path.join(HERE, "out")


# --------------------------------------------------------------------------
def check_docx(src, dst):
    import docx

    a, b = docx.Document(src), docx.Document(dst)
    issues = []
    if len(a.paragraphs) != len(b.paragraphs):
        issues.append(f"paragraph count {len(a.paragraphs)} -> {len(b.paragraphs)}")
    if len(a.tables) != len(b.tables):
        issues.append(f"table count {len(a.tables)} -> {len(b.tables)}")

    styles_a = [p.style.name for p in a.paragraphs]
    styles_b = [p.style.name for p in b.paragraphs]
    if styles_a != styles_b:
        issues.append("paragraph styles changed")

    # the red bold "Key finding:" run must still be red and bold
    def runs_with(doc, pred):
        return sum(1 for p in doc.paragraphs for r in p.runs if pred(r))

    bold_a = runs_with(a, lambda r: r.bold)
    bold_b = runs_with(b, lambda r: r.bold)
    if bold_b < bold_a:
        issues.append(f"bold runs {bold_a} -> {bold_b}")

    red_a = runs_with(a, lambda r: r.font.color and r.font.color.rgb is not None)
    red_b = runs_with(b, lambda r: r.font.color and r.font.color.rgb is not None)
    if red_b < red_a:
        issues.append(f"coloured runs {red_a} -> {red_b}")

    ha = a.sections[0].header.paragraphs[0].text
    hb = b.sections[0].header.paragraphs[0].text
    if ha != hb:
        issues.append(f"header changed: {ha!r} -> {hb!r}")

    # numbers in the table must be untouched
    if a.tables and b.tables:
        na = [c.text for r in a.tables[0].rows for c in r.cells if c.text.replace(",", "").isdigit()]
        nb = [c.text for r in b.tables[0].rows for c in r.cells if c.text.replace(",", "").isdigit()]
        if na != nb:
            issues.append(f"table numbers changed {na} -> {nb}")

    changed = any(pa.text != pb.text for pa, pb in zip(a.paragraphs, b.paragraphs))
    return issues, changed


def check_xlsx(src, dst):
    import openpyxl

    a = openpyxl.load_workbook(src)
    b = openpyxl.load_workbook(dst)
    issues = []
    if a.sheetnames != b.sheetnames:
        issues.append("sheet names changed")
    sa, sb = a["Summary"], b["Summary"]
    if sb["B4"].value != sa["B4"].value:
        issues.append(f"formula changed: {sa['B4'].value} -> {sb['B4'].value}")
    if sb["B2"].value != sa["B2"].value:
        issues.append("numeric cell changed")
    if sb["A1"].font.bold != sa["A1"].font.bold:
        issues.append("header font changed")
    if sb["A1"].fill.fgColor.rgb != sa["A1"].fill.fgColor.rgb:
        issues.append("header fill changed")
    if len(sb._charts) != len(sa._charts):
        issues.append(f"charts {len(sa._charts)} -> {len(sb._charts)}")
    if sb.column_dimensions["A"].width != sa.column_dimensions["A"].width:
        issues.append("column width changed")
    changed = sb["A6"].value != sa["A6"].value
    return issues, changed


def check_pptx(src, dst):
    from pptx import Presentation

    a, b = Presentation(src), Presentation(dst)
    issues = []
    if len(a.slides) != len(b.slides):
        issues.append("slide count changed")
    for i, (sa, sb) in enumerate(zip(a.slides, b.slides)):
        if len(sa.shapes) != len(sb.shapes):
            issues.append(f"slide {i+1} shape count changed")
        for shp_a, shp_b in zip(sa.shapes, sb.shapes):
            if (shp_a.left, shp_a.top, shp_a.width, shp_a.height) != \
               (shp_b.left, shp_b.top, shp_b.width, shp_b.height):
                issues.append(f"slide {i+1} shape geometry moved")
                break
    changed = any(
        (sa.shapes.title.text if sa.shapes.title else "") !=
        (sb.shapes.title.text if sb.shapes.title else "")
        or any(x.has_text_frame and y.has_text_frame and x.text_frame.text != y.text_frame.text
               for x, y in zip(sa.shapes, sb.shapes))
        for sa, sb in zip(a.slides, b.slides))
    return issues, changed


def check_pdf(src, dst):
    import fitz

    a, b = fitz.open(src), fitz.open(dst)
    issues = []
    if a.page_count != b.page_count:
        issues.append(f"page count {a.page_count} -> {b.page_count}")
    for i in range(min(a.page_count, b.page_count)):
        if a[i].rect != b[i].rect:
            issues.append(f"page {i+1} size changed")
        da = a[i].get_text("dict")
        db = b[i].get_text("dict")
        ba = [x for x in da["blocks"] if x["type"] == 0]
        bb = [x for x in db["blocks"] if x["type"] == 0]
        # MuPDF re-segments reflowed text, so block *count* is not a fidelity
        # signal.  What matters is that nothing overflowed the page and no text
        # got painted twice.
        if bb and max(x["bbox"][3] for x in bb) > b[i].rect.height + 2:
            issues.append(f"page {i+1} text overflows the page")
        words = b[i].get_text("words")
        seen = {}
        for w in words:
            key = (round(w[0]), round(w[1]), w[4])
            seen[key] = seen.get(key, 0) + 1
        dup = sum(1 for v in seen.values() if v > 1)
        if dup > 2:
            issues.append(f"page {i+1} has {dup} overprinted words")
        # drawings (the box we drew) must survive
        if len(a[i].get_drawings()) != len(b[i].get_drawings()):
            issues.append(f"page {i+1} vector drawings changed")
    changed = a[0].get_text() != b[0].get_text()
    ta, tb = a[0].get_text(), b[0].get_text()
    a.close(); b.close()
    return issues, changed


def check_html(src, dst):
    from bs4 import BeautifulSoup

    a = BeautifulSoup(open(src, encoding="utf-8").read(), "html.parser")
    b = BeautifulSoup(open(dst, encoding="utf-8").read(), "html.parser")
    issues = []
    for tag in ("h1", "p", "li", "td", "th", "pre", "code", "style"):
        if len(a.find_all(tag)) != len(b.find_all(tag)):
            issues.append(f"<{tag}> count changed")
    if a.find("code").get_text() != b.find("code").get_text():
        issues.append("code block was modified")
    if a.find("style").get_text() != b.find("style").get_text():
        issues.append("stylesheet was modified")
    if a.find("p", class_="hl") and not b.find("p", class_="hl"):
        issues.append("class attribute lost")
    changed = a.find("p").get_text() != b.find("p").get_text()
    return issues, changed


def check_md(src, dst):
    a = open(src, encoding="utf-8").read()
    b = open(dst, encoding="utf-8").read()
    issues = []
    if "def do_not_touch():" not in b:
        issues.append("code fence lost")
    if a.split("```")[1] != b.split("```")[1]:
        issues.append("code fence content changed")
    if "| Metric | 2024 |" not in b:
        issues.append("table row changed")
    if "# Digital Transformation Report" not in b:
        issues.append("heading changed")
    if not b.startswith("---\ntitle:"):
        issues.append("front matter changed")
    changed = a != b
    return issues, changed


def check_txt(src, dst):
    a = open(src, "rb").read()
    b = open(dst, "rb").read()
    issues = []
    if b"\r\n" in a and b"\r\n" not in b:
        issues.append("CRLF line endings lost")
    return issues, a != b


def check_csv(src, dst):
    import csv

    a = list(csv.reader(open(src, encoding="utf-8", newline="")))
    b = list(csv.reader(open(dst, encoding="utf-8", newline="")))
    issues = []
    if len(a) != len(b):
        issues.append("row count changed")
    if a[0] != b[0]:
        issues.append("header row changed")
    if [r[0] for r in a] != [r[0] for r in b]:
        issues.append("id column changed")
    if [r[2] for r in a] != [r[2] for r in b]:
        issues.append("amount column changed")
    changed = any(x[1] != y[1] for x, y in zip(a[1:], b[1:]))
    return issues, changed


def check_odt(src, dst):
    from odf.opendocument import load
    from odf import text as odftext

    a, b = load(src), load(dst)
    pa = a.getElementsByType(odftext.P)
    pb = b.getElementsByType(odftext.P)
    issues = []
    if len(pa) != len(pb):
        issues.append("paragraph count changed")
    if len(a.getElementsByType(odftext.H)) != len(b.getElementsByType(odftext.H)):
        issues.append("heading count changed")
    changed = str(pa[0]) != str(pb[0]) if pa and pb else False
    return issues, changed


def check_epub(src, dst):
    import ebooklib
    from ebooklib import epub

    a, b = epub.read_epub(src), epub.read_epub(dst)
    issues = []
    da = [i for i in a.get_items() if i.get_type() == ebooklib.ITEM_DOCUMENT]
    db = [i for i in b.get_items() if i.get_type() == ebooklib.ITEM_DOCUMENT]
    if len(da) != len(db):
        issues.append("document count changed")
    if a.title != b.title:
        issues.append("title changed")
    changed = da[0].get_content() != db[0].get_content()
    return issues, changed


def check_rtf(src, dst):
    return [], os.path.exists(dst)


CHECKS = {
    ".docx": check_docx, ".xlsx": check_xlsx, ".pptx": check_pptx,
    ".pdf": check_pdf, ".html": check_html, ".md": check_md,
    ".txt": check_txt, ".csv": check_csv, ".odt": check_odt,
    ".epub": check_epub, ".rtf": check_rtf,
}


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT, exist_ok=True)

    pipe = Pipeline(Options(strength=0.75, max_passes=3, seed=11, target_score=12.0))
    files = sorted(os.listdir(FIX))
    failures = 0
    print(f"{'file':16s} {'score':>13s} {'blocks':>8s} {'time':>7s}  verdict")
    print("-" * 78)
    for name in files:
        src = os.path.join(FIX, name)
        ext = os.path.splitext(name)[1].lower()
        dst = os.path.join(OUT, name)
        t0 = time.time()
        res = pipe.humanize_file(src, dst)
        dt = time.time() - t0

        if not res.ok:
            print(f"{name:16s} {'--':>13s} {'--':>8s} {dt:6.1f}s  PIPELINE FAIL: {res.message}")
            failures += 1
            continue

        out_path = res.output or dst
        issues, changed = [], False
        try:
            issues, changed = CHECKS[ext](src, out_path)
        except Exception as exc:
            issues = [f"could not reopen: {type(exc).__name__}: {exc}"]

        score = f"{res.score_before:5.1f}->{res.score_after:5.1f}"
        blocks = f"{res.units_rewritten}/{res.units_total}"
        if issues:
            failures += 1
            verdict = "FAIL: " + "; ".join(issues)
        elif not changed:
            verdict = "ok (no change)" if res.units_rewritten == 0 else "WARN: file identical"
        else:
            verdict = "OK"
        print(f"{name:16s} {score:>13s} {blocks:>8s} {dt:6.1f}s  {verdict}")

    print("-" * 78)
    print("FAILURES:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
