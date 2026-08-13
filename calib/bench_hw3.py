# -*- coding: utf-8 -*-
"""Reglage workers x fils ONNX sur CPU, resultat verifie.

Les deux premieres versions de ce banc ont menti :

  * la premiere mesurait surtout le chargement des modeles ;
  * la seconde comptait comme "rapide" des executions GPU qui avaient echoue,
    parce qu'elle ne verifiait pas ``result.ok``.

Ici toute execution qui n'a pas reellement humanise le document est rejetee.
"""

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

DOC = os.path.join("tests", "fixtures", "ia_memoire.pdf")

CHILD = r'''
import sys, time, os
sys.path.insert(0, r"{root}")
os.chdir(r"{root}")
from bh.core import lm
from bh.core.engine import Options
from bh.pipeline import Pipeline

t = time.time()
lm.scorer().mean_nll("chauffe le graphe")
lm.embedder().similarity("a", "b")
cold = time.time() - t

opt = Options(language="auto", clean_only=True, max_passes=2, use_embeddings=True)
p = Pipeline(opt, workers={workers})
best = None
for i in range(2):
    t = time.time()
    r = p.humanize_file(r"{doc}", os.path.join(os.environ.get("TEMP","."), "bh_b%d.pdf" % i))
    el = time.time() - t
    if not r.ok or r.units_rewritten == 0:
        print("FAIL %s | rewritten=%d" % (r.message, r.units_rewritten))
        raise SystemExit(1)
    best = el if best is None else min(best, el)
print("RESULT %.2f %.2f %.0f %.0f %d" % (cold, best, r.score_before, r.score_after,
                                         r.units_rewritten))
'''


def run(workers: int, threads: int):
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["BH_THREADS"] = str(threads)
    env["BH_FORCE_CPU"] = "1"
    root = os.getcwd()
    code = CHILD.format(root=root, doc=os.path.abspath(DOC), workers=workers)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                         env=env, cwd=root)
    text = out.stdout.decode("utf-8", "replace")
    for line in text.splitlines():
        if line.startswith("RESULT"):
            f = line.split()
            return dict(cold=float(f[1]), warm=float(f[2]),
                        before=float(f[3]), after=float(f[4]), units=int(f[5]))
    return dict(err=(text + out.stderr.decode("utf-8", "replace"))[-300:],
                code=out.returncode)


if __name__ == "__main__":
    print(f"document : {DOC}   (6 coeurs physiques / 12 fils)\n")
    grid = [(3, 4), (6, 2), (6, 3), (6, 4), (8, 2), (12, 1), (4, 3)]
    rows = []
    for w, t in grid:
        r = run(w, t)
        if "warm" in r:
            print(f"workers={w:2d} fils={t}  ->  {r['warm']:6.2f} s   "
                  f"chargement {r['cold']:4.2f} s   "
                  f"{r['before']:.0f}% -> {r['after']:.0f}%   "
                  f"{r['units']} blocs")
            rows.append((r["warm"], w, t))
        else:
            print(f"workers={w:2d} fils={t}  ->  ECHEC ({r.get('code')}) {r.get('err','')}")
    if rows:
        rows.sort()
        print(f"\nmeilleur : workers={rows[0][1]} fils={rows[0][2]} en {rows[0][0]:.2f} s")
        print(f"pire     : workers={rows[-1][1]} fils={rows[-1][2]} en {rows[-1][0]:.2f} s")
