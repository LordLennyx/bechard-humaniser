"""Candidate-generating transformations.

Each generator takes a sentence (already typography-normalised and masked) and
returns *candidate* rewrites.  Nothing here decides anything: generators are
deliberately over-productive, and :mod:`bh.core.engine` scores the pool and
picks a winner.  That split is what lets the engine stay aggressive without
being reckless - a bad candidate simply loses.

All generators are pure functions of (text, context) plus the context's RNG, so
a given seed reproduces a given document exactly.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence

from bh.core.metrics import fold, words
from bh.core.protect import _SENTINEL_RE

# ---------------------------------------------------------------------------
# Context
# ---------------------------------------------------------------------------
REGISTER_FORMAL = "formal"
REGISTER_NEUTRAL = "neutral"
REGISTER_CASUAL = "casual"


@dataclass
class Ctx:
    pack: object
    rng: random.Random
    register: str = REGISTER_NEUTRAL
    strength: float = 0.6          # 0..1, how far transforms may go
    lang: str = "en"
    doc: object | None = None      # spaCy Doc for this sentence, if available

    @property
    def allow_contractions(self) -> bool:
        return self.register != REGISTER_FORMAL

    @property
    def allow_noise(self) -> bool:
        return self.register == REGISTER_CASUAL or (
            self.register == REGISTER_NEUTRAL and self.strength >= 0.55
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
# True coordinating conjunctions take no comma when they open a sentence.
# "Also" and "Plus" are conjunctive adverbs and do take one ("Also, this...").
COORDINATORS = {
    "and", "but", "so", "yet", "or", "nor",
    "et", "mais", "donc", "ou", "car", "ni",
}

# Sentences already opening with one of these must not receive another marker.
_ALREADY_MARKED = re.compile(
    r"^\W*(?:still|even so|then again|granted|true|and|but|so|yet|also|plus|"
    r"however|though|moreover|furthermore|additionally|therefore|thus|hence|"
    r"consequently|nevertheless|nonetheless|indeed|notably|importantly|"
    r"ultimately|essentially|basically|roughly|usually|overall|first|finally|"
    r"meanwhile|instead|besides|actually|clearly|honestly|frankly|"
    r"cela dit|quand meme|pourtant|mais|donc|ainsi|neanmoins|toutefois|"
    r"cependant|notamment|finalement|globalement|bref|certes|bon|en effet|"
    r"par ailleurs|de plus|en outre|par consequent|d'abord|ensuite|enfin)"
    r"\b\s*[,:]?", re.I)


def _match_case(original: str, replacement: str) -> str:
    """Give ``replacement`` the capitalisation pattern of ``original``."""
    if not replacement or not original:
        return replacement
    if original.isupper() and len(original) > 1:
        return replacement.upper()
    if original[0].isupper():
        return replacement[0].upper() + replacement[1:]
    return replacement


_AN_NEEDED = re.compile(r"\ba\s+(?=[aeiou])(?!use|uni|user|one|euro|ubiqu)", re.I)
_A_NEEDED = re.compile(r"\ban\s+(?![aeiouAEIOU]|hour|honest|honou?r|heir)", re.I)


# French elision: le/la/de/ne/que/se/ce/je/me/te + vowel or mute h must contract.
# A substitution that changes the following word breaks it - "la dimension
# physique" rewritten to "la aspect physique" instead of "l'aspect physique".
_ELISION = re.compile(
    r"\b([Ll]a|[Ll]e|[Dd]e|[Nn]e|[Qq]ue|[Ss]e|[Cc]e|[Jj]e|[Mm]e|[Tt]e)\s+"
    r"(?=[aeiouyàâäéèêëîïôöûüh])", re.UNICODE)
# "à le" / "de le" / "de les" contract too.
_CONTRACTIONS_FR = [
    (re.compile(r"\bà\s+le\b"), "au"), (re.compile(r"\bà\s+les\b"), "aux"),
    (re.compile(r"\bde\s+le\b"), "du"), (re.compile(r"\bde\s+les\b"), "des"),
]


def fix_articles(text: str) -> str:
    """Repair a/an after a substitution ("a overall approach" -> "an overall")."""
    t = _AN_NEEDED.sub(lambda m: ("An " if m.group(0)[0].isupper() else "an "), text)
    t = _A_NEEDED.sub(lambda m: ("A " if m.group(0)[0].isupper() else "a "), t)
    return t


def fix_elision(text: str) -> str:
    """Repair French elision and article contraction after a substitution."""
    t = _ELISION.sub(lambda m: m.group(1)[:-1] + "'", text)
    for pat, repl in _CONTRACTIONS_FR:
        t = pat.sub(repl, t)
    return t


def _tidy(text: str) -> str:
    """Repair the seams left by deletions and substitutions."""
    t = text
    t = fix_articles(t)
    t = fix_elision(t)
    t = re.sub(r"\b(?:and|but|so|yet|or)\s+(and|but|so|yet|or)\b", r"\1", t, flags=re.I)
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = re.sub(r"\(\s+", "(", t)
    t = re.sub(r"\s+\)", ")", t)
    t = re.sub(r",\s*,", ",", t)
    t = re.sub(r"^\s*[,;:]\s*", "", t)
    t = re.sub(r"\s*,\s*\.", ".", t)
    t = re.sub(r"\.\s*\.(?!\.)", ".", t)
    t = t.strip()
    if t:
        # Re-capitalise the first alphabetic character.
        for i, ch in enumerate(t):
            if ch.isalpha():
                if not _SENTINEL_RE.match(t[i:]):
                    t = t[:i] + ch.upper() + t[i + 1 :]
                break
    return t


def _sub_folded(text: str, pattern: str, repl_fn: Callable[[re.Match], str],
                count: int = 0) -> str:
    """Regex-substitute against the accent-folded view of ``text`` while
    editing the original string.

    ``fold`` preserves length exactly, so match offsets are transferable.  This
    is what lets the French pack write its patterns without accents and still
    match accented source text.
    """
    folded = fold(text)
    out: List[str] = []
    last = 0
    n = 0
    for m in re.finditer(pattern, folded, re.I):
        if count and n >= count:
            break
        out.append(text[last : m.start()])
        # Re-anchor the match onto the original text so the replacement callback
        # sees real (accented) content.
        real = re.match(pattern, text[m.start() : m.end()], re.I) or m
        out.append(repl_fn(real))
        last = m.end()
        n += 1
    out.append(text[last:])
    return "".join(out)


def _has_sentinel_overlap(text: str, start: int, end: int) -> bool:
    for m in _SENTINEL_RE.finditer(text):
        if m.start() < end and start < m.end():
            return True
    return False


# ---------------------------------------------------------------------------
# 1. Typography  (deterministic, always applied, document-wide)
# ---------------------------------------------------------------------------
def normalize_typography(text: str, pack) -> str:
    """Replace LLM/typesetter characters with what a person actually types.

    The em dash is the single most cited "AI tell"; smart quotes, non-breaking
    spaces and zero-width characters are close behind and several detectors
    flag zero-width characters outright.
    """
    if not text:
        return text
    out = text
    for src, dst in pack.TYPOGRAPHY.items():
        if src in out:
            out = out.replace(src, dst)
    # An em dash became ", " - collapse the damage if it produced ", ,"
    out = re.sub(r",\s*,", ",", out)
    out = re.sub(r",\s*([.;:!?])", r"\1", out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    return out


# ---------------------------------------------------------------------------
# 2. Filler phrases
# ---------------------------------------------------------------------------
def filler_variants(text: str, ctx: Ctx, limit: int = 3) -> List[str]:
    pack = ctx.pack
    out: List[str] = []
    folded = fold(text)
    for pattern, options in pack.FILLER_PHRASES.items():
        m = re.search(pattern, folded, re.I)
        if not m:
            continue
        if _has_sentinel_overlap(text, m.start(), m.end()):
            continue
        for opt in options[: limit + 1]:
            original = text[m.start() : m.end()]
            repl = _match_case(original, opt) if opt else ""
            cand = text[: m.start()] + repl + text[m.end() :]
            cand = _tidy(cand)
            if cand and cand != text:
                out.append(cand)
        if len(out) >= limit * 2:
            break
    return out


# ---------------------------------------------------------------------------
# 3. Sentence-initial connectives
# ---------------------------------------------------------------------------
def opener_variants(text: str, ctx: Ctx) -> List[str]:
    pack = ctx.pack
    folded = fold(text)
    out: List[str] = []
    for opener, options in pack.OPENERS.items():
        f_open = fold(opener)
        pat = r"^\s*" + re.escape(f_open) + r"\s*,?\s+"
        m = re.match(pat, folded, re.I)
        if not m:
            continue
        rest = text[m.end() :]
        if not rest:
            continue
        for opt in options:
            if opt:
                head = opt[0].upper() + opt[1:]
                if head.endswith((",", ":")):
                    cand = f"{head} {rest}"
                elif head.lower() in COORDINATORS:
                    # "But he left." - a coordinator takes no comma.
                    cand = f"{head} {rest}"
                else:
                    # "Finally, those who..." - an adverbial does, however short.
                    cand = f"{head}, {rest}"
            else:
                cand = rest[0].upper() + rest[1:] if rest[0].isalpha() else rest
            cand = _tidy(cand)
            if cand and cand != text:
                out.append(cand)
        break  # only one opener per sentence
    return out


def mid_connective_variants(text: str, ctx: Ctx, limit: int = 2) -> List[str]:
    pack = ctx.pack
    folded = fold(text)
    out: List[str] = []
    for phrase, options in pack.MID_CONNECTIVES.items():
        f = fold(phrase)
        pat = r"\b" + re.escape(f) + r"\b"
        m = re.search(pat, folded, re.I)
        if not m or _has_sentinel_overlap(text, m.start(), m.end()):
            continue
        for opt in options:
            original = text[m.start() : m.end()]
            cand = _tidy(text[: m.start()] + _match_case(original, opt) + text[m.end() :])
            if cand and cand != text:
                out.append(cand)
        if len(out) >= limit * 2:
            break
    return out


# ---------------------------------------------------------------------------
# 4. AI vocabulary
# ---------------------------------------------------------------------------
def ai_word_variants(text: str, ctx: Ctx, max_swaps: int = 3) -> List[str]:
    """Swap "AI vocabulary" for ordinary words.

    Two candidate shapes are produced: single swaps (safe, easy to score) and
    one combined swap of everything found (maximal fingerprint removal).
    """
    pack = ctx.pack
    never = getattr(pack, "NEVER_REPLACE", set())
    folded = fold(text)
    hits: List[tuple[int, int, str, List[str]]] = []

    for m in re.finditer(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", folded, re.UNICODE):
        w = m.group(0).lower()
        if w in never:
            continue
        options = pack.AI_WORDS.get(w)
        if not options:
            continue
        if _has_sentinel_overlap(text, m.start(), m.end()):
            continue
        hits.append((m.start(), m.end(), text[m.start() : m.end()], options))

    if not hits:
        return []

    out: List[str] = []
    # a) individual swaps
    for start, end, original, options in hits[:max_swaps]:
        for opt in options[:3]:
            if not _gender_ok(ctx.lang, text, start, original, opt):
                continue
            opt = _inflect(ctx.lang, text, start, opt)
            cand = text[:start] + _match_case(original, opt) + text[end:]
            cand = _tidy(cand)
            if cand != text:
                out.append(cand)

    # b) everything at once
    if len(hits) > 1:
        for pick in range(min(2, max(len(o[3]) for o in hits))):
            buf = text
            for start, end, original, options in reversed(hits):
                opt = options[min(pick, len(options) - 1)]
                if not _gender_ok(ctx.lang, buf, start, original, opt):
                    continue
                opt = _inflect(ctx.lang, buf, start, opt)
                buf = buf[:start] + _match_case(original, opt) + buf[end:]
            buf = _tidy(buf)
            if buf != text:
                out.append(buf)
    return out


# ---------------------------------------------------------------------------
# 5. Contractions  (English only in practice)
# ---------------------------------------------------------------------------
def scrub_vocabulary(text: str, ctx: Ctx, guard=None) -> str:
    """Strip AI filler phrases and AI vocabulary in one deterministic pass.

    These are the highest-confidence, lowest-risk edits available, and they are
    exactly what a detector's "AI vocabulary" feature keys on.  Left to compete
    in the candidate pool they lose: the engine picks one winner per sentence
    per pass, so a sentence containing "leverage", "robust", "facilitate" and
    "seamless" would shed at most one of them before the score hit target and
    processing stopped.  Applying them up front removes the whole fingerprint,
    and leaves the scored search to do what only it can do - structure.

    Every edit is still validated; anything that trips a guard is reverted, so
    this cannot introduce a meaning change.
    """
    pack = ctx.pack
    rng = ctx.rng
    never = getattr(pack, "NEVER_REPLACE", set())
    current = text

    # 1. filler phrases (whole-phrase deletions and reductions)
    for pattern, options in pack.FILLER_PHRASES.items():
        m = re.search(pattern, fold(current), re.I)
        if not m or _has_sentinel_overlap(current, m.start(), m.end()):
            continue
        opt = options[0] if len(options) == 1 else rng.choice(options)
        original = current[m.start():m.end()]
        candidate = _tidy(current[:m.start()]
                          + (_match_case(original, opt) if opt else "")
                          + current[m.end():])
        if candidate and _accept(current, candidate, guard):
            current = candidate

    # 1b. connecteur en tete de phrase.
    #
    # « Moreover », « Furthermore », « De plus », « Par ailleurs »... : c'est le
    # deuxieme marqueur le plus lourd apres le vocabulaire, et il etait traite
    # par la reecriture.  En mode nettoyage il faut l'enlever ici, sinon un
    # texte dont tout le vocabulaire a ete nettoye garde un score maximal.
    folded_head = fold(current).lstrip()
    offset = len(current) - len(current.lstrip())
    for opener, options in pack.OPENERS.items():
        f = fold(opener)
        if not folded_head.lower().startswith(f):
            continue
        after = folded_head[len(f):]
        if after and after[0].isalpha():
            continue                      # « Ainsi » dans « Ainsimeme »
        end = offset + len(f)
        while end < len(current) and current[end] in " ,:":
            end += 1
        if end >= len(current):
            break
        opt = options[0] if len(options) == 1 else rng.choice(options)
        rest = current[end:]
        if opt:
            head = opt[0].upper() + opt[1:]
            joiner = " " if head.endswith((",", ":")) else (
                " " if head.lower() in COORDINATORS else ", ")
            candidate = _tidy(current[:offset] + head + joiner + rest)
        else:
            candidate = _tidy(current[:offset] + rest)
        if candidate and _accept(current, candidate, guard):
            current = candidate
        break

    # 2. single-word AI vocabulary.
    #
    # Offsets are re-derived on every iteration rather than precomputed:
    # _tidy() normalises the *whole* string (articles, doubled conjunctions,
    # collapsed spaces), so any edit can shift every position after it.  Caching
    # match positions across edits silently splices replacements into the wrong
    # place - "requires significant investment" came out as "requires worth
    # noting investment".
    cursor = 0
    for _ in range(40):                       # bounded: never loop forever
        hit = None
        for m in re.finditer(r"[^\W\d_]+(?:['’-][^\W\d_]+)*",
                             fold(current), re.UNICODE):
            if m.start() < cursor:
                continue
            w = m.group(0).lower()
            if w in never or w not in pack.AI_WORDS:
                continue
            if _has_sentinel_overlap(current, m.start(), m.end()):
                continue
            hit = (m.start(), m.end(), pack.AI_WORDS[w])
            break
        if hit is None:
            break

        start, end, options = hit
        original = current[start:end]
        # En francais, un remplacement de genre different laisse le determinant
        # en place : "un enjeu majeur" devenait "un question important".
        allowed = [o for o in options
                   if _gender_ok(ctx.lang, current, start, original, o)]
        if not allowed:
            cursor = end
            continue
        opt = _inflect(ctx.lang, current, start, _pick(allowed, rng))
        candidate = _tidy(current[:start] + _match_case(original, opt) + current[end:])
        if candidate and _accept(current, candidate, guard):
            current = candidate
            cursor = start + len(opt)
        else:
            cursor = end

    return current


def _gender_ok(lang: str, text: str, start: int, original: str,
               replacement: str) -> bool:
    """Accord de genre, pour le francais uniquement."""
    if not lang.startswith("fr"):
        return True
    try:
        from bh.lexicon.fr_gender import agrees

        return agrees(text, start, original, replacement)
    except Exception:
        return True


def _inflect(lang: str, text: str, start: int, replacement: str) -> str:
    """Retient la forme accordee d'un adjectif ecrit "masculin|feminin"."""
    if not lang.startswith("fr") or "|" not in replacement:
        return replacement.split("|")[0]
    try:
        from bh.lexicon.fr_gender import inflect

        return inflect(text, start, replacement)
    except Exception:
        return replacement.split("|")[0]


