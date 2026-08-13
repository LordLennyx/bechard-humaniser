# -*- coding: utf-8 -*-
"""Reevalue les detecteurs en affichant les etiquettes reelles.

La premiere version devinait quelle colonne etait « IA » a partir du nom de la
classe, et se trompait : plusieurs modeles sortaient 100 % sur tout.  Ici on
affiche les deux probabilites et on choisit la colonne qui separe le mieux,
puis on verifie que cette separation va dans le bon sens.
"""
from __future__ import annotations

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))

SAMPLES = [
    ("IA  fr jeuvideo", "real_ai/fr_jeuvideo.txt", True),
    ("IA  fr source", "real_ai/fr_source.txt", True),
    ("IA  en photosynth", "real_ai/photosynthesis.txt", True),
    ("IA  en remote", "real_ai/remote_teams.txt", True),
    ("IA  en inflation", "real_ai/inflation.txt", True),
    ("HUM en sherlock", "human/gb_sherlock.txt", False),
    ("HUM en dorian", "human/gb_dorian.txt", False),
    ("HUM en wiki_coffee", "human/wiki_Coffee.txt", False),
    ("HUM en wiki_chess", "human/wiki_Chess.txt", False),
    ("HUM en wiki_jazz", "human/wiki_Jazz.txt", False),
]

MODELS = [
    "PirateXX/AI-Content-Detector",
    "bibbbu/multilingual-ai-human-detector_xlm-roberta-base",
    "Hello-SimpleAI/chatgpt-detector-roberta",
    "openai-community/roberta-base-openai-detector",
]


def load():
    out = []
    for label, rel, is_ai in SAMPLES:
        p = os.path.join(HERE, rel)
        if os.path.exists(p):
            t = io.open(p, encoding="utf-8").read()
            out.append((label, " ".join(t.split()[:320]), is_ai))
    return out


def auc(pos, neg) -> float:
    if not pos or not neg:
        return float("nan")
    wins = sum((1.0 if a > b else 0.5 if a == b else 0.0)
               for a in pos for b in neg)
    return wins / (len(pos) * len(neg))


def main() -> int:
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    texts = load()
    best = None
    for repo in MODELS:
        print(f"=== {repo}")
        try:
            tok = AutoTokenizer.from_pretrained(repo)
            model = AutoModelForSequenceClassification.from_pretrained(repo)
            model.eval()
        except Exception as exc:
            print(f"    indisponible : {type(exc).__name__}: {str(exc)[:100]}\n")
            continue

        print(f"    etiquettes : {model.config.id2label}")
        rows = []
        for label, text, is_ai in texts:
            enc = tok(text, return_tensors="pt", truncation=True, max_length=512)
            with torch.no_grad():
                probs = torch.softmax(model(**enc).logits[0], dim=-1).tolist()
            rows.append((label, probs, is_ai))
            shown = "  ".join(f"{model.config.id2label.get(i, i)}={p*100:5.1f}"
                              for i, p in enumerate(probs))
            print(f"    {label:20s} {shown}")

        # On teste chaque colonne comme candidate « score IA ».
        n_cls = len(rows[0][1])
        for col in range(n_cls):
            pos = [p[col] for _l, p, a in rows if a]
            neg = [p[col] for _l, p, a in rows if not a]
            a = auc(pos, neg)
            name = model.config.id2label.get(col, col)
            verdict = ("utilisable" if a >= 0.9 else
                       "inverse (utilisable en 1-p)" if a <= 0.1 else "inutile")
            print(f"    colonne {col} ({name}) : AUC {a:.2f}  {verdict}")
            if a >= 0.9 and (best is None or a > best[1]):
                best = (repo, a, col, False)
            if a <= 0.1 and (best is None or (1 - a) > best[1]):
                best = (repo, 1 - a, col, True)
        print()

    print("MEILLEUR :", best if best else "aucun detecteur ne separe")
    return 0


if __name__ == "__main__":
    sys.exit(main())
