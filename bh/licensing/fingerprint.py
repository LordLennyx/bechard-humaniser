# -*- coding: utf-8 -*-
"""Empreinte machine.

Une licence est liee au poste sur lequel elle est activee.  L'empreinte doit
etre stable dans le temps (un redemarrage, une mise a jour de pilote ou un
changement de barrette memoire ne doivent pas invalider la licence) et
suffisamment specifique pour ne pas se repeter d'une machine a l'autre.

On combine trois identifiants qui ne bougent pas avec l'usage :

  * le ``MachineGuid`` genere par Windows a l'installation ;
  * le numero de serie du volume systeme ;
  * l'identifiant du processeur.

Chacun est facultatif : si l'un manque, les autres suffisent.  Le tout est
hache, donc l'empreinte publiee ne revele aucun de ces identifiants.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from functools import lru_cache
from typing import List

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _powershell(command: str) -> str:
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                             capture_output=True, text=True, timeout=15,
                             creationflags=_NO_WINDOW)
        return out.stdout.strip()
    except Exception:
        return ""


def _machine_guid() -> str:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return str(winreg.QueryValueEx(k, "MachineGuid")[0]).strip()
    except Exception:
        return ""


def _volume_serial() -> str:
    system_drive = os.environ.get("SystemDrive", "C:")
    return _powershell(
        f"(Get-CimInstance Win32_LogicalDisk -Filter \"DeviceID='{system_drive}'\")"
        ".VolumeSerialNumber")


def _cpu_id() -> str:
    return _powershell("(Get-CimInstance Win32_Processor | Select-Object -First 1)"
                       ".ProcessorId")


@lru_cache(maxsize=1)
def _parts() -> List[str]:
    found = [p for p in (_machine_guid(), _volume_serial(), _cpu_id()) if p]
    if not found:
        # Aucun identifiant materiel lisible : on se rabat sur le nom de la
        # machine, moins solide mais toujours mieux qu'une empreinte vide.
        found = [os.environ.get("COMPUTERNAME", "") or sys.platform]
    return found


@lru_cache(maxsize=1)
def machine_fingerprint() -> str:
    """20 caracteres hexadecimaux identifiant ce poste."""
    digest = hashlib.sha256("|".join(_parts()).encode("utf-8")).hexdigest()
    return digest[:20].upper()


def pretty_fingerprint(value: str = "") -> str:
    """Empreinte en groupes de 5, lisible au telephone."""
    value = value or machine_fingerprint()
    return "-".join(value[i:i + 5] for i in range(0, len(value), 5))


def fingerprint_sources() -> int:
    """Nombre d'identifiants materiels reellement lus (diagnostic)."""
    return len(_parts())
