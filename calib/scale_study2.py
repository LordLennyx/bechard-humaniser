# -*- coding: utf-8 -*-
"""Recherche d'une courbe de score qui varie vraiment.

Diagnostic de ``scale_study.py`` : la penalite brute vaut exactement 0.0000
pour 19 textes humains sur 24, parce que ``_band`` renvoie 0 partout a
l'interieur de la bande humaine. Un texte pile au centre de toutes les bandes
et un texte colle aux bords rendent le meme chiffre, donc le score ne peut pas
varier : il n'a rien pour varier.

On teste ici une bande graduee - la position *dans* la bande compte, un peu -
puis on ajuste la logistique sur les nouvelles valeurs.

Aucune modification du produit : tout est simule.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from bh.core import metrics
from bh.core.engine import Humanizer, Options, detect_language

HERE = os.path.dirname(os.path.abspath(__file__))
GROUPS = [("humain EN", "human"), ("humain FR", "human_fr"),
          ("IA (synth.)", "ai"), ("IA (reelle)", "real_ai")]

INSIDE_MAX = 0.22


def band_new(value, human_low, human_high, hard_low, hard_high):
    """Bande graduee : continue et monotone, contrairement a l'actuelle."""
    if value != value:
        return 0.5
    if human_low <= value <= human_high:
        mid = (human_low + human_high) / 2.0
        half = max((human_high - human_low) / 2.0, 1e-9)
        u = min(1.0, abs(value - mid) / half)
        return INSIDE_MAX * u * u
    if value < human_low:
        span = max(human_low - hard_low, 1e-6)
        out = min(1.0, (human_low - value) / span)
    else:
        span = max(hard_high - human_high, 1e-6)
        out = min(1.0, (value - human_high) / span)
    return INSIDE_MAX + (1.0 - INSIDE_MAX) * out


def raw_with(band_fn, m):
    total_w = acc = 0.0
    for name, weight, hl, hh, cl, ch in metrics._COMPONENTS:
        val = getattr(m, name)
        if val != val:
            continue
        acc += weight * band_fn(val, hl, hh, cl, ch)
        total_w += weight
    if total_w <= 0:
        return 0.0
    raw = acc / total_w
    if m.invisible_chars:
        raw = min(1.0, raw + 0.10)
    return raw


def logistic(raw, mid, steep):
    return 100.0 / (1.0 + math.exp(-steep * (raw - mid)))


def collect():
    h = Humanizer(Options(use_embeddings=False))
    rows = []
    for label, folder in GROUPS:
        path = os.path.join(HERE, folder)
        if not os.path.isdir(path):
            continue
        for name in sorted(os.listdir(path)):
            if not name.endswith(".txt"):
                continue
            text = open(os.path.join(path, name), encoding="utf-8",
                        errors="replace").read()
            if len(metrics.words(text)) < 60:
                continue
            lang = detect_language(text[:4000])
            m = h._measure(text, lang)
            rows.append([label, name, raw_with(metrics._band, m),
                         raw_with(band_new, m)])
    return rows


def spread(scores):
    """Nombre de tranches de 10 % occupees : mesure de la dispersion."""
    return len({int(s // 10) for s in scores})


if __name__ == "__main__":
    rows = collect()
    humans = [r for r in rows if r[0].startswith("humain")]
    ais = [r for r in rows if r[0].startswith("IA")]

    print("=== penalite brute : bande actuelle -> bande graduee ===")
    for label, _ in GROUPS:
        old = sorted(r[2] for r in rows if r[0] == label)
        new = sorted(r[3] for r in rows if r[0] == label)
        if old:
            print(f"{label:13s} actuelle [{old[0]:.4f} .. {old[-1]:.4f}]"
                  f"   graduee [{new[0]:.4f} .. {new[-1]:.4f}]")

    print("\n=== recherche du couple (milieu, pente) ===")
    best = None
    for mid in [x / 1000 for x in range(60, 260, 5)]:
        for steep in [4, 6, 8, 10, 12, 15, 20, 25, 30, 40]:
            hs = [logistic(r[3], mid, steep) for r in humans]
            as_ = [logistic(r[3], mid, steep) for r in ais]
            # Contraintes : aucun texte humain au-dessus de 35 %, aucune IA
            # synthetique en dessous de 80 %, et le tout doit s'etaler.
            synth = [logistic(r[3], mid, steep) for r in rows
                     if r[0] == "IA (synth.)"]
            if max(hs) > 35 or min(synth) < 80:
                continue
            score = spread(hs + as_) * 100 - (max(hs) - min(hs))
            if best is None or score > best[0]:
                best = (score, mid, steep, hs, as_)
    if not best:
        print("aucun couple ne satisfait les contraintes")
        sys.exit(1)

    _, mid, steep, hs, as_ = best
    print(f"retenu : milieu={mid:.3f}  pente={steep}")
    print(f"  humains : {min(hs):.1f}% .. {max(hs):.1f}%")
    print(f"  IA      : {min(as_):.1f}% .. {max(as_):.1f}%")

    print("\n=== detail par texte ===")
    print(f"{'groupe':13s} {'fichier':28s} {'avant':>7s} {'apres':>7s}")
    print("-" * 60)
    for label, name, old_raw, new_raw in rows:
        old = logistic(old_raw, 0.030, 120.0)
        new = logistic(new_raw, mid, steep)
        print(f"{label:13s} {name[:28]:28s} {old:6.1f}% {new:6.1f}%")

    print("\n=== repartition ===")
    for title, fn in (("avant", lambda r: logistic(r[2], 0.030, 120.0)),
                      ("apres", lambda r: logistic(r[3], mid, steep))):
        buckets = {}
        for r in rows:
            b = int(min(99.9, fn(r)) // 10) * 10
            buckets[b] = buckets.get(b, 0) + 1
        print(f"  -- {title} : {len(buckets)} tranches occupees")
        for b in sorted(buckets):
            print(f"     {b:3d}-{b+9:3d}% : {'#' * buckets[b]}")
