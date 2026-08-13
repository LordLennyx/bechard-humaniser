# -*- coding: utf-8 -*-
"""Chargement froid et debit chaud, separement.

Le premier benchmark melangeait les deux et mesurait surtout le temps de
chargement des modeles.  Ici on distingue :

  * cold  : ouvrir les sessions ONNX (paye une fois au lancement) ;
  * warm  : humaniser un document reel, modeles deja charges (paye a chaque
            document, c'est ce que l'utilisateur ressent).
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
from bh.core import lm, hardware
from bh.core.engine import Options
from bh.pipeline import Pipeline

t = time.time()
s = lm.scorer(); s.mean_nll("chauffe le graphe")
e = lm.embedder(); e.similarity("a", "b")
cold = time.time() - t

opt = Options(language="auto", clean_only=True, max_passes=2, use_embeddings=True)
p = Pipeline(opt, workers={workers})
times = []
for i in range(2):
    t = time.time()
    r = p.humanize_file(r"{doc}", os.path.join(os.environ.get("TEMP","."), "bh_bench_%d.pdf" % i))
    times.append(time.time() - t)
warm = min(times)
print("RESULT %.2f %.2f %.0f %.0f %d %s" % (cold, warm, r.score_before, r.score_after,
                                            r.units_rewritten, s._sess.get_providers()[0]))
'''


def run(force_cpu: bool, workers: int, threads: int):
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["BH_THREADS"] = str(threads)
    if force_cpu:
        env["BH_FORCE_CPU"] = "1"
    else:
        env.pop("BH_FORCE_CPU", None)
    root = os.getcwd()
    code = CHILD.format(root=root, doc=os.path.abspath(DOC), workers=workers)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                         env=env, cwd=root)
    text = out.stdout.decode("utf-8", "replace")
    for line in text.splitlines():
        if line.startswith("RESULT"):
            f = line.split()
            return float(f[1]), float(f[2]), f[6], line
    return None, None, None, out.stderr.decode("utf-8", "replace")[-400:]


if __name__ == "__main__":
    print(f"document : {DOC}  ({os.path.getsize(DOC)/1e6:.1f} Mo)\n")
    grid = [(True, 6, 3), (True, 12, 1), (True, 6, 2),
            (False, 6, 3), (False, 12, 1), (False, 4, 2)]
    best = None
    for cpu, w, t in grid:
        cold, warm, prov, raw = run(cpu, w, t)
        label = "CPU" if cpu else "GPU"
        if warm is None:
            print(f"{label} workers={w:2d} fils={t}  ->  ECHEC : {raw}")
            continue
        print(f"{label} workers={w:2d} fils={t}  ->  chargement {cold:5.2f} s   "
              f"traitement {warm:6.2f} s   [{prov}]")
        if best is None or warm < best[0]:
            best = (warm, label, w, t, cold)
    if best:
        print(f"\nmeilleur traitement : {best[1]} workers={best[2]} fils={best[3]} "
              f"-> {best[0]:.2f} s (chargement {best[4]:.2f} s)")
