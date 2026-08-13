"""Plain text, Markdown, HTML, CSV, RTF, ODT/ODP/ODS and EPUB adapters."""

from __future__ import annotations

import io
import os
import re
from typing import Dict, List, Optional

from bh.io.base import DocumentAdapter, TextUnit, redistribute

_MIN_WORDS = 4


def _wordy(text: str, minimum: int = _MIN_WORDS) -> bool:
    return len(re.findall(r"[^\W\d_]+", text, re.UNICODE)) >= minimum


def sniff_encoding(path: str) -> str:
    """Detect encoding, defaulting to utf-8 rather than a lossy codepage."""
    with open(path, "rb") as fh:
        raw = fh.read(200_000)
    for bom, enc in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16-le"),
                     (b"\xfe\xff", "utf-16-be")):
        if raw.startswith(bom):
            return enc
    try:
        from charset_normalizer import from_bytes

        best = from_bytes(raw).best()
        if best is not None and best.encoding:
            return best.encoding
    except Exception:
        pass
    try:
        raw.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "cp1252"


# ---------------------------------------------------------------------------
class TextAdapter(DocumentAdapter):
    """.txt and friends - one unit per blank-line-separated block.

    Line endings and the original encoding are round-tripped so a CRLF file
    stays CRLF.
    """

    extensions = ("txt", "text", "log", "srt", "vtt", "tex", "rst", "org")
    name = "Text file"

    def open(self) -> None:
        self.encoding = sniff_encoding(self.path)
        with io.open(self.path, encoding=self.encoding, errors="replace",
                     newline="") as fh:
            raw = fh.read()
        self.newline = "\r\n" if "\r\n" in raw else ("\r" if "\r" in raw and "\n" not in raw else "\n")
        self._doc = raw.replace("\r\n", "\n").replace("\r", "\n")
        self._parts: List[str] = re.split(r"(\n\s*\n)", self._doc)
        self._index: Dict[str, int] = {}

    def units(self) -> List[TextUnit]:
        out: List[TextUnit] = []
        for i, part in enumerate(self._parts):
            if not part.strip() or re.fullmatch(r"\n\s*\n", part):
                continue
            uid = f"b{i}"
            self._index[uid] = i
            out.append(TextUnit(uid=uid, text=part, editable=_wordy(part)))
        return out

    def apply(self, updates: Dict[str, str]) -> None:
        for uid, new_text in updates.items():
            i = self._index.get(uid)
            if i is not None:
                self._parts[i] = new_text

    def save(self, out_path: str) -> None:
        body = "".join(self._parts)
        if self.newline != "\n":
            body = body.replace("\n", self.newline)
        with io.open(out_path, "w", encoding=self.encoding, errors="replace",
                     newline="") as fh:
            fh.write(body)


# ---------------------------------------------------------------------------
class MarkdownAdapter(TextAdapter):
    """Markdown - prose blocks only.

    Code fences, tables, link-reference definitions, YAML front matter and
    heading lines are passed through untouched; rewriting them would break the
    document's structure rather than its style.
    """

    extensions = ("md", "markdown", "mdx")
    name = "Markdown"

    _SKIP = re.compile(
        r"^\s*(?:```|~~~|\||#{1,6}\s|>\s|\[\^?[^\]]+\]:|---\s*$|\+\+\+\s*$)")

    def units(self) -> List[TextUnit]:
        out: List[TextUnit] = []
        in_fence = False
        for i, part in enumerate(self._parts):
            if not part.strip() or re.fullmatch(r"\n\s*\n", part):
                continue
            fences = len(re.findall(r"^\s*(?:```|~~~)", part, re.M))
            skip = in_fence or bool(self._SKIP.match(part))
            if fences % 2 == 1:
                in_fence = not in_fence
            if skip:
                continue
            uid = f"b{i}"
            self._index[uid] = i
            out.append(TextUnit(uid=uid, text=part, editable=_wordy(part)))
        return out


