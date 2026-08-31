"""Stylometric measurements.

Everything here is deliberately the *same family of features* that GPTZero,
Originality, Copyleaks and friends compute, so the number the app shows tracks
the number those services show.
"""

from __future__ import annotations

import math
import re
import statistics
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Sequence

import numpy as np

# ---------------------------------------------------------------------------
# Accent folding: lets French patterns be written without accents while still
# matching accented source text.  Strictly 1 character -> 1 character so that
# match offsets computed on the folded string are valid on the original.
# ---------------------------------------------------------------------------
_FOLD_CACHE: Dict[int, str] = {}


def fold(text: str) -> str:
    """Strip diacritics, preserving length exactly."""
    out = []
    for ch in text:
        f = _FOLD_CACHE.get(ord(ch))
        if f is None:
            if ord(ch) < 128:
                f = ch
            else:
                d = unicodedata.normalize("NFD", ch)
                base = "".join(c for c in d if not unicodedata.combining(c))
                f = base if len(base) == 1 else ch
            _FOLD_CACHE[ord(ch)] = f
        out.append(f)
    return "".join(out)


# ---------------------------------------------------------------------------
_WORD_RE = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", re.UNICODE)
_SENT_SPLIT = re.compile(r"(?<=[.!?…])[\"'”’)\]]*\s+(?=[\"'“‘(\[]*[A-ZÀ-Ý0-9])")

FUNCTION_WORDS_EN = {
    "the", "of", "and", "a", "to", "in", "is", "it", "you", "that", "he", "was",
    "for", "on", "are", "as", "with", "his", "they", "i", "at", "be", "this",
    "have", "from", "or", "one", "had", "by", "but", "not", "what", "all",
    "were", "we", "when", "your", "can", "there", "an", "which", "their",
    "if", "will", "up", "other", "about", "out", "them", "then", "she", "so",
    "some", "would", "into", "has", "more", "her", "him", "its", "who", "than",
}

FUNCTION_WORDS_FR = {
    "le", "de", "un", "etre", "et", "a", "il", "avoir", "ne", "je", "son",
    "que", "se", "qui", "ce", "dans", "en", "du", "elle", "au", "pour", "pas",
    "sur", "faire", "plus", "dire", "me", "on", "mon", "lui", "nous", "comme",
    "mais", "pouvoir", "avec", "tout", "y", "aller", "voir", "vous", "la",
    "les", "des", "une", "par", "ou", "si", "leur", "bien", "ces", "cette",
}


def words(text: str) -> List[str]:
    return _WORD_RE.findall(text)


def split_sentences(text: str) -> List[str]:
    """Cheap sentence splitter used for metrics (the engine uses spaCy).

    Une fin de paragraphe est une fin de phrase, meme sans point final.  Le
    decoupage ne reposait que sur la ponctuation : deux blocs consecutifs sans
    point - courant dans un PDF, ou un paragraphe coupe par un saut de page
    perd sa ponctuation - se collaient en une seule pseudo-phrase.  Sur un
    rapport de 109 pages cela produisait des phrases de 150 a 190 mots, qui
    faisaient a elles seules monter l'ecart-type de 16,9 a 26,8 et bloquaient
    le document a 100 %.
    """
    text = text.strip()
    if not text:
        return []
    out: List[str] = []
    for bloc in re.split(r"\n\s*\n|\n", text):
        bloc = bloc.strip()
        if not bloc:
            continue
        out.extend(p.strip() for p in _SENT_SPLIT.split(bloc) if p.strip())
    return out


# ---------------------------------------------------------------------------
# Selection de la prose avant notation
# ---------------------------------------------------------------------------
# Un document reel n'est pas fait que de phrases : page de garde, sommaire,
# titres, cellules de tableau, legendes.  Mesurees comme si c'etaient des
# phrases, ces lignes faussent toutes les statistiques de longueur.
#
# Cas mesure sur un rapport de 109 pages : sd_sent_len = 23,74 (plafond humain
# 21,00) pour un score de 99,8 %, alors qu'aucune autre composante ne sortait
# de sa bande - le vocabulaire etait deja propre.  En ne notant que la prose,
# le meme document tombe a 4,1 % avec sd_sent_len = 14,17.  Les 100 % ne
# mesuraient pas l'ecriture, ils mesuraient la mise en page.
#
# Les lignes ecartees ici ne sont pas epargnees par le nettoyage : elles sont
# traitees comme le reste.  Elles ne servent simplement pas a noter.

