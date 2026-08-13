# -*- coding: utf-8 -*-
"""Recalibre la courbe qui transforme la penalite brute en pourcentage.

La penalite brute (somme ponderee des ecarts aux bandes humaines) separe
correctement les deux classes, mais la courbe logistique d'origine, reglee sur
l'anglais, ecrasait tout : un texte ChatGPT francais ressortait a 18 % et un
texte humain a 3 %.  On ajuste le point milieu et la pente sur l'ensemble du
corpus pour que l'echelle redevienne lisible.
"""
from __future__ import annotations

import io
import math
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from bh.core import metrics

HERE = os.path.dirname(os.path.abspath(__file__))

GROUPS = [
    ("IA", "real_ai", None),
    ("HUM", "human", None),
    ("HUM", "human_fr", None),
]


def raw_penalty(m: metrics.Metrics) -> float:
    """Penalite 0..1 avant la mise a l'echelle."""
    acc = total = 0.0
    for name, weight, hl, hh, cl, ch in metrics._COMPONENTS:
        val = getattr(m, name)
        if val != val:
            continue
        acc += weight * metrics._band(val, hl, hh, cl, ch)
        total += weight
    return acc / total if total else 0.5


def collect():
    out = []
    for label, folder, _ in GROUPS:
        d = os.path.join(HERE, folder)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if not f.endswith(".txt"):
                continue
            t = io.open(os.path.join(d, f), encoding="utf-8").read()
            lang = "fr" if ("_fr" in folder or f.startswith("fr_")) else "en"
            m = metrics.compute(t, lang)
            if m.n_words < 60:
                continue
            out.append((label, f, raw_penalty(m)))
    return out


def main() -> int:
    rows = collect()
    ai = [p for l, _f, p in rows if l == "IA"]
    hu = [p for l, _f, p in rows if l == "HUM"]
    print(f"{len(ai)} textes IA, {len(hu)} textes humains\n")
    for label, f, p in sorted(rows, key=lambda r: -r[2]):
        print(f"  {label:4s} {f[:30]:30s} penalite brute {p:.3f}")

    print(f"\nIA     : min {min(ai):.3f}  moy {statistics.fmean(ai):.3f}  max {max(ai):.3f}")
    print(f"HUMAIN : min {min(hu):.3f}  moy {statistics.fmean(hu):.3f}  max {max(hu):.3f}")

    # Point milieu entre les deux nuages, pente reglee pour que la frontiere
    # soit franche sans saturer.
    mid = (statistics.fmean(ai) + statistics.fmean(hu)) / 2
    spread = max(statistics.fmean(ai) - statistics.fmean(hu), 0.02)
    k = 9.0 / spread

    print(f"\nproposition : midpoint = {mid:.3f}   steepness = {k:.1f}")
    print("\nce que donnerait la nouvelle echelle :")
    for label, f, p in sorted(rows, key=lambda r: -r[2]):
        s = 100.0 / (1.0 + math.exp(-k * (p - mid)))
        print(f"  {label:4s} {f[:30]:30s} {s:5.1f} %")

    ai_s = [100.0 / (1.0 + math.exp(-k * (p - mid))) for p in ai]
    hu_s = [100.0 / (1.0 + math.exp(-k * (p - mid))) for p in hu]
    print(f"\nIA     : {min(ai_s):.0f} - {max(ai_s):.0f} %")
    print(f"HUMAIN : {min(hu_s):.0f} - {max(hu_s):.0f} %")
    print(f"ecart  : {min(ai_s) - max(hu_s):+.0f} points")
    return 0


if __name__ == "__main__":
    sys.exit(main())