# ---------------------------------------------------------------------------
class HtmlAdapter(DocumentAdapter):
    """HTML/XML - rewrites text nodes only.

    Tags, attributes, scripts, styles and whitespace between elements are never
    touched, so the markup and any CSS hooks survive exactly.
    """

    extensions = ("html", "htm", "xhtml", "xml")
    name = "HTML document"

    SKIP_PARENTS = {"script", "style", "code", "pre", "kbd", "samp", "var",
                    "textarea", "title", "meta", "head", "noscript"}

    def open(self) -> None:
        from bs4 import BeautifulSoup

        self.encoding = sniff_encoding(self.path)
        with io.open(self.path, encoding=self.encoding, errors="replace") as fh:
            raw = fh.read()
        parser = "lxml-xml" if self.path.lower().endswith("xml") else "html.parser"
        self._doc = BeautifulSoup(raw, parser)
        self._index: Dict[str, object] = {}

    def units(self) -> List[TextUnit]:
        from bs4 import NavigableString, Comment

        out: List[TextUnit] = []
        for i, node in enumerate(self._doc.find_all(string=True)):
            if isinstance(node, Comment) or not isinstance(node, NavigableString):
                continue
            parent = node.parent.name if node.parent else ""
            if parent in self.SKIP_PARENTS:
                continue
            text = str(node)
            if not text.strip() or not _wordy(text):
                continue
            uid = f"n{i}"
            self._index[uid] = node
            out.append(TextUnit(uid=uid, text=text, context=parent))
        return out

    def apply(self, updates: Dict[str, str]) -> None:
        for uid, new_text in updates.items():
            node = self._index.get(uid)
            if node is not None:
                node.replace_with(new_text)

    def save(self, out_path: str) -> None:
        with io.open(out_path, "w", encoding="utf-8", errors="replace") as fh:
            fh.write(str(self._doc))


# ---------------------------------------------------------------------------
class CsvAdapter(DocumentAdapter):
    """CSV/TSV - only prose-looking cells, dialect and quoting preserved."""

    extensions = ("csv", "tsv")
    name = "CSV file"

    def open(self) -> None:
        import csv

        self.encoding = sniff_encoding(self.path)
        with io.open(self.path, encoding=self.encoding, errors="replace",
                     newline="") as fh:
            sample = fh.read(65536)
            fh.seek(0)
            try:
                self.dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except Exception:
                self.dialect = csv.excel
                if self.path.lower().endswith("tsv"):
                    self.dialect.delimiter = "\t"
            self._doc = list(csv.reader(fh, self.dialect))
        self._index: Dict[str, tuple] = {}

    def units(self) -> List[TextUnit]:
        out: List[TextUnit] = []
        for r, row in enumerate(self._doc):
            if r == 0:
                continue          # header row stays put
            for c, cell in enumerate(row):
                if not isinstance(cell, str) or not _wordy(cell, 6):
                    continue
                uid = f"r{r}c{c}"
                self._index[uid] = (r, c)
                out.append(TextUnit(uid=uid, text=cell, kind="cell"))
        return out

    def apply(self, updates: Dict[str, str]) -> None:
        for uid, new_text in updates.items():
            pos = self._index.get(uid)
            if pos:
                self._doc[pos[0]][pos[1]] = new_text

    def save(self, out_path: str) -> None:
        import csv

        with io.open(out_path, "w", encoding=self.encoding, errors="replace",
                     newline="") as fh:
            csv.writer(fh, self.dialect).writerows(self._doc)


# ---------------------------------------------------------------------------
class OdfAdapter(DocumentAdapter):
    """OpenDocument (.odt/.odp/.ods) via odfpy, editing text nodes in place."""

    extensions = ("odt", "odp", "ods", "fodt")
    name = "OpenDocument"

    def open(self) -> None:
        from odf.opendocument import load

        self._doc = load(self.path)
        self._index: Dict[str, object] = {}

    def units(self) -> List[TextUnit]:
        from odf import text as odftext
        from odf.element import Text as OdfText

        out: List[TextUnit] = []
        for i, para in enumerate(self._doc.getElementsByType(odftext.P)
                                 + self._doc.getElementsByType(odftext.H)):
            nodes = [n for n in para.childNodes if isinstance(n, OdfText)]
            body = "".join(n.data for n in nodes)
            if not body.strip() or not _wordy(body):
                continue
            uid = f"p{i}"
            self._index[uid] = nodes
            # qname is (namespace, localname); "p" is a paragraph, "h" a heading.
            out.append(TextUnit(uid=uid, text=body,
                                kind="paragraph" if para.qname[1] == "p" else "heading",
                                editable=para.qname[1] == "p"))
        return out

    def apply(self, updates: Dict[str, str]) -> None:
        for uid, new_text in updates.items():
            nodes = self._index.get(uid)
            if not nodes:
                continue
            pieces = redistribute([n.data for n in nodes], new_text)
            for node, piece in zip(nodes, pieces):
                node.data = piece

    def save(self, out_path: str) -> None:
        self._doc.save(out_path)


