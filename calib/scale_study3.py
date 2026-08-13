# -*- coding: utf-8 -*-
"""Reglage final : etaler les scores sans perdre la detection.

La premiere tentative (``scale_study2.py``) etalait bien mais faisait retomber
trois textes reellement generes de ~90 % a ~50 % : la bande graduee ajoutait un
socle constant a tous les textes, ce qui diluait le signal utile.

On cherche donc sur trois parametres a la fois - l'amplitude du degrade dans la
bande, le milieu et la pente - sous des contraintes explicites :

  * aucun texte humain au-dessus de 30 % (pas de faux positif) ;
  * toute IA de synthese au-dessus de 85 % ;
  * les textes reellement generes qui etaient deja bien detectes le restent ;

et parmi les reglages qui tiennent ces contraintes, on prend le plus etale.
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

# Textes reellement generes que la version actuelle detecte bien : ils ne
# doivent pas se degrader.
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


def collect():
    h = Humanizer(Options(use_embeddings=False))
    out = []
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
            m = h._measure(text, detect_language(text[:4000]))
            out.append((label, name, m))
    return out


if __name__ == "__main__":
    data = collect()
    best = None
    tested = kept = 0

    for inside in [0.02, 0.04, 0.06, 0.08, 0.10, 0.13, 0.16, 0.20]:
        band = make_band(inside)
        raws = [(lab, nom, raw_with(band, m)) for lab, nom, m in data]
        for mid in [x / 1000 for x in range(20, 300, 5)]:
            for steep in [8, 10, 12, 15, 18, 22, 26, 30, 36, 45, 60]:
                tested += 1
                hum, synth, reel = [], [], []
                for lab, nom, raw in raws:
                    s = logistic(raw, mid, steep)
                    if lab.startswith("humain"):
                        hum.append(s)
                    elif lab == "IA (synth.)":
                        synth.append(s)
                    else:
                        reel.append((nom, s))
                if max(hum) > 30 or min(synth) < 85:
                    continue
                if any(s < 70 for nom, s in reel if nom in DEJA_DETECTES):
                    continue
                kept += 1
                allsc = hum + synth + [s for _, s in reel]
                etalement = len({int(min(99.9, s) // 10) for s in allsc})
                marge = min(synth) - max(hum)
                note = etalement * 1000 + marge
                if best is None or note > best[0]:
                    best = (note, inside, mid, steep, raws)

    print(f"{tested} reglages testes, {kept} respectent les contraintes")
    if not best:
        print("aucun reglage ne tient : les contraintes sont incompatibles")
        sys.exit(1)

    _, inside, mid, steep, raws = best
    print(f"\nretenu : degrade={inside}  milieu={mid:.3f}  pente={steep}\n")

    print(f"{'groupe':13s} {'fichier':28s} {'avant':>7s} {'apres':>7s}")
    print("-" * 60)
    old_band = metrics._band
    for (lab, nom, m), (_, _, raw) in zip(data, raws):
        old = logistic(raw_with(old_band, m), 0.030, 120.0)
        new = logistic(raw, mid, steep)
        flag = "  <-- protege" if nom in DEJA_DETECTES else ""
        print(f"{lab:13s} {nom[:28]:28s} {old:6.1f}% {new:6.1f}%{flag}")

    hum = [logistic(r, mid, steep) for (lab, _, _), (_, _, r)
           in zip(data, raws) if lab.startswith("humain")]
    ia = [logistic(r, mid, steep) for (lab, _, _), (_, _, r)
          in zip(data, raws) if lab.startswith("IA")]
    print(f"\nhumains : {min(hum):.1f}% .. {max(hum):.1f}%")
    print(f"IA      : {min(ia):.1f}% .. {max(ia):.1f}%")

    buckets = {}
    for (lab, _, _), (_, _, r) in zip(data, raws):
        b = int(min(99.9, logistic(r, mid, steep)) // 10) * 10
        buckets[b] = buckets.get(b, 0) + 1
    print(f"\n{len(buckets)} tranches occupees (contre 6 aujourd'hui) :")
    for b in sorted(buckets):
        print(f"  {b:3d}-{b+9:3d}% : {'#' * buckets[b]}")