#: Points de conduite suivis d'un numero : la signature d'un sommaire.  On les
#: cherche PARTOUT dans le bloc, pas seulement a la fin : dans un PDF, plusieurs
#: entrees de sommaire fusionnent en un seul bloc de cent cinquante mots, qui
#: passait alors pour de la prose au seul titre de sa longueur.
_TOC_LEADER = re.compile(r"\.{3,}\s*\d")

#: Fin de ligne d'un sommaire sans points de conduite : un numero isole apres
#: une tabulation ou une longue suite d'espaces.
_TOC_TAIL = re.compile(r"(?:\t|\s{3,})\d+\s*$")

#: En dessous de ce nombre de mots, un bloc n'est pas une phrase.
_PROSE_MIN_WORDS = 8

#: Au-dela, la longueur suffit : le bloc est de la prose quelle que soit sa
#: ponctuation finale.  Exiger un point partout ecartait des paragraphes de
#: soixante mots terminant par un point-virgule - les enumerations, qui sont
#: partout dans la redaction academique francaise.
_PROSE_LONG_ENOUGH = 25

#: En deca, le filtre n'a pas assez de matiere pour etre fiable : on note tout.
_PROSE_MIN_TOTAL = 120


def is_prose(block: str) -> bool:
    """Vrai si le bloc se lit comme de la prose, pas comme une structure.

    Deux regimes, parce qu'un seul critere ne tient pas :

      * un bloc long est de la prose par sa seule longueur - aucun titre, aucune
        cellule de tableau ne fait vingt-cinq mots ;
      * un bloc court doit se terminer comme une phrase pour etre distingue d'un
        titre, d'une legende ou d'une ligne de sommaire.
    """
    t = block.strip()
    if not t or _TOC_LEADER.search(t) or _TOC_TAIL.search(t):
        return False
    mots = words(t)
    if len(mots) < _PROSE_MIN_WORDS:
        return False
    # Une ligne entierement capitalisee est un titre, meme ponctuee.
    lettres = [c for c in t if c.isalpha()]
    if lettres and sum(1 for c in lettres if c.isupper()) / len(lettres) > 0.7:
        return False
    if len(mots) >= _PROSE_LONG_ENOUGH:
        return True
    return t.rstrip("\"'”’)]}").rstrip()[-1:] in ".!?…"


def prose_for_scoring(text: str) -> str:
    """Ne garde que les blocs de prose, pour la notation.

    Retombe sur le texte complet quand le filtre ne laisse pas assez de
    matiere : un diaporama, un tableur ou une note breve n'ont pas de prose au
    sens strict, et il vaut mieux les noter imparfaitement que pas du tout.
    """
    blocs = [b for b in re.split(r"\n+", text or "") if b.strip()]
    if not blocs:
        return text
    gardes = [b for b in blocs if is_prose(b)]
    if len(gardes) < 3 or len(words("\n".join(gardes))) < _PROSE_MIN_TOTAL:
        return text
    return "\n\n".join(gardes)


@dataclass
class Metrics:
    n_words: int = 0
    n_sentences: int = 0
    mean_sent_len: float = 0.0
    sd_sent_len: float = 0.0
    burstiness: float = 0.0          # coefficient of variation of sentence length
    len_entropy: float = 0.0         # entropy of the sentence-length histogram
    mean_nll: float = float("nan")   # perplexity signal from GPT-2
    nll_variance: float = float("nan")
    ttr: float = 0.0                 # type-token ratio (length-dependent!)
    mattr: float = 0.0               # moving-average TTR, length-robust
    hapax_ratio: float = 0.0
    func_word_ratio: float = 0.0
    comma_rate: float = 0.0
    semicolon_rate: float = 0.0
    emdash_rate: float = 0.0
    colon_rate: float = 0.0
    question_rate: float = 0.0
    exclam_rate: float = 0.0
    contraction_rate: float = 0.0
    opener_repeat: float = 0.0       # fraction of sentences starting the same way
    connector_rate: float = 0.0      # sentence-initial discourse connectives
    ai_phrase_hits: int = 0
    ai_word_hits: int = 0
    ai_density: float = 0.0          # AI-marker hits per 100 words
    rule_of_three: float = 0.0       # "X, Y, and Z" triads per 100 words
    para_len_cv: float = 0.0
    smart_punct: int = 0
    invisible_chars: int = 0
    detail: Dict[str, float] = field(default_factory=dict)


