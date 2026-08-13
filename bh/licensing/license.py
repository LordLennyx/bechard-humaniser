# -*- coding: utf-8 -*-
"""Format de licence, verification hors ligne et installation.

Principe
--------
L'editeur possede une paire de cles Ed25519.  La cle **privee** ne quitte
jamais son poste : elle vit dans le generateur de cles, chiffree par une phrase
secrete.  Bechard Humaniser n'embarque que la cle **publique**, qui ne permet
que de verifier, jamais de signer.  Une licence est donc infalsifiable sans la
cle privee, et l'application n'a besoin d'aucun serveur pour la controler.

Une cle de licence est une chaine :

    BH1-<charge utile en base64url>.<signature en base64url>

La charge utile est un JSON compact contenant le titulaire, l'empreinte de la
machine autorisee, la date d'emission et, le cas echeant, la date d'expiration.
La signature couvre exactement les octets de cette charge utile : modifier un
seul caractere - une date, un nom, une empreinte - invalide la cle.
"""

from __future__ import annotations

import base64
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional, Tuple

from bh.licensing.fingerprint import machine_fingerprint

PREFIX = "BH1-"
PRODUCT = "Bechard Humaniser"

#: Cle publique de l'editeur, en hexadecimal (32 octets Ed25519).
#: Remplacee a la generation de la paire par le generateur de cles.
PUBLIC_KEY_HEX = ""

ANY_MACHINE = "*"


class LicenseError(Exception):
    """Cle absente, illisible, non signee par l'editeur, ou hors domaine."""


@dataclass
class License:
    licensee: str = ""
    machine: str = ANY_MACHINE
    issued: str = ""
    expires: str = ""
    edition: str = "Standard"
    serial: str = ""
    notes: str = ""
    raw: str = field(default="", repr=False)

    # -- serialisation -----------------------------------------------------
    def payload(self) -> bytes:
        """Octets signes.  Les cles sont triees pour que la meme licence
        produise toujours exactement les memes octets."""
        data = {
            "p": PRODUCT,
            "n": self.licensee,
            "m": self.machine,
            "i": self.issued,
            "x": self.expires,
            "e": self.edition,
            "s": self.serial,
        }
        if self.notes:
            data["c"] = self.notes
        return json.dumps(data, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False).encode("utf-8")

    @classmethod
    def from_payload(cls, blob: bytes) -> "License":
        data = json.loads(blob.decode("utf-8"))
        if data.get("p") != PRODUCT:
            raise LicenseError("Cette cle ne concerne pas Bechard Humaniser.")
        return cls(licensee=data.get("n", ""), machine=data.get("m", ANY_MACHINE),
                   issued=data.get("i", ""), expires=data.get("x", ""),
                   edition=data.get("e", "Standard"), serial=data.get("s", ""),
                   notes=data.get("c", ""))

    # -- etat --------------------------------------------------------------
    @property
    def expiry_date(self) -> Optional[date]:
        if not self.expires:
            return None
        try:
            return datetime.strptime(self.expires, "%Y-%m-%d").date()
        except ValueError:
            raise LicenseError("Date d'expiration illisible dans la cle.")

    def days_left(self) -> Optional[int]:
        end = self.expiry_date
        return None if end is None else (end - date.today()).days

    def describe(self) -> str:
        bits = [f"Titulaire : {self.licensee or 'non precise'}",
                f"Edition : {self.edition}"]
        if self.serial:
            bits.append(f"Serie : {self.serial}")
        left = self.days_left()
        if left is None:
            bits.append("Licence perpetuelle")
        elif left >= 0:
            bits.append(f"Valide jusqu'au {self.expires} ({left} jours)")
        else:
            bits.append(f"Expiree depuis le {self.expires}")
        if self.machine != ANY_MACHINE:
            bits.append("Liee a ce poste")
        return "  ·  ".join(bits)


# ---------------------------------------------------------------------------
# encodage
# ---------------------------------------------------------------------------
def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def format_key(payload: bytes, signature: bytes) -> str:
    return f"{PREFIX}{_b64e(payload)}.{_b64e(signature)}"