def _pick(options: List[str], rng: random.Random) -> str:
    """Choose a replacement, biased towards the first (most natural) option.

    A uniform draw makes a document read oddly: the third-choice synonym is
    listed third for a reason.  Some variety is still wanted so the same word
    is not translated identically 200 times.
    """
    if len(options) == 1:
        return options[0]
    weights = [0.55, 0.27, 0.12, 0.06][: len(options)]
    while len(weights) < len(options):
        weights.append(0.03)
    return rng.choices(options, weights=weights, k=1)[0]


def _accept(before: str, after: str, guard) -> bool:
    """Validate a scrub edit; without a guard, fall back to the cheap checks."""
    if after == before:
        return False
    if guard is None:
        from bh.core.guards import Invariants, sane
        return sane(after, before).ok and Invariants(before).check(after).ok
    return guard.check_one(before, after).ok


def contraction_variants(text: str, ctx: Ctx) -> List[str]:
    if not ctx.allow_contractions:
        return []
    pack = ctx.pack
    out: List[str] = []

    contracted = text
    n = 0
    for src, dst in pack.CONTRACTIONS.items():
        pat = r"\b" + re.escape(src) + r"\b"
        new = re.sub(pat, lambda m: _match_case(m.group(0), dst), contracted, count=1, flags=re.I)
        if new != contracted:
            contracted = new
            n += 1
        if n >= 3:
            break
    if n:
        out.append(_tidy(contracted))

    # The reverse direction is just as useful: variety between sentences is
    # what burstiness actually measures.
    expanded = text
    n = 0
    for src, dst in pack.EXPANSIONS.items():
        pat = r"\b" + re.escape(src).replace(r"\'", "['’]") + r"\b"
        new = re.sub(pat, lambda m: _match_case(m.group(0), dst), expanded, count=1, flags=re.I)
        if new != expanded:
            expanded = new
            n += 1
        if n >= 2:
            break
    if n:
        out.append(_tidy(expanded))
    return out


