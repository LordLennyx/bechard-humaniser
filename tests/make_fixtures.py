# -*- coding: utf-8 -*-
"""Create a test document in every supported format, with rich formatting.

The point is not that the text is interesting - it is that each file carries
formatting that must survive: bold/italic runs, headings, tables, colours,
merged cells, images, headers/footers, styles.
"""
from __future__ import annotations

import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "fixtures")
os.makedirs(OUT, exist_ok=True)

AI1 = ("In today's rapidly evolving digital landscape, organizations must leverage "
       "robust frameworks that facilitate seamless integration. It is important to "
       "note that this comprehensive approach plays a crucial role in fostering "
       "innovation across diverse teams.")
AI2 = ("Moreover, businesses that delve into the intricacies of machine learning can "
       "unlock significant value from their existing data assets. Furthermore, "
       "stakeholders must carefully evaluate the potential risks associated with "
       "algorithmic decision-making. Revenue increased by 23% in 2024.")
AI3 = ("Ultimately, those that embrace a holistic approach will be best positioned "
       "to thrive. However, it is worth noting that this multifaceted journey is "
       "not without its challenges, and careful planning remains essential.")


def make_docx():
    import docx
    from docx.shared import Pt, RGBColor, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    d = docx.Document()
    d.core_properties.title = "BH fixture"
    d.core_properties.author = "Lennyx IT"

    d.add_heading("Digital Transformation Report", level=0)
    d.add_heading("1. Executive Summary", level=1)

    p = d.add_paragraph()
    r = p.add_run("Key finding: ")
    r.bold = True
    r.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
    r2 = p.add_run(AI1)
    r2.italic = False
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    p2 = d.add_paragraph(AI2)
    p2.style = d.styles["Normal"]

    d.add_heading("2. Analysis", level=1)
    mixed = d.add_paragraph()
    mixed.add_run("Note: ").bold = True
    mixed.add_run("emphasis matters ").italic = True
    mixed.add_run(AI3)

    d.add_paragraph("First bullet about the strategy", style="List Bullet")
    d.add_paragraph("Second bullet about the rollout", style="List Bullet")

    t = d.add_table(rows=3, cols=3)
    t.style = "Light Grid Accent 1"
    hdr = ["Metric", "2023", "2024"]
    for i, h in enumerate(hdr):
        cell = t.rows[0].cells[i]
        cell.text = ""
        run = cell.paragraphs[0].add_run(h)
        run.bold = True
    t.rows[1].cells[0].text = "Revenue"
    t.rows[1].cells[1].text = "1,200"
    t.rows[1].cells[2].text = "1,476"
    t.rows[2].cells[0].text = AI3[:90]
    t.rows[2].cells[1].text = "n/a"
    t.rows[2].cells[2].text = "n/a"

    section = d.sections[0]
    section.header.paragraphs[0].text = "Lennyx IT - Confidential"
    section.footer.paragraphs[0].text = "Page footer text"

    path = os.path.join(OUT, "sample.docx")
    d.save(path)
    return path


def make_xlsx():
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.chart import BarChart, Reference

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = "Metric"
    ws["B1"] = "2023"
    ws["C1"] = "2024"
    for c in "ABC":
        ws[f"{c}1"].font = Font(bold=True, color="FFFFFF")
        ws[f"{c}1"].fill = PatternFill("solid", fgColor="4472C4")
    ws["A2"], ws["B2"], ws["C2"] = "Revenue", 1200, 1476
    ws["A3"], ws["B3"], ws["C3"] = "Costs", 900, 1010
    ws["B4"] = "=SUM(B2:B3)"
    ws["C4"] = "=SUM(C2:C3)"
    ws["A6"] = AI1
    ws["A6"].alignment = Alignment(wrap_text=True)
    ws["A7"] = AI2
    ws.column_dimensions["A"].width = 60

    ch = BarChart()
    ch.title = "Revenue"
    ch.add_data(Reference(ws, min_col=2, min_row=1, max_col=3, max_row=3), titles_from_data=True)
    ws.add_chart(ch, "E2")

    ws2 = wb.create_sheet("Notes")
    ws2["A1"] = AI3
    path = os.path.join(OUT, "sample.xlsx")
    wb.save(path)
    return path


def make_pptx():
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor

    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[0])
    s1.shapes.title.text = "Digital Transformation"
    s1.placeholders[1].text = "Lennyx IT - 2026"

    s2 = prs.slides.add_slide(prs.slide_layouts[1])
    s2.shapes.title.text = "Key Findings"
    tf = s2.placeholders[1].text_frame
    tf.text = AI1
    p = tf.add_paragraph()
    p.text = AI3
    p.level = 1

    s3 = prs.slides.add_slide(prs.slide_layouts[5])
    s3.shapes.title.text = "Data"
    rows, cols = 3, 3
    tbl = s3.shapes.add_table(rows, cols, Inches(1), Inches(2), Inches(8), Inches(2)).table
    for i, h in enumerate(["Metric", "2023", "2024"]):
        tbl.cell(0, i).text = h
    tbl.cell(1, 0).text = "Revenue"
    tbl.cell(1, 1).text = "1200"
    tbl.cell(1, 2).text = "1476"
    tbl.cell(2, 0).text = AI2[:80]
    if s2.has_notes_slide or True:
        s2.notes_slide.notes_text_frame.text = AI2

    path = os.path.join(OUT, "sample.pptx")
    prs.save(path)
    return path