def parse_key(key: str) -> Tuple[bytes, bytes]:
    """Decoupe une cle en (charge utile, signature) sans rien verifier."""
    cleaned = re.sub(r"\s+", "", key or "")
    if not cleaned:
        raise LicenseError("Aucune cle saisie.")
    if not cleaned.startswith(PREFIX):
        raise LicenseError("Cle non reconnue : elle doit commencer par BH1-.")
    body = cleaned[len(PREFIX):]
    if body.count(".") != 1:
        raise LicenseError("Cle incomplete ou tronquee.")
    payload_b64, sig_b64 = body.split(".")
    try:
        return _b64d(payload_b64), _b64d(sig_b64)
    except Exception:
        raise LicenseError("Cle abimee : caracteres invalides.")


# ---------------------------------------------------------------------------
# verification
# ---------------------------------------------------------------------------
def publisher_key_path() -> str:
    """Emplacement du fichier de cle publique, a cote de l'executable.

    L'editeur cree sa paire de cles sur son propre poste, apres la compilation
    de l'application : la cle publique ne peut donc pas etre figee dans le
    binaire au moment du build.  Le generateur de cles la depose ici.
    """
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "editeur.pub")


def _key_from_file() -> str:
    try:
        with open(publisher_key_path(), "r", encoding="utf-8") as fh:
            value = "".join(fh.read().split())
    except Exception:
        return ""
    # Un fichier abime ne doit pas etre pris pour une cle : 32 octets, pas un
    # de plus, sinon on considere qu'il n'y a pas de cle du tout.
    try:
        return value if len(bytes.fromhex(value)) == 32 else ""
    except ValueError:
        return ""


def public_key_hex() -> str:
    """Cle publique de l'editeur : environnement, binaire, puis fichier."""
    return (os.environ.get("BH_PUBLIC_KEY", "") or PUBLIC_KEY_HEX
            or _key_from_file())


def verify(key: str, machine: Optional[str] = None,
           check_expiry: bool = True) -> License:
    """Valide une cle et rend la licence.  Leve ``LicenseError`` sinon."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    pub_hex = public_key_hex()
    if not pub_hex:
        raise LicenseError("Cette installation ne contient pas de cle publique "
                           "d'editeur : elle ne peut valider aucune licence.")
    payload, signature = parse_key(key)
    try:
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(pub_hex))
    except Exception:
        raise LicenseError("Cle publique d'editeur illisible.")
    try:
        pub.verify(signature, payload)
    except InvalidSignature:
        raise LicenseError("Cette cle n'a pas ete emise par l'editeur, "
                           "ou elle a ete modifiee.")

    lic = License.from_payload(payload)
    lic.raw = re.sub(r"\s+", "", key)

    target = machine if machine is not None else machine_fingerprint()
    if lic.machine != ANY_MACHINE and lic.machine.upper() != target.upper():
        raise LicenseError("Cette cle a ete emise pour un autre poste.")

    if check_expiry:
        left = lic.days_left()
        if left is not None and left < 0:
            raise LicenseError(f"Licence expiree le {lic.expires}.")
    return lic


# ---------------------------------------------------------------------------
# stockage
# ---------------------------------------------------------------------------
def license_path() -> str:
    base = os.environ.get("BH_LICENSE_DIR") or os.path.join(
        os.environ.get("APPDATA") or os.path.expanduser("~"), "Bechard Humaniser")
    return os.path.join(base, "licence.key")


def read_installed() -> str:
    try:
        with open(license_path(), "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except Exception:
        return ""


def install(key: str) -> License:
    """Verifie la cle puis l'enregistre.  Rien n'est ecrit si elle est invalide."""
    lic = verify(key)
    path = license_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(lic.raw)
    return lic


def remove() -> None:
    try:
        os.remove(license_path())
    except OSError:
        pass


def status() -> Tuple[bool, str, Optional[License]]:
    """(activee, message lisible, licence)."""
    key = read_installed()
    if not key:
        return False, "Aucune licence installee.", None
    try:
        lic = verify(key)
    except LicenseError as exc:
        return False, str(exc), None
    return True, lic.describe(), lic