# ---------------------------------------------------------------------------
# 6. Punctuation habits
# ---------------------------------------------------------------------------
def punctuation_variants(text: str, ctx: Ctx) -> List[str]:
    out: List[str] = []

    # Semicolon -> full stop (humans under-use the semicolon; LLMs love it)
    if ";" in text:
        m = re.search(r";\s+([a-zà-ÿ])", text)
        if m:
            cand = text[: m.start()] + ". " + m.group(1).upper() + text[m.end() :]
            out.append(_tidy(cand))
        out.append(_tidy(re.sub(r"\s*;\s*", ", ", text, count=1)))

    # Colon -> full stop, when what follows is a clause
    m = re.search(r":\s+([a-zà-ÿ]\w+\s+\w+)", text)
    if m:
        cand = text[: m.start()] + ". " + m.group(1)[0].upper() + m.group(1)[1:] + text[m.end() :]
        out.append(_tidy(cand))

    # Oxford comma removal - a genuine idiolect marker, but only inside a real
    # short list.  Applied to "X, and these reactions take place in the
    # membranes" it deleted the comma joining two independent clauses, produced
    # a run-on, and undid the comma merge_pair had just correctly inserted.
    # Requiring two existing commas and a short tail confines it to lists.
    m = re.search(r"(\w),\s+(and|or|et|ou)\s+([\w'-]+(?:\s+[\w'-]+){0,3})\s*[.!?]?$", text)
    if m and text.count(",") >= 2:
        out.append(_tidy(text[: m.start()] + f"{m.group(1)} {m.group(2)} {m.group(3)}"
                         + text[m.end():]))
    return out