def make_pdf():
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    css = "* {font-family: serif; font-size: 11px; color:#111111; line-height:1.3;}"
    page.insert_htmlbox(fitz.Rect(60, 60, 540, 110),
                        "<h2>Digital Transformation Report</h2>",
                        css="* {font-family: serif; font-size:18px; color:#003366;}")
    page.insert_htmlbox(fitz.Rect(60, 120, 540, 230), f"<p>{AI1}</p>", css=css)
    page.insert_htmlbox(fitz.Rect(60, 240, 540, 380), f"<p>{AI2}</p>", css=css)
    page.insert_htmlbox(fitz.Rect(60, 390, 540, 500), f"<p>{AI3}</p>", css=css)
    page.draw_rect(fitz.Rect(60, 520, 540, 620), color=(0.2, 0.3, 0.6), width=1.5)
    page.insert_htmlbox(fitz.Rect(66, 526, 534, 614),
                        "<b>Boxed note.</b> " + AI3, css=css)

    page2 = doc.new_page()
    page2.insert_htmlbox(fitz.Rect(60, 60, 540, 200), f"<p>{AI1}</p>", css=css)
    page2.insert_htmlbox(fitz.Rect(60, 210, 540, 340), f"<p>{AI2}</p>", css=css)

    path = os.path.join(OUT, "sample.pdf")
    doc.save(path)
    doc.close()
    return path


def make_html():
    html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Report</title>
<style>body {{ font-family: Georgia, serif; max-width: 40em; }} .hl {{ color: crimson; }}</style>
</head>
<body>
<h1>Digital Transformation Report</h1>
<p class="hl">{AI1}</p>
<p>{AI2}</p>
<ul><li>First bullet about the strategy</li><li>Second bullet about the rollout</li></ul>
<pre><code>def do_not_touch():
    return "this is code"
</code></pre>
<p>{AI3}</p>
<table><tr><th>Metric</th><th>2024</th></tr><tr><td>Revenue</td><td>1476</td></tr></table>
</body></html>"""
    path = os.path.join(OUT, "sample.html")
    io.open(path, "w", encoding="utf-8").write(html)
    return path


def make_md():
    md = f"""---
title: Digital Transformation
author: Lennyx IT
---

# Digital Transformation Report

## Executive Summary

{AI1}

{AI2}

- First bullet about the strategy
- Second bullet about the rollout

```python
def do_not_touch():
    return "this is code"
```

| Metric | 2024 |
|--------|------|
| Revenue| 1476 |

{AI3}
"""
    path = os.path.join(OUT, "sample.md")
    io.open(path, "w", encoding="utf-8").write(md)
    return path


def make_txt():
    path = os.path.join(OUT, "sample.txt")
    io.open(path, "w", encoding="utf-8", newline="\r\n").write(
        f"{AI1}\n\n{AI2}\n\n{AI3}\n")
    return path


def make_csv():
    path = os.path.join(OUT, "sample.csv")
    io.open(path, "w", encoding="utf-8", newline="").write(
        "id,note,amount\n"
        f'1,"{AI1}",1200\n'
        f'2,"{AI3}",1476\n')
    return path


def make_odt():
    from odf.opendocument import OpenDocumentText
    from odf.text import H, P
    from odf.style import Style, TextProperties

    doc = OpenDocumentText()
    bold = Style(name="Bold", family="text")
    bold.addElement(TextProperties(fontweight="bold"))
    doc.automaticstyles.addElement(bold)
    doc.text.addElement(H(outlinelevel=1, text="Digital Transformation Report"))
    doc.text.addElement(P(text=AI1))
    doc.text.addElement(P(text=AI2))
    doc.text.addElement(P(text=AI3))
    path = os.path.join(OUT, "sample.odt")
    doc.save(path)
    return path


def make_epub():
    from ebooklib import epub

    book = epub.EpubBook()
    book.set_identifier("bh-fixture")
    book.set_title("Digital Transformation")
    book.set_language("en")
    book.add_author("Lennyx IT")
    c1 = epub.EpubHtml(title="Chapter 1", file_name="c1.xhtml", lang="en")
    c1.content = f"<h1>Chapter 1</h1><p>{AI1}</p><p>{AI2}</p>"
    c2 = epub.EpubHtml(title="Chapter 2", file_name="c2.xhtml", lang="en")
    c2.content = f"<h1>Chapter 2</h1><p>{AI3}</p>"
    book.add_item(c1)
    book.add_item(c2)
    book.toc = (c1, c2)
    book.spine = ["nav", c1, c2]
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    path = os.path.join(OUT, "sample.epub")
    epub.write_epub(path, book)
    return path


def make_rtf():
    rtf = (r"{\rtf1\ansi\deff0{\fonttbl{\f0 Times New Roman;}}"
           r"\f0\fs24 " + AI1.replace("'", "'") + r"\par\par " + AI3 + r"}")
    path = os.path.join(OUT, "sample.rtf")
    io.open(path, "w", encoding="utf-8").write(rtf)
    return path


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    makers = [make_docx, make_xlsx, make_pptx, make_pdf, make_html, make_md,
              make_txt, make_csv, make_odt, make_epub, make_rtf]
    for fn in makers:
        try:
            p = fn()
            print(f"  {os.path.basename(p):18s} {os.path.getsize(p):>9,d} bytes")
        except Exception as exc:
            print(f"  {fn.__name__:18s} FAILED: {type(exc).__name__}: {exc}")
