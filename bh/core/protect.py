"""Protection masking.

Anything that must survive humanisation byte-for-byte (URLs, e-mails, code,
numbers, citations, file paths, placeholders, proper nouns...) is replaced by an
opaque sentinel before the transforms run and restored afterwards.

Sentinels are chosen so that they are:
  * a single "word" to the tokenizer / spaCy,
  * stable under casing operations,
  * impossible to produce naturally.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Pattern, Tuple

# A sentinel looks like "Bhx7Zq".  Purely alphanumeric so that every tokenizer
# (spaCy, HuggingFace, naive whitespace) keeps it as a single atom, and matched
# case-insensitively so that a stray .lower()/.title() cannot lose it.
_SENTINEL_RE = re.compile(r"Bhx(\d+)Zq", re.I)


def _sent(i: int) -> str:
    return f"Bhx{i}Zq"


# --- Ordered patterns.  Earlier patterns win over later ones. ---------------
PROTECT_PATTERNS: List[Tuple[str, Pattern[str]]] = [
    # fenced / inline code
    ("code_fence", re.compile(r"```.*?```", re.S)),
    ("code_inline", re.compile(r"`[^`\n]+`")),
    # markup & templating placeholders
    ("tag", re.compile(r"</?[A-Za-z][\w:-]*(?:\s[^<>]*)?/?>")),
    ("mustache", re.compile(r"\{\{[^{}]{0,200}\}\}|\{%[^{}]{0,200}%\}")),
    ("brace_var", re.compile(r"\{[A-Za-z_][\w.]*\}|\$\{[^}]{0,100}\}|%\w+%")),
    # network / filesystem
    ("url", re.compile(r"(?:https?://|ftp://|www\.)[^\s<>\"')\]]+", re.I)),
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("winpath", re.compile(r"[A-Za-z]:\\[^\s\"'<>|]+")),
    ("unixpath", re.compile(r"(?<![\w.])/(?:[\w.-]+/){1,}[\w.-]*")),
    ("filename", re.compile(
        r"\b[\w-]+\.(?:py|js|ts|tsx|jsx|java|c|cpp|h|cs|go|rs|rb|php|sh|ps1|sql|"
        r"html|css|json|ya?ml|toml|ini|cfg|xml|csv|tsv|md|txt|pdf|docx?|xlsx?|"
        r"pptx?|zip|tar|gz|exe|dll|png|jpe?g|gif|svg)\b", re.I)),
    # identifiers & references
    ("doi", re.compile(r"\b(?:doi:|DOI:)?10\.\d{4,9}/[-._;()/:\w]+", re.I)),
    ("isbn", re.compile(r"\bISBN(?:-1[03])?:?\s*[\d-]{10,17}\b", re.I)),
    ("arxiv", re.compile(r"\barXiv:\d{4}\.\d{4,5}(?:v\d+)?\b", re.I)),
    ("citation", re.compile(r"\[(?:\d{1,3})(?:\s*[,;-]\s*\d{1,3})*\]")),
    ("cite_author", re.compile(r"\((?:[A-Z][\w'-]+(?:\s+(?:et\s+al\.?|and|&)\s*"
                              r"[A-Z]?[\w'-]*)*,\s*\d{4}[a-z]?)\)")),
    ("ref_marker", re.compile(r"\b(?:Fig(?:ure)?|Tab(?:le)?|Eq(?:uation)?|Sec(?:tion)?|"
                             r"Chap(?:ter)?|App(?:endix)?)\.?\s*\d+(?:\.\d+)*[a-z]?\b")),
    # code-ish identifiers
    ("snake_case", re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+){1,}\b")),
    ("camel_case", re.compile(r"\b[a-z]+(?:[A-Z][a-z0-9]+){1,}\b")),
    ("const_case", re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+){1,}\b")),
    ("dotted_call", re.compile(r"\b\w+(?:\.\w+){1,}\(\)")),
    ("hex", re.compile(r"\b0x[0-9A-Fa-f]+\b|#[0-9A-Fa-f]{3,8}\b")),
    ("uuid", re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)),
    # quantities - never touch a number
    ("datetime", re.compile(r"\b\d{1,4}[/-]\d{1,2}[/-]\d{1,4}\b|\b\d{1,2}:\d{2}(?::\d{2})?\s*(?:[ap]\.?m\.?)?\b", re.I)),
    ("currency", re.compile(r"[$€£¥₹]\s?\d[\d\s.,]*(?:\s?(?:k|m|bn|billion|million|thousand))?", re.I)),
    ("percent", re.compile(r"\b\d[\d.,]*\s?%")),
    ("measure", re.compile(
        r"\b\d[\d.,]*\s?(?:kg|g|mg|lb|oz|km|m|cm|mm|mi|ft|in|l|ml|s|ms|min|h|hr|"
        r"kb|mb|gb|tb|hz|khz|mhz|ghz|w|kw|mw|v|a|°[cf]?|℃|℉)\b", re.I)),
    ("number", re.compile(r"(?<![\w.])[+-]?\d[\d\s.,]*\d|(?<![\w.])[+-]?\d(?![\w.])")),
    # inline maths
    ("math", re.compile(r"\$[^$\n]{1,200}\$|\\\([^)]{1,200}\\\)")),
]

# Named-entity labels from spaCy that must never be rewritten.
PROTECTED_ENTS = {
    "PERSON", "ORG", "GPE", "LOC", "FAC", "NORP", "PRODUCT", "WORK_OF_ART",
    "EVENT", "LAW", "LANGUAGE", "DATE", "TIME", "PERCENT", "MONEY",
    "QUANTITY", "ORDINAL", "CARDINAL",
    # French model labels
    "PER", "MISC",
}


@dataclass
class Mask:
    """Result of masking a piece of text."""

    text: str
    values: Dict[str, str] = field(default_factory=dict)
    kinds: Dict[str, str] = field(default_factory=dict)

    def restore(self, text: str) -> str:
        """Put the original substrings back."""
        if not self.values:
            return text

        def _sub(m: re.Match) -> str:
            return self.values.get(m.group(0), m.group(0))

        # Loop in case a restored value itself contained a sentinel.
        for _ in range(3):
            new = _SENTINEL_RE.sub(_sub, text)
            if new == text:
                break
            text = new
        return text

    def is_sentinel(self, token: str) -> bool:
        return bool(_SENTINEL_RE.fullmatch(token.strip()))

    @property
    def count(self) -> int:
        return len(self.values)


class Protector:
    """Masks and restores protected spans."""

    def __init__(self, extra_patterns: List[Tuple[str, Pattern[str]]] | None = None):
        self.patterns = list(PROTECT_PATTERNS)
        if extra_patterns:
            self.patterns = list(extra_patterns) + self.patterns

    def mask(self, text: str, start_index: int = 0) -> Mask:
        values: Dict[str, str] = {}
        kinds: Dict[str, str] = {}
        counter = start_index

        # Collect all matches from all patterns, then resolve overlaps by
        # (pattern priority, then longest match).
        spans: List[Tuple[int, int, int, str]] = []
        for prio, (kind, pat) in enumerate(self.patterns):
            for m in pat.finditer(text):
                if m.start() == m.end():
                    continue
                spans.append((m.start(), m.end(), prio, kind))

        spans.sort(key=lambda s: (s[0], s[2], -(s[1] - s[0])))

        chosen: List[Tuple[int, int, str]] = []
        cursor = -1
        for start, end, _prio, kind in spans:
            if start < cursor:
                continue
            chosen.append((start, end, kind))
            cursor = end

        if not chosen:
            return Mask(text=text)

        out: List[str] = []
        last = 0
        for start, end, kind in chosen:
            out.append(text[last:start])
            token = _sent(counter)
            counter += 1
            values[token] = text[start:end]
            kinds[token] = kind
            out.append(token)
            last = end
        out.append(text[last:])

        return Mask(text="".join(out), values=values, kinds=kinds)

    def mask_entities(self, mask: Mask, doc) -> Mask:
        """Second pass: mask spaCy named entities inside an already-masked text.

        ``doc`` is a spaCy Doc built over ``mask.text``.
        """
        if doc is None:
            return mask

        spans = [
            (e.start_char, e.end_char)
            for e in doc.ents
            if e.label_ in PROTECTED_ENTS and e.text.strip()
        ]
        # Also protect any multi-word Capitalised sequence that is not at the
        # start of a sentence - conservative proper-noun guard.
        for tok in doc:
            if tok.pos_ == "PROPN" and not tok.is_sent_start:
                spans.append((tok.idx, tok.idx + len(tok.text)))

        if not spans:
            return mask

        spans.sort()
        merged: List[Tuple[int, int]] = []
        for s, e in spans:
            if merged and s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))

        text = mask.text
        counter = len(mask.values) + 10_000
        out: List[str] = []
        last = 0
        values = dict(mask.values)
        kinds = dict(mask.kinds)
        for s, e in merged:
            if s < last:
                continue
            frag = text[s:e]
            if _SENTINEL_RE.search(frag):
                continue
            out.append(text[last:s])
            token = _sent(counter)
            counter += 1
            values[token] = frag
            kinds[token] = "entity"
            out.append(token)
            last = e
        out.append(text[last:])

        return Mask(text="".join(out), values=values, kinds=kinds)


_default = Protector()


def mask(text: str) -> Mask:
    return _default.mask(text)


def strip_sentinels(text: str) -> str:
    """Remove sentinels entirely (used for length/statistics only)."""
    return _SENTINEL_RE.sub("X", text)


def has_sentinel(text: str) -> bool:
    return bool(_SENTINEL_RE.search(text))


def sentinel_count(text: str) -> int:
    return len(_SENTINEL_RE.findall(text))
