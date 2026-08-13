"""Activation du produit.

Cette fenêtre s'ouvre au premier lancement, et à chaque fois que la licence
installée n'est plus valable. Elle a deux devoirs : donner à l'utilisateur
l'empreinte de son poste — que l'éditeur lui demandera pour émettre la clé —
et accepter la clé en retour.

L'empreinte est proposée en un clic dans le presse-papiers : c'est la première
chose qu'on demande à quelqu'un qui vient d'acheter, autant que ce soit
immédiat.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QMessageBox,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

from bh.licensing import license as lic_mod
from bh.licensing.fingerprint import machine_fingerprint, pretty_fingerprint
from bh.ui import theme
from bh.ui.widgets import card


class ActivationDialog(QDialog):
    def __init__(self, parent=None, current_error: str = ""):
        super().__init__(parent)
        self.license = None
        self.setWindowTitle("Activation de Bechard Humaniser")
        self.setMinimumWidth(620)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 20)
        outer.setSpacing(14)

        title = QLabel("Activer Bechard Humaniser")
        title.setObjectName("Title")
        outer.addWidget(title)

        intro = QLabel("Bechard Humaniser nécessite une licence pour "
                       "fonctionner.")
        intro.setObjectName("Hint")
        intro.setWordWrap(True)
        outer.addWidget(intro)

        if not lic_mod.public_key_hex():
            # Sans clé publique d'éditeur, aucune clé ne pourra être validée :
            # autant le dire tout de suite plutôt que de laisser l'utilisateur
            # coller une clé correcte et se faire refuser sans comprendre.
            current_error = (
                "Cette installation est incomplète : le fichier « editeur.pub » "
                "est absent du dossier de l'application. Aucune clé ne peut "
                "être vérifiée. Contactez Lennyx IT pour obtenir une "
                "installation complète.")

        if current_error:
            warn = QLabel(current_error)
            warn.setWordWrap(True)
            warn.setStyleSheet(
                f"background:{theme.BAD_SOFT}; color:{theme.BAD}; "
                f"border-radius:9px; padding:10px 12px; font-size:13px;")
            outer.addWidget(warn)

        c1, l1 = card("1 · Votre empreinte de poste")
        fp = QLabel(pretty_fingerprint())
        fp.setTextInteractionFlags(Qt.TextSelectableByMouse)
        fp.setStyleSheet(f"font-family:{theme.MONO}; font-size:18px; "
                         f"font-weight:600; color:{theme.ACCENT}; "
                         f"letter-spacing:1px; padding:6px 0;")
        l1.addWidget(fp)
        hint = QLabel("Transmettez cette empreinte à Lennyx IT. Elle identifie "
                      "cet ordinateur et ne révèle aucune information "
                      "personnelle.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        l1.addWidget(hint)
        row = QHBoxLayout()
        row.addStretch(1)
        copy = QPushButton("Copier l'empreinte")
        copy.clicked.connect(self._copy_fingerprint)
        row.addWidget(copy)
        l1.addLayout(row)
        outer.addWidget(c1)

        c2, l2 = card("2 · Votre clé de licence")
        self.key_edit = QPlainTextEdit()
        self.key_edit.setPlaceholderText("Collez ici la clé reçue (BH1-…)")
        self.key_edit.setFixedHeight(96)
        self.key_edit.setStyleSheet(f"font-family:{theme.MONO}; font-size:12px;")
        l2.addWidget(self.key_edit)
        paste_row = QHBoxLayout()
        paste = QPushButton("Coller")
        paste.setObjectName("Ghost")
        paste.clicked.connect(self._paste)
        paste_row.addWidget(paste)
        paste_row.addStretch(1)
        l2.addLayout(paste_row)
        outer.addWidget(c2)

        self.message = QLabel("")
        self.message.setWordWrap(True)
        self.message.setObjectName("Hint")
        outer.addWidget(self.message)
        outer.addStretch(1)

        btns = QHBoxLayout()
        quit_btn = QPushButton("Quitter")
        quit_btn.clicked.connect(self.reject)
        btns.addWidget(quit_btn)
        btns.addStretch(1)
        self.activate_btn = QPushButton("Activer")
        self.activate_btn.setObjectName("Primary")
        self.activate_btn.clicked.connect(self._activate)
        btns.addWidget(self.activate_btn)
        outer.addLayout(btns)

        self.key_edit.textChanged.connect(self._on_typed)
        self._on_typed()

    # ------------------------------------------------------------------
    def _copy_fingerprint(self):
        QGuiApplication.clipboard().setText(pretty_fingerprint())
        self._say("Empreinte copiée dans le presse-papiers.", ok=True)

    def _paste(self):
        text = QGuiApplication.clipboard().text().strip()
        if text:
            self.key_edit.setPlainText(text)

    def _on_typed(self):
        self.activate_btn.setEnabled(bool(self.key_edit.toPlainText().strip()))

    def _say(self, text: str, ok: bool = False):
        colour = theme.GOOD if ok else theme.BAD
        self.message.setText(text)
        self.message.setStyleSheet(f"color:{colour}; font-size:13px;")

    def _activate(self):
        key = self.key_edit.toPlainText().strip()
        try:
            lic = lic_mod.install(key)
        except lic_mod.LicenseError as exc:
            self._say(str(exc))
            return
        except Exception as exc:
            self._say(f"Activation impossible : {type(exc).__name__} — {exc}")
            return
        self.license = lic
        QMessageBox.information(
            self, "Activation réussie",
            f"Merci {lic.licensee or ''}.\n\n{lic.describe()}".strip())
        self.accept()


def machine_id() -> str:
    return machine_fingerprint()
