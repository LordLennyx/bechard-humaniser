# -*- coding: utf-8 -*-
"""Recupere les deux modeles ONNX que l'application utilise.

Ils ne sont pas versionnes dans le depot : 565 Mo a eux deux, dont un fichier
de 476 Mo, ce qui n'a rien a faire dans un historique Git.

  * GPT-2 (fp32)          - signal de perplexite, la meme famille de mesures
                            que celle sur laquelle reposent les detecteurs ;
  * all-MiniLM-L6-v2      - garde-fou semantique : une modification qui
                            s'eloigne trop du sens d'origine est rejetee.

Le format fp32 est un choix, pas un oubli.  Les versions quantifiees en int8
rendent le score dependant de la composition du lot : sur un meme texte, la
valeur changeait selon les phrases qui l'accompagnaient dans le batch, au point
d'inverser le classement de deux documents.
"""

from __future__ import annotations

import os
import sys
import urllib.request

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(RACINE, "bh", "models")

BASE = "https://huggingface.co"

FICHIERS = [
    # (dossier local, chemin distant, taille approximative en Mo)
    ("gpt2", "Xenova/gpt2/resolve/main/onnx/decoder_model.onnx", 476,
     "model.onnx"),
    ("gpt2", "Xenova/gpt2/resolve/main/tokenizer.json", 2,
     "tokenizer.json"),
    ("minilm", "Xenova/all-MiniLM-L6-v2/resolve/main/onnx/model.onnx", 86,
     "model.onnx"),
    ("minilm", "Xenova/all-MiniLM-L6-v2/resolve/main/tokenizer.json", 1,
     "tokenizer.json"),
    ("minilm", "Xenova/all-MiniLM-L6-v2/resolve/main/config.json", 1,
     "config.json"),
]


def _progression(bloc: int, taille_bloc: int, total: int) -> None:
    if total <= 0:
        return
    fait = min(bloc * taille_bloc, total)
    part = fait / total
    barre = "#" * int(part * 40)
    sys.stdout.write(f"\r    [{barre:<40}] {part * 100:5.1f} %")
    sys.stdout.flush()


def telecharger() -> int:
    manquants = 0
    for dossier, chemin, taille_mo, nom in FICHIERS:
        cible_dir = os.path.join(DEST, dossier)
        os.makedirs(cible_dir, exist_ok=True)
        cible = os.path.join(cible_dir, nom)

        if os.path.exists(cible) and os.path.getsize(cible) > 1000:
            print(f"  deja present : {dossier}/{nom}")
            continue

        url = f"{BASE}/{chemin}"
        print(f"  {dossier}/{nom}  (~{taille_mo} Mo)")
        provisoire = cible + ".partiel"
        try:
            urllib.request.urlretrieve(url, provisoire, _progression)
            os.replace(provisoire, cible)
            print()
        except Exception as exc:
            manquants += 1
            print(f"\n    echec : {type(exc).__name__} - {exc}")
            if os.path.exists(provisoire):
                os.remove(provisoire)
    return manquants


def verifier() -> bool:
    sys.path.insert(0, RACINE)
    try:
        from bh.core import lm
    except Exception as exc:
        print(f"import impossible : {exc}")
        return False
    etat = lm.status()
    print(f"\ngpt2   : {'OK' if etat['gpt2'] else 'ABSENT'}")
    print(f"minilm : {'OK' if etat['minilm'] else 'ABSENT'}")
    if etat["gpt2"] and etat["minilm"]:
        valeur = lm.scorer().mean_nll("The quick brown fox jumps over the "
                                      "lazy dog every single morning.")
        print(f"controle : perplexite calculee, mean_nll = {valeur:.3f}")
        return True
    return False


if __name__ == "__main__":
    print(f"Destination : {DEST}\n")
    rates = telecharger()
    ok = verifier()
    if rates or not ok:
        print("\nLes modeles ne sont pas complets. Sans eux l'application "
              "fonctionne en mode degrade : le garde-fou semantique et le "
              "signal de perplexite sont inactifs.")
        raise SystemExit(1)
    print("\nModeles en place.")