# ---------------------------------------------------------------------------
class EpubAdapter(DocumentAdapter):
    """EPUB - each XHTML chapter is handled like an HTML document."""

    extensions = ("epub",)
    name = "EPUB book"

    def open(self) -> None:
        import ebooklib
        from ebooklib import epub

        self._doc = epub.read_epub(self.path)
        self._items: Dict[str, object] = {}
        self._soups: Dict[str, object] = {}
        self._index: Dict[str, object] = {}

    def units(self) -> List[TextUnit]:
        import ebooklib
        from bs4 import BeautifulSoup, NavigableString, Comment

        out: List[TextUnit] = []
        for ii, item in enumerate(self._doc.get_items()):
            if item.get_type() != ebooklib.ITEM_DOCUMENT:
                continue
            soup = BeautifulSoup(item.get_content(), "html.parser")
            self._items[str(ii)] = item
            self._soups[str(ii)] = soup
            for ni, node in enumerate(soup.find_all(string=True)):
                if isinstance(node, Comment):
                    continue
                parent = node.parent.name if node.parent else ""
                if parent in HtmlAdapter.SKIP_PARENTS:
                    continue
                text = str(node)
                if not text.strip() or not _wordy(text):
                    continue
                uid = f"i{ii}n{ni}"
                self._index[uid] = node
                out.append(TextUnit(uid=uid, text=text,
                                    context=item.get_name()))
        return out

    def apply(self, updates: Dict[str, str]) -> None:
        for uid, new_text in updates.items():
            node = self._index.get(uid)
            if node is not None:
                node.replace_with(new_text)
        for key, soup in self._soups.items():
            self._items[key].set_content(str(soup).encode("utf-8"))

    def save(self, out_path: str) -> None:
        from ebooklib import epub

        epub.write_epub(out_path, self._doc)


# ---------------------------------------------------------------------------
class RtfAdapter(DocumentAdapter):
    """RTF.

    RTF is read-only here: the format interleaves control words with text so
    densely that a safe in-place rewrite is not achievable without a full RTF
    parser.  Rather than risk corrupting the file, BH converts to .txt and says
    so, leaving the original alone.
    """

    extensions = ("rtf",)
    name = "Rich Text (converted to .txt)"
    converts_to = ".txt"

    def open(self) -> None:
        from striprtf.striprtf import rtf_to_text

        with io.open(self.path, encoding="utf-8", errors="ignore") as fh:
            self._doc = rtf_to_text(fh.read(), errors="ignore")
        self._parts = re.split(r"(\n\s*\n)", self._doc)
        self._index: Dict[str, int] = {}

    def units(self) -> List[TextUnit]:
        out: List[TextUnit] = []
        for i, part in enumerate(self._parts):
            if not part.strip() or re.fullmatch(r"\n\s*\n", part):
                continue
            uid = f"b{i}"
            self._index[uid] = i
            out.append(TextUnit(uid=uid, text=part, editable=_wordy(part)))
        return out

    def apply(self, updates: Dict[str, str]) -> None:
        for uid, new_text in updates.items():
            i = self._index.get(uid)
            if i is not None:
                self._parts[i] = new_text

    def save(self, out_path: str) -> None:
        if out_path.lower().endswith(".rtf"):
            out_path = out_path[:-4] + ".txt"
        with io.open(out_path, "w", encoding="utf-8") as fh:
            fh.write("".join(self._parts))
