# -*- coding: utf-8 -*-
"""Detection materielle et reglage des moteurs d'execution.

BH fait tourner deux modeles neuronaux en local et n'a aucune raison de
menager la machine : les reglages ci-dessous prennent tout ce que le
processeur offre.  Ils ne sont pas choisis a l'intuition, ils sortent du banc
d'essai ``calib/bench_hw3.py`` (memoire PDF de 1,4 Mo, 6 coeurs / 12 fils) :

    workers=12 fils=1   18,78 s        workers=6 fils=3   10,10 s
    workers= 3 fils=4   15,47 s        workers=6 fils=4    8,80 s   <-- retenu
    workers= 8 fils=2   12,59 s        workers=6 fils=5    8,62 s
    workers= 6 fils=2   11,45 s        workers=6 fils=8    9,84 s

Toutes ces executions rendent exactement le meme document (100 % -> 32 %,
9 blocs) : le reglage ne fait que gagner du temps, il ne change rien au
resultat.  Entre le pire et le meilleur il y a un facteur 2,1.

Pourquoi le GPU n'est pas utilise par defaut
--------------------------------------------
DirectML est detecte (RTX 4050) et a ete mesure.  Il perd sur les deux plans :

  * vitesse - GPT-2 small sur des phrases courtes est domine par la latence de
    lancement des noyaux : 72 ms par phrase sur GPU contre 25 ms sur CPU, et
    23 ms/phrase contre 14 ms en lot ;
  * stabilite - deux sessions DirectML sollicitees depuis le pool de threads
    font tomber le processus sur une corruption de tas (0xC0000374), sans
    message d'erreur.

Un GPU sert quand le modele est gros et les lots longs ; ici le modele tient
dans le cache du processeur.  ``BH_GPU=1`` force quand meme le GPU pour les
machines ou le rapport s'inverserait (gros GPU, petit CPU), et le pool tombe
alors a un seul worker pour eviter le plantage ci-dessus.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import List, Optional


@dataclass
class Machine:
    physical_cores: int
    logical_cores: int
    total_ram_gb: float
    gpu_names: List[str]
    gpu_provider: Optional[str]

    @property
    def uses_gpu(self) -> bool:
        return self.gpu_provider is not None

    def summary(self) -> str:
        gpu = self.gpu_names[0] if self.gpu_names else "aucun"
        return (f"{self.physical_cores} coeurs / {self.logical_cores} fils  ·  "
                f"{self.total_ram_gb:.0f} Go RAM  ·  {gpu}  ·  "
                f"calcul sur {'GPU' if self.uses_gpu else 'CPU'}  ·  "
                f"{worker_count()} blocs en parallele")


def _detect_gpus() -> List[str]:
    """Nom des cartes graphiques, pour l'affichage seulement."""
    try:
        import subprocess

        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_VideoController).Name"],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return [l.strip() for l in out.stdout.splitlines() if l.strip()]
    except Exception:
        return []


def _pick_provider() -> Optional[str]:
    """Fournisseur ONNX retenu.  Voir l'en-tete : CPU sauf demande explicite."""
    if not os.environ.get("BH_GPU"):
        return None
    try:
        import onnxruntime as ort

        available = ort.get_available_providers()
    except Exception:
        return None
    for name in ("CUDAExecutionProvider", "DmlExecutionProvider"):
        if name in available:
            return name
    return None


@lru_cache(maxsize=1)
def machine() -> Machine:
    physical = logical = os.cpu_count() or 4
    ram = 8.0
    try:
        import psutil

        physical = psutil.cpu_count(logical=False) or physical
        logical = psutil.cpu_count(logical=True) or logical
        ram = psutil.virtual_memory().total / (1024 ** 3)
    except Exception:
        pass
    return Machine(physical_cores=physical, logical_cores=logical,
                   total_ram_gb=ram, gpu_names=_detect_gpus(),
                   gpu_provider=_pick_provider())


def thread_count() -> int:
    """Fils par session ONNX.

    Le banc plafonne vers 0,7 x le nombre de coeurs physiques ; au-dela les
    fils se disputent les memes unites de calcul et le temps remonte.
    """
    override = os.environ.get("BH_THREADS")
    if override:
        return max(1, int(override))
    m = machine()
    if m.uses_gpu:
        return 1
    return max(2, min(6, m.physical_cores - 2))


def worker_count() -> int:
    """Blocs de texte traites en parallele.

    Un worker par coeur physique.  La borne memoire evite qu'une machine a
    beaucoup de coeurs mais peu de RAM ne se mette a paginer, chaque worker
    portant ses propres tampons ONNX.
    """
    m = machine()
    if m.uses_gpu:
        # Une seule session GPU a la fois : DirectML corrompt le tas quand
        # plusieurs threads la sollicitent en parallele.
        return 1
    by_cpu = max(2, m.physical_cores)
    by_ram = max(2, int(m.total_ram_gb // 2))
    return max(2, min(by_cpu, by_ram, 16))


def session_options():
    """Options ONNX Runtime calees sur la machine."""
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    opts.log_severity_level = 3
    opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    opts.intra_op_num_threads = thread_count()
    opts.inter_op_num_threads = 1
    opts.enable_mem_pattern = True
    return opts


def providers() -> List:
    """Liste de fournisseurs, GPU d'abord quand il a ete demande."""
    m = machine()
    if m.gpu_provider == "DmlExecutionProvider":
        return [("DmlExecutionProvider", {"device_id": 0}), "CPUExecutionProvider"]
    if m.gpu_provider:
        return [m.gpu_provider, "CPUExecutionProvider"]
    return ["CPUExecutionProvider"]
