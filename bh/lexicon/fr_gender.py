# -*- coding: utf-8 -*-
"""Genre des noms utilises comme remplacements en francais.

Sans cette table, le moteur remplacait "enjeu" (masculin) par "question"
(feminin) et laissait le determinant en place : "un question important".
Un remplacement n'est retenu que s'il a le meme genre que le mot d'origine.
"""

from __future__ import annotations

from typing import Dict, Optional
import re

M, F = "m", "f"

GENDER: Dict[str, str] = {
    # remplacements employes par AI_WORDS
    "question": F, "questions": F, "problematique": F, "problematiques": F,
    "point": M, "points": M, "probleme": M, "problemes": M,
    "difficulte": F, "difficultes": F, "obstacle": M, "obstacles": M,
    "moyen": M, "moyens": M, "outil": M, "outils": M, "ressort": M,
    "avantage": M, "avantages": M, "base": F, "bases": F,
    "fondation": F, "fondations": F, "socle": M,
    "reseau": M, "milieu": M, "environnement": M,
    "scene": F, "terrain": M, "ensemble": M,
    "monde": M, "domaine": M, "aspect": M, "cote": M, "volet": M,
    "methode": F, "methodes": F, "approche": F, "facon": F, "angle": M,
    "systeme": M, "montage": M, "mecanisme": M,
    "reponse": F, "reponses": F, "capacite": F, "marge": F,
    "possibilite": F, "occasion": F, "occasions": F, "chance": F,
    "chances": F, "complementarite": F, "structure": F, "contexte": M,
    "limite": F, "instrument": M, "centre": M, "cadre": M,
    "gens": M, "personnes": F, "participants": M, "intervenants": M,
    "usagers": M, "clients": M, "parties": F, "morceaux": M,
    "effet": M, "effets": M, "consequence": F, "consequences": F,
    # mots d'origine
    "enjeu": M, "enjeux": M, "defi": M, "defis": M, "levier": M,
    "leviers": M, "atout": M, "atouts": M, "pilier": M, "piliers": M,
    "ecosysteme": M, "paysage": M, "univers": M, "dimension": F,
    "demarche": F, "methodologie": F, "dispositif": M, "solution": F,
    "solutions": F, "potentiel": M, "opportunite": F, "opportunites": F,
    "synergie": F, "acteurs": M, "utilisateurs": M, "individus": M,
    "elements": M, "aspects": M, "element": M,
}

# Determinants qui imposent le genre du nom qui suit.
_DET_M = r"(?:un|le|du|au|ce|cet|mon|ton|son|notre|votre|leur|chaque|quel)"
_DET_F = r"(?:une|la|de\s+la|cette|ma|ta|sa|quelle)"

# Le determinant ouvre le groupe nominal, il n'est donc pas forcement colle au
# mot remplace : dans "une solution robuste", l'adjectif est deux mots plus
# loin.  On cherche le dernier determinant de la fenetre, pas celui qui touche.
_DET_ANY = re.compile(r"\b(" + _DET_F + r"|" + _DET_M + r")\s", re.I)


def _fold(word: str) -> str:
    """Les cles de la table sont sans accent ; le texte, lui, en a."""
    from bh.core.metrics import fold

    return fold(word.lower())


def gender_of(word: str) -> Optional[str]:
    return GENDER.get(_fold(word))


FEMININE_DETS = {"une", "la", "cette", "ma", "ta", "sa", "quelle", "de la"}


def required_gender(text: str, start: int) -> Optional[str]:
    """Genre impose par le determinant qui ouvre le groupe nominal."""
    left = text[max(0, start - 40):start]
    found = _DET_ANY.findall(left)
    if not found:
        return None
    last = " ".join(found[-1].lower().split())
    return F if last in FEMININE_DETS else M


def inflect(text: str, start: int, replacement: str) -> str:
    """Choisit la forme d'un adjectif ecrit "masculin|feminin".

    Les adjectifs francais s'accordent : remplacer "robuste" par "resistant"
    apres un nom feminin donne "une reponse resistant".  Les entrees du
    lexique portent donc les deux formes, et on retient celle qu'impose le
    determinant le plus proche a gauche.
    """
    if "|" not in replacement:
        return replacement
    masc, fem = replacement.split("|", 1)
    return fem if required_gender(text, start) == F else masc


def agrees(text: str, start: int, original: str, replacement: str) -> bool:
    """Vrai si le remplacement peut prendre la place du mot d'origine.

    On refuse uniquement les cas ou le genre est connu des deux cotes et
    differe : sans information, on laisse passer plutot que de tout bloquer.
    """
    head = replacement.split()[0] if replacement else ""
    g_new = gender_of(head)
    if g_new is None:
        return True
    g_req = required_gender(text, start) or gender_of(original)
    if g_req is None:
        return True
    return g_new == g_req
