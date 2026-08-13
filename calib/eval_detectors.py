# -*- coding: utf-8 -*-
"""Evalue des detecteurs publics sur des textes dont on connait la reponse.

Verite terrain :
  - fr_jeuvideo    : ChatGPT, GPTZero le donne a 79 %  -> doit sortir HAUT
  - fr_source      : redige par une IA                 -> doit sortir HAUT
  - photosynthesis : redige par une IA (anglais)       -> doit sortir HAUT
  - gb_sherlock    : Conan Doyle, 1892                 -> doit sortir BAS
  - wiki_*         : Wikipedia, humain                 -> doit sortir BAS
"""
from __future__ import annotations

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))

SAMPLES = [
    ("IA fr  jeuvideo", "real_ai/fr_jeuvideo.txt", True),
    ("IA fr  source", "real_ai/fr_source.txt", True),
    ("IA en  photosynth", "real_ai/photosynthesis.txt", True),
    ("IA en  remote", "real_ai/remote_teams.txt", True),
    ("HUM en sherlock", "human/gb_sherlock.txt", False),
    ("HUM en dorian", "human/gb_dorian.txt", False),
    ("HUM en wiki_coffee", "human/wiki_Coffee.txt", False),
    ("HUM en wiki_chess", "human/wiki_Chess.txt", False),
]

MODELS = [
    "PirateXX/AI-Content-Detector",
    "vraj33/ai-text-detector-deberta",
    "bibbbu/multilingual-ai-human-detector_xlm-roberta-base",
    "yongchao/ai_text_detector",
]


def load_texts():
    out = []
    for label, rel, is_ai in SAMPLES:
        p = os.path.join(HERE, rel)
        if not os.path.exists(p):
            continue
        t = io.open(p, encoding="utf-8").read()
        out.append((label, " ".join(t.split()[:320]), is_ai))
    return out


def ai_prob(model, tok, text, device="cpu"):
    import torch

    enc = tok(text, return_tensors="pt", truncation=True, max_length=512)
    with torch.no_grad():
        logits = model(**enc).logits[0]
    probs = torch.softmax(logits, dim=-1).tolist()
    labels = {i: model.config.id2label.get(i, str(i)).lower()
              for i in range(len(probs))}
    for i, name in labels.items():
        if any(k in name for k in ("ai", "fake", "machine", "generated",
                                   "chatgpt", "label_1")):
            if "human" not in name:
                return probs[i], labels
    return probs[-1], labels


def main() -> int:
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    texts = load_texts()
    print(f"{len(texts)} textes\n")

    for repo in MODELS:
        print(f"=== {repo}")
        try:
            tok = AutoTokenizer.from_pretrained(repo)
            model = AutoModelForSequenceClassification.from_pretrained(repo)
            model.eval()
        except Exception as exc:
            print(f"    indisponible : {type(exc).__name__}: {str(exc)[:110]}\n")
            continue

        rows = []
        for label, text, is_ai in texts:
            try:
                p, labels = ai_prob(model, tok, text)
            except Exception as exc:
                print(f"    {label:20s} erreur {type(exc).__name__}")
                continue
            rows.append((label, p, is_ai))
            print(f"    {label:20s} {p * 100:5.1f} %  {'(IA)' if is_ai else '(humain)'}")

        ai = [p for _l, p, a in rows if a]
        hu = [p for _l, p, a in rows if not a]
        if ai and hu:
            gap = min(ai) - max(hu)
            print(f"    -> IA min {min(ai)*100:.0f} %   humain max {max(hu)*100:.0f} %"
                  f"   ecart {gap*100:+.0f} pts"
                  f"   {'SEPARE' if gap > 0 else 'NE SEPARE PAS'}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
