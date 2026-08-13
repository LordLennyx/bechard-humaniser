# -*- coding: utf-8 -*-
"""End-to-end benchmark: humanise every AI sample and report before/after.

Also runs the engine over the *human* corpus, which is the important safety
check: BH must leave human writing essentially alone.
"""
from __future__ import annotations

import io
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from bh.core import metrics
from bh.core.engine import Humanizer, Options
from bh.core.guards import Invariants

HERE = os.path.dirname(os.path.abspath(__file__))


def load(folder):
    d = os.path.join(HERE, folder)
    return [(f, io.open(os.path.join(d, f), encoding="utf-8").read())
            for f in sorted(os.listdir(d)) if f.endswith(".txt")]


def run(folder, strength, passes, limit=None, show=0):
    samples = load(folder)[:limit]
    opt = Options(strength=strength, max_passes=passes, seed=7, target_score=12.0)
    befores, afters, times = [], [], []
    print(f"\n=== {folder}  (strength={strength}, passes={passes}) ===")
    for i, (name, text) in enumerate(samples):
        h = Humanizer(opt)
        t0 = time.time()
        out, rep = h.humanize(text)
        dt = time.time() - t0
        times.append(dt / max(1, rep.metrics_before.n_words) * 1000)
        befores.append(rep.original_score)
        afters.append(rep.final_score)
        inv_ok = Invariants(text).check(out).ok
        flag = "" if inv_ok else "  <-- INVARIANT BREACH"
        print(f"  {name:26s} {rep.original_score:5.1f} -> {rep.final_score:5.1f} "
              f"({rep.label_after:12s}) {rep.metrics_before.n_words:5d}w "
              f"{dt:5.1f}s{flag}")
        if i < show:
            print("   " + "-" * 70)
            print("   " + out.replace("\n", "\n   ")[:1400])
            print("   " + "-" * 70)
    if befores:
        print(f"  MEAN: {statistics.fmean(befores):5.1f} -> {statistics.fmean(afters):5.1f}"
              f"   worst after: {max(afters):5.1f}"
              f"   {statistics.fmean(times):.1f} ms/word")
    return befores, afters


if __name__ == "__main__":
    strength = float(sys.argv[1]) if len(sys.argv) > 1 else 0.75
    passes = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    show = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    run("ai", strength, passes, show=show)
    run("human", strength, passes, limit=8)
