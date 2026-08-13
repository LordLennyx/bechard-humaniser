"""Semantic safety guards.

A humaniser that changes what a document *says* is worse than useless, so every
candidate rewrite has to clear three independent checks:

1. **Invariants** - a deterministic check that meaning-critical tokens are
   untouched: negations, numbers, comparatives, modals, and protected spans.
   This exists because embedding models are famously blind to polarity: MiniLM
   scores "sales increased 20%" against "sales decreased 20%" at 0.72, i.e. it
   would happily wave through an inverted fact.  The invariant check will not.
2. **Similarity** - MiniLM cosine, catching wholesale topic drift that the
   invariant check cannot see.
3. **Sanity** - length ratio, repetition and well-formedness.

A candidate must pass all three.  When in doubt the original is kept: the
engine's failure mode is "did less humanising", never "changed the facts".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Sequence

from bh.core.metrics import fold
from bh.core.protect import _SENTINEL_RE

# ---------------------------------------------------------------------------
# Tokens whose multiset must be identical before and after a rewrite.
# ---------------------------------------------------------------------------
NEGATIONS = {
    # English
    "not", "no", "never", "none", "nothing", "nobody", "nowhere", "neither",
    "nor", "without", "cannot", "cant", "wont", "dont", "doesnt", "didnt",
    "isnt", "arent", "wasnt", "werent", "hasnt", "havent", "hadnt",
    "shouldnt", "wouldnt", "couldnt", "mustnt", "unable", "fail", "fails",
    "failed", "lack", "lacks", "lacking", "absent", "except", "unless",
    # French
    # "plus" removed: it is an ordinary English conjunction ("six plus six"),
    # and the French negation it belongs to always carries "ne" as well.
    "ne", "pas", "jamais", "rien", "aucun", "aucune", "ni", "sans",
    "personne", "nul", "nulle", "sauf", "hormis", "depourvu", "incapable",
}

DIRECTIONAL = {
    # comparatives / polarity carriers - swapping any of these inverts a claim
    "more", "less", "fewer", "greater", "lower", "higher", "smaller", "larger",
    "bigger", "increase", "increases", "increased", "increasing", "rise",
    "rises", "rose", "rising", "grow", "grows", "grew", "growing", "gain",
    "gains", "up", "upward", "decrease", "decreases", "decreased",
    "decreasing", "fall", "falls", "fell", "falling", "drop", "drops",
    "dropped", "decline", "declines", "declined", "downward",
    # up/down/over/under stay in the set; _bag() only counts them when a figure
    # is nearby, so "sales are down 20%" is still protected while "wrote up a
    # report" is not treated as a direction claim.
    "up", "down", "over", "under",
    "above", "below", "before", "after", "best", "worst",
    "better", "worse", "maximum", "minimum", "most", "least", "always",
    "majority", "minority", "positive", "negative", "gain", "loss", "profit",
    # French
    "plus", "moins", "superieur", "inferieur", "hausse", "baisse",
    "augmente", "augmentation", "diminue", "diminution", "croissance",
    "recul", "avant", "apres", "dessus", "dessous", "meilleur", "pire",
    "maximum", "minimum", "toujours", "majorite", "minorite", "benefice",
    "perte", "gain",
}

MODALS = {
    "must", "shall", "should", "may", "might", "can", "could", "will",
    "would", "ought", "required", "mandatory", "optional", "prohibited",
    "forbidden", "permitted", "allowed",
    "doit", "doivent", "devra", "devrait", "peut", "peuvent", "pourrait",
    "faut", "obligatoire", "interdit", "autorise", "facultatif",
}

_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
# Must end on a digit.  A trailing "." or "," belongs to the sentence, not the
# number: "...in 2016." would otherwise be recorded as the number "2016." and
# compare unequal to the same figure mid-sentence, so every rewrite that moved
# a number away from a sentence end was rejected as a meaning change.
_NUM = re.compile(r"\d(?:[\d.,]*\d)?")


# "up", "down", "over" and "under" carry a real claim next to a figure
# ("sales are up 20%"), but far more often they are just verb particles or
# prepositions - "wrote up a report", "over the years".  Counting them
# unconditionally rejected sound rewrites such as "reported" -> "wrote up" as
# a direction change.  They are only counted when a number is nearby.
_AMBIGUOUS_DIRECTION = {"up", "down", "over", "under"}
_NEAR_NUMBER_WINDOW = 3


# Tokenise letters AND digits: the proximity test below needs to see "20" next
# to "up", and the letters-only pattern used elsewhere never does.
_ANY_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
_HAS_DIGIT = re.compile(r"\d")


# Directional words are compared by *class*, not by exact form.
#
# Comparing exact words made the guard reject sound paraphrases: "happens
# mainly in the leaves" -> "most of it happens in the leaves" was refused as a
# direction change, because "most" is a quantity word and "mainly" is not the
# same string.  A guard that rejects most valid rewrites is a guard nobody can
# use.  Classes keep the protection that matters - swapping *across* a class
# still fails - while allowing synonymous rewording inside one.
_DIRECTION_CLASS: Dict[str, str] = {}


def _register(cls: str, *words: str) -> None:
    for w in words:
        _DIRECTION_CLASS[w] = cls


# "plus" is deliberately absent: in English it is a conjunction ("six of carbon
# dioxide plus six of water") and in French it is both "more" and half of the
# negation "ne...plus".  Too ambiguous to carry a direction claim.
_register("UP", "more", "greater", "higher", "larger", "bigger", "increase",
          "increases", "increased", "increasing", "rise", "rises", "rose",
          "rising", "grow", "grows", "grew", "growing", "gain", "gains",
          "up", "upward", "superieur", "hausse", "augmente",
          "augmentation", "croissance")
_register("DOWN", "less", "fewer", "lower", "smaller", "decrease", "decreases",
          "decreased", "decreasing", "fall", "falls", "fell", "falling",
          "drop", "drops", "dropped", "decline", "declines", "declined",
          "down", "downward", "loss", "moins", "inferieur", "baisse",
          "diminue", "diminution", "recul", "perte")
_register("MOST", "most", "majority", "mainly", "mostly", "largely",
          "primarily", "chiefly", "majorite", "plupart", "surtout")
_register("LEAST", "least", "few", "minority", "minorite", "peu")
_register("BEST", "best", "better", "meilleur")
_register("WORST", "worst", "worse", "pire")
_register("MAX", "maximum")
_register("MIN", "minimum")
_register("ALWAYS", "always", "toujours")
_register("BEFORE", "before", "avant")
_register("AFTER", "after", "apres")
_register("ABOVE", "above", "over", "dessus")
_register("BELOW", "below", "under", "dessous")
_register("POSITIVE", "positive", "profit", "benefice")
_register("NEGATIVE", "negative")

# Every word that has a class must also be recognised in the first place, or
# one side of a comparison counts it and the other does not: "mainly" was
# classified as MOST but absent from DIRECTIONAL, so "mainly" -> "most" still
# read as a change.
DIRECTIONAL |= set(_DIRECTION_CLASS)


def _bag(text: str, vocab: set[str], classify: bool = False) -> Dict[str, int]:
    out: Dict[str, int] = {}
    tokens = _ANY_TOKEN.findall(fold(text.lower()))
    is_num = [bool(_HAS_DIGIT.search(t)) for t in tokens]

    for i, tok in enumerate(tokens):
        w = tok.replace("'", "")
        if w not in vocab:
            continue
        if w in _AMBIGUOUS_DIRECTION:
            lo = max(0, i - _NEAR_NUMBER_WINDOW)
            hi = min(len(tokens), i + _NEAR_NUMBER_WINDOW + 1)
            if not any(is_num[lo:hi]):
                # A verb particle or preposition, not a quantitative claim.
                continue
        key = _DIRECTION_CLASS.get(w, w) if classify else w
        out[key] = out.get(key, 0) + 1
    return out


# What must never happen is an *inversion*.  Requiring the direction bags to
# match exactly also forbade ordinary paraphrase - "considerably more involved"
# -> "a good deal messier" drops an UP token without changing the claim, and a
# guard that blocks that blocks most generative rewriting.
#
# So each pair of opposites is reduced to a balance, and only a change of
# *sign* is refused.  "increased" -> "decreased" flips +1 to -1 and fails;
# dropping a comparative moves +1 to 0 and passes.
_OPPOSITES = [
    ("UP", "DOWN"), ("MOST", "LEAST"), ("BEST", "WORST"), ("MAX", "MIN"),
    ("ABOVE", "BELOW"), ("BEFORE", "AFTER"), ("POSITIVE", "NEGATIVE"),
]


def _sign(n: int) -> int:
    return (n > 0) - (n < 0)


def _direction_flipped(before: Dict[str, int], after: Dict[str, int]) -> str:
    for a, b in _OPPOSITES:
        s1 = _sign(before.get(a, 0) - before.get(b, 0))
        s2 = _sign(after.get(a, 0) - after.get(b, 0))
        if s1 and s2 and s1 != s2:
            return f"{a}/{b}"
    # Classes with no opposite (ALWAYS) must not simply appear or vanish.
    for key in ("ALWAYS",):
        if bool(before.get(key)) != bool(after.get(key)):
            return key
    return ""


@dataclass
class GuardResult:
    ok: bool
    reason: str = ""
    similarity: float = 1.0


class Invariants:
    """Precomputed fingerprint of the meaning-critical content of a sentence."""

    __slots__ = ("negations", "directional", "modals", "numbers", "sentinels", "text")

    def __init__(self, text: str):
        self.text = text
        self.negations = _bag(text, NEGATIONS)
        self.directional = _bag(text, DIRECTIONAL, classify=True)
        self.modals = _bag(text, MODALS)
        self.numbers = sorted(_NUM.findall(text))
        self.sentinels = sorted(m.group(0).lower() for m in _SENTINEL_RE.finditer(text))

    def check(self, candidate: str) -> GuardResult:
        other = Invariants(candidate)
        if other.sentinels != self.sentinels:
            return GuardResult(False, "protected span lost or duplicated")
        if other.numbers != self.numbers:
            return GuardResult(False, "numeric content changed")
        if other.negations != self.negations:
            return GuardResult(False, "negation changed")
        flipped = _direction_flipped(self.directional, other.directional)
        if flipped:
            return GuardResult(False, f"direction/comparison changed ({flipped})")
        if other.modals != self.modals:
            return GuardResult(False, "modality changed")
        return GuardResult(True)


# ---------------------------------------------------------------------------
_REPEAT = re.compile(r"\b(\w+)(\s+\1\b){1,}", re.I)
_SPACE_BEFORE_PUNCT = re.compile(r"\s+[,.;:!?]")
_DOUBLE_PUNCT = re.compile(r"[,;:]{2,}|\.{4,}|\?{3,}|!{3,}")
# A dangling dash, or two parenthetical asides glued onto one sentence.
_DASH_ARTEFACT = re.compile(r"\s-\s*[.!?]\s*$|\s-\s*$|(?:\s-\s.*){2,}")

# Discourse markers that may legitimately open a sentence - but only one of
# them.  Injecting a hedge in front of a sentence that already starts with a
# connective produces "Roughly, furthermore, businesses...", which reads worse
# than the AI text we started from.
_MARKERS = (
    r"still|even so|then again|granted|true|fair enough|that aside|either way|"
    r"put simply|worth noting|roughly|more or less|pretty much|by and large|"
    r"for the most part|in most cases|usually|basically|actually|clearly|"
    r"worth saying|worth noting|note that|keep in mind|remember|in the end|"
    r"so to speak|give or take|at least in practice|in practice|as far as it goes|"
    r"grosso modo|en gros|a peu pres|plus ou moins|la plupart du temps|"
    r"honestly|frankly|overall|on balance|in short|and|but|so|yet|also|plus|"
    r"however|though|moreover|furthermore|additionally|therefore|thus|hence|"
    r"consequently|nevertheless|nonetheless|indeed|notably|importantly|"
    r"ultimately|essentially|specifically|particularly|similarly|finally|"
    r"first|firstly|second|secondly|next|meanwhile|instead|besides|"
    r"cela dit|quand meme|pourtant|mais|donc|ainsi|neanmoins|toutefois|"
    r"cependant|en revanche|notamment|effectivement|finalement|globalement|"
    r"essentiellement|concretement|bref|en gros|plus ou moins|a peu pres|"
    r"certes|bon|reste que|en pratique|dans les faits|en effet|par ailleurs|"
    r"de plus|en outre|par consequent|d'abord|ensuite|enfin"
)
# The separator is optional: "But and organizations..." is just as broken as
# "However, worth saying, ...".
_STACKED_MARKERS = re.compile(
    rf"^\W*(?:{_MARKERS})\b\s*[,:]?\s+(?:{_MARKERS})\b", re.I)
_BURIED_MARKER = re.compile(rf"^[^,]{{5,70}},\s*(?:{_MARKERS})\b\s*,", re.I)
_TRAILING_CONJ = re.compile(r"\b(?:and|or|but|so|yet|because|which|that|of|to|"
                            r"in|on|for|with|et|ou|mais|donc|car|que|qui|de|"
                            r"pour|dans|avec)\s*[.!?]?\s*$", re.I)
_DANGLING_GERUND = re.compile(
    r"\b(?:drives|shapes|shows|proves|makes|gives|takes|holds|keeps|"
    r"montre|prouve|donne|garde)\s+\w+ing\b", re.I)


def sane(candidate: str, original: str, max_len_ratio: float = 1.45,
         min_len_ratio: float = 0.45) -> GuardResult:
    """Cheap well-formedness checks that run before any model is consulted."""
    c = candidate.strip()
    if not c:
        return GuardResult(False, "empty")
    if len(c) < 2:
        return GuardResult(False, "too short")

    o_words = len(_WORD.findall(original))
    c_words = len(_WORD.findall(c))
    if o_words >= 4:
        ratio = c_words / o_words
        if ratio > max_len_ratio:
            return GuardResult(False, f"too long ({ratio:.2f}x)")
        if ratio < min_len_ratio:
            return GuardResult(False, f"too short ({ratio:.2f}x)")

    if _REPEAT.search(c):
        return GuardResult(False, "word repeated")
    if _DOUBLE_PUNCT.search(c):
        return GuardResult(False, "punctuation artefact")
    if _DASH_ARTEFACT.search(c) and not _DASH_ARTEFACT.search(original):
        return GuardResult(False, "dangling or duplicated dash aside")
    if _SPACE_BEFORE_PUNCT.search(c) and not _SPACE_BEFORE_PUNCT.search(original):
        return GuardResult(False, "stray space before punctuation")
    # A rewrite must not start with a dangling conjunction/comma.
    if re.match(r"^\s*[,;:.]", c):
        return GuardResult(False, "leading punctuation")
    # Balanced brackets and quotes
    for opener, closer in (("(", ")"), ("[", "]"), ("{", "}")):
        if c.count(opener) != c.count(closer):
            if original.count(opener) == original.count(closer):
                return GuardResult(False, "unbalanced brackets")
    if c.count('"') % 2 != original.count('"') % 2:
        return GuardResult(False, "unbalanced quotes")

    # Two discourse markers stacked at the head ("Roughly, furthermore, ...").
    if _STACKED_MARKERS.match(c) and not _STACKED_MARKERS.match(original):
        return GuardResult(False, "stacked discourse markers")
    # A marker buried behind a fronted phrase ("In encoding X, additionally, we...").
    if _BURIED_MARKER.match(c) and not _BURIED_MARKER.match(original):
        return GuardResult(False, "marker buried mid-sentence")
    # A clause left hanging on a conjunction after a deletion.
    if _TRAILING_CONJ.search(c) and not _TRAILING_CONJ.search(original):
        return GuardResult(False, "trailing conjunction")
    # "shapes fostering innovation" - a preposition was dropped from in front
    # of a gerund.
    if _DANGLING_GERUND.search(c) and not _DANGLING_GERUND.search(original):
        return GuardResult(False, "dangling gerund")
    return GuardResult(True)


_TERMINAL = ".!?:;\"')]…"


def paragraph_is_sane(original: str, rewritten: str) -> GuardResult:
    """Final whole-paragraph check, applied after all passes.

    Individual edits are each validated against the sentence they touch, but
    they *compose* across passes, and the composition can be broken even when
    every step was fine on its own.  Observed failures include a merge and a
    phrase-move combining into "...captures the inputs and outputs in practice
    the chemistry is considerably more involved" - two sentences fused with no
    punctuation between them.

    Anything that trips this check causes the whole paragraph to revert to the
    original, which is always a valid document.
    """
    o, r = original.strip(), rewritten.strip()
    if not r:
        return GuardResult(False, "empty paragraph")

    from bh.core.metrics import split_sentences, words

    o_sents, r_sents = split_sentences(o), split_sentences(r)
    if not r_sents:
        return GuardResult(False, "no sentences")

    # Every sentence but possibly the last must be terminated.
    for s in r_sents[:-1]:
        if s and s[-1] not in _TERMINAL:
            return GuardResult(False, "sentence without terminal punctuation")
    if o and o[-1] in ".!?" and r[-1] not in _TERMINAL:
        return GuardResult(False, "paragraph lost its final punctuation")

    # A run-on far longer than anything in the source.
    o_max = max((len(words(s)) for s in o_sents), default=0)
    r_max = max((len(words(s)) for s in r_sents), default=0)
    if r_max > max(o_max + 12, int(o_max * 1.6) + 6):
        return GuardResult(False, f"run-on sentence ({r_max} words vs {o_max})")

    # Conjunction pile-ups: "A and B and C and D".
    for s in r_sents:
        low = s.lower()
        if low.count(" and ") >= 3 and not any(
                x.lower().count(" and ") >= 3 for x in o_sents):
            return GuardResult(False, "conjunction pile-up")

    if _REPEAT.search(r) and not _REPEAT.search(o):
        return GuardResult(False, "word repeated")
    return GuardResult(True)


class Guard:
    """Bundles the three checks behind one call."""

    def __init__(self, min_similarity: float = 0.62, use_embeddings: bool = True):
        self.min_similarity = min_similarity
        self.use_embeddings = use_embeddings

    def filter(self, original: str, candidates: Sequence[str]) -> List[tuple[str, float]]:
        """Return the candidates that are safe, paired with their similarity."""
        inv = Invariants(original)
        staged: List[str] = []
        for cand in candidates:
            if cand.strip() == original.strip():
                continue
            if not sane(cand, original).ok:
                continue
            if not inv.check(cand).ok:
                continue
            staged.append(cand)

        if not staged:
            return []
        if not self.use_embeddings:
            return [(c, 1.0) for c in staged]

        from bh.core import lm

        emb = lm.embedder()
        if not emb.available:
            return [(c, 1.0) for c in staged]
        sims = emb.similarities(original, staged)
        return [(c, s) for c, s in zip(staged, sims) if s >= self.min_similarity]

    def filter_many(self, groups: Sequence[tuple[str, Sequence[str]]]
                    ) -> List[List[tuple[str, float]]]:
        """Batched :meth:`filter` over many (original, candidates) pairs.

        Running the embedder once per sentence dominated the runtime; this
        collapses the whole document into a single encode call.
        """
        staged: List[List[str]] = []
        for original, cands in groups:
            inv = Invariants(original)
            keep: List[str] = []
            for cand in cands:
                if cand.strip() == original.strip():
                    continue
                if not sane(cand, original).ok:
                    continue
                if not inv.check(cand).ok:
                    continue
                keep.append(cand)
            staged.append(keep)

        if not self.use_embeddings or not any(staged):
            return [[(c, 1.0) for c in group] for group in staged]

        from bh.core import lm

        emb = lm.embedder()
        if not emb.available:
            return [[(c, 1.0) for c in group] for group in staged]

        # One encode for every distinct string in play.
        texts: List[str] = []
        for (original, _c), keep in zip(groups, staged):
            if keep:
                texts.append(original)
                texts.extend(keep)
        texts = list(dict.fromkeys(texts))
        if not texts:
            return [[] for _ in staged]

        import numpy as np

        vecs = emb.encode(texts)
        index = {t: i for i, t in enumerate(texts)}

        out: List[List[tuple[str, float]]] = []
        for (original, _c), keep in zip(groups, staged):
            row: List[tuple[str, float]] = []
            if keep:
                ov = vecs[index[original]]
                for cand in keep:
                    sim = float(np.dot(ov, vecs[index[cand]]))
                    if sim >= self.min_similarity:
                        row.append((cand, sim))
            out.append(row)
        return out

    def check_one(self, original: str, candidate: str) -> GuardResult:
        r = sane(candidate, original)
        if not r.ok:
            return r
        r = Invariants(original).check(candidate)
        if not r.ok:
            return r
        if self.use_embeddings:
            from bh.core import lm

            emb = lm.embedder()
            if emb.available:
                sim = emb.similarity(original, candidate)
                if sim < self.min_similarity:
                    return GuardResult(False, f"meaning drift ({sim:.2f})", sim)
                return GuardResult(True, "", sim)
        return GuardResult(True)
