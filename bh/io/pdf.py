"""PDF adapter.

PDF is the only format here that has no notion of a paragraph: it stores glyphs
at coordinates.  There is no way to "edit" a PDF the way you edit a Word file,
so the approach is:

    1. read the page's text blocks with their geometry and span styling,
    2. rewrite the prose,
    3. erase the original block via a redaction,
    4. lay the new text back into exactly the same rectangle.

What this preserves: page count and size, every image, vector graphic, table
rule and annotation, the position and extent of every text block, and each
block's dominant font family, size, weight, slant and colour.

What it cannot preserve perfectly: glyph-level kerning and justification inside
a rewritten block, and the original embedded font when that font is subset in a
way that cannot be re-used (a base-14 lookalike is substituted).  For that
reason the engine runs in length-preserving mode for PDF, and any block whose
rewrite will not fit is left exactly as it was rather than being squeezed.

Scanned PDFs contain no extractable text; those are reported as having nothing
to humanise instead of being silently mangled.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from bh.core import metrics
from bh.io.base import DocumentAdapter, TextUnit

# Flags in PyMuPDF span dicts
_FLAG_ITALIC = 1 << 1
_FLAG_BOLD = 1 << 4
_FLAG_SERIF = 1 << 2
_FLAG_MONO = 1 << 3


# Numbered headings, figure/table captions and bullet items: structural, not
# prose, and rewriting them breaks cross-references.
_LIST_OR_CAPTION = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\s|[-*•●▪]\s|Figure\s|Tableau\s|Table\s|Annexe\s|"
    r"Source\s*:|Fig\.|Tab\.)", re.I)

_MIN_WORDS = 8


def _wordy(text: str) -> bool:
    """Assez de mots pour etre de la prose plutot qu'un titre."""
    return len(re.findall(r"[^\W\d_]+", text, re.UNICODE)) >= _MIN_WORDS


_HYPHEN_BREAK = re.compile(r"(\w)-\s*\n\s*(\w)")
_SOFT_WRAP = re.compile(r"\s*\n\s*")


