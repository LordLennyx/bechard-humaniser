# -*- coding: utf-8 -*-
"""Measure feature distributions over the calibration corpus.

Prints, per feature, the human and AI ranges so the bands in
``bh.core.metrics._COMPONENTS`` can be set from data rather than guessed, plus
the separation each feature achieves on its own.
"""
from __future__ import annotations

import io
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from bh.core import metrics
from bh.core.engine import Humanizer, Options, detect_language

HERE = os.path.dirname(os.path.abspath(__file__))

FEATURES = ["burstiness", "len_entropy", "mean_nll", "nll_variance",
            "ai_density", "connector_rate", "opener_repeat", "rule_of_three",
            "emdash_rate", "hapax_ratio", "func_word_ratio", "ttr", "mattr",
            "mean_sent_len", "sd_sent_len", "comma_rate", "contraction_rate"]


WINDOW = 150  # words


def chunk(text: str, size: int = WINDOW) -> list[str]:
    """Cut a text into paragraph-aligned windows of roughly ``size`` words.

    Type-token ratio and hapax ratio fall mechanically as a text gets longer,
    so comparing 1300-word human samples against 140-word AI samples would
    "separate" the classes on length alone.  Length-matched windows remove that
    confound; whatever separation survives is real.
    """
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    out, buf, n = [], [], 0
    for p in paras:
        buf.append(p)
        n += len(p.split())
        if n >= size:
            out.append("\n\n".join(buf))
            buf, n = [], 0
    if n >= size * 0.6 and buf:
        out.append("\n\n".join(buf))
    return out


def load(folder: str) -> list[tuple[str, str]]:
    d = os.path.join(HERE, folder)
    out = []
    for f in sorted(os.listdir(d)):
        if not f.endswith(".txt"):
            continue
        text = io.open(os.path.join(d, f), encoding="utf-8").read()
        for i, piece in enumerate(chunk(text)):
            out.append((f"{f}#{i}", piece))
    return out


def measure(samples):
    h = Humanizer(Options(use_embeddings=False))
    rows = []
    for name, text in samples:
        lang = detect_language(text)
        m = h._measure(text, lang)
        rows.append((name, m, metrics.ai_score(m)))
    return rows


def stats(vals):
    vals = [v for v in vals if v == v]
    if not vals:
        return (float("nan"),) * 4
    vals.sort()
    n = len(vals)
    return (vals[0], vals[n // 10], statistics.fmean(vals), vals[-1])


def auc(human, ai):
    """P(random AI sample scores higher than a random human sample).

    0.5 = the feature is noise, 1.0 = AI always higher, 0.0 = AI always lower
    (equally useful, just inverted).  Range-overlap was too pessimistic: one
    outlier window widened the human range and hid real separation.
    """
    h = [v for v in human if v == v]
    a = [v for v in ai if v == v]
    if not h or not a:
        return float("nan")
    wins = 0.0
    for x in a:
        for y in h:
            wins += 1.0 if x > y else (0.5 if x == y else 0.0)
    return wins / (len(a) * len(h))


def best_threshold(human, ai):
    """Threshold maximising balanced accuracy, and that accuracy."""
    h = [v for v in human if v == v]
    a = [v for v in ai if v == v]
    if not h or not a:
        return float("nan"), float("nan")
    cands = sorted(set(h + a))
    best, best_acc = float("nan"), 0.0
    for t in cands:
        hi = (sum(1 for x in a if x > t) / len(a) + sum(1 for y in h if y <= t) / len(h)) / 2
        lo = (sum(1 for x in a if x <= t) / len(a) + sum(1 for y in h if y > t) / len(h)) / 2
        acc = max(hi, lo)
        if acc > best_acc:
            best, best_acc = t, acc
    return best, best_acc


def main():
    human = measure(load("human"))
    ai = measure(load("ai"))
    print(f"human samples: {len(human)}   ai samples: {len(ai)}\n")

    print(f"{'feature':18s} {'HUMAN mean [min..max]':>26s} {'AI mean [min..max]':>26s}"
          f"  {'AUC':>5s} {'thr':>8s} {'acc':>5s}")
    print("-" * 100)
    rows = []
    for f in FEATURES:
        hv = [getattr(m, f) for _n, m, _s in human]
        av = [getattr(m, f) for _n, m, _s in ai]
        hs, as_ = stats(hv), stats(av)
        a = auc(hv, av)
        thr, acc = best_threshold(hv, av)
        rows.append((abs(a - 0.5), f, a, thr, acc))
        print(f"{f:18s} {hs[2]:8.3f} [{hs[0]:7.3f}..{hs[3]:7.3f}] "
              f"{as_[2]:8.3f} [{as_[0]:7.3f}..{as_[3]:7.3f}]"
              f"  {a:5.2f} {thr:8.3f} {acc:5.2f}")

    print("\nfeatures ranked by discriminative power (|AUC-0.5|):")
    for power, f, a, thr, acc in sorted(rows, reverse=True):
        verdict = "AI higher" if a > 0.5 else "AI lower "
        print(f"  {power:.3f}  {f:18s} AUC={a:.2f}  {verdict}  thr={thr:8.3f} acc={acc:.2f}")

    print("\ncurrent ai_score:")
    hsc = sorted(s for _n, _m, s in human)
    asc = sorted(s for _n, _m, s in ai)
    print(f"  human: min={hsc[0]:.1f} mean={statistics.fmean(hsc):.1f} max={hsc[-1]:.1f}")
    print(f"  ai   : min={asc[0]:.1f} mean={statistics.fmean(asc):.1f} max={asc[-1]:.1f}")
    print(f"  separation gap: {asc[0] - hsc[-1]:+.1f}  (positive = clean split)")
    print("\nper-sample scores:")
    for name, _m, s in sorted(human, key=lambda r: -r[2]):
        print(f"  HUMAN {s:6.1f}  {name}")
    for name, _m, s in sorted(ai, key=lambda r: -r[2]):
        print(f"  AI    {s:6.1f}  {name}")


if __name__ == "__main__":
    main()