# ---------------------------------------------------------------------------
# 7. Structural rewrites (regex-level, language-aware, conservative)
# ---------------------------------------------------------------------------
# Existential "there" only.  "It is important that X" is extraposition, not an
# expletive subject, and rewriting it yields "Important to note organizations
# seeking..." - grammatical rubbish that the meaning guards cannot see.
_EXPLETIVE_EN = re.compile(
    r"^There\s+(?:is|are|was|were)\s+(?:a\s+|an\s+|the\s+|many\s+|several\s+|"
    r"some\s+|few\s+|numerous\s+)?(.{3,80}?)\s+(?:that|which|who)\s+(\w+)", re.I)


def expletive_variants(text: str, ctx: Ctx) -> List[str]:
    """"There are many factors that affect X" -> "Many factors affect X"."""
    if ctx.lang.startswith("fr"):
        m = re.match(r"^Il\s+(?:y\s+a|existe)\s+(.{3,80}?)\s+qui\s+(\w+)", text, re.I)
        if m:
            head = m.group(1).strip()
            verb = m.group(2)
            rest = text[m.end():]
            cand = f"{head[0].upper()}{head[1:]} {verb}{rest}"
            return [_tidy(cand)]
        return []
    m = _EXPLETIVE_EN.match(text)
    if not m:
        return []
    head, verb = m.group(1).strip(), m.group(2)
    rest = text[m.end():]
    return [_tidy(f"{head[0].upper()}{head[1:]} {verb}{rest}")]