def _entropy(counts: Sequence[float]) -> float:
    total = sum(counts)
    if total <= 0:
        return 0.0
    h = 0.0
    for c in counts:
        if c > 0:
            p = c / total
            h -= p * math.log(p, 2)
    return h


def _mattr(tokens: Sequence[str], window: int = 100) -> float:
    """Moving-average type-token ratio: lexical diversity, length-independent."""
    n = len(tokens)
    if n == 0:
        return 0.0
    if n <= window:
        return len(set(tokens)) / n
    counts: Dict[str, int] = {}
    for t in tokens[:window]:
        counts[t] = counts.get(t, 0) + 1
    total = len(counts)
    steps = 1
    for i in range(window, n):
        drop = tokens[i - window]
        counts[drop] -= 1
        if counts[drop] == 0:
            del counts[drop]
        add = tokens[i]
        counts[add] = counts.get(add, 0) + 1
        total += len(counts)
        steps += 1
    return (total / steps) / window


def compute(text: str, lang: str = "en", nll: np.ndarray | None = None,
            sentence_nlls: Sequence[float] | None = None) -> Metrics:
    """Compute the full stylometric profile of ``text``."""
    m = Metrics()
    stripped = text.strip()
    if not stripped:
        return m

    sents = split_sentences(stripped)
    toks = words(stripped)
    m.n_words = len(toks)
    m.n_sentences = len(sents)
    if not toks:
        return m

    # --- sentence-length distribution -------------------------------------
    lens = [len(words(s)) for s in sents] or [len(toks)]
    lens = [l for l in lens if l > 0] or [1]
    m.mean_sent_len = statistics.fmean(lens)
    m.sd_sent_len = statistics.pstdev(lens) if len(lens) > 1 else 0.0
    m.burstiness = m.sd_sent_len / m.mean_sent_len if m.mean_sent_len else 0.0

    # histogram entropy over 5-word buckets - captures "every sentence is the
    # same size" better than the standard deviation alone
    buckets: Dict[int, int] = {}
    for l in lens:
        buckets[min(l // 5, 9)] = buckets.get(min(l // 5, 9), 0) + 1
    m.len_entropy = _entropy(list(buckets.values()))

    # --- perplexity -------------------------------------------------------
    if nll is not None and len(nll):
        m.mean_nll = float(np.mean(nll))
        m.nll_variance = float(np.var(nll))
    if sentence_nlls:
        vals = [v for v in sentence_nlls if v == v]  # drop NaN
        if vals:
            m.detail["sent_nll_mean"] = float(np.mean(vals))
            m.detail["sent_nll_sd"] = float(np.std(vals))
            if m.mean_nll != m.mean_nll:
                m.mean_nll = float(np.mean(vals))
                m.nll_variance = float(np.var(vals))

    # --- lexical richness --------------------------------------------------
    low = [w.lower() for w in toks]
    uniq = set(low)
    m.ttr = len(uniq) / len(low)
    counts: Dict[str, int] = {}
    for w in low:
        counts[w] = counts.get(w, 0) + 1
    m.hapax_ratio = sum(1 for c in counts.values() if c == 1) / len(uniq)

    # Raw TTR falls mechanically as a text lengthens, so comparing a 200-word
    # abstract with a 5000-word chapter on it measures length, not vocabulary.
    # MATTR averages TTR over a fixed-width sliding window instead.
    m.mattr = _mattr(low, window=100)

    fw = FUNCTION_WORDS_FR if lang.startswith("fr") else FUNCTION_WORDS_EN
    folded = [fold(w) for w in low]
    m.func_word_ratio = sum(1 for w in folded if w in fw) / len(folded)

    # --- punctuation profile (per 100 words) -------------------------------
    per100 = 100.0 / len(toks)
    m.comma_rate = text.count(",") * per100
    m.semicolon_rate = text.count(";") * per100
    m.emdash_rate = (text.count("—") + text.count("–")) * per100
    m.colon_rate = text.count(":") * per100
    m.question_rate = text.count("?") * per100
    m.exclam_rate = text.count("!") * per100
    m.contraction_rate = len(re.findall(r"\w['’](?:s|t|re|ve|ll|d|m)\b", text, re.I)) * per100

    m.smart_punct = sum(text.count(c) for c in "‘’“”—–…")
    m.invisible_chars = sum(text.count(c) for c in "​‌‍⁠﻿­")

    # --- opener uniformity -------------------------------------------------
    if len(sents) > 2:
        openers = [" ".join(words(s)[:2]).lower() for s in sents]
        first = [o.split(" ")[0] for o in openers if o]
        if first:
            top = max(set(first), key=first.count)
            m.opener_repeat = first.count(top) / len(first)

    # --- discourse connective load ----------------------------------------
    from bh import lexicon

    pack = lexicon.get(lang)
    conn = set(pack.OPENERS)
    hits = 0
    for s in sents:
        head = fold(s.lower()).lstrip("\"'“( ")
        for c in conn:
            if head.startswith(fold(c)) and (len(head) == len(c) or not head[len(c)].isalpha()):
                hits += 1
                break
    m.connector_rate = hits / max(len(sents), 1)

    # --- AI fingerprint ----------------------------------------------------
    fl = fold(text.lower())
    phrase_hits = 0
    for pat in pack.FILLER_PHRASES:
        phrase_hits += len(re.findall(pat, fl))
    for pat in pack.MID_CONNECTIVES:
        phrase_hits += len(re.findall(r"\b" + re.escape(fold(pat)) + r"\b", fl))
    m.ai_phrase_hits = phrase_hits

    aiw = {fold(k) for k in pack.AI_WORDS}
    m.ai_word_hits = sum(1 for w in folded if w in aiw)
    m.ai_density = (m.ai_phrase_hits * 2 + m.ai_word_hits) * per100

    # --- "rule of three" triads (a very strong LLM tell) -------------------
    triads = len(re.findall(r"\b[\w'-]+,\s+[\w'-]+,?\s+(?:and|or|et|ou)\s+[\w'-]+\b", fl))
    m.rule_of_three = triads * per100

    # --- paragraph uniformity ---------------------------------------------
    paras = [p for p in re.split(r"\n\s*\n", stripped) if p.strip()]
    if len(paras) > 2:
        plens = [len(words(p)) for p in paras]
        pm = statistics.fmean(plens)
        m.para_len_cv = (statistics.pstdev(plens) / pm) if pm else 0.0

    return m


# ---------------------------------------------------------------------------
# Score aggregation
# ---------------------------------------------------------------------------
# Pourquoi la bande est plate a l'interieur - et pourquoi elle le reste
# ---------------------------------------------------------------------
# Cette fonction rend exactement 0 partout dans la bande humaine, ce qui a une
# consequence visible : sur le corpus, 19 textes humains sur 24 ont une
# penalite brute de 0.0000 pile, donc le meme score affiche.  D'ou l'impression
# que l'application ne connait que « 100 % » et « 3 % ».
#
# On a essaye d'y remedier en graduant l'interieur de la bande - la position
# dans la bande compte un peu - et mesure le resultat (``calib/scale_study2``
# a ``scale_study4``).  Les deux reglages essayes etalent bien les scores et
# degradent le produit :
#
#   degrade 0.040 + courbe douce : memoire humanise  32 %  ->  44,7 %
#   degrade 0.008 + courbe raide : memoire humanise  32 %  ->  47,9 %
#
# alors que GPTZero rend 0 % sur cette meme sortie.  La cause est structurelle :
# un texte IA et le meme texte nettoye sont proches en penalite brute (0.06
# contre 0.005).  Seule une courbe raide exploite cet ecart, et une courbe
# raide produit forcement des scores tranches.  Sur 4 928 reglages balayes,
# aucun ne tient a la fois l'etalement et la separation.
#
# L'etalement n'est donc pas gratuit : il se paie en justesse, exactement la ou
# l'utilisateur regarde.  On garde la bande plate.  Les scores varient bel et
# bien - de 3,6 % a 100 % sur des textes reellement generes - simplement pas sur
# des documents integralement ecrits par une IA, qui meritent 100 %.
def _band(value: float, human_low: float, human_high: float,
          hard_low: float, hard_high: float) -> float:
    """Return 0.0 when ``value`` sits inside the human band, rising to 1.0 as it
    leaves it, saturating at the hard limits."""
    if value != value:  # NaN
        return 0.5
    if human_low <= value <= human_high:
        return 0.0
    if value < human_low:
        span = max(human_low - hard_low, 1e-6)
        return min(1.0, (human_low - value) / span)
    span = max(hard_high - human_high, 1e-6)
    return min(1.0, (value - human_high) / span)


# Weight, then the (human_low, human_high, hard_low, hard_high) band.
#
# These are measured, not guessed.  ``calib/calibrate.py`` scores a reference
# corpus of human prose (Wikipedia articles, Project Gutenberg) against LLM
# output across seven registers and two languages, in length-matched 150-word
# windows, and reports the AUC of each feature.  The bands below sit at the
# balanced-accuracy threshold each feature achieved.
#
# Two results are worth recording because they contradict the usual account:
#
#  * GPT-2 perplexity (``mean_nll``) barely separates the classes at all
#    (AUC 0.46, i.e. chance).  The "AI text has low perplexity" story does not
#    survive contact with RLHF-era output measured against real human prose, so
#    it carries almost no weight here.
#  * Lexical diversity runs the *opposite* way to intuition: LLM text scores
#    HIGHER on MATTR than human text (AUC 1.00).  Models are tuned away from
#    repetition, while people happily repeat the topic word twelve times.
#
# The heavy weights therefore go to the sentence-length family and the lexical
# fingerprint, which are both strongly discriminative and directly addressable
# by the engine's transforms.
_COMPONENTS = [
    # name,             weight, human_low, human_high, hard_low, hard_high
    # hard_high sets how fast the penalty ramps once the band is left.  At 12
    # the ramp was so gradual that six surviving AI words in 188 (density 3.19)
    # cost under one point of score - nowhere near enough to keep the engine
    # working.  Human prose averages 0.79 here, so 6.0 is already extreme.
    ("ai_density",      0.22,   0.00,  2.20,  0.00,  6.00),   # AUC 1.00
    ("connector_rate",  0.16,   0.00,  0.17,  0.00,  0.45),   # AUC 0.99
    ("burstiness",      0.16,   0.32,  1.65,  0.10,  1.80),   # AUC 0.05
    ("sd_sent_len",     0.12,   5.03, 21.00,  1.50, 25.00),   # AUC 0.00
    # Borne haute portee au maximum theorique (log2 de 10 paquets = 3,32).
    # Une entropie elevee veut dire « longueurs de phrases tres variees »,
    # c'est-a-dire plus humain : la penaliser etait a l'envers.  Et le plafond
    # a 3,10 etait un artefact de calibration sur des fenetres de 150 mots ;
    # un memoire de 3 700 mots le depasse mecaniquement et se retrouvait
    # bloque a 100 %.
    ("len_entropy",     0.10,   1.94,  3.33,  0.30,  3.34),   # AUC 0.03
    ("mattr",           0.09,   0.50,  0.785, 0.45,  0.95),   # AUC 1.00
    ("func_word_ratio", 0.06,   0.323, 0.55,  0.15,  0.60),   # AUC 0.10
    ("mean_sent_len",   0.04,  16.10, 45.00,  8.00, 60.00),   # AUC 0.10
    ("emdash_rate",     0.03,   0.00,  1.60,  0.00,  4.00),
    ("mean_nll",        0.02,   3.30,  6.00,  1.60,  9.00),   # AUC 0.46 - noise
]


# Mesures sur le corpus complet (43 textes, FR + EN) :
#   penalite brute humaine : 0.000 - 0.010
#   penalite brute IA      : 0.003 - 0.234
#
# La pente reste ferme volontairement : voir INSIDE_GRADIENT ci-dessus, une
# courbe plus douce etale les scores mais cesse de distinguer un texte IA d'un
# texte IA nettoye, ce qui est precisement ce que l'application doit montrer.
SCALE_MIDPOINT = 0.030
SCALE_STEEPNESS = 120.0


def ai_score(m: Metrics) -> float:
    """0 = reads as human, 100 = reads as raw LLM output."""
    if m.n_words < 25:
        return 50.0  # too short to judge; detectors say the same

    total_w = 0.0
    acc = 0.0
    for name, weight, hl, hh, cl, ch in _COMPONENTS:
        val = getattr(m, name)
        if val != val:
            continue
        acc += weight * _band(val, hl, hh, cl, ch)
        total_w += weight

    if total_w <= 0:
        return 50.0
    raw = acc / total_w

    # Invisible characters are an automatic red flag for several detectors.
    if m.invisible_chars:
        raw = min(1.0, raw + 0.10)

    # Mise a l'echelle, calibree sur l'ensemble du corpus (calib/fit_scale.py).
    #
    # L'ancienne courbe (midpoint 0.42) etait reglee a la main et ecrasait
    # tout : la penalite brute d'un texte humain vaut 0.000-0.010 et celle d'un
    # texte d'assistant 0.003-0.234, donc un texte ChatGPT francais ressortait a
    # 18 % et un texte humain a 3 %.  Le point milieu est desormais place entre
    # les deux nuages observes, avec une pente assez ferme pour trancher sans
    # devenir binaire.
    score = 100.0 / (1.0 + math.exp(-SCALE_STEEPNESS * (raw - SCALE_MIDPOINT)))
    return round(max(0.0, min(100.0, score)), 1)


def contributions(m: Metrics) -> List[tuple[str, float, float]]:
    """Per-feature (name, raw value, penalty 0-1) for the UI breakdown."""
    out = []
    for name, weight, hl, hh, cl, ch in _COMPONENTS:
        val = getattr(m, name)
        out.append((name, val, _band(val, hl, hh, cl, ch) * weight))
    out.sort(key=lambda t: -t[2])
    return out


# These describe *style*, not provenance.
#
# The previous labels ("Human", "Likely AI") claimed a verdict this score
# cannot deliver, and were badly wrong in practice: natural ChatGPT prose that
# ZeroGPT rates 98% AI scores about 4 here and was reported as "Human".
#
# The reason is measurable and worth recording.  Three things were tried as a
# local detector and all three failed:
#
#   * GPT-2 perplexity - runs *backwards*.  Wikipedia is more predictable under
#     GPT-2 (top-1 token rate 0.377) than modern assistant prose (0.305),
#     because GPT-2 is a 2019 model trained on web text and no longer models
#     current LLM output.  AUC 0.46, i.e. chance.
#   * Stylometrics - the heavy features here (stock vocabulary, connective
#     openings) fire on 2023-era LLM output and read zero on current output.
#   * Published open detectors - chatgpt-detector-roberta calls four of six
#     genuine LLM samples "Human" and flags a Wikipedia article as 96% ChatGPT.
#
# So this number reports how many *fixable surface traits* of machine style the
# text still carries.  It is useful for showing what BH changed. It is not a
# detector and must never gate whether rewriting happens.
LABELS = [
    (15.0, "Few AI-style traits"),
    (35.0, "Some AI-style traits"),
    (55.0, "Several AI-style traits"),
    (75.0, "Many AI-style traits"),
    (101.0, "Heavy AI style"),
]

DISCLAIMER = ("Style score, not a detector: it counts machine-style traits BH "
              "can fix. It does not predict GPTZero or ZeroGPT.")


def label(score: float) -> str:
    for limit, name in LABELS:
        if score < limit:
            return name
    return LABELS[-1][1]
