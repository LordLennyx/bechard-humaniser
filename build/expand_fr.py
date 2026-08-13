# -*- coding: utf-8 -*-
"""Enrichit le lexique francais avec les marqueurs reellement produits par les
assistants en francais.

Mesure de depart : sur un texte ChatGPT francais typique, le lexique ne
reconnaissait que 2 marqueurs sur 38 releves a la main, d'ou un score de 3 %.
Les entrees ci-dessous viennent de textes reels, pas d'une caricature.

Les adjectifs portent leurs deux formes "masculin|feminin" pour que l'accord
tienne apres substitution.
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "bh", "lexicon", "fr.py")

NEW_WORDS = {
    # noms grandiloquents
    "carrefour": ["croisement", "point de rencontre"],
    "medium": ["support", "moyen"],
    "mediums": ["supports", "moyens"],
    "essor": ["développement", "montée"],
    "catalyseur": ["déclencheur", "moteur"],
    "miroir": ["reflet", "image"],
    "imaginaire": ["univers mental", "imagination"],
    "cliche": ["idée reçue", "lieu commun"],
    "facultes": ["capacités", "aptitudes"],
    "avancees": ["progrès", "découvertes"],
    "vecteur": ["moyen", "support"],
    "socle": ["base", "fondation"],
    "prisme": ["angle", "point de vue"],
    "eventail": ["gamme", "choix"],
    "panoplie": ["gamme", "série"],
    "spectre": ["gamme", "étendue"],
    "creuset": ["mélange", "brassage"],
    "terreau": ["terrain", "base"],
    "fer de lance": ["figure de proue", "moteur"],
    "pierre angulaire": ["base", "fondement"],
    "veritable": ["vrai|vraie", "réel|réelle"],
    # adjectifs, avec accord
    "influent": ["marquant|marquante", "en vue"],
    "influents": ["marquants|marquantes", "en vue"],
    "immersif": ["prenant|prenante", "englobant|englobante"],
    "immersive": ["prenante", "englobante"],
    "inedit": ["nouveau|nouvelle", "jamais vu|jamais vue"],
    "inedite": ["nouvelle", "jamais vue"],
    "inegale": ["sans équivalent", "rare"],
    "formidable": ["puissant|puissante", "solide"],
    "puissant": ["fort|forte", "solide"],
    "puissante": ["forte", "solide"],
    "vaste": ["large", "étendu|étendue"],
    "vastes": ["larges", "étendus|étendues"],
    "profond": ["fort|forte", "marqué|marquée"],
    "profonde": ["forte", "marquée"],
    "unique": ["particulier|particulière", "rare"],
    "passionne": ["engagé|engagée", "mordu|mordue"],
    "passionnees": ["engagées", "mordues"],
    "connecte": ["relié|reliée", "en réseau"],
    "connectee": ["reliée", "en réseau"],
    "enrichissant": ["utile", "profitable"],
    "innovante": ["nouvelle", "originale"],
    "prometteur": ["encourageant|encourageante"],
    "notable": ["net|nette", "visible"],
    "considerables": ["importants|importantes", "gros|grosses"],
    "multiples": ["nombreux|nombreuses", "divers|diverses"],
    "croissant": ["qui augmente", "en hausse"],
    "croissante": ["qui augmente", "en hausse"],
    # verbes
    "stimule": ["développe", "entraîne"],
    "stimuler": ["développer", "entraîner"],
    "elaborer": ["construire", "monter"],
    "ancrer": ["fixer", "enraciner"],
    "rassemble": ["réunit", "regroupe"],
    "rassembler": ["réunir", "regrouper"],
    "depassant": ["franchissant", "au-delà de"],
    "beneficient": ["profitent", "tirent parti"],
    "enrichit": ["nourrit", "élargit"],
    "affiner": ["préciser", "aiguiser"],
    "faconne": ["construit", "forme"],
    "faconner": ["construire", "former"],
    "temoigne": ["montre", "prouve"],
    "illustre": ["montre", "donne à voir"],
    "conjugue": ["associe", "mêle"],
    "conjuguer": ["associer", "mêler"],
    "allier": ["associer", "combiner"],
    "alliant": ["associant", "combinant"],
    "repose": ["s'appuie", "tient"],
    "s'impose": ["domine", "prend le dessus"],
    "explorer": ["examiner", "parcourir"],
    "aborder": ["traiter", "examiner"],
    "englobe": ["couvre", "regroupe"],
    "decouler": ["venir de", "résulter de"],
}

NEW_PHRASES = {
    r"en somme": ["", "bref", "au total"],
    r"loin du cliche de": ["contrairement à l'idée que", "à rebours de"],
    r"loin de l'?image": ["contrairement à l'image"],
    r"souvent qualifie de": ["souvent appelé", "qu'on appelle"],
    r"plus qu'un[e]? (?:simple )?": ["", "au-delà d'un "],
    r"au c(?:oeur|œur) de": ["dans", "au centre de"],
    r"a travers le monde": ["partout", "dans le monde"],
    r"de plus en plus": ["toujours plus", "davantage"],
    r"l'un des plus": ["parmi les plus"],
    r"pousse les limites de": ["fait reculer", "repousse"],
    r"ouvre la voie a": ["mène à", "prépare"],
    r"joue un role de premier plan": ["compte beaucoup", "pèse"],
    r"il ne s'agit pas (?:seulement|uniquement) de": ["il ne s'agit pas que de"],
    r"tant sur le plan .{3,30} que sur le plan": ["autant pour"],
    r"que ce soit .{3,40} ou": ["comme"],
    r"a l'heure ou": ["alors que", "quand"],
    r"force est de constater": ["visiblement", ""],
    r"il convient de (?:souligner|rappeler|noter)": ["", "notons"],
    r"a n'en pas douter": ["sans doute", ""],
    r"sans conteste": ["clairement", ""],
    r"grace a (?:l'|la |le |les )?essor": ["avec le développement"],
    r"dans un contexte (?:de |ou |marque par )": ["quand", "alors que"],
    r"les (?:etudes|recherches) (?:scientifiques )?(?:montrent|demontrent) qu": [
        "on observe qu", "on constate qu"],
    r"un (?:formidable|veritable|puissant) (?:outil|levier|moteur|createur)": [
        "un outil", "un moteur"],
}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    src = io.open(PATH, encoding="utf-8").read()

    # --- mots ---
    added_w = 0
    m = re.search(r"(AI_WORDS: dict\[str, list\[str\]\] = \{)", src)
    assert m, "AI_WORDS introuvable"
    existing = set(re.findall(r'^\s*"([^"]+)":', src, re.M))
    lines = []
    for word, repl in NEW_WORDS.items():
        if word in existing:
            continue
        vals = ", ".join(f'"{r}"' for r in repl)
        lines.append(f'    "{word}": [{vals}],')
        added_w += 1
    if lines:
        block = ("\n    # --- marqueurs releves sur des textes francais reels ---\n"
                 + "\n".join(lines))
        src = src[:m.end()] + block + src[m.end():]

    # --- phrases ---
    added_p = 0
    m2 = re.search(r"(FILLER_PHRASES: dict\[str, list\[str\]\] = \{)", src)
    assert m2, "FILLER_PHRASES introuvable"
    existing_p = set(re.findall(r'^\s*r"([^"]+)":', src, re.M))
    lines = []
    for pat, repl in NEW_PHRASES.items():
        if pat in existing_p:
            continue
        vals = ", ".join(f'"{r}"' for r in repl)
        lines.append(f'    r"{pat}": [{vals}],')
        added_p += 1
    if lines:
        block = ("\n    # --- tournures relevees sur des textes francais reels ---\n"
                 + "\n".join(lines))
        src = src[:m2.end()] + block + src[m2.end():]

    io.open(PATH, "w", encoding="utf-8").write(src)
    print(f"ajout : {added_w} mots, {added_p} tournures")
    return 0


if __name__ == "__main__":
    sys.exit(main())
