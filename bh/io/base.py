"""Document adapter contract.

Every format is reduced to the same shape: a list of :class:`TextUnit`.  The
engine never sees a .docx or a .pdf - it sees strings, and hands strings back.
The adapter is solely responsible for putting them back where they came from
without disturbing anything else in the file.

The rule that matters: an adapter must **edit the original document in place**
and never rebuild it.  Rebuilding is how humanisers lose styles, headers,
footnotes, images, track-changes history and embedded objects.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence


@dataclass
class TextUnit:
    """One editable run of prose."""

    uid: str                       # adapter-specific address, opaque to callers
    text: str
    kind: str = "paragraph"        # paragraph | heading | cell | note | caption | slide
    editable: bool = True          # False -> extracted for context only
    context: str = ""              # e.g. sheet name, slide number, page number
    max_chars: Optional[int] = None  # hard ceiling (PDF blocks, table cells)
    meta: Dict[str, object] = field(default_factory=dict)


class DocumentAdapter:
    """Base class for all format handlers."""

    #: lowercase extensions this adapter claims, without the dot
    extensions: Sequence[str] = ()
    #: human-readable format name
    name: str = "document"
    #: True when the format constrains how much the text may grow
    length_sensitive: bool = False

    def __init__(self, path: str):
        self.path = path
        self._doc = None

    # -- lifecycle -------------------------------------------------------
    def open(self) -> None:            # pragma: no cover - trivial
        raise NotImplementedError

    def units(self) -> List[TextUnit]:
        raise NotImplementedError

    def apply(self, updates: Dict[str, str]) -> None:
        """Write rewritten text back into the in-memory document."""
        raise NotImplementedError

    def save(self, out_path: str) -> None:
        raise NotImplementedError

    def close(self) -> None:
        self._doc = None

    # -- helpers ---------------------------------------------------------
    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    @property
    def size(self) -> int:
        try:
            return os.path.getsize(self.path)
        except OSError:
            return 0


# ---------------------------------------------------------------------------
# Run-level redistribution: the core trick for DOCX/PPTX/ODT
# ---------------------------------------------------------------------------
def redistribute(runs: Sequence[str], new_text: str) -> List[str]:
    """Spread ``new_text`` back over a paragraph's formatting runs.

    A Word paragraph is a sequence of runs, each with its own bold/italic/font.
    Rewriting the paragraph as one string and dumping it into the first run
    would flatten all of that.  Instead we keep the run boundaries and give each
    run a proportional slice of the new text, snapped to word boundaries so no
    run ever starts or ends mid-word.

    Runs that were empty stay empty; the last run absorbs any remainder.
    """
    runs = list(runs)
    if not runs:
        return []
    if len(runs) == 1:
        return [new_text]

    old_total = sum(len(r) for r in runs)
    if old_total == 0:
        out = [""] * len(runs)
        out[0] = new_text
        return out

    # Word-boundary positions in the new text.
    boundaries = [0]
    for i, ch in enumerate(new_text):
        if ch.isspace():
            boundaries.append(i + 1)
    boundaries.append(len(new_text))

    def snap(pos: int) -> int:
        return min(boundaries, key=lambda b: (abs(b - pos), b))

    out: List[str] = []
    consumed = 0
    acc = 0
    for i, run in enumerate(runs):
        if i == len(runs) - 1:
            out.append(new_text[consumed:])
            continue
        if not run:
            out.append("")
            continue
        acc += len(run)
        target = int(round(len(new_text) * acc / old_total))
        cut = snap(target)
        if cut < consumed:
            cut = consumed
        out.append(new_text[consumed:cut])
        consumed = cut
    return out


def split_kept(text: str) -> tuple[str, str, str]:
    """Split into (leading whitespace, body, trailing whitespace)."""
    stripped = text.strip()
    if not stripped:
        return text, "", ""
    start = text.index(stripped[0])
    end = start + len(stripped)
    return text[:start], text[start:end], text[end:]
