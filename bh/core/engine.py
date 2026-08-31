"""The humanisation engine.

One pass over a document::

    normalise typography
      -> mask protected spans, per block
      -> split every block into sentences
      -> generate candidates for every sentence     (cheap, no model)
      -> guard-filter the whole document at once    (one MiniLM encode)
      -> score the whole document at once           (batched GPT-2)
      -> pick a winner per sentence
      -> reshape each block's sentence-length distribution
      -> unmask

Batching at *document* scope rather than sentence scope is what makes this
usable on large files: the models are called a handful of times per pass
instead of once per sentence.

Candidates are scored, never assumed.  The engine is free to conclude that the
original sentence was already the best option, and on human-written input that
is exactly what happens - which is why running BH over a human document does
not wreck it.
"""

from __future__ import annotations

import math
import random
import re
import statistics
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from bh import lexicon
from bh.core import lm, metrics, transforms
from bh.core.guards import Guard
from bh.core.metrics import fold, words
from bh.core.protect import Protector, _SENTINEL_RE
from bh.core.transforms import (Ctx, REGISTER_CASUAL, REGISTER_FORMAL,
                                REGISTER_NEUTRAL)

# GPT-2 mean-NLL band that human prose occupies at sentence granularity.
NLL_LOW = 4.55
NLL_HIGH = 7.30
NLL_CEILING = 9.20          # beyond this a "rewrite" is usually broken English

BURST_TARGET = 0.62         # target coefficient of variation of sentence length
MAX_SHAPE_MOVES = 6

# Generators that actually change word order / sentence boundaries, as opposed
# to substituting words in place.  Only these satisfy the coverage rule.
# Prefixing a hedge ("That aside, ...") satisfies no detector: the sentence
# body is still the same token sequence.  Only transforms that move words
# around or move a sentence boundary count.
STRUCTURAL_GENERATORS = frozenset({
    "split", "clause_split", "adverbial", "fronting", "expletive",
    "nominalization", "punctuation",
})


# ---------------------------------------------------------------------------
@dataclass
class Options:
    language: str = "auto"            # "auto" | "en" | "fr"
    strength: float = 0.65            # 0..1
    register: str = "auto"            # auto | formal | neutral | casual
    target_score: float = 22.0        # stop early once the local score is here
    max_passes: int = 3
    seed: Optional[int] = None
    use_lm: bool = True
    use_embeddings: bool = True
    min_similarity: float = 0.62
    preserve_length: bool = False     # PDF mode: keep each block the same size
    length_tolerance: float = 0.10
    batch_size: int = 32
    max_candidates: int = 5           # per sentence, per generator
    min_coverage: float = 0.55        # share of long sentences that must be
                                      # structurally rewritten before the
                                      # engine is allowed to stop early
    clean_only: bool = True
    """Nettoyer plutot que reecrire.

    Le mode reecriture deplacait des propositions, fusionnait des phrases et
    injectait des incises.  Chaque operation etait gardee individuellement,
    mais leur accumulation produisait un texte abime pour un gain de score
    marginal : l'essentiel du score vient de la densite de marqueurs, que le
    nettoyage suffit a effacer.  On identifie les marques d'IA et on les
    enleve ; on ne recrit pas le texte de l'utilisateur.
    """

    def clone(self, **kw) -> "Options":
        d = self.__dict__.copy()
        d.update(kw)
        return Options(**d)


@dataclass
class Report:
    original_score: float = 0.0
    final_score: float = 0.0
    label_before: str = ""
    label_after: str = ""
    sentences: int = 0
    rewritten: int = 0
    passes: int = 0
    language: str = "en"
    register: str = REGISTER_NEUTRAL
    changes: Dict[str, int] = field(default_factory=dict)
    metrics_before: Optional[metrics.Metrics] = None
    metrics_after: Optional[metrics.Metrics] = None


# ---------------------------------------------------------------------------
# Language & register detection
# ---------------------------------------------------------------------------
_FR_HINTS = {"le", "la", "les", "des", "une", "un", "et", "est", "que", "qui",
             "dans", "pour", "pas", "plus", "sur", "avec", "cette", "ces",
             "nous", "vous", "sont", "leur", "aux", "par", "ou", "il", "elle"}
