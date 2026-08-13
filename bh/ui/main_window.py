"""Fenetre principale de Bechard Humaniser.

Un seul ecran, un seul parcours :

    1. on depose un document OU on colle du texte, au meme endroit
    2. l'application analyse
    3. elle affiche un score IA unique
    4. on clique sur Humaniser
    5. elle rend le fichier ou le texte humanise, avec son nouveau score
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from typing import List, Optional

from PySide6.QtCore import QObject, QSettings, Qt, QThread, Signal, Slot
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton,
                               QScrollArea, QSizePolicy, QSlider, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)

from bh import io as bhio
from bh.core import lm, metrics
from bh.core.engine import Humanizer, Options, analyze
from bh.pipeline import Pipeline, Progress, default_output_path
from bh.ui import theme
from bh.ui.settings_dialog import SettingsDialog
from bh.ui.widgets import DropZone, ScoreDial, card
from bh.version import APP_NAME, VENDOR, __version__

import re

MIN_CHARS = 120
_PARAGRAPHS = re.compile(r"\r?\n\s*\r?\n")


# ---------------------------------------------------------------------------
class AnalyseWorker(QObject):
    done = Signal(float, int, str)      # score, mots, message d'erreur
    failed = Signal(str)

    def __init__(self, text: str = "", path: str = ""):
        super().__init__()
        self.text, self.path = text, path

    @Slot()
    def run(self):
        try:
            text = self.text
            if self.path:
                with bhio.open_document(self.path) as doc:
                    units = doc.units()
                    text = "\n\n".join(u.text for u in units if u.editable)
                    if not text.strip():
                        extra = ""
                        if getattr(doc, "pages_without_text", 0):
                            extra = (" Le PDF semble scanné : aucun texte "
                                     "exploitable n'a ete trouvé.")
                        self.failed.emit("Aucun texte à analyser dans ce "
                                         "document." + extra)
                        return
            score, m = analyze(text)
            self.done.emit(score, m.n_words, "")
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__} : {exc}")


class HumaniseWorker(QObject):
    progress = Signal(float, str)
    doneText = Signal(str, float)
    doneFile = Signal(object)
    failed = Signal(str)
    engineWarning = Signal(str)   # le moteur IA etait actif mais n'a rien donne

    def __init__(self, options: Options, text: str = "", path: str = "",
                 out_dir: str = ""):
        super().__init__()
        self.options, self.text, self.path, self.out_dir = options, text, path, out_dir
        self.prog = Progress(lambda f, m: self.progress.emit(f, m))

    def cancel(self):
        self.prog.cancel()

    @Slot()
    def run(self):
        try:
            if self.path:
                out = None
                if self.out_dir:
                    out = default_output_path(self.path, out_dir=self.out_dir)
                res = Pipeline(self.options).humanize_file(self.path, out, self.prog)
                self.doneFile.emit(res)
            else:
                self.progress.emit(0.1, "Réécriture en cours")
                text, rep = Humanizer(self.options).humanize(
                    self.text, lambda f: self.progress.emit(0.1 + 0.8 * f,
                                                            "Réécriture en cours"))
                self.progress.emit(0.95, "Calcul du nouveau score")
                score, _m = analyze(text)
                self.doneText.emit(text, score)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__} : {exc}")


# ---------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — {VENDOR}")
        self.resize(1120, 780)
        self.setMinimumSize(960, 660)

        self.settings = QSettings(VENDOR, APP_NAME)
        self.path = ""
        self.result_path = ""
        self.result_text = ""
        self.score_before: Optional[float] = None
        self.thread: Optional[QThread] = None
        self.worker = None

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(28, 20, 28, 20)
        outer.setSpacing(16)

        outer.addLayout(self._header())
        body = QHBoxLayout()
        body.setSpacing(18)
        body.addWidget(self._left_panel(), 3)
        body.addWidget(self._right_panel(), 2)
        outer.addLayout(body, 1)

        # Le depot doit marcher partout dans la fenetre : viser exactement la
        # zone pointillee est une contrainte inutile, et rate le geste donne
        # l'impression que l'application refuse les documents.
        self.setAcceptDrops(True)
        self._reset_state()

    # -- glisser-deposer -------------------------------------------------
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.toLocalFile()]
        if paths:
            self.on_files(paths)
            ev.acceptProposedAction()

    # -- entete ----------------------------------------------------------
    def _header(self) -> QHBoxLayout:
        lay = QHBoxLayout()
        left = QVBoxLayout()
        left.setSpacing(0)
        t = QLabel(APP_NAME)
        t.setObjectName("Title")
        s = QLabel(f"{VENDOR}  ·  v{__version__}  ·  humaniseur de documents")
        s.setObjectName("Subtitle")
        left.addWidget(t)
        left.addWidget(s)
        lay.addLayout(left)
        lay.addStretch(1)

        self.engine_lbl = QLabel()
        self.engine_lbl.setObjectName("Hint")
        self.engine_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(self.engine_lbl)

        gear = QPushButton("Réglages")
        gear.clicked.connect(self.open_settings)
        lay.addWidget(gear)
        self._refresh_engine_label()
        return lay

    # -- panneau gauche : saisie ----------------------------------------
    def _left_panel(self) -> QWidget:
        wrap, lay = card()
        lay.setSpacing(12)

        self.drop = DropZone()
        self.drop.filesDropped.connect(self.on_files)
        self.drop.clicked.connect(self.browse)
        lay.addWidget(self.drop)

        self.file_bar = QFrame()
        self.file_bar.setObjectName("Card")
        fb = QHBoxLayout(self.file_bar)
        fb.setContentsMargins(14, 10, 10, 10)
        self.file_lbl = QLabel()
        self.file_lbl.setObjectName("Big")
        fb.addWidget(self.file_lbl, 1)
        drop_btn = QPushButton("Retirer")
        drop_btn.setObjectName("Ghost")
        drop_btn.clicked.connect(self.clear_file)
        fb.addWidget(drop_btn)
        lay.addWidget(self.file_bar)

        self.or_lbl = QLabel("— ou collez votre texte —")
        self.or_lbl.setObjectName("Hint")
        self.or_lbl.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.or_lbl)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText(
            "Collez ici le texte à analyser…\n\n"
            "Comptez au moins quelques phrases : en dessous de 120 caractères, "
            "aucun outil ne peut se prononcer sérieusement.")
        self.editor.textChanged.connect(self.on_text_changed)
        lay.addWidget(self.editor, 1)

        self.counter = QLabel("0 mot")
        self.counter.setObjectName("Hint")
        lay.addWidget(self.counter)

        self.doc_info = QLabel("")
        self.doc_info.setObjectName("Hint")
        self.doc_info.setWordWrap(True)
        self.doc_info.setAlignment(Qt.AlignTop)
        self.doc_info.setVisible(False)
        lay.addWidget(self.doc_info, 1)
        return wrap

    # -- panneau droit : score et actions -------------------------------
    def _right_panel(self) -> QWidget:
        wrap, lay = card()
        lay.setSpacing(14)

        head = QLabel("SCORE IA")
        head.setObjectName("SectionHdr")
        head.setAlignment(Qt.AlignCenter)
        lay.addWidget(head)

        # L'anneau ne doit pas s'etirer : avec un facteur d'etirement il
        # occupait toute la colonne et repoussait les boutons sous le bord de
        # la fenetre.  On voyait « Cliquez sur Analyser » sans aucun bouton.
        self.dial = ScoreDial()
        self.dial.setFixedHeight(250)
        self.dial.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lay.addWidget(self.dial, 0)

        self.delta_lbl = QLabel("")
        self.delta_lbl.setAlignment(Qt.AlignCenter)
        self.delta_lbl.setObjectName("Big")
        lay.addWidget(self.delta_lbl)

        self.status = QLabel("Déposez un document ou collez du texte pour commencer.")
        self.status.setObjectName("Hint")
        self.status.setWordWrap(True)
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setMinimumHeight(46)
        lay.addWidget(self.status)

        # L'espace libre se met ici, entre le message et les boutons : les
        # boutons restent donc toujours colles en bas et toujours visibles.
        lay.addStretch(1)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setVisible(False)
        lay.addWidget(self.bar)

        self.primary = QPushButton("Analyser")
        self.primary.setObjectName("Primary")
        self.primary.clicked.connect(self.on_primary)
        lay.addWidget(self.primary)

        row = QHBoxLayout()
        self.open_btn = QPushButton("Ouvrir le fichier")
        self.open_btn.clicked.connect(self.open_result)
        self.open_btn.setVisible(False)
        row.addWidget(self.open_btn)
        self.copy_btn = QPushButton("Copier le texte")
        self.copy_btn.clicked.connect(self.copy_result)
        self.copy_btn.setVisible(False)
        row.addWidget(self.copy_btn)
        lay.addLayout(row)

        self.save_btn = QPushButton("Enregistrer sous…")
        self.save_btn.clicked.connect(self.save_result)
        self.save_btn.setVisible(False)
        lay.addWidget(self.save_btn)

        self.cancel_btn = QPushButton("Annuler")
        self.cancel_btn.setObjectName("Danger")
        self.cancel_btn.clicked.connect(self.cancel)
        self.cancel_btn.setVisible(False)
        lay.addWidget(self.cancel_btn)

        self.restart_btn = QPushButton("Nouveau document")
        self.restart_btn.setObjectName("Ghost")
        self.restart_btn.clicked.connect(self.reset)
        self.restart_btn.setVisible(False)
        lay.addWidget(self.restart_btn)
        return wrap

    # -- etats -----------------------------------------------------------
    def _reset_state(self):
        self.stage = "input"
        # _show_result() masque le bouton principal ; sans ce rappel il ne
        # revenait jamais, et le second document se retrouvait sur un ecran
        # sans aucun bouton cliquable.
        self.primary.setVisible(True)
        self.file_bar.setVisible(False)
        self.dial.clear()
        self.delta_lbl.setText("")
        self.open_btn.setVisible(False)
        self.copy_btn.setVisible(False)
        self.save_btn.setVisible(False)
        self.restart_btn.setVisible(False)
        self.cancel_btn.setVisible(False)
        self.bar.setVisible(False)
        self.primary.setText("Analyser")
        self._update_ready()

    def reset(self):
        self.restart_btn.setObjectName("Ghost")
        self.restart_btn.setStyleSheet("")
        self.restart_btn.setText("Nouveau document")
        self.path = ""
        self.result_path = ""
        self.result_text = ""
        self.score_before = None
        self.editor.setReadOnly(False)
        self.editor.clear()
        self.editor.setVisible(True)
        self.counter.setVisible(True)
        self.doc_info.setVisible(False)
        self.drop.setVisible(True)
        self.or_lbl.setVisible(True)
        self.status.setText("Déposez un document ou collez du texte pour commencer.")
        self._reset_state()

    def _update_ready(self):
        n = len(self.editor.toPlainText().strip())
        ready = bool(self.path) or n >= MIN_CHARS
        self.primary.setEnabled(ready and self.thread is None)
        self.counter.setText(
            f"{len(metrics.words(self.editor.toPlainText())):,} mots".replace(",", " "))

    def on_text_changed(self):
        if self.stage in ("analysed", "done"):
            self.stage = "input"
            self.primary.setText("Analyser")
            self.dial.clear()
            self.delta_lbl.setText("")
        self._update_ready()

    # -- fichiers --------------------------------------------------------
    def browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choisir un document", self.settings.value("last_dir", ""),
            bhio.file_filter())
        if path:
            self.settings.setValue("last_dir", os.path.dirname(path))
            self.on_files([path])

    @Slot(list)
    def on_files(self, paths: List[str]):
        good = [p for p in paths if bhio.is_supported(p)]
        if not good:
            QMessageBox.warning(self, "Format non pris en charge",
                                "Ce type de fichier n'est pas géré.\n\nFormats "
                                "acceptés : " + ", ".join(bhio.supported_extensions()))
            return
        self.path = good[0]
        size = os.path.getsize(self.path) / 1048576
        self.file_lbl.setText(f"{os.path.basename(self.path)}   ({size:.1f} Mo)")
        self.file_bar.setVisible(True)
        self.drop.setVisible(False)
        self.or_lbl.setVisible(False)
        self.editor.clear()
        # On cache la zone de saisie au lieu de la griser : une grande boite
        # vide et inerte donne l'impression que l'application est bloquee.
        self.editor.setVisible(False)
        self.counter.setVisible(False)
        self.doc_info.setVisible(True)
        self.doc_info.setText("Lecture du document…")
        self.stage = "input"
        self.primary.setText("Analyser")
        self.dial.clear()
        self.status.setText("Document prêt. Cliquez sur Analyser.")
        self._update_ready()

    def clear_file(self):
        self.reset()

    # -- parcours principal ---------------------------------------------
    def on_primary(self):
        if self.stage == "input":
            self.start_analyse()
        elif self.stage == "analysed":
            self.start_humanise()

    def _busy(self, on: bool, msg: str = "", indeterminate: bool = False):
        self.primary.setVisible(not on)
        self.cancel_btn.setVisible(on and self.stage == "analysed")
        self.bar.setVisible(on)
        if indeterminate:
            # Barre qui defile en continu : sans elle, une analyse de 66 pages
            # ressemble a une application figee.
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 100)
            self.bar.setValue(0)
        if msg:
            self.status.setText(msg)
        QApplication.setOverrideCursor(Qt.BusyCursor) if on else QApplication.restoreOverrideCursor()

    def start_analyse(self):
        text = self.editor.toPlainText().strip()
        if not self.path and len(text) < MIN_CHARS:
            return
        self._busy(True, "Analyse du document en cours…", indeterminate=True)
        self.thread = QThread(self)
        self.worker = AnalyseWorker(text=text, path=self.path)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.done.connect(self.on_analysed)
        self.worker.failed.connect(self.on_failed)
        self.thread.start()

    @Slot(float, int, str)
    def on_analysed(self, score: float, n_words: int, _msg: str):
        self._finish_thread()
        self._busy(False)
        self.score_before = score
        self.dial.set_score(score)
        self.stage = "analysed"
        self.primary.setText("Humaniser")
        self.primary.setObjectName("Primary")
        self.primary.setStyleSheet("")
        self.restart_btn.setVisible(True)
        words = f"{n_words:,}".replace(",", " ")
        if self.path:
            self.doc_info.setText(
                f"<b>{os.path.basename(self.path)}</b><br><br>"
                f"{words} mots de texte à traiter.<br><br>"
                f"BH va retirer les marques d'écriture automatique et écrire "
                f"un nouveau fichier à côté de l'original. La mise en page, "
                f"les images et les tableaux sont conservés.")
        self.status.setText(
            f"{words} mots analysés. {theme.score_band(score)}.\n"
            "Cliquez sur Humaniser pour réécrire le texte.")
        self._update_ready()

    def start_humanise(self):
        opt = self.current_options()
        if opt is None:
            return
        self.stage = "analysed"
        self._busy(True, "Nettoyage en cours…")
        self.cancel_btn.setVisible(True)
        self.restart_btn.setVisible(False)
        self.thread = QThread(self)
        self.worker = HumaniseWorker(opt, text=self.editor.toPlainText(),
                                     path=self.path,
                                     out_dir=self.settings.value("out_dir", "") or "")
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.doneText.connect(self.on_text_done)
        self.worker.doneFile.connect(self.on_file_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.engineWarning.connect(self.on_engine_warning)
        self.engine_warning = ""
        self.thread.start()

    @Slot(str)
    def on_engine_warning(self, note: str):
        self.engine_warning = note

    @Slot(float, str)
    def on_progress(self, frac: float, msg: str):
        if self.bar.maximum() == 0:
            self.bar.setRange(0, 100)
        self.bar.setValue(int(frac * 100))
        if msg:
            self.status.setText(msg)

    @Slot(str, float)
    def on_text_done(self, text: str, score: float):
        self._finish_thread()
        self._busy(False)
        self.result_text = text
        self.editor.setReadOnly(False)
        self.editor.setPlainText(text)
        self.editor.setReadOnly(True)
        self._show_result(score)
        self.copy_btn.setVisible(True)

    @Slot(object)
    def on_file_done(self, res):
        self._finish_thread()
        self._busy(False)
        if not res.ok:
            self.on_failed(res.message)
            return
        if res.skipped_reason:
            self.status.setText(res.skipped_reason)
            self.restart_btn.setVisible(True)
            self.primary.setVisible(True)
            return
        self.result_path = res.output
        self._show_result(res.score_after)
        self.open_btn.setVisible(True)
        self.status.setText(
            f"{self.status.text()}\nFichier : {os.path.basename(res.output)}")

    def _show_result(self, score: float):
        self.stage = "done"
        self.dial.set_score(score)
        before = self.score_before if self.score_before is not None else score
        drop = before - score
        colour = theme.GOOD if drop > 0 else theme.TEXT_DIM
        self.delta_lbl.setText(
            f"<span style='color:{theme.TEXT_FAINT}'>{before:.0f}%</span>"
            f"<span style='color:{theme.TEXT_FAINT}'>  →  </span>"
            f"<span style='color:{colour};font-weight:700'>{score:.0f}%</span>")
        self.status.setText(
            f"Terminé. Le score a baissé de {drop:.0f} points."
            if drop > 0 else
            "Terminé. Le score n'a pas bougé : ce texte ne contient pas "
            "de marques d'écriture automatique que BH sache retirer.")
        warn = getattr(self, "engine_warning", "")
        if warn:
            self.status.setText(
                f"Terminé, mais le moteur IA n'a rien produit ({warn}).\n"
                "Seul le moteur local a travaillé — d'où le faible écart. "
                "Vérifiez le fournisseur et la clé dans les Réglages.")
        self.restart_btn.setVisible(True)
        self.restart_btn.setObjectName("Primary")
        self.restart_btn.setStyleSheet("")
        self.restart_btn.setText("Humaniser un autre document")
        self.save_btn.setVisible(True)
        self.primary.setVisible(False)
        self.cancel_btn.setVisible(False)

    @Slot(str)
    def on_failed(self, msg: str):
        self._finish_thread()
        self._busy(False)
        self.primary.setVisible(True)
        self.restart_btn.setVisible(True)
        self.status.setText(f"Échec : {msg}")

    def cancel(self):
        if self.worker and hasattr(self.worker, "cancel"):
            self.worker.cancel()
            self.status.setText("Annulation…")

    def _finish_thread(self):
        if self.thread:
            self.thread.quit()
            self.thread.wait(4000)
        self.thread = None
        self.worker = None

    # -- reglages --------------------------------------------------------
    def current_options(self) -> Optional[Options]:
        """Un seul mode : nettoyage local. Plus aucun reglage moteur.

        Le registre, l'intensite et le nombre de passes etaient exposes a
        l'utilisateur ; les mauvaises combinaisons abimaient le texte et
        personne ne pouvait deviner leur effet.  Le moteur en ligne est retire :
        c'est lui qui inserait des « So » et des « And » dans du francais.
        """
        return Options(
            language="auto",
            clean_only=True,
            max_passes=2,
            use_embeddings=True,
            seed=None,
        )

    def open_settings(self):
        dlg = SettingsDialog(self.settings, self)
        dlg.exec()
        self._refresh_engine_label()

    def _refresh_engine_label(self):
        self.engine_lbl.setText("nettoyage local  ·  hors ligne")

    # -- resultats -------------------------------------------------------
    def open_result(self):
        if not self.result_path or not os.path.exists(self.result_path):
            return
        try:
            if sys.platform == "win32":
                os.startfile(self.result_path)  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self.result_path])
            else:
                subprocess.Popen(["xdg-open", self.result_path])
        except Exception:
            pass

    def save_result(self):
        """Enregistrer le resultat la ou l'utilisateur veut."""
        if self.result_path and os.path.exists(self.result_path):
            base = os.path.basename(self.result_path)
            dest, _ = QFileDialog.getSaveFileName(self, "Enregistrer sous", base)
            if dest:
                import shutil

                shutil.copyfile(self.result_path, dest)
                self.status.setText(f"Enregistré : {os.path.basename(dest)}")
            return
        if not self.result_text:
            return
        dest, _ = QFileDialog.getSaveFileName(
            self, "Enregistrer sous", "texte humanise.txt",
            "Texte (*.txt);;Word (*.docx);;Tous les fichiers (*)")
        if not dest:
            return
        try:
            if dest.lower().endswith(".docx"):
                import docx

                d = docx.Document()
                for para in _PARAGRAPHS.split(self.result_text):
                    if para.strip():
                        d.add_paragraph(para.strip())
                d.save(dest)
            else:
                with open(dest, "w", encoding="utf-8") as fh:
                    fh.write(self.result_text)
            self.status.setText(f"Enregistré : {os.path.basename(dest)}")
        except Exception as exc:
            self.status.setText(f"Enregistrement impossible : {exc}")

    def copy_result(self):
        QApplication.clipboard().setText(self.result_text)
        self.status.setText("Texte copie dans le presse-papiers.")

    def closeEvent(self, ev):
        if self.thread is not None:
            self.cancel()
            self.thread.quit()
            self.thread.wait(3000)
        ev.accept()
