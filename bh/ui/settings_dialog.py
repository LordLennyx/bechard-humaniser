"""Réglages : uniquement ce qui concerne l'utilisateur.

Tout ce qui touchait au moteur — registre, intensité, nombre de passes,
fournisseur en ligne, clé d'API — a été retiré. Ce n'était pas à l'utilisateur
de régler ça : les mauvaises combinaisons produisaient du texte abîmé, et
personne ne peut deviner ce qu'un « registre » va donner. BH nettoie, un point
c'est tout, et il le fait entièrement sur la machine.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout)

from bh.ui.widgets import card


class SettingsDialog(QDialog):
    def __init__(self, settings: QSettings, parent=None):
        super().__init__(parent)
        self.s = settings
        self.setWindowTitle("Réglages")
        self.setMinimumWidth(560)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(14)

        c1, l1 = card("Dossier de sortie")
        row = QHBoxLayout()
        self.out_lbl = QLabel()
        self.out_lbl.setObjectName("Hint")
        self.out_lbl.setWordWrap(True)
        row.addWidget(self.out_lbl, 1)
        pick = QPushButton("Choisir…")
        pick.clicked.connect(self.pick_dir)
        row.addWidget(pick)
        reset = QPushButton("Par défaut")
        reset.clicked.connect(lambda: self.set_dir(""))
        row.addWidget(reset)
        l1.addLayout(row)
        hint = QLabel("Votre document d'origine n'est jamais modifié : BH écrit "
                      "toujours un nouveau fichier à côté.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        l1.addWidget(hint)
        outer.addWidget(c1)

        c2, l2 = card("Fonctionnement")
        info = QLabel(
            "BH repère les marques d'écriture automatique — vocabulaire type, "
            "tournures de remplissage, connecteurs en tête de phrase, "
            "ponctuation typographique — et les retire. Il ne réécrit pas vos "
            "phrases et ne déplace rien.\n\n"
            "Tout se passe sur votre ordinateur. Aucun texte n'est envoyé sur "
            "Internet, aucun compte ni abonnement n'est nécessaire.")
        info.setObjectName("Hint")
        info.setWordWrap(True)
        l2.addWidget(info)
        outer.addWidget(c2)
        outer.addStretch(1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        close = QPushButton("Fermer")
        close.setObjectName("Primary")
        close.clicked.connect(self.save)
        btns.addWidget(close)
        outer.addLayout(btns)

        self.load()

    def pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier de sortie",
                                             self.out_dir or "")
        if d:
            self.set_dir(d)

    def set_dir(self, d: str):
        self.out_dir = d
        self.out_lbl.setText(d or "À côté du fichier d'origine")

    def load(self):
        self.set_dir(self.s.value("out_dir", "") or "")

    def save(self):
        self.s.setValue("out_dir", self.out_dir)
        # On efface les anciens reglages moteur : ils ne doivent plus etre lus.
        for stale in ("register", "strength", "passes", "language",
                      "llm_on", "llm_provider", "llm_model", "llm_key"):
            self.s.remove(stale)
        self.accept()
