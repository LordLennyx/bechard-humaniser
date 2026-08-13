# -*- coding: utf-8 -*-
"""Debit bout en bout selon le fournisseur, les workers et les fils ONNX.

On ne choisit pas le materiel a l'oreille : on mesure le seul chiffre qui
compte pour l'utilisateur, le temps de traitement d'un vrai document.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

DOC = os.path.join("tests", "fixtures", "ia_memoire.docx")


def run(provider_cpu: bool, workers: int, threads: int) -> float:
    env = dict(os.environ)
    env["BH_FORCE_CPU"] = "1" if provider_cpu else ""
    env["BH_THREADS"] = str(threads)
    import subprocess

    code = (
        "import sys,time,os;sys.path.insert(0,'.');"
        "from bh.core.engine import Options;from bh.pipeline import Pipeline;"
        f"p=Pipeline(Options(language='auto',clean_only=True,max_passes=2,use_embeddings=True),workers={workers});"
        "t=time.time();"
        f"r=p.humanize_file(r'{DOC}', r'"
        + os.path.join(os.environ.get("TEMP", "."), "bench_out.docx")
        + "');"
        "print(f'{time.time()-t:.2f} {r.score_before:.0f} {r.score_after:.0f} {r.units_rewritten}')"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                         text=True, env=env, cwd=os.getcwd())
    line = [l for l in out.stdout.splitlines() if l.strip()]
    if not line:
        return -1.0
    return float(line[-1].split()[0]), line[-1]


if __name__ == "__main__":
    print(f"document : {DOC}\n")
    grid = [
        ("CPU", True, 6, 3),
        ("CPU", True, 6, 1),
        ("CPU", True, 12, 1),
        ("CPU", True, 4, 3),
        ("GPU", False, 6, 3),
        ("GPU", False, 12, 1),
    ]
    best = None
    for label, cpu, w, t in grid:
        res = run(cpu, w, t)
        if isinstance(res, tuple):
            secs, raw = res
            print(f"{label}  workers={w:2d} fils={t}  ->  {secs:6.2f} s   ({raw})")
            if best is None or secs < best[0]:
                best = (secs, label, w, t)
        else:
            print(f"{label}  workers={w:2d} fils={t}  ->  ECHEC")
    if best:
        print(f"\nmeilleur : {best[1]} workers={best[2]} fils={best[3]} en {best[0]:.2f} s")
