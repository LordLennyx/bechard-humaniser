"""Format registry."""

from __future__ import annotations

import os
from typing import Dict, List, Optional, Type

from bh.io.base import DocumentAdapter, TextUnit
from bh.io.office import DocxAdapter, PptxAdapter, XlsxAdapter
from bh.io.pdf import PdfAdapter
from bh.io.plain import (CsvAdapter, EpubAdapter, HtmlAdapter, MarkdownAdapter,
                         OdfAdapter, RtfAdapter, TextAdapter)

ADAPTERS: List[Type[DocumentAdapter]] = [
    DocxAdapter, XlsxAdapter, PptxAdapter, PdfAdapter,
    OdfAdapter, EpubAdapter, HtmlAdapter, MarkdownAdapter,
    CsvAdapter, RtfAdapter, TextAdapter,
]

_BY_EXT: Dict[str, Type[DocumentAdapter]] = {}
for _cls in ADAPTERS:
    for _ext in _cls.extensions:
        _BY_EXT.setdefault(_ext, _cls)


def supported_extensions() -> List[str]:
    return sorted(_BY_EXT)


def file_filter() -> str:
    """Qt file-dialog filter string."""
    groups = [
        ("Word", ("docx", "docm", "dotx")),
        ("PDF", ("pdf",)),
        ("Excel", ("xlsx", "xlsm", "xltx")),
        ("PowerPoint", ("pptx", "pptm", "potx")),
        ("OpenDocument", ("odt", "odp", "ods")),
        ("Web", ("html", "htm", "xhtml", "xml")),
        ("Text", ("txt", "md", "markdown", "rst", "tex", "log")),
        ("Data", ("csv", "tsv")),
        ("Books", ("epub",)),
        ("Rich text", ("rtf",)),
    ]
    every = " ".join(f"*.{e}" for e in supported_extensions())
    parts = [f"All supported documents ({every})"]
    parts += [f"{name} ({' '.join('*.' + e for e in exts)})" for name, exts in groups]
    parts.append("All files (*)")
    return ";;".join(parts)


def adapter_for(path: str) -> Optional[Type[DocumentAdapter]]:
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    return _BY_EXT.get(ext)


def is_supported(path: str) -> bool:
    return adapter_for(path) is not None


def open_document(path: str) -> DocumentAdapter:
    cls = adapter_for(path)
    if cls is None:
        raise ValueError(
            f"Unsupported format: {os.path.splitext(path)[1] or path!r}. "
            f"Supported: {', '.join(supported_extensions())}")
    adapter = cls(path)
    adapter.open()
    return adapter


__all__ = ["DocumentAdapter", "TextUnit", "ADAPTERS", "adapter_for",
           "open_document", "is_supported", "supported_extensions",
           "file_filter"]
