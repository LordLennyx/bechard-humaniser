# -*- coding: utf-8 -*-
"""Donne aux adjectifs du lexique francais leurs deux formes "masc|fem".

Sans cela le moteur produisait "une reponse resistant" : l'adjectif ne
s'accordait pas avec le nom qu'il qualifie.
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "bh", "lexicon", "fr.py")

# adjectif masculin -> "masculin|feminin"
PAIRS = {
    "important": "important|importante",
    "décisif": "décisif|décisive",
    "central": "central|centrale",
    "nécessaire": "nécessaire|nécessaire",
    "indispensable": "indispensable|indispensable",
    "capital": "capital|capitale",
    "obligatoire": "obligatoire|obligatoire",
    "gros": "gros|grosse",
    "net": "net|nette",
    "notable": "notable|notable",
    "réel": "réel|réelle",
    "énorme": "énorme|énorme",
    "solide": "solide|solide",
    "résistant": "résistant|résistante",
    "fiable": "fiable|fiable",
    "nouveau": "nouveau|nouvelle",
    "inédit": "inédit|inédite",
    "original": "original|originale",
    "radical": "radical|radicale",
    "efficace": "efficace|efficace",
    "rapide": "rapide|rapide",
    "idéal": "idéal|idéale",
    "utile": "utile|utile",
    "juste": "juste|juste",
    "adapté": "adapté|adaptée",
    "entier": "entier|entière",
    "détaillé": "détaillé|détaillée",
    "exhaustif": "exhaustif|exhaustive",
    "complet": "complet|complète",
    "fourni": "fourni|fournie",
    "dense": "dense|dense",
    "varié": "varié|variée",
    "différent": "différent|différente",
    "mélangé": "mélangé|mélangée",
    "divers": "divers|diverse",
    "vif": "vif|vive",
    "actif": "actif|active",
    "mouvant": "mouvant|mouvante",
    "clé": "clé|clé",
    "réfléchi": "réfléchi|réfléchie",
    "équilibré": "équilibré|équilibrée",
    "cohérent": "cohérent|cohérente",
    "fort": "fort|forte",
    "sérieux": "sérieux|sérieuse",
    "marqué": "marqué|marquée",
    "frappant": "frappant|frappante",
    "impressionnant": "impressionnant|impressionnante",
    "performant": "performant|performante",
    "durable": "durable|durable",
    "long": "long|longue",
}

# Cles du lexique qui sont des adjectifs (leurs valeurs doivent etre accordees).
ADJ_KEYS = {
    "crucial", "cruciale", "essentiel", "essentielle", "primordial",
    "fondamental", "incontournable", "majeur", "significatif", "considerable",
    "robuste", "innovant", "novateur", "revolutionnaire", "performant",
    "optimal", "pertinent", "complet", "exhaustif", "riche", "varié",
    "dynamique", "strategique", "harmonieux", "durable", "efficace",
    "profond", "remarquable",
}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    src = io.open(PATH, encoding="utf-8").read()
    out_lines = []
    changed = 0
    for line in src.split("\n"):
        m = re.match(r'^(\s*)"([^"]+)":\s*\[([^\]]*)\],\s*$', line)
        if not m or m.group(2) not in ADJ_KEYS:
            out_lines.append(line)
            continue
        indent, key, body = m.groups()
        values = re.findall(r'"([^"]*)"', body)
        new_values = [PAIRS.get(v, v) for v in values]
        if new_values != values:
            changed += 1
        joined = ", ".join(f'"{v}"' for v in new_values)
        out_lines.append(f'{indent}"{key}": [{joined}],')
    io.open(PATH, "w", encoding="utf-8").write("\n".join(out_lines))
    print(f"adjectifs accordes : {changed} entrees")
    return 0


if __name__ == "__main__":
    sys.exit(main())
