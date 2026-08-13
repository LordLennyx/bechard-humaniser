# -*- coding: utf-8 -*-
"""Reglage final, avec le groupe qui manquait : les textes nettoyes par BH.

``scale_study3.py`` etalait bien les scores mais faisait remonter le memoire
humanise de 32 % a 44,7 %.  C'est une regression, pas un progres : GPTZero rend
0 % sur cette meme sortie, donc afficher 44 % serait moins exact qu'avant.

La cause est que le corpus ne contenait aucun texte nettoye.  Les contraintes
portaient sur du Wikipedia et du Gutenberg, jamais sur ce que l'application
produit reellement - c'est-a-dire du texte d'origine IA dont on a retire les
marqueurs.  On l'ajoute ici comme quatrieme groupe contraint.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from bh.core import metrics
from bh.core.engine import Humanizer, Options, detect_language

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "nettoye")

DEJA_DETECTES = {"fr_jeuvideo.txt", "fr_source.txt", "inflation.txt",
                 "remote_teams.txt"}


def make_band(inside_max):
    def band(value, human_low, human_high, hard_low, hard_high):
        if value != value:
            return 0.5
        if human_low <= value <= human_high:
            mid = (human_low + human_high) / 2.0
            half = max((human_high - human_low) / 2.0, 1e-9)
            u = min(1.0, abs(value - mid) / half)
            return inside_max * u * u
        if value < human_low:
            span = max(human_low - hard_low, 1e-6)
            out = min(1.0, (human_low - value) / span)
        else:
            span = max(hard_high - human_high, 1e-6)
            out = min(1.0, (value - human_high) / span)
        return inside_max + (1.0 - inside_max) * out
    return band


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


def build_cleaned():
    """Nettoie le corpus IA une fois et met le resultat en cache."""
    os.makedirs(CACHE, exist_ok=True)
    h = Humanizer(Options(clean_only=True, max_passes=2, use_embeddings=True,
                          seed=7))
    for folder in ("ai", "real_ai"):
        src = os.path.join(HERE, folder)
        for name in sorted(os.listdir(src)):
            if not name.endswith(".txt"):
                continue
            target = os.path.join(CACHE, f"{folder}_{name}")
            if os.path.exists(target):
                continue
            text = open(os.path.join(src, name), encoding="utf-8",
                        errors="replace").read()
            out, _ = h.humanize(text)
            open(target, "w", encoding="utf-8").write(out)
    return CACHE


def collect():
    build_cleaned()
    h = Humanizer(Options(use_embeddings=False))
    groups = [("humain EN", "human"), ("humain FR", "human_fr"),
              ("IA (synth.)", "ai"), ("IA (reelle)", "real_ai"),
              ("nettoye BH", "nettoye")]
    out = []
    for label, folder in groups:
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
            m = h._measure(text, detect_language(text[:4000]))
            out.append((label, name, m))
    return out


if __name__ == "__main__":
    data = collect()
    n_clean = sum(1 for d in data if d[0] == "nettoye BH")
    print(f"corpus : {len(data)} textes, dont {n_clean} nettoyes par BH\n")

    best = None
    kept = 0
    for inside in [0.0, 0.005, 0.01, 0.015, 0.02, 0.03, 0.04]:
        band = make_band(inside)
        raws = [(lab, nom, raw_with(band, m)) for lab, nom, m in data]
        for mid in [x / 1000 for x in range(15, 200, 5)]:
            for steep in [15, 20, 25, 30, 40, 50, 60, 80, 100, 120]:
                hum, synth, reel, clean = [], [], [], []
                for lab, nom, raw in raws:
                    s = logistic(raw, mid, steep)
                    if lab.startswith("humain"):
                        hum.append(s)
                    elif lab == "IA (synth.)":
                        synth.append(s)
                    elif lab == "nettoye BH":
                        clean.append(s)
                    else:
                        reel.append((nom, s))
                # Contraintes.  La derniere est la nouvelle : ce que
                # l'application produit doit rester franchement bas.
                if max(hum) > 30 or min(synth) < 85:
                    continue
                if any(s < 70 for nom, s in reel if nom in DEJA_DETECTES):
                    continue
                if sorted(clean)[len(clean) // 2] > 20 or max(clean) > 40:
                    continue
                kept += 1
                allsc = hum + synth + clean + [s for _, s in reel]
                etalement = len({int(min(99.9, s) // 10) for s in allsc})
                note = etalement * 1000 + (min(synth) - max(hum))
                if best is None or note > best[0]:
                    best = (note, inside, mid, steep, raws)

    if not best:
        print("aucun reglage ne tient toutes les contraintes")
        sys.exit(1)

    _, inside, mid, steep, raws = best
    print(f"{kept} reglages valides ; retenu : degrade={inside} "
          f"milieu={mid:.3f} pente={steep}\n")

    for grp in ("humain EN", "humain FR", "nettoye BH", "IA (reelle)",
                "IA (synth.)"):
        vals = sorted(logistic(r, mid, steep) for (lab, _, _), (_, _, r)
                      in zip(data, raws) if lab == grp)
        if vals:
            med = vals[len(vals) // 2]
            print(f"{grp:13s} n={len(vals):2d}  {vals[0]:5.1f}% .. "
                  f"{vals[-1]:5.1f}%   mediane {med:5.1f}%")

    buckets = {}
    for (lab, _, _), (_, _, r) in zip(data, raws):
        b = int(min(99.9, logistic(r, mid, steep)) // 10) * 10
        buckets[b] = buckets.get(b, 0) + 1
    print(f"\n{len(buckets)} tranches de 10 % occupees :")
    for b in sorted(buckets):
        print(f"  {b:3d}-{b+9:3d}% : {'#' * buckets[b]}")
