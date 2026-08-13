# -*- coding: utf-8 -*-
"""Rend l'interface dans ses differents etats, pour inspection visuelle."""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
# Ne pas forcer la plateforme "offscreen" : sous Windows elle demarre sans la
# base de polices et tout s'affiche en carres vides.

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from bh.ui import theme
from bh.ui.main_window import MainWindow
from bh.ui.settings_dialog import SettingsDialog

OUT = os.path.join(HERE, "render")
os.makedirs(OUT, exist_ok=True)

SAMPLE = (
    "L'intelligence artificielle transforme en profondeur notre rapport au "
    "travail. Dans un monde en constante evolution, il est important de noter "
    "que ces changements depassent largement la simple automatisation des "
    "taches repetitives. De plus, l'integration de ces technologies necessite "
    "une comprehension approfondie des enjeux ethiques et sociaux."
)


def shoot(win, app, name):
    app.processEvents()
    win.grab().save(os.path.join(OUT, f"ui_{name}.png"))
    print("wrote", f"ui_{name}.png")


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.STYLESHEET)

    win = MainWindow()
    win.resize(1120, 780)
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    win.show()
    shoot(win, app, "1_depart")

    win.editor.setPlainText(SAMPLE)
    app.processEvents()
    shoot(win, app, "2_texte_colle")

    # etat "analyse" simule, sans lancer les modeles
    win.score_before = 96.0
    win.dial.set_score(96.0, animate=False)
    win.stage = "analysed"
    win.primary.setText("Humaniser")
    win.restart_btn.setVisible(True)
    win.status.setText("312 mots analyses. Genere par IA.\n"
                       "Cliquez sur Humaniser pour reecrire le texte.")
    shoot(win, app, "3_analyse")

    # etat "termine" simule
    win._show_result(18.0)
    win.copy_btn.setVisible(True)
    shoot(win, app, "4_resultat")

    dlg = SettingsDialog(win.settings, win)
    dlg.setAttribute(Qt.WA_DontShowOnScreen, True)
    dlg.show()
    app.processEvents()
    dlg.grab().save(os.path.join(OUT, "ui_5_reglages.png"))
    print("wrote ui_5_reglages.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