# English deverbal nouns are too irregular to derive ("management" -> "manageing",
# "implementation" -> "implementating").  A curated map is short, safe and
# covers the nominalisations that actually show up in LLM prose.
_NOMINALISATIONS: Dict[str, str] = {
    "implementation": "implementing", "development": "developing",
    "management": "managing", "creation": "creating", "adoption": "adopting",
    "integration": "integrating", "utilization": "using", "utilisation": "using",
    "optimization": "optimising", "optimisation": "optimising",
    "application": "applying", "evaluation": "evaluating",
    "improvement": "improving", "expansion": "expanding",
    "reduction": "reducing", "introduction": "introducing",
    "production": "producing", "protection": "protecting",
    "selection": "selecting", "collection": "collecting",
    "construction": "building", "transformation": "transforming",
    "automation": "automating", "measurement": "measuring",
    "assessment": "assessing", "deployment": "deploying",
    "establishment": "establishing", "enhancement": "improving",
    "identification": "identifying", "verification": "verifying",
    "distribution": "distributing", "allocation": "allocating",
    "acquisition": "acquiring", "elimination": "eliminating",
    "preservation": "preserving", "exploration": "exploring",
    "consideration": "considering", "recognition": "recognising",
}


def nominalization_variants(text: str, ctx: Ctx) -> List[str]:
    """"the implementation of X" -> "implementing X" - de-bureaucratises prose."""
    if ctx.lang.startswith("fr"):
        return []
    m = re.search(r"\b[Tt]he\s+(\w+)\s+of\s+", text)
    if not m:
        return []
    verb = _NOMINALISATIONS.get(m.group(1).lower())
    if not verb:
        return []
    cand = text[: m.start()] + _match_case(m.group(0).lstrip(), verb) + " " + text[m.end():]
    return [_tidy(cand)]


_FRONTED = re.compile(r"^((?:In|On|At|For|With|By|During|Through|Within|Across|"
                      r"Despite|Although|While|When|After|Before|Since|Because|"
                      r"Dans|Sur|Pour|Avec|Par|Pendant|Malgre|Bien que|Lorsque|"
                      r"Apres|Avant|Depuis|Parce que|Au|Aux|En)\b[^,]{3,70}),\s+(.+)$",
                      re.I)

# A finite verb means the "fronted phrase" is actually a full clause.
_FINITE_VERB = re.compile(
    r"\b(?:is|are|was|were|be|been|being|has|have|had|do|does|did|can|could|"
    r"will|would|shall|should|may|might|must|remains?|becomes?|seems?|"
    r"appears?|means?|makes?|gives?|takes?|comes?|goes?|\w+[^s]s)\b", re.I)


def _is_adverbial(phrase: str) -> bool:
    """True when a fronted phrase is a short adverbial, not a whole clause.

    "In practice the chemistry is considerably more involved, but that summary
    captures the inputs and outputs" fooled the pattern: the regex saw
    everything before the comma as a frontable phrase and moved an entire
    independent clause to the end, fusing two sentences into
    "...captures the inputs and outputs in practice the chemistry is
    considerably more involved."
    """
    w = words(phrase)
    if not 1 <= len(w) <= 7:
        return False
    return not _FINITE_VERB.search(phrase)


def defront_variants(text: str, ctx: Ctx) -> List[str]:
    """Move a fronted adverbial to the end, or front a trailing one.

    LLMs front adverbials far more consistently than people do; alternating the
    position is one of the cheapest genuine burstiness gains available.
    """
    out: List[str] = []
    # A sentence already carrying a dash aside must not have a phrase moved
    # past it, or the two collide: "...collaboration - in practice anyway in
    # today's rapidly evolving business environment."
    if " - " in text:
        return out
    m = _FRONTED.match(text.strip())
    if m and _is_adverbial(m.group(1)):
        phrase, rest = m.group(1).strip(), m.group(2).strip()
        end = ""
        if rest and rest[-1] in ".!?":
            rest, end = rest[:-1].rstrip(), rest[-1]
        if rest:
            body = rest[0].upper() + rest[1:]
            lead = phrase[0].lower() + phrase[1:] if not _SENTINEL_RE.match(phrase) else phrase
            out.append(_tidy(f"{body} {lead}{end}"))
        return out

    # The reverse direction (pulling an *un-delimited* trailing phrase to the
    # front) used to live here.  It was removed: without a comma there is
    # nothing marking the phrase as a clause-level adverbial, so moving it
    # re-attaches it to a different head and quietly changes the meaning.
    # fronting_variants() handles the safe, closed-list cases instead.
    return out


