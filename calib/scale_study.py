# -*- coding: utf-8 -*-
"""Etude de la courbe de score : pourquoi elle ne donne que 100 % et 3 %.

Le score final est une logistique appliquee a une penalite brute. On mesure
cette penalite brute sur tout le corpus, puis on compare la courbe actuelle a
une courbe candidate.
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


def raw_penalty(m: metrics.Metrics) -> float:
    """Reproduit le calcul interne, avant mise a l'echelle."""
    total_w = acc = 0.0
    for name, weight, hl, hh, cl, ch in metrics._COMPONENTS:
        val = getattr(m, name)
        if val != val:
            continue
        acc += weight * metrics._band(val, hl, hh, cl, ch)
        total_w += weight
    if total_w <= 0:
        return 0.0
    raw = acc / total_w
    if m.invisible_chars:
        raw = min(1.0, raw + 0.10)
    return raw


def current_curve(raw: float) -> float:
    return 100.0 / (1.0 + math.exp(-120.0 * (raw - 0.030)))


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
            rows.append((label, name, raw_penalty(m), len(metrics.words(text))))
    return rows


if __name__ == "__main__":
    rows = collect()
    print(f"{'groupe':13s} {'fichier':28s} {'mots':>6s} {'brut':>8s} {'actuel':>8s}")
    print("-" * 70)
    for label, name, raw, n in rows:
        print(f"{label:13s} {name[:28]:28s} {n:6d} {raw:8.4f} "
              f"{current_curve(raw):7.1f}%")

    print("\n=== dispersion de la penalite brute ===")
    for label, _ in GROUPS:
        vals = sorted(r[2] for r in rows if r[0] == label)
        if vals:
            print(f"{label:13s} n={len(vals):2d}  min={vals[0]:.4f}  "
                  f"med={vals[len(vals)//2]:.4f}  max={vals[-1]:.4f}")

    print("\n=== ou tombent les scores actuels ===")
    buckets = {}
    for _, _, raw, _ in rows:
        b = int(current_curve(raw) // 10) * 10
        buckets[b] = buckets.get(b, 0) + 1
    for b in sorted(buckets):
        print(f"  {b:3d}-{b+9:3d}% : {'#' * buckets[b]} ({buckets[b]})")
