# -*- coding: utf-8 -*-
"""Restaure les accents dans les chaines de l'interface.

Ne touche qu'aux litteraux de chaine, jamais aux identifiants Python.
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

WORDS = {
    "Deposez": "Déposez", "deposez": "déposez",
    "reecrire": "réécrire", "Reecriture": "Réécriture", "reecriture": "réécriture",
    "Genere": "Généré", "genere": "généré", "generee": "générée",
    "analyses": "analysés", "analysee": "analysée",
    "Reglages": "Réglages", "reglages": "réglages",
    "Modele": "Modèle", "modele": "modèle", "modeles": "modèles",
    "Cle": "Clé", "cle": "clé",
    "Detection": "Détection", "detection": "détection",
    "Francais": "Français",
    "Intensite": "Intensité",
    "recommande": "recommandé", "recommandee": "recommandée",
    "memoire": "mémoire",
    "ecrit": "écrit", "ecrite": "écrite",
    "Termine": "Terminé", "termine": "terminé",
    "Echec": "Échec",
    "pret": "prêt", "prete": "prête",
    "gere": "géré", "geres": "gérés",
    "acceptes": "acceptés",
    "Reponse": "Réponse", "reponse": "réponse",
    "Connecte": "Connecté",
    "necessite": "nécessite",
    "comprehension": "compréhension",
    "ethiques": "éthiques",
    "repetitives": "répétitives",
    "taches": "tâches",
    "depassent": "dépassent",
    "evolution": "évolution",
    "defaut": "défaut",
    "controles": "contrôles",
    "memes": "mêmes",
    "resultat": "résultat", "resultats": "résultats",
    "conserve": "conservé",
    "reorganise": "réorganise",
    "reconnaitre": "reconnaître",
    "serieusement": "sérieusement",
    "caracteres": "caractères",
    "scanne": "scanné",
    "trouve": "trouvé",
    "difference": "différence",
    "apres": "après",
    "echoue": "échoue",
    "cote": "côté",
    "Verifie": "Vérifié",
    "integration": "intégration",
    "profondeur": "profondeur",
    "automatisation": "automatisation",
    "enjeux": "enjeux",
    "Systemes": "Systèmes",
    "Modeles": "Modèles",
    "parametres": "paramètres",
    "generatif": "génératif",
    "detecteur": "détecteur", "detecteurs": "détecteurs",
    "soigne": "soigné",
    "evitera": "évitera",
    "eviter": "éviter",
    "regle": "règle", "reglage": "réglage",
    "Systeme": "Système",
    "Presse": "Presse",
    "mesures": "mesures",
    "Aucune": "Aucune",
    "presse": "presse",
    "Deja": "Déjà",
}

# Mots isoles a accentuer : "a" preposition -> "à"
PREP_A = re.compile(r"(?<![\w'’])a(?![\w'’])")


def fix_literal(s: str) -> str:
    def repl(m):
        w = m.group(0)
        return WORDS.get(w, w)

    s = re.sub(r"[A-Za-zÀ-ÿ]+", repl, s)
    s = PREP_A.sub("à", s)
    # Corrections contextuelles que la table mot-a-mot ne peut pas faire.
    for a, b in (
        ("à cote", "à côté"), ("A cote", "À côté"),
        ("il y à", "il y a"), ("n'à ", "n'a "), ("y à ", "y a "),
        ("Il à ", "Il a "), ("il à ", "il a "),
        ("qu'il à", "qu'il a"), ("cela à", "cela a"),
        ("à jour", "à jour"), ("Chaque à", "Chaque a"),
    ):
        s = s.replace(a, b)
    return s


STRING_RE = re.compile(r'("(?:[^"\\\n]|\\.)*")')


def process(path: str) -> int:
    src = io.open(path, encoding="utf-8").read()
    out_lines = []
    changed = 0
    for line in src.split("\n"):
        stripped = line.lstrip()
        # On ignore les imports, les chaines brutes et les cles de reglages.
        if (stripped.startswith(("import ", "from ", "#"))
                or 'r"' in line or "setValue(" in line or "value(" in line
                or "setObjectName" in line or "findData" in line):
            out_lines.append(line)
            continue

        def sub(m):
            nonlocal changed
            body = m.group(1)[1:-1]
            fixed = fix_literal(body)
            if fixed != body:
                changed += 1
            return '"' + fixed + '"'

        out_lines.append(STRING_RE.sub(sub, line))
    if changed:
        io.open(path, "w", encoding="utf-8").write("\n".join(out_lines))
    return changed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    total = 0
    for rel in ("bh/ui/main_window.py", "bh/ui/settings_dialog.py",
                "bh/ui/widgets.py", "bh/ui/theme.py"):
        p = os.path.join(ROOT, rel)
        n = process(p)
        total += n
        print(f"  {rel:32s} {n} chaines corrigees")
    print("total:", total)