# ---------------------------------------------------------------------------
# 8. Sentence splitting and merging - the direct burstiness levers
# ---------------------------------------------------------------------------
_SPLIT_POINTS = re.compile(
    r",\s+(and|but|so|yet|while|whereas|although|because|since|"
    r"mais|donc|alors que|tandis que|bien que|parce que|car|puisque)\s+", re.I)

_CONJ_TO_OPENER = {
    "and": ["And", "Also,", "Plus,"],
    "but": ["But", "Still,", "Yet"],
    "so": ["So", "That is why", "Which is why"],
    "yet": ["Yet", "Still,"],
    "because": ["Because", "The reason:"],
    "since": ["Since"],
    "while": ["Meanwhile,", "At the same time,"],
    "whereas": ["By contrast,"],
    "although": ["Even so,", "That said,"],
    "mais": ["Mais", "Pourtant,"],
    "donc": ["Donc", "Du coup,"],
    "car": ["En effet,", "La raison :"],
    "parce que": ["Parce que"],
    "puisque": ["Puisque"],
    "alors que": ["En parallele,"],
    "tandis que": ["Pendant ce temps,"],
    "bien que": ["Cela dit,"],
}


_PARTICIPIAL_TAIL = re.compile(
    r"^(.{18,}?[a-zà-ÿ\)\]]),\s+((?:thereby\s+|thus\s+|so\s+)?"
    r"[a-zà-ÿ]{3,}(?:ing|ant)\b.{5,140})$", re.I)

_TRAILING_PREP = re.compile(
    r"^(.{18,}?[a-zà-ÿ\)\]]),\s+((?:in|on|at|for|with|by|from|during|through|"
    r"across|within|despite|without|under|over|among|between|"
    r"dans|sur|pour|avec|par|depuis|pendant|malgre|sans|entre|parmi)\s+"
    r"[^,]{4,90})([.!?])$", re.I)


# Only phrases that unambiguously modify the whole clause may be moved.
#
# Fronting an arbitrary trailing phrase changes what it attaches to:
# "...forms the base of nearly every food chain on the planet" became
# "On the planet, it supplies the oxygen..." - the phrase silently jumped from
# modifying "food chain" to modifying the main verb.  Participial tails are
# worse: "...driven by light, yielding one glucose molecule" fronted into
# "Yielding one glucose molecule..., the overall equation is written as...",
# which asserts that the equation does the yielding.  Both are meaning changes
# that no guard can see, so both are now restricted to a closed list of
# sentence-level adverbials.
_SENTENCE_ADVERBIAL = re.compile(
    r"^(?:in|over|during|throughout|within|after|before|since|by)\s+"
    r"(?:the\s+)?(?:recent\s+|past\s+|last\s+|coming\s+|next\s+)?"
    r"(?:\d{4}|years?|decades?|months?|weeks?|days?|time|practice|principle|"
    r"theory|general|particular|addition|contrast|response|turn|short|fact)\b"
    r"|^(?:as a result|for this reason|in practice|in theory|by contrast|"
    r"at the same time|over time|for now|so far|to date|in the end)\b",
    re.I)


def fronting_variants(text: str, ctx: Ctx) -> List[str]:
    """Move a trailing sentence-adverbial to the front.

    A pure reordering: no word is added, removed or inflected, yet the token
    sequence changes from the first word onwards - which is the level detectors
    classify at.  Restricted to adverbials that modify the clause as a whole,
    because anything else changes attachment and therefore meaning.
    """
    stripped = text.strip()
    if len(words(stripped)) < 12:
        return []
    out: List[str] = []

    m = _TRAILING_PREP.match(stripped)
    if m:
        head, phrase, dot = m.group(1).strip(), m.group(2).strip(), m.group(3)
        if (len(words(head)) >= 5 and not _SENTINEL_RE.match(phrase)
                and _SENTENCE_ADVERBIAL.match(phrase)):
            lead = phrase[0].upper() + phrase[1:]
            rest = head[0].lower() + head[1:] if not _SENTINEL_RE.match(head) else head
            out.append(_tidy(f"{lead}, {rest}{dot}"))
    return out


_SUBORDINATORS = re.compile(
    r",?\s+\b(because|since|although|though|whereas|while|unless|"
    r"parce que|puisque|bien que|alors que|tandis que|sauf si)\b\s+", re.I)

# Each subordinator becomes an opener that preserves the logical relation when
# the clause is promoted to its own sentence.
_SUBORDINATOR_OPENERS: Dict[str, List[str]] = {
    "because":    ["The reason:", "That is because"],
    "since":      ["The reason:", "That is because"],
    "although":   ["That said,", "Even so,"],
    "though":     ["That said,", "Even so,"],
    "whereas":    ["By contrast,"],
    "while":      ["Meanwhile,", "At the same time,"],
    "unless":     ["The exception:"],
    "parce que":  ["La raison :", "C'est parce que"],
    "puisque":    ["La raison :", "C'est parce que"],
    "bien que":   ["Cela dit,", "Pourtant,"],
    "alors que":  ["En parallele,"],
    "tandis que": ["Pendant ce temps,"],
    "sauf si":    ["L'exception :"],
}


