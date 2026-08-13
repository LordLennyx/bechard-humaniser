"""Language packs for the humanisation engine."""

from __future__ import annotations

from typing import Dict

from bh.lexicon import en, fr

PACKS: Dict[str, object] = {"en": en, "fr": fr}

DEFAULT = "en"


def get(lang: str):
    """Return the lexicon module for ``lang`` (falls back to English)."""
    return PACKS.get((lang or "").lower()[:2], en)


def supported() -> list[str]:
    return sorted(PACKS)