_EN_HINTS = {"the", "and", "is", "of", "to", "in", "that", "it", "for", "with",
             "this", "these", "are", "was", "on", "as", "be", "have", "from",
             "they", "you", "not", "but", "at", "by", "or", "an"}


def detect_language(text: str) -> str:
    toks = [fold(w.lower()) for w in words(text[:20000])]
    if not toks:
        return "en"
    fr = sum(1 for t in toks if t in _FR_HINTS)
    en = sum(1 for t in toks if t in _EN_HINTS)
    return "fr" if fr > en else "en"


def detect_register(text: str, pack) -> str:
    low = fold(text.lower())
    formal = sum(1 for m in pack.FORMAL_MARKERS if fold(m) in low)
    informal = sum(1 for m in pack.INFORMAL_MARKERS if fold(m) in low)
    if formal >= 2 and formal > informal:
        return REGISTER_FORMAL
    if informal >= 4 and informal > formal * 2:
        return REGISTER_CASUAL
    return REGISTER_NEUTRAL


# ---------------------------------------------------------------------------
# spaCy is optional: it improves sentence splitting, but the engine must work
# without it (including inside a frozen exe whose model data failed to ship).
# ---------------------------------------------------------------------------
_NLP_CACHE: Dict[str, object] = {}


def nlp_for(lang: str, with_ner: bool = False):
    """Load a spaCy pipeline.

    NER is off by default because sentence splitting does not need it and it
    costs time on every block.  The generative path needs it, though: without
    entity masking a model rewrote "la Caisse" - the institution a whole thesis
    is about - into "la Caissiere".
    """
    key = f"{lang}+ner" if with_ner else lang
    if key in _NLP_CACHE:
        return _NLP_CACHE[key]
    model = "fr_core_news_sm" if lang.startswith("fr") else "en_core_web_sm"
    exclude = ["lemmatizer"] if with_ner else ["lemmatizer", "ner", "attribute_ruler"]
    try:
        import spacy

        obj = spacy.load(model, exclude=exclude)
        obj.max_length = 2_000_000
    except Exception:
        obj = None
    _NLP_CACHE[key] = obj
    return obj


PARA_SEP = "\n\n"
_PARA_SPLIT = re.compile(r"(\r?\n\s*\r?\n)")
_PARA_SPLIT_PLAIN = re.compile(r"\r?\n\s*\r?\n")
_ONLY_SPACE = re.compile(r"[\s\r\n]+")

_ABBREV = (r"(?:[A-Z]\.|Mr|Mrs|Ms|Dr|Prof|St|Jr|Sr|vs|etc|e\.g|i\.e|cf|al|no|"
           r"fig|vol|ch|pp|approx|dept|est|Inc|Ltd|Co|M|Mme|Mlle|Pr|env|réf)")
_SENT_RE = re.compile(r"(?<=[.!?])[\"'”’)\]]*\s+(?=[\"'“‘(\[]*[A-ZÀ-Ý0-9])")


def split_sentences(text: str, nlp=None) -> List[str]:
    text = text.strip()
    if not text:
        return []
    if nlp is not None and len(text) < 100_000:
        try:
            out = [s.text.strip() for s in nlp(text).sents if s.text.strip()]
            if out:
                return out
        except Exception:
            pass
    guarded = re.sub(rf"\b({_ABBREV})\.\s", lambda m: m.group(1) + "\x00 ", text)
    parts = _SENT_RE.split(guarded)
    return [p.replace("\x00", ".").strip() for p in parts if p.strip()]


# ---------------------------------------------------------------------------
def _resplit(items: Sequence[str]) -> List[str]:
    """Re-split a working list on sentence boundaries.

    A "split" candidate is a single string containing two sentences; burstiness
    must be measured over the sentences a reader (and a detector) would see,
    not over the engine's internal list slots.
    """
    out: List[str] = []
    for item in items:
        out.extend(metrics.split_sentences(item) or [item])
    return out


def _cv(items: Sequence[str]) -> float:
    """Coefficient of variation of sentence length."""
    lens = [len(words(s)) for s in items]
    lens = [l for l in lens if l > 0]
    if len(lens) < 2:
        return 0.0
    mean = statistics.fmean(lens)
    if mean <= 0:
        return 0.0
    return statistics.pstdev(lens) / mean


@dataclass
class _Block:
    """One paragraph-sized unit of work."""
    index: int
    lead: str = ""
    trail: str = ""
    passthrough: Optional[str] = None   # emitted verbatim
    mask: object = None
    sentences: List[str] = field(default_factory=list)