def split_variants(text: str, ctx: Ctx) -> List[str]:
    """Break one long sentence into two - the strongest burstiness move."""
    n_words = len(words(text))
    if n_words < 16:
        return []
    out: List[str] = []

    for m in _SPLIT_POINTS.finditer(text):
        left = text[: m.start()].strip()
        right = text[m.end() :].strip()
        if len(words(left)) < 5 or len(words(right)) < 5:
            continue
        conj = m.group(1).lower()
        if not left.endswith((".", "!", "?")):
            left += "."
        for opener in _CONJ_TO_OPENER.get(conj, [conj.capitalize()])[:2]:
            head = right[0].lower() + right[1:] if right[:1].isupper() and len(right) > 1 else right
            if opener.endswith(","):
                cand = f"{left} {opener} {head}"
            else:
                cand = f"{left} {opener} {head}"
            out.append(_tidy(cand))
        if out:
            break

    # Subordinators, with or without a preceding comma.  LLM sentences are
    # typically long *and* comma-light, so the comma-anchored patterns above
    # miss most of them.
    if not out:
        for m in _SUBORDINATORS.finditer(text):
            left = text[: m.start()].strip().rstrip(",")
            right = text[m.end():].strip()
            if len(words(left)) < 6 or len(words(right)) < 5:
                continue
            if not left.endswith((".", "!", "?")):
                left += "."
            head = right[0].lower() + right[1:] if len(right) > 1 else right
            for opener in _SUBORDINATOR_OPENERS.get(m.group(1).lower(), []):
                out.append(_tidy(f"{left} {opener} {head}"))
            if out:
                break

    # Split at a semicolon or a relative clause if no conjunction worked.
    if not out and n_words >= 22:
        m = re.search(r"(\w{3,}),\s+(?:which|who|that)\s+", text, re.I)
        if m:
            left = text[: m.end(1)].strip()
            right = text[m.end() :].strip()
            if (len(words(left)) >= 6 and len(words(right)) >= 5
                    and _AGREEMENT_SAFE.match(right)):
                if not left.endswith((".", "!", "?")):
                    left += "."
                out.append(_tidy(f"{left} It {right}"))
    return out


# Trailing subordinate clauses that can be promoted to their own sentence
# *without dropping a single word*.  Each entry maps the clause introducer to
# the phrase that replaces it once the clause stands alone.
# Verbs after which a promoted "That ..." clause is agreement-safe.  "which
# contain" must NOT become "That contain": the new subject is singular "That",
# so the plural verb no longer agrees.  Past-tense and modal forms carry no
# person marking and are therefore always safe.
_AGREEMENT_SAFE = re.compile(
    r"^(?:\w+ed|was|were|had|has|could|would|will|shall|can|may|might|should|"
    r"must|is|does|makes|gives|means|allows|helps|leads|causes|creates)\b", re.I)

_CLAUSE_PROMOTIONS: List[tuple[re.Pattern[str], List[str]]] = [
    (re.compile(r",\s+which\s+", re.I),          ["That ", "This "]),
    (re.compile(r",\s+allowing\s+", re.I),       ["That allows "]),
    (re.compile(r",\s+enabling\s+", re.I),       ["That enables "]),
    (re.compile(r",\s+helping\s+", re.I),        ["That helps "]),
    (re.compile(r",\s+resulting in\s+", re.I),   ["The result: "]),
    (re.compile(r",\s+leading to\s+", re.I),     ["That leads to "]),
    (re.compile(r",\s+making\s+", re.I),         ["That makes "]),
    (re.compile(r",\s+ce qui\s+", re.I),         ["Cela ", "Ce qui "]),
    (re.compile(r",\s+permettant de\s+", re.I),  ["Cela permet de "]),
    (re.compile(r",\s+permettant\s+", re.I),     ["Cela permet "]),
    (re.compile(r",\s+entrainant\s+", re.I),     ["Cela entraine "]),
    (re.compile(r",\s+menant a\s+", re.I),       ["Cela mene a "]),
]


def clause_split_variants(text: str, ctx: Ctx) -> List[str]:
    """Promote a trailing subordinate clause into its own short sentence.

    Burstiness is the coefficient of variation of sentence length, so it moves
    far more on *outliers* than on nudging every sentence toward the mean.  One
    short sentence in a paragraph shifts the metric more than rewording all of
    them, and LLM prose essentially never produces one.

    Crucially this is a split, not a trim: every word of the original survives,
    so no information is lost.
    """
    n = len(words(text))
    if n < 14:
        return []
    stripped = text.strip()
    out: List[str] = []
    for pat, openers in _CLAUSE_PROMOTIONS:
        m = pat.search(stripped)
        if not m:
            continue
        head = stripped[: m.start()].rstrip(" ,;")
        tail = stripped[m.end() :].lstrip()
        if len(words(head)) < 5 or len(words(tail)) < 3:
            continue
        if _SENTINEL_RE.match(tail):
            continue
        # "which contain X" -> "That contain X" breaks agreement.
        if openers[0].startswith(("That ", "This ")) and not _AGREEMENT_SAFE.match(tail):
            continue
        if not head.endswith((".", "!", "?")):
            head += "."
        for opener in openers:
            out.append(_tidy(f"{head} {opener}{tail}"))
        break
    return out