def _clean_extracted(text: str) -> str:
    """Undo PDF line wrapping so the engine sees real sentences."""
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    text = _SOFT_WRAP.sub(" ", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def _escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;"))


class PdfAdapter(DocumentAdapter):
    extensions = ("pdf",)
    name = "PDF document"
    length_sensitive = True

    def __init__(self, path: str):
        super().__init__(path)
        self._blocks: Dict[str, dict] = {}
        self.pages_without_text = 0
        self._column: Optional[tuple] = None

    def open(self) -> None:
        import fitz

        self._doc = fitz.open(self.path)

    # -- reading ---------------------------------------------------------
    def _body_size(self) -> float:
        """The document's dominant body font size, weighted by character count.

        Needed to tell prose from headings.  Once line-blocks are merged into
        paragraphs, a thesis title ends with a full stop like any sentence and
        would otherwise be rewritten - which is not something anyone wants done
        to the cover page.
        """
        tally: Dict[float, int] = {}
        pages = min(self._doc.page_count, 40)
        for pno in range(pages):
            try:
                data = self._doc[pno].get_text("dict")
            except Exception:
                continue
            for b in data.get("blocks", []):
                if b.get("type") != 0:
                    continue
                for line in b.get("lines", []):
                    for span in line.get("spans", []):
                        size = round(span.get("size", 11.0), 1)
                        tally[size] = tally.get(size, 0) + len(span.get("text", ""))
        if not tally:
            return 11.0
        return max(tally.items(), key=lambda kv: kv[1])[0]

    def _text_column(self) -> tuple:
        """Marge gauche et largeur de la colonne de texte du document.

        On prend le bord gauche *dominant*, pondere par le nombre de
        caracteres, et non le plus petit : les paragraphes du corps partagent
        tous la meme marge, tandis qu'en-tetes, pieds de page et tableaux sont
        des exceptions.  Une mediane ou un mode resiste a ces exceptions la ou
        un minimum leur cede immediatement.
        """
        if self._column is not None:
            return self._column

        gauche: Dict[float, int] = {}
        droite: Dict[float, int] = {}
        pages = min(self._doc.page_count, 60)
        for pno in range(pages):
            try:
                data = self._doc[pno].get_text("dict")
            except Exception:
                continue
            for b in data.get("blocks", []):
                if b.get("type") != 0:
                    continue
                texte = "".join(s.get("text", "") for l in b.get("lines", [])
                                for s in l.get("spans", []))
                poids = len(texte.strip())
                if poids < 40:
                    # Un bloc trop court ne dit rien de la colonne : un titre
                    # centre ou un numero de page pesent autant qu'un
                    # paragraphe si on les compte a l'unite.
                    continue
                x0, _, x1, _ = b["bbox"]
                gauche[round(x0 / 4.0) * 4.0] = gauche.get(round(x0 / 4.0) * 4.0, 0) + poids
                droite[round(x1 / 4.0) * 4.0] = droite.get(round(x1 / 4.0) * 4.0, 0) + poids

        if not gauche:
            page = self._doc[0] if self._doc.page_count else None
            largeur = page.rect.width if page is not None else 595.0
            self._column = (0.0, largeur)
            return self._column

        bord_g = max(gauche.items(), key=lambda kv: kv[1])[0]
        bord_d = max(droite.items(), key=lambda kv: kv[1])[0]
        largeur = max(bord_d - bord_g, 80.0)
        self._column = (bord_g, largeur)
        return self._column

    def units(self) -> List[TextUnit]:
        out: List[TextUnit] = []
        body_size = self._body_size()
        for pno in range(self._doc.page_count):
            page = self._doc[pno]
            try:
                data = page.get_text("dict")
            except Exception:
                continue
            all_boxes = [b["bbox"] for b in data.get("blocks", [])]
            page_bottom = page.rect.y1 - 28.0        # keep a bottom margin

            # La colonne de texte du document, mesuree une fois pour toutes.
            #
            # Elle etait deduite par page avec min(x0) et max(x1), ce qui la
            # rendait fausse des qu'un seul element deborde : un en-tete, un
            # numero de page ou un tableau pleine largeur tirait la marge
            # gauche vers zero, et le test de colonne rejetait ensuite tous
            # les paragraphes de la page.  Sur un rapport de 109 pages, cela
            # donnait zero bloc modifiable - le document paraissait vide.
            col_left, col_width = self._text_column()
            found = bool([b for b in data.get("blocks", []) if b.get("type") == 0])

            # Group blocks into paragraphs before doing anything else.
            #
            # PyMuPDF's "blocks" follow the PDF's own structure, and plenty of
            # producers (LaTeX, some Word exports) emit one block per *line*.
            # A 66-page thesis came through as 1207 blocks, of which 754 had
            # enough words but only 153 ended in a full stop - the rest were
            # line fragments like "je tiens a exprimer ma profonde gratitude a
            # toutes les personnes qui".  Rewriting those individually is
            # meaningless, and rejecting them skipped 87% of the document.
            for bno, block in enumerate(self._group_blocks(data.get("blocks", []))):
                lines = block.get("lines", [])
                raw = "\n".join(
                    "".join(span.get("text", "") for span in line.get("spans", []))
                    for line in lines)
                text = _clean_extracted(raw)
                if not text:
                    continue

                style = self._dominant_style(lines)
                style["leading"] = self._leading(block, style["size"])
                style["align"] = self._alignment(block, col_left, col_width)
                uid = f"p{pno}b{bno}"
                self._blocks[uid] = {
                    "page": pno,
                    "rect": block["bbox"],
                    # Each source block is erased separately; a merged group's
                    # union rectangle can span whitespace we must not blank.
                    "erase": block.get("parts", [block["bbox"]]),
                    # A block's own bbox hugs its glyphs exactly, so re-flowed
                    # text almost never fits back into it - different font
                    # metrics need a fraction more room and the rewrite loses.
                    # The usable area is the block plus the empty space beneath
                    # it, stopping short of whatever comes next.
                    "room": self._room_below(block["bbox"], all_boxes, page_bottom),
                    "style": style,
                    "original": text,
                    "n_lines": len(lines),
                }
                # Grouped paragraphs end in punctuation; headings, captions and
                # table cells generally do not.  Size filters out the rest:
                # a title set two points larger reads as a sentence once its
                # lines are merged, and must still be left alone.
                # The decisive test is geometric: body paragraphs fill the text
                # column, headings and cover-page lines do not.  On this thesis
                # body text runs x=[85,527] while the title sits at x=[144,244]
                # and a numbered heading at x=[85,330] - so a width test
                # separates prose from structure far more reliably than
                # punctuation or font size alone.
                x0, _y0, x1, _y1 = block["bbox"]
                # Le seuil etait a 0,72 de la largeur de colonne : trop severe.
                # Un paragraphe dont la derniere ligne est courte, ou dont les
                # lignes n'ont pas fusionne, se retrouvait ecarte, et le
                # document ressortait a moitie nettoye.  0,45 laisse passer les
                # paragraphes tout en ecartant titres et legendes, qui sont de
                # toute facon filtres par la taille et la ponctuation finale.
                # Le bord gauche est compare a la marge dominante, avec une
                # tolerance des deux cotes : un paragraphe peut commencer
                # quelques points a droite (retrait) ou a gauche (puce
                # debordante) sans cesser d'appartenir a la colonne.
                spans_column = (abs(x0 - col_left) <= 14.0
                                and (x1 - x0) >= col_width * 0.45)
                # « Est-ce de la prose ? » est une question de texte, pas de
                # mise en page : on pose la meme que pour la notation, au lieu
                # d'exiger un point final.  Cette exigence ecartait 124 des 285
                # paragraphes d'un rapport de 109 pages - un paragraphe coupe
                # par un saut de page perd sa ponctuation, et une enumeration
                # se termine par un point-virgule.  Restent ici les conditions
                # qui relevent vraiment de la page : la taille de police, la
                # colonne, et le fait de ne pas etre une legende.
                editable = (
                    _wordy(text)
                    and style["size"] <= body_size * 1.12
                    and spans_column
                    and not _LIST_OR_CAPTION.match(text)
                )
                # How much the text may grow is set by the empty space under
                # the block, not by an arbitrary percentage: a paragraph with
                # half a page beneath it can breathe, one wedged above a table
                # cannot.
                bbox_h = max(block["bbox"][3] - block["bbox"][1], 1.0)
                room_h = max(self._blocks[uid]["room"] - block["bbox"][1], bbox_h)
                headroom = min(room_h / bbox_h, 1.60)
                out.append(TextUnit(
                    uid=uid,
                    text=text,
                    kind="paragraph",
                    editable=editable,
                    context=f"page {pno + 1}",
                    max_chars=int(len(text) * headroom) + 4,
                    meta={"page": pno, "headroom": headroom},
                ))
            if not found:
                self.pages_without_text += 1
        return out

    @staticmethod
    def _line_height(block) -> float:
        sizes = [s.get("size", 11.0)
                 for l in block.get("lines", []) for s in l.get("spans", [])]
        return (max(sizes) if sizes else 11.0) * 1.35

    @staticmethod
    def _face(block) -> tuple:
        """Dominant (font, flags, colour) of a block, by character count.

        Size alone does not separate a heading from the paragraph beneath it:
        this thesis sets sub-headings in italic blue at the same 12pt as the
        body, so they were being merged into the following paragraph and then
        rewritten as prose - the heading "1.2.1. M-Files" vanished into its own
        section text.  Face catches what size misses.
        """
        tally: Dict[tuple, int] = {}
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                key = (span.get("font", ""), span.get("flags", 0),
                       span.get("color", 0))
                tally[key] = tally.get(key, 0) + len(span.get("text", ""))
        if not tally:
            return ("", 0, 0)
        return max(tally.items(), key=lambda kv: kv[1])[0]

    @classmethod
    def _group_blocks(cls, blocks) -> List[dict]:
        """Merge consecutive text blocks that form one paragraph.

        Two blocks join when they sit in the same column, follow each other
        closely enough vertically to be consecutive lines, share a font size,
        and the earlier one does not already end a sentence.  Anything else
        starts a new paragraph, so headings and captions stay separate.
        """
        text_blocks = [b for b in blocks if b.get("type") == 0
                       and b.get("lines")]
        text_blocks.sort(key=lambda b: (round(b["bbox"][1], 1), b["bbox"][0]))

        groups: List[dict] = []
        for blk in text_blocks:
            joined = False
            if groups:
                prev = groups[-1]
                px0, _py0, px1, py1 = prev["bbox"]
                x0, y0, x1, _y1 = blk["bbox"]

                overlap = min(px1, x1) - max(px0, x0)
                width = max(px1 - px0, x1 - x0, 1.0)
                gap = y0 - py1
                lh = cls._line_height(blk)
                same_size = abs(cls._line_height(prev) - lh) < 1.5
                prev_text = prev["_text"].rstrip()
                closed = prev_text[-1:] in ".!?:;" or not prev_text

                # Tolerance covers 1.5 line spacing, which is what theses use.
                same_face = cls._face(prev) == cls._face(blk)
                if (overlap > width * 0.55 and -lh * 0.4 <= gap <= lh * 1.5
                        and same_size and same_face and not closed):
                    prev["lines"].extend(blk["lines"])
                    prev["parts"].append(blk["bbox"])
                    prev["n_parts"] += 1
                    prev["bbox"] = (min(px0, x0), min(prev["bbox"][1], y0),
                                    max(px1, x1), max(py1, blk["bbox"][3]))
                    prev["_text"] = cls._block_text(prev)
                    joined = True

            if not joined:
                g = dict(blk)
                g["lines"] = list(blk["lines"])
                g["parts"] = [blk["bbox"]]
                g["n_parts"] = 1
                g["_text"] = cls._block_text(g)
                groups.append(g)
        return groups

    @staticmethod
    def _block_text(block) -> str:
        return " ".join(
            "".join(s.get("text", "") for s in l.get("spans", []))
            for l in block.get("lines", [])).strip()

    @staticmethod
    def _room_below(bbox, all_boxes, page_bottom: float) -> float:
        """Lowest y this block may grow to without colliding with anything."""
        x0, _y0, x1, y1 = bbox
        limit = page_bottom
        for ox0, oy0, ox1, oy1 in all_boxes:
            if oy0 <= y1 + 0.5:                # not below us
                continue
            if ox1 <= x0 + 2 or ox0 >= x1 - 2:  # no horizontal overlap
                continue
            limit = min(limit, oy0 - 3.0)
        return max(limit, y1)

    @staticmethod
    def _leading(block, size: float) -> float:
        """Line spacing of the original block, as a multiple of the font size."""
        tops = sorted({round(l["bbox"][1], 1) for l in block.get("lines", [])})
        if len(tops) < 2 or size <= 0:
            return 1.16
        steps = [b - a for a, b in zip(tops, tops[1:]) if b - a > 0]
        if not steps:
            return 1.16
        steps.sort()
        median = steps[len(steps) // 2]
        return max(0.9, min(median / size, 2.4))

    @staticmethod
    def _alignment(block, col_left: float, col_width: float) -> str:
        """Justified when the block's inner lines reach both margins."""
        lines = block.get("lines", [])
        if len(lines) < 2:
            return "left"
        right = col_left + col_width
        inner = lines[:-1]                      # the last line never justifies
        flush = sum(1 for l in inner if l["bbox"][2] >= right - 4.0)
        return "justify" if flush >= max(1, len(inner) - 1) else "left"

    @staticmethod
    def _dominant_style(lines) -> dict:
        """Most common span style in the block, weighted by character count."""
        tally: Dict[Tuple, int] = {}
        for line in lines:
            for span in line.get("spans", []):
                key = (round(span.get("size", 11), 1),
                       span.get("flags", 0),
                       span.get("color", 0),
                       span.get("font", ""))
                tally[key] = tally.get(key, 0) + len(span.get("text", ""))
        if not tally:
            return {"size": 11.0, "flags": 0, "color": 0, "font": ""}
        size, flags, color, font = max(tally.items(), key=lambda kv: kv[1])[0]
        return {"size": size, "flags": flags, "color": color, "font": font}

    # -- writing ---------------------------------------------------------
    def apply(self, updates: Dict[str, str]) -> None:
        import fitz

        by_page: Dict[int, List[Tuple[str, str]]] = {}
        for uid, new_text in updates.items():
            info = self._blocks.get(uid)
            if not info or new_text.strip() == info["original"].strip():
                continue
            by_page.setdefault(info["page"], []).append((uid, new_text))

        for pno, items in by_page.items():
            page = self._doc[pno]

            # Decide what fits BEFORE erasing anything.
            #
            # insert_htmlbox draws as much as it can and *then* reports the
            # shortfall, so there is no way to "try and undo" on the real page -
            # a failed attempt leaves half the text painted, and a retry paints
            # a second copy on top of it.  Every candidate is therefore
            # rehearsed on a scratch page first, and a block that will not fit
            # is simply left as it was.
            planned: List[Tuple[List[fitz.Rect], fitz.Rect, str, dict]] = []
            for uid, new_text in items:
                info = self._blocks[uid]
                b = info["rect"]
                # A hair of padding: glyph ink can exceed the reported bbox.
                # Erase each constituent line-block rather than the merged
                # rectangle, which can span whitespace holding other content.
                erase = [fitz.Rect(r[0] - 1, r[1] - 1, r[2] + 1, r[3] + 1)
                         for r in info.get("erase", [b])]
                draw = fitz.Rect(b[0] - 1, b[1] - 1, b[2] + 1,
                                 max(info.get("room", b[3]), b[3]) + 1)
                if self._fits(draw, new_text, info["style"]):
                    planned.append((erase, draw, new_text, info["style"]))

            if not planned:
                continue

            for erase, _draw, _t, _s in planned:
                for r in erase:
                    page.add_redact_annot(r)
            try:
                # images=0 keeps pictures the block may overlap; graphics=0
                # keeps vector art such as table rules and borders.
                page.apply_redactions(images=0, graphics=0)
            except TypeError:
                page.apply_redactions()

            for _erase, draw, text, style in planned:
                try:
                    page.insert_htmlbox(draw, f"<div>{_escape(text)}</div>",
                                        css=self._css(style), scale_low=0.72)
                except Exception:
                    pass

    @staticmethod
    def _css(style: dict) -> str:
        flags = style.get("flags", 0)
        size = float(style.get("size", 11.0)) or 11.0
        color = int(style.get("color", 0))
        rgb = f"#{(color >> 16) & 255:02x}{(color >> 8) & 255:02x}{color & 255:02x}"
        family = "sans-serif"
        if flags & _FLAG_MONO:
            family = "monospace"
        elif flags & _FLAG_SERIF:
            family = "serif"
        weight = "bold" if flags & _FLAG_BOLD else "normal"
        italic = "italic" if flags & _FLAG_ITALIC else "normal"
        # Leading and alignment are measured from the block being replaced, not
        # assumed.  A fixed 1.16 with no justification made every rewritten
        # paragraph in a 1.5-spaced justified thesis stand out on the page.
        leading = float(style.get("leading", 1.16))
        align = style.get("align", "justify")
        return (f"* {{font-family:{family};font-size:{size}px;color:{rgb};"
                f"font-weight:{weight};font-style:{italic};"
                f"line-height:{leading:.2f};text-align:{align};"
                f"margin:0;padding:0;}}")

    _scratch = None

    @classmethod
    def _fits(cls, rect, text: str, style: dict) -> bool:
        """Rehearse the insertion on a throwaway page and report the outcome.

        ``insert_htmlbox`` returns ``(spare_height, scale)``; a negative spare
        height means the content did not fit even after shrinking down to
        ``scale_low``.
        """
        import fitz

        doc = None
        try:
            doc = fitz.open()
            page = doc.new_page(width=max(rect.x1 + 20, 50),
                                height=max(rect.y1 + 20, 50))
            result = page.insert_htmlbox(rect, f"<div>{_escape(text)}</div>",
                                         css=cls._css(style), scale_low=0.72)
            if result is None:
                return True
            spare = result[0] if isinstance(result, (tuple, list)) else result
            return float(spare) >= 0
        except Exception:
            return False
        finally:
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    pass

    def save(self, out_path: str) -> None:
        self._doc.save(out_path, garbage=3, deflate=True)

    def close(self) -> None:
        try:
            if self._doc is not None:
                self._doc.close()
        except Exception:
            pass
        super().close()
