"""OOXML adapters: .docx, .xlsx, .pptx.

All three edit the parsed document object in place and re-save it, so styles,
themes, images, headers/footers, comments, embedded objects and every part of
the package we did not touch survive untouched.
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional

from bh.io.base import DocumentAdapter, TextUnit, redistribute, split_kept

_MIN_WORDS = 4


def _wordy(text: str, minimum: int = _MIN_WORDS) -> bool:
    return len(re.findall(r"[^\W\d_]+", text, re.UNICODE)) >= minimum


#: Elements qu'un run peut porter en plus de son texte, et qu'ecrire dans ce
#: run detruirait.  ``run.text = ...`` remplace TOUS les enfants du run par un
#: seul noeud de texte : une image inline, un objet incorpore ou un appel de
#: note de bas de page disparait sans erreur ni avertissement.
_RUN_PAYLOAD = ("drawing", "pict", "object", "footnoteReference",
                "endnoteReference", "fldChar", "instrText")


def _carries_object(run) -> bool:
    """Vrai si le run contient autre chose que du texte."""
    try:
        xml = run._element.xml
    except Exception:
        return False
    return any(f"<w:{nom}" in xml or f"<{nom}" in xml for nom in _RUN_PAYLOAD)


def _writable_runs(runs):
    """Les runs ou l'on peut ecrire sans rien detruire.

    Un paragraphe qui melange du texte et une figure garde ainsi sa figure :
    le texte est redistribue sur les seuls runs qui n'en portent pas.
    """
    return [r for r in runs if not _carries_object(r)]


def _rewrite_runs(runs, new_text: str) -> bool:
    """Ecrit ``new_text`` dans les runs qui peuvent le recevoir.

    Rend False quand le paragraphe ne peut pas etre reecrit sans perte - il est
    alors laisse intact, ce qui est toujours preferable a un document ampute.
    """
    ecrivables = _writable_runs(runs)
    if not ecrivables:
        return False
    porte = "".join(r.text for r in ecrivables)
    if not porte.strip():
        return False
    # Si un run porteur d'objet contient aussi du texte, redistribuer sur les
    # seuls autres runs laisserait ce texte en double.  On prefere renoncer.
    if any(r.text.strip() for r in runs if r not in ecrivables):
        return False
    for run, piece in zip(ecrivables, redistribute([r.text for r in ecrivables],
                                                   new_text)):
        run.text = piece
    return True


# ---------------------------------------------------------------------------
class DocxAdapter(DocumentAdapter):
    """Microsoft Word.

    Editing happens at *run* level.  Each paragraph's runs are collected, the
    engine rewrites the joined text, and :func:`redistribute` puts the result
    back across the same runs - so a paragraph that was "**bold intro** then
    normal text" keeps that structure.
    """

    extensions = ("docx", "docm", "dotx")
    name = "Word document"

    def open(self) -> None:
        import docx

        self._doc = docx.Document(self.path)
        self._index: Dict[str, object] = {}

    # -- traversal -------------------------------------------------------
    def _iter_paragraphs(self):
        """Body, tables, headers, footers, footnotes - everything with prose."""
        doc = self._doc
        seen = set()

        def walk_container(container, tag: str):
            for i, para in enumerate(getattr(container, "paragraphs", [])):
                key = id(para._p)
                if key in seen:
                    continue
                seen.add(key)
                yield f"{tag}/p{i}", para, "paragraph"
            for ti, table in enumerate(getattr(container, "tables", [])):
                for ri, row in enumerate(table.rows):
                    for ci, cell in enumerate(row.cells):
                        for pi, para in enumerate(cell.paragraphs):
                            key = id(para._p)
                            if key in seen:
                                continue
                            seen.add(key)
                            yield f"{tag}/t{ti}r{ri}c{ci}p{pi}", para, "cell"

        yield from walk_container(doc, "body")
        for si, section in enumerate(doc.sections):
            for part_name in ("header", "footer", "first_page_header",
                              "first_page_footer", "even_page_header",
                              "even_page_footer"):
                try:
                    part = getattr(section, part_name)
                except Exception:
                    continue
                if part is None:
                    continue
                yield from walk_container(part, f"s{si}{part_name}")

    def units(self) -> List[TextUnit]:
        out: List[TextUnit] = []
        for uid, para, kind in self._iter_paragraphs():
            text = para.text
            if not text.strip():
                continue
            style = (para.style.name if para.style is not None else "") or ""
            is_heading = style.lower().startswith(("heading", "titre", "title"))
            self._index[uid] = para
            out.append(TextUnit(
                uid=uid,
                text=text,
                kind="heading" if is_heading else kind,
                editable=not is_heading and _wordy(text),
                context=style,
                meta={"style": style},
            ))
        return out

    def apply(self, updates: Dict[str, str]) -> None:
        for uid, new_text in updates.items():
            para = self._index.get(uid)
            if para is None:
                continue
            runs = list(para.runs)
            if not runs:
                continue
            old = "".join(r.text for r in runs)
            if old == new_text:
                continue
            # Preserve the paragraph's outer whitespace exactly.
            lead, _body, trail = split_kept(old)
            payload = lead + new_text.strip() + trail
            _rewrite_runs(runs, payload)

    def save(self, out_path: str) -> None:
        self._doc.save(out_path)


# ---------------------------------------------------------------------------
class XlsxAdapter(DocumentAdapter):
    """Excel.

    Only string cells are touched, and only those that read like prose.  Cells
    holding formulas, numbers, dates or short labels are left completely alone:
    rewriting "Q3" or "=SUM(B2:B9)" would corrupt the workbook, and rewriting
    column headers would break anything referencing them.
    """

    extensions = ("xlsx", "xlsm", "xltx")
    name = "Excel workbook"

    def open(self) -> None:
        import openpyxl

        self._doc = openpyxl.load_workbook(self.path, data_only=False,
                                           keep_vba=self.path.lower().endswith("m"))
        self._index: Dict[str, object] = {}

    def units(self) -> List[TextUnit]:
        out: List[TextUnit] = []
        for sheet in self._doc.worksheets:
            for row in sheet.iter_rows():
                for cell in row:
                    val = cell.value
                    if not isinstance(val, str):
                        continue
                    s = val.strip()
                    if not s or s.startswith("="):
                        continue
                    # Prose only: needs several words and a sentence feel.
                    if not _wordy(s, 6):
                        continue
                    uid = f"{sheet.title}!{cell.coordinate}"
                    self._index[uid] = cell
                    out.append(TextUnit(uid=uid, text=val, kind="cell",
                                        context=sheet.title))
        return out

    def apply(self, updates: Dict[str, str]) -> None:
        for uid, new_text in updates.items():
            cell = self._index.get(uid)
            if cell is not None:
                cell.value = new_text

    def save(self, out_path: str) -> None:
        self._doc.save(out_path)


# ---------------------------------------------------------------------------
class PptxAdapter(DocumentAdapter):
    """PowerPoint.

    Same run-level approach as Word, applied to every text frame including
    tables, grouped shapes and speaker notes.  Slide text is length-sensitive:
    a rewrite that grows 40% will overflow its placeholder, so the pipeline
    passes ``max_chars`` through.
    """

    extensions = ("pptx", "pptm", "potx")
    name = "PowerPoint presentation"
    length_sensitive = True

    def open(self) -> None:
        from pptx import Presentation

        self._doc = Presentation(self.path)
        self._index: Dict[str, object] = {}

    def _iter_frames(self):
        for si, slide in enumerate(self._doc.slides):
            for shape in self._walk_shapes(slide.shapes):
                yield si, shape
            notes = getattr(slide, "notes_slide", None) if slide.has_notes_slide else None
            if notes is not None:
                for shape in self._walk_shapes(notes.shapes):
                    yield si, shape

    @staticmethod
    def _walk_shapes(shapes):
        for shape in shapes:
            if shape.shape_type == 6 and hasattr(shape, "shapes"):   # group
                yield from PptxAdapter._walk_shapes(shape.shapes)
            else:
                yield shape

    def units(self) -> List[TextUnit]:
        out: List[TextUnit] = []
        for si, shape in self._iter_frames():
            frames = []
            if shape.has_text_frame:
                frames.append((f"s{si}sh{shape.shape_id}", shape.text_frame))
            if getattr(shape, "has_table", False):
                for ri, row in enumerate(shape.table.rows):
                    for ci, cell in enumerate(row.cells):
                        frames.append((f"s{si}sh{shape.shape_id}t{ri}x{ci}",
                                       cell.text_frame))
            for base_uid, frame in frames:
                for pi, para in enumerate(frame.paragraphs):
                    text = "".join(r.text for r in para.runs)
                    if not text.strip() or not _wordy(text):
                        continue
                    uid = f"{base_uid}p{pi}"
                    self._index[uid] = para
                    out.append(TextUnit(
                        uid=uid, text=text, kind="slide",
                        context=f"slide {si + 1}",
                        # Slide placeholders do not reflow: keep it close.
                        max_chars=int(len(text) * 1.15) + 8,
                    ))
        return out

    def apply(self, updates: Dict[str, str]) -> None:
        for uid, new_text in updates.items():
            para = self._index.get(uid)
            if para is None:
                continue
            runs = list(para.runs)
            if not runs:
                continue
            _rewrite_runs(runs, new_text)

    def save(self, out_path: str) -> None:
        self._doc.save(out_path)