def merge_pair(first: str, second: str, ctx: Ctx) -> List[str]:
    """Glue two short sentences together, so not every sentence is medium."""
    w1, w2 = len(words(first)), len(words(second))
    if w1 == 0 or w2 == 0 or w1 + w2 > 26:
        return []
    # Gluing a coordinator onto a sentence that already opens with a discourse
    # marker produces "..., and finally, those that..." - a run-on that reads
    # worse than either sentence did.
    if _ALREADY_MARKED.match(second.strip()):
        return []
    if second.strip().endswith("?") or first.strip().endswith(("?", ":")):
        return []
    body = first.rstrip()
    if body.endswith((".", "!", "?")):
        body = body[:-1].rstrip()
    tail = second.strip()
    if not tail:
        return []
    tail_low = tail[0].lower() + tail[1:] if tail[0].isupper() and not _SENTINEL_RE.match(tail) else tail

    fr = ctx.lang.startswith("fr")
    joiners = [", and ", ", but ", ", so ", " - "] if not fr else [", et ", ", mais ", ", donc ", " - "]
    out = []
    for j in joiners[:3]:
        out.append(_tidy(body + j + tail_low))
    return out


# ---------------------------------------------------------------------------
# 9. Human noise - hedges, asides, fragments
# ---------------------------------------------------------------------------
def noise_variants(text: str, ctx: Ctx) -> List[str]:
    if not ctx.allow_noise:
        return []
    pack = ctx.pack
    rng = ctx.rng
    out: List[str] = []
    n_words = len(words(text))
    if n_words < 8:
        return []
    # Pas d'injection en francais.
    #
    # Les amorces et incises francaises produisaient des fragments isoles :
    # "L'hic." et "Grosso modo, autre chose." se sont retrouves seuls entre deux
    # points dans un texte reel.  Le decoupage en phrases francais et ces
    # tournures ne s'accordent pas assez bien pour que ce soit sur, et un
    # fragment absurde coute plus cher qu'il ne rapporte.
    if ctx.lang.startswith("fr"):
        return []
    # Never stack a marker on a sentence that already opens with one, and never
    # add a second aside to a sentence that already carries one.
    if _ALREADY_MARKED.match(text):
        return []
    if " - " in text or " — " in text:
        return []
    low = text.lower()
    if any(h in low for h in pack.HEDGES[:6]):
        return []

    # a) a hedge in front
    if n_words >= 10:
        hedge = rng.choice(pack.HEDGES)
        body = text[0].lower() + text[1:] if text[:1].isupper() and not _SENTINEL_RE.match(text) else text
        out.append(_tidy(f"{hedge.capitalize()}, {body}"))

    # b) a parenthetical aside before the final punctuation
    if n_words >= 14 and text.rstrip().endswith((".", "!")):
        aside = rng.choice(pack.ASIDES)
        stem = text.rstrip()
        out.append(_tidy(f"{stem[:-1].rstrip()} - {aside}{stem[-1]}"))

    # c) a human opener
    if n_words >= 9:
        opener = rng.choice(pack.HUMAN_OPENERS)
        body = text[0].lower() + text[1:] if text[:1].isupper() and not _SENTINEL_RE.match(text) else text
        joiner = " " if opener.endswith((",", ":")) else ", "
        out.append(_tidy(f"{opener}{joiner}{body}"))

    # A "downtoner" branch used to sit here, inserting "quite"/"a bit" after a
    # copula.  It could not tell an adjective from a past participle, so it
    # produced "what was a bit decided" and "messages are quite answered".
    # Distinguishing the two needs a parse; the payoff did not justify it.
    return out


# ---------------------------------------------------------------------------
# 10. Cliche templates - detected, then handled by the other generators
# ---------------------------------------------------------------------------
def has_cliche(text: str, ctx: Ctx) -> bool:
    folded = fold(text.lower().strip())
    return any(re.search(p, folded) for p in ctx.pack.CLICHE_TEMPLATES)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------
GENERATORS: List[tuple[str, Callable[[str, Ctx], List[str]]]] = [
    ("filler", filler_variants),
    ("opener", opener_variants),
    ("connective", mid_connective_variants),
    ("vocabulary", ai_word_variants),
    ("contraction", contraction_variants),
    ("punctuation", punctuation_variants),
    ("expletive", expletive_variants),
    ("nominalization", nominalization_variants),
    ("adverbial", defront_variants),
    ("fronting", fronting_variants),
    ("split", split_variants),
    ("clause_split", clause_split_variants),
    ("noise", noise_variants),
]


def generate(text: str, ctx: Ctx, exclude: Iterable[str] = ()) -> Dict[str, List[str]]:
    """Run every generator and return {generator_name: [candidates]}."""
    skip = set(exclude)
    out: Dict[str, List[str]] = {}
    for name, fn in GENERATORS:
        if name in skip:
            continue
        try:
            cands = fn(text, ctx)
        except Exception:
            cands = []
        cleaned = []
        seen = set()
        for c in cands:
            c = c.strip()
            if c and c != text and c not in seen:
                seen.add(c)
                cleaned.append(c)
        if cleaned:
            out[name] = cleaned
    return out
