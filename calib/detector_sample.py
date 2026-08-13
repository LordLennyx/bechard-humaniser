# -*- coding: utf-8 -*-
"""Produce an original/humanised pair for testing against live AI detectors."""
from __future__ import annotations

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from bh.core.engine import Humanizer, Options

AI = """Remote work has fundamentally transformed the modern employment landscape, \
reshaping how organizations approach talent acquisition and team collaboration. \
In today's rapidly evolving business environment, it is important to note that \
companies embracing flexible arrangements are increasingly gaining a competitive \
advantage in attracting skilled professionals.

Moreover, the transition to distributed teams has necessitated a comprehensive \
reevaluation of traditional management practices. Furthermore, organizations must \
leverage robust digital infrastructure to facilitate seamless communication across \
geographically dispersed workforces. It is worth noting that this shift requires \
significant investment in both technology and training.

However, remote work is not without its challenges. Studies indicate that 43% of \
remote employees report feelings of isolation, while managers frequently struggle \
to maintain team cohesion. Additionally, the blurring of boundaries between \
professional and personal life has raised concerns about employee burnout and \
long-term wellbeing.

To navigate these complexities effectively, forward-thinking organizations are \
adopting hybrid models that balance flexibility with meaningful in-person \
collaboration. By fostering a culture of trust and establishing clear \
communication protocols, companies can unlock the full potential of distributed \
teams. Ultimately, those that embrace a holistic approach to workplace \
transformation will be best positioned to thrive in an increasingly competitive \
talent market."""


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.join(here, "detector")
    os.makedirs(out_dir, exist_ok=True)

    opt = Options(strength=0.85, max_passes=5, target_score=8.0, seed=3)
    out, rep = Humanizer(opt).humanize(AI)

    io.open(os.path.join(out_dir, "original.txt"), "w", encoding="utf-8").write(AI)
    io.open(os.path.join(out_dir, "humanised.txt"), "w", encoding="utf-8").write(out)

    print(f"BH score: {rep.original_score:.1f} ({rep.label_before}) -> "
          f"{rep.final_score:.1f} ({rep.label_after})   passes={rep.passes}")
    print(f"words: {rep.metrics_before.n_words} -> {rep.metrics_after.n_words}")
    print("\n=== HUMANISED ===\n")
    print(out)


if __name__ == "__main__":
    main()