class Humanizer:
    """Safe to share across threads; all mutable state is per-call."""

    def __init__(self, options: Options | None = None):
        self.opt = options or Options()
        self._seed = self.opt.seed if self.opt.seed is not None else 0xBEC4A2D
        self.rng = random.Random(self._seed)
        self.guard = Guard(min_similarity=self.opt.min_similarity,
                           use_embeddings=self.opt.use_embeddings)
        self.protector = Protector()
        self._scorer = lm.scorer() if self.opt.use_lm else None
        self._aiw_cache: Dict[int, set] = {}

    @property
    def lm_available(self) -> bool:
        return bool(self._scorer and self._scorer.available)

    # -- scoring helpers -------------------------------------------------
    def _nll_utility(self, nll: float) -> float:
        """Desirability of a given mean-NLL.  Flat inside the human band.

        This is deliberately *not* "maximise perplexity".  Maximising it yields
        word salad, which detectors flag as readily as fluent LLM prose - and
        which destroys the document.  We aim for the band, not the ceiling.
        """
        if nll != nll:
            return 0.0
        if nll < NLL_LOW:
            return (nll - NLL_LOW) * 0.55
        if nll > NLL_CEILING:
            return (NLL_CEILING - nll) * 1.60
        if nll > NLL_HIGH:
            return (NLL_HIGH - nll) * 0.30
        return 0.0

    def _ai_word_set(self, pack) -> set:
        s = self._aiw_cache.get(id(pack))
        if s is None:
            s = {fold(k) for k in pack.AI_WORDS}
            self._aiw_cache[id(pack)] = s
        return s

    def _marker_count(self, text: str, pack) -> float:
        low = fold(text.lower())
        n = 0.0
        for pat in pack.FILLER_PHRASES:
            if re.search(pat, low):
                n += 2.0
        aiw = self._ai_word_set(pack)
        n += sum(1.0 for w in (fold(x.lower()) for x in words(text)) if w in aiw)
        for opener in pack.OPENERS:
            if low.startswith(fold(opener)):
                n += 1.5
                break
        return n

    def _score_texts(self, texts: Sequence[str]) -> Dict[str, float]:
        """Batched mean-NLL for a set of distinct strings."""
        out: Dict[str, float] = {}
        if not self.lm_available or not texts:
            return out
        uniq = list(dict.fromkeys(t for t in texts if t and t.strip()))
        # Sorting by length keeps each padded batch tight, which is where the
        # wasted compute would otherwise go.
        uniq.sort(key=len)
        bs = max(4, self.opt.batch_size)
        for i in range(0, len(uniq), bs):
            chunk = uniq[i : i + bs]
            for t, v in zip(chunk, self._scorer.batch_mean_nll(chunk)):
                out[t] = v
        return out

    # -- public ----------------------------------------------------------
    def humanize(self, text: str,
                 progress: Optional[Callable[[float], None]] = None
                 ) -> Tuple[str, Report]:
        report = Report()
        if not text or not text.strip():
            return text, report

        lang = self.opt.language if self.opt.language != "auto" else detect_language(text)
        pack = lexicon.get(lang)
        report.language = lang
        register = (self.opt.register if self.opt.register != "auto"
                    else detect_register(text, pack))
        report.register = register

        m_before = self._measure(text, lang)
        report.metrics_before = m_before
        report.original_score = metrics.ai_score(m_before)
        report.label_before = metrics.label(report.original_score)

        current = text

        baseline = current          # etat de depart, avant les passes de nettoyage
        best_text, best_score = current, metrics.ai_score(self._measure(current, lang))
        covered = 0.0
        for p in range(max(1, self.opt.max_passes)):
            current, covered = self._one_pass(current, lang, pack, register, p)
            report.passes = p + 1
            m_now = self._measure(current, lang)
            score = metrics.ai_score(m_now)
            # Keep the latest pass, not the best-scoring one.
            #
            # The score is a *style* heuristic, not a detector (see
            # metrics.ai_score).  Selecting output by it meant that on clean
            # LLM prose - where the score barely moves because there is no
            # stock vocabulary to strip - the engine ran four passes and then
            # returned pass one, throwing three quarters of its work away.
            best_text, best_score = current, score
            if progress:
                progress((p + 1) / max(1, self.opt.max_passes))
            # Stopping on the score alone let the engine quit after a single
            # pass that had only swapped vocabulary, leaving every sentence's
            # word order intact - which is what detectors actually key on.
            # A pass must also have restructured a real share of the text.
            if score <= self.opt.target_score and covered >= self.opt.min_coverage:
                break

        current = best_text
        # Last line of defence: any paragraph the offline passes degraded goes
        # back to how it stood before them.  Per-edit guards cannot see damage
        # that only appears when several passes compose.
        #
        # The baseline is the text *after* the generative pass, not the raw
        # input: reverting to the input would throw away a perfectly good model
        # rewrite whenever a later offline pass mishandled it.
        current = self._revert_broken_paragraphs(baseline, current)
        m_after = self._measure(current, lang)
        report.metrics_after = m_after
        report.final_score = metrics.ai_score(m_after)
        report.label_after = metrics.label(report.final_score)
        report.sentences = m_after.n_sentences
        return current, report

    @staticmethod
    def _revert_broken_paragraphs(original: str, rewritten: str) -> str:
        """Restore any paragraph whose rewrite failed the whole-block check."""
        from bh.core.guards import paragraph_is_sane

        o_parts = _PARA_SPLIT.split(original)
        r_parts = _PARA_SPLIT.split(rewritten)
        if len(o_parts) != len(r_parts):
            # Paragraph structure changed; verify the document as one block.
            return rewritten if paragraph_is_sane(original, rewritten).ok else original

        out = []
        for o, r in zip(o_parts, r_parts):
            if not o.strip() or o == r:
                out.append(r)
                continue
            out.append(r if paragraph_is_sane(o, r).ok else o)
        return "".join(out)

    def _measure(self, text: str, lang: str) -> metrics.Metrics:
        """Metrics including the perplexity features, which need the model."""
        sent_nlls = None
        if self.lm_available:
            sents = metrics.split_sentences(text)
            if sents:
                if len(sents) > 300:      # sample long documents
                    step = len(sents) / 300.0
                    sample = [sents[int(i * step)] for i in range(300)]
                else:
                    sample = sents
                scored = self._score_texts(sample)
                sent_nlls = [scored.get(s, float("nan")) for s in sample]
        return metrics.compute(text, lang, sentence_nlls=sent_nlls)

    # -- one pass, document-wide ----------------------------------------
    def _one_pass(self, text: str, lang: str, pack, register: str,
                  pass_no: int) -> Tuple[str, float]:
        nlp = nlp_for(lang)
        raw_blocks = re.split(r"(\r?\n\s*\r?\n)", text)

        blocks: List[_Block] = []
        for i, raw in enumerate(raw_blocks):
            b = _Block(index=i)
            if not raw.strip():
                b.passthrough = raw
                blocks.append(b)
                continue
            lead = re.match(r"^\s*", raw).group(0)
            trail_m = re.search(r"\s*$", raw)
            trail = trail_m.group(0) if trail_m else ""
            body = raw[len(lead): len(raw) - len(trail)] if trail else raw[len(lead):]
            if not body.strip():
                b.passthrough = raw
                blocks.append(b)
                continue

            body = transforms.normalize_typography(body, pack)
            if self._is_structural(body):
                b.passthrough = lead + body + trail
                blocks.append(b)
                continue

            b.lead, b.trail = lead, trail
            b.mask = self.protector.mask(body)
            b.sentences = split_sentences(b.mask.text, nlp)
            if not b.sentences:
                b.passthrough = lead + b.mask.restore(b.mask.text) + trail
            blocks.append(b)

        work = [b for b in blocks if b.passthrough is None]
        if not work:
            return "".join(b.passthrough or "" for b in blocks), 1.0

        ctx = Ctx(pack=pack,
                  rng=random.Random(self._seed + pass_no * 7919),
                  register=register,
                  strength=self.opt.strength,
                  lang=lang)

        coverage = self._rewrite_all(work, ctx)
        if not self.opt.clean_only:
            self._shape_burstiness(work, ctx)

        out: List[str] = []
        for b in blocks:
            if b.passthrough is not None:
                out.append(b.passthrough)
                continue
            joined = self._fix_spacing(" ".join(s for s in b.sentences if s))
            out.append(b.lead + b.mask.restore(joined) + b.trail)
        return "".join(out), coverage

    _HEADING_CHARS = re.compile(r"^[A-Z0-9 ,.'\"()\-–—:&/]{0,90}$")

    def _is_structural(self, body: str) -> bool:
        """Headings, bullets, table rows, key:value lines, code - leave alone."""
        stripped = body.strip()
        if len(stripped) < 25:
            return True
        w = words(stripped)
        if len(w) < 5:
            return True
        if re.match(r"^\s*(?:[-*+•●]|\d+[.)]|[a-z][.)]|#{1,6}\s|\|)", stripped):
            # A bullet with real prose in it is still worth humanising.
            if len(w) < 12:
                return True
        if re.match(r"^\s*\S{1,40}\s*[:=]\s*\S+\s*$", stripped):
            return True
        if len(w) <= 12 and not stripped.endswith((".", "!", "?", ":", ";")):
            return True
        alpha = sum(1 for c in stripped if c.isalpha())
        if alpha / max(len(stripped), 1) < 0.55:
            return True
        return False

    # -- selection -------------------------------------------------------
    def _rewrite_all(self, blocks: List[_Block], ctx: Ctx) -> float:
        """Rewrite every sentence; return the share that was restructured."""
        # 0. deterministic lexical scrub, before anything has to compete.
        #    The scored search below picks a single winner per sentence, so
        #    vocabulary fixes and structural fixes would otherwise cannibalise
        #    each other and the AI fingerprint would survive.
        for b in blocks:
            for si, sent in enumerate(b.sentences):
                if len(words(sent)) < 4:
                    continue
                scrubbed = transforms.scrub_vocabulary(sent, ctx, self.guard)
                if scrubbed and scrubbed != sent:
                    b.sentences[si] = scrubbed

        # En mode nettoyage on s'arrete la : le scrub ci-dessus a enleve les
        # marqueurs, et c'est l'essentiel du score.  Tout ce qui suit deplace
        # des mots, et c'est de la que venaient les degats.
        if self.opt.clean_only:
            return 1.0

        # 1. generate
        groups: List[tuple[str, List[str]]] = []
        index: List[tuple[_Block, int, List[str]]] = []   # block, sent idx, generator names
        for b in blocks:
            for si, sent in enumerate(b.sentences):
                if len(words(sent)) < 5:
                    continue
                produced = transforms.generate(sent, ctx, exclude=("split",))
                cands: List[str] = []
                gens: List[str] = []
                for gen, lst in produced.items():
                    for c in lst[: self.opt.max_candidates]:
                        cands.append(c)
                        gens.append(gen)
                if cands:
                    groups.append((sent, cands))
                    index.append((b, si, gens))

        if not groups:
            return 1.0

        # 2. guard, whole document in one embedding batch
        kept = self.guard.filter_many(groups)
        eligible = sum(1 for (o, _c) in groups if len(words(o)) >= 9)
        restructured = 0
        # The budget is document-global, not per-pass: asides already injected
        # by an earlier pass count against it, or five passes quietly produce
        # five of them.
        already = sum(1 for b in blocks for s in b.sentences if " - " in s)
        noise_budget = max(0, len(groups) // 7 - already)

        # 3. score, whole document in a few LM batches
        to_score: List[str] = []
        for (orig, _c), survivors in zip(groups, kept):
            if survivors:
                to_score.append(orig)
                to_score.extend(c for c, _s in survivors)
        nll = self._score_texts(to_score)

        # 4. choose
        pack = ctx.pack
        used: Dict[str, int] = {}
        # Count how each sentence in the document already begins, so the engine
        # cannot "fix" three sentences by starting all three with "And".
        openers: Dict[str, int] = {}
        for b in blocks:
            for s in b.sentences:
                w = words(s)
                if w:
                    openers[w[0].lower()] = openers.get(w[0].lower(), 0) + 1

        for (orig, cands), survivors, (b, si, gens) in zip(groups, kept, index):
            if not survivors:
                continue
            gen_of = {}
            for c, g in zip(cands, gens):
                gen_of.setdefault(c, g)

            base_nll = nll.get(orig, float("nan"))
            base_markers = self._marker_count(orig, pack)
            base_len = len(words(orig))
            orig_words = words(orig)
            orig_opener = orig_words[0].lower() if orig_words else ""

            best, best_util = None, 0.06   # must clearly beat "do nothing"
            for cand, sim in survivors:
                gen = gen_of.get(cand, "?")
                # Hedges and asides are the strongest human signal there is,
                # and for exactly that reason they stop reading as human once
                # they are everywhere.  Roughly one sentence in seven.
                if gen == "noise" and used.get("noise", 0) >= noise_budget:
                    continue
                util = 0.0

                cn = nll.get(cand, float("nan"))
                if cn == cn and base_nll == base_nll:
                    util += self._nll_utility(cn) - self._nll_utility(base_nll)
                    if cn > base_nll:
                        util += min(0.30, (cn - base_nll) * 0.18)

                util += (base_markers - self._marker_count(cand, pack)) * 0.34
                util -= (1.0 - sim) * 0.85
                util -= used.get(gen, 0) * 0.010
                util -= abs(len(words(cand)) - base_len) * (1.0 - ctx.strength) * 0.035

                # Monotony penalty: swapping one AI tic for a repeated human tic
                # is not an improvement.  Charge for every other sentence that
                # already opens with this word.
                cw = words(cand)
                new_opener = cw[0].lower() if cw else ""
                if new_opener and new_opener != orig_opener:
                    already = openers.get(new_opener, 0)
                    util -= already * 0.22
                    if already >= 2:
                        util -= 0.45

                if self.opt.preserve_length:
                    # Seule la croissance est penalisee.  La valeur absolue
                    # punissait aussi le raccourcissement - or nettoyer, c'est
                    # retirer des mots : le moteur etait donc dissuade de faire
                    # precisement ce qu'on lui demande. Sur un PDF sature, la
                    # densite de marqueurs ne descendait qu'a moitie. Un bloc
                    # plus court tient toujours dans son cadre ; un bloc plus
                    # long deborde, et c'est la le seul risque a couvrir.
                    ratio = len(cand) / max(len(orig), 1)
                    over = (ratio - 1.0) - self.opt.length_tolerance
                    if over > 0:
                        util -= over * 3.0

                util += ctx.rng.uniform(0.0, 0.05)
                if util > best_util:
                    best, best_util = (gen, cand), util

            # Coverage rule.
            #
            # Detectors classify sentence by sentence, and a sentence whose word
            # order is untouched stays flagged no matter how many synonyms were
            # swapped inside it - live testing against ZeroGPT showed precisely
            # the structurally-unchanged sentences surviving.  So if nothing
            # cleared the bar above, take the best *structural* candidate that
            # the guards accepted, as long as it is not actively harmful.
            if best is None and len(orig_words) >= 9:
                fallback, fb_util = None, -0.30
                for cand, sim in survivors:
                    gen = gen_of.get(cand, "?")
                    if gen not in STRUCTURAL_GENERATORS:
                        continue
                    u = -(1.0 - sim) * 0.85 - used.get(gen, 0) * 0.010
                    cw = words(cand)
                    if cw and cw[0].lower() != orig_opener:
                        u -= openers.get(cw[0].lower(), 0) * 0.22
                    cn = nll.get(cand, float("nan"))
                    if cn == cn and base_nll == base_nll:
                        u += self._nll_utility(cn) - self._nll_utility(base_nll)
                    if u > fb_util:
                        fallback, fb_util = (gen, cand), u
                best = fallback

            if best:
                if best[0] in STRUCTURAL_GENERATORS and len(orig_words) >= 9:
                    restructured += 1
                used[best[0]] = used.get(best[0], 0) + 1
                if orig_opener:
                    openers[orig_opener] = max(0, openers.get(orig_opener, 1) - 1)
                nw = words(best[1])
                if nw:
                    openers[nw[0].lower()] = openers.get(nw[0].lower(), 0) + 1
                b.sentences[si] = best[1]

        return restructured / eligible if eligible else 1.0

    # -- burstiness ------------------------------------------------------
    def _shape_burstiness(self, blocks: List[_Block], ctx: Ctx) -> None:
        """Drive the sentence-length distribution towards a human profile.

        After perplexity this is the feature detectors weight most heavily, and
        unlike word choice it cannot be fixed by swapping synonyms - it needs
        structural edits, so it gets its own greedy pass.

        Two things matter here.  First, the objective is measured over the whole
        document, because that is the scale a detector measures it at; shaping
        each paragraph in isolation cannot move a document-level statistic.
        Second, moves are *evaluated*, not assumed: picking by heuristic
        ("merge the two shortest") reliably backfires, because merging away a
        short outlier lowers the coefficient of variation - the exact opposite
        of what this pass exists to do.  Edits still stay inside one block, so
        paragraph boundaries are never crossed.
        """
        if not blocks:
            return

        def global_sents() -> List[str]:
            out: List[str] = []
            for b in blocks:
                out.extend(_resplit(b.sentences))
            return out

        budget = min(MAX_SHAPE_MOVES * max(1, len(blocks)), 120)
        for _ in range(budget):
            current = _cv(global_sents())
            if current >= BURST_TARGET:
                break

            best_cv, best_move = current, None
            for b in blocks:
                others = [s for ob in blocks if ob is not b for s in _resplit(ob.sentences)]

                # (a) split a long sentence in this block
                for i, sent in enumerate(b.sentences):
                    if len(words(sent)) < 14:
                        continue
                    cands = (transforms.clause_split_variants(sent, ctx)
                             + transforms.split_variants(sent, ctx))
                    if not cands:
                        continue
                    for cand, _sim in self.guard.filter(sent, cands):
                        trial = b.sentences[:i] + [cand] + b.sentences[i + 1 :]
                        c = _cv(others + _resplit(trial))
                        if c > best_cv + 1e-6:
                            best_cv, best_move = c, (b, trial)

                # (b) merge an adjacent pair in this block
                for i in range(len(b.sentences) - 1):
                    if len(words(b.sentences[i])) + len(words(b.sentences[i + 1])) > 26:
                        continue
                    merged = transforms.merge_pair(b.sentences[i], b.sentences[i + 1], ctx)
                    if not merged:
                        continue
                    combined = b.sentences[i] + " " + b.sentences[i + 1]
                    for cand, _sim in self.guard.filter(combined, merged):
                        trial = b.sentences[:i] + [cand] + b.sentences[i + 2 :]
                        c = _cv(others + _resplit(trial))
                        if c > best_cv + 1e-6:
                            best_cv, best_move = c, (b, trial)

            if best_move is None:
                break
            blk, new_sents = best_move
            blk.sentences = new_sents

    # -- cosmetics -------------------------------------------------------
    # Mots-outils qui ne portent jamais de majuscule en milieu de phrase.
    # _tidy() met une capitale en tete de chaque candidat ; quand un candidat
    # commencait en fait au milieu d'une phrase, la capitale restait apres
    # recollage : "une empathie marquee Envers les personnages".
    _MIDSENTENCE_CAPS = re.compile(
        r"(?<=[^.!?:\n]\s)(Envers|Avec|Dans|Pour|Sur|Sous|Vers|Chez|Entre|Parmi|"
        r"Selon|Depuis|Pendant|Malgré|Sans|Contre|Après|Avant|Et|Ou|Mais|Donc|"
        r"Car|Que|Qui|Dont|Ainsi|Alors|"
        r"With|Into|Onto|Upon|Among|Between|Through|Against|Toward|Towards|"
        r"During|Before|After|Since|Unless|Whereas)\b")

    @classmethod
    def _fix_spacing(cls, text: str) -> str:
        t = re.sub(r"[ \t]{2,}", " ", text)
        t = re.sub(r"\s+([,.;:!?])", r"\1", t)
        t = re.sub(r"([,;:])(?=[^\s\d])", r"\1 ", t)
        t = re.sub(r"([.!?])(?=[A-ZÀ-Ý])", r"\1 ", t)
        t = cls._MIDSENTENCE_CAPS.sub(lambda m: m.group(1).lower(), t)
        return t.strip()


# ---------------------------------------------------------------------------
def humanize_text(text: str, options: Options | None = None) -> Tuple[str, Report]:
    return Humanizer(options).humanize(text)


def analyze(text: str, language: str = "auto") -> Tuple[float, metrics.Metrics]:
    """Score a text without modifying it.

    La note porte sur la prose seule : titres, sommaires et lignes de tableau
    ne sont pas des phrases, et les compter comme telles fausse toutes les
    statistiques de longueur (voir ``metrics.prose_for_scoring``).
    """
    lang = language if language != "auto" else detect_language(text)
    h = Humanizer(Options(language=lang, use_embeddings=False))
    m = h._measure(metrics.prose_for_scoring(text), lang)
    return metrics.ai_score(m), m
