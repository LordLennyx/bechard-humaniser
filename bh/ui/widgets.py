"""Composants d'interface : jauge de score, zone de depot."""

from __future__ import annotations

import os
from typing import List, Optional

from PySide6.QtCore import (Property, QEasingCurve, QPropertyAnimation, QRectF,
                            Qt, Signal)
from PySide6.QtGui import (QColor, QDragEnterEvent, QDropEvent, QFont, QPainter,
                           QPen)
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QSizePolicy,
                               QVBoxLayout, QWidget)

from bh.ui import theme


class ScoreDial(QWidget):
    """Anneau affichant un seul pourcentage : le score IA."""

    def __init__(self, caption: str = "", parent=None):
        super().__init__(parent)
        self._value = 0.0
        self._shown = 0.0
        self.caption = caption
        self.band = ""
        self.empty = True
        self.setMinimumSize(210, 210)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self._anim = QPropertyAnimation(self, b"shown", self)
        self._anim.setDuration(900)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def get_shown(self) -> float:
        return self._shown

    def set_shown(self, v: float) -> None:
        self._shown = v
        self.update()

    shown = Property(float, get_shown, set_shown)

    def clear(self):
        self.empty = True
        self.band = ""
        self._anim.stop()
        self.set_shown(0.0)

    def set_score(self, value: float, band: str = "", animate: bool = True):
        self.empty = False
        self._value = max(0.0, min(100.0, float(value)))
        self.band = band or theme.score_band(self._value)
        if animate:
            self._anim.stop()
            self._anim.setStartValue(self._shown)
            self._anim.setEndValue(self._value)
            self._anim.start()
        else:
            self.set_shown(self._value)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        side = min(w, h) - 26
        rect = QRectF((w - side) / 2, (h - side) / 2, side, side)
        thickness = max(14, side // 12)

        pen = QPen(QColor(theme.BORDER_SOFT), thickness, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 90 * 16, -360 * 16)

        if not self.empty:
            pen.setColor(QColor(theme.score_color(self._shown)))
            p.setPen(pen)
            p.drawArc(rect, 90 * 16, int(-360 * 16 * self._shown / 100.0))

        f = QFont(self.font())
        if self.empty:
            p.setPen(QColor(theme.TEXT_FAINT))
            f.setPointSize(11)
            p.setFont(f)
            p.drawText(rect, Qt.AlignCenter, "en attente\nd'analyse")
            p.end()
            return

        p.setPen(QColor(theme.TEXT))
        f.setPointSize(max(24, side // 5))
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(rect.x(), rect.y() + side * 0.24, side, side * 0.34),
                   Qt.AlignCenter, f"{self._shown:.0f}%")

        f.setPointSize(10)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(theme.score_color(self._shown)))
        # Le libelle suit la valeur affichee, pas la valeur cible : sinon,
        # pendant l'animation, l'anneau montre encore 96 % en rouge sous la
        # mention « TEXTE HUMAIN ».
        p.drawText(QRectF(rect.x(), rect.y() + side * 0.56, side, side * 0.14),
                   Qt.AlignCenter, theme.score_band(self._shown).upper())

        if self.caption:
            f.setPointSize(9)
            f.setBold(False)
            p.setFont(f)
            p.setPen(QColor(theme.TEXT_FAINT))
            p.drawText(QRectF(rect.x(), rect.y() + side * 0.70, side, side * 0.12),
                       Qt.AlignCenter, self.caption)
        p.end()


class DropZone(QFrame):
    """Zone unique : deposer un document, ou coller du texte."""

    filesDropped = Signal(list)
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setObjectName("DropZone")
        self._hover = False
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(120)

        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(4)

        title = QLabel("Déposez un document ici")
        title.setAlignment(Qt.AlignCenter)
        tf = QFont(); tf.setPointSize(12); tf.setBold(True)
        title.setFont(tf)

        sub = QLabel("ou cliquez pour parcourir  ·  Word, PDF, Excel, PowerPoint, "
                     "OpenDocument, EPUB, HTML, Markdown, texte, CSV")
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        sub.setObjectName("Hint")

        lay.addWidget(title)
        lay.addWidget(sub)
        self._restyle()

    def _restyle(self):
        border = theme.ACCENT if self._hover else theme.BORDER
        bg = theme.ACCENT_SOFT if self._hover else theme.BG_CARD
        self.setStyleSheet(
            f"QFrame#DropZone {{ background:{bg}; border:2px dashed {border};"
            f" border-radius:14px; }}")

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.clicked.emit()

    def dragEnterEvent(self, ev: QDragEnterEvent):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()
            self._hover = True
            self._restyle()

    def dragLeaveEvent(self, _ev):
        self._hover = False
        self._restyle()

    def dropEvent(self, ev: QDropEvent):
        self._hover = False
        self._restyle()
        paths: List[str] = []
        for url in ev.mimeData().urls():
            p = url.toLocalFile()
            if not p:
                continue
            if os.path.isdir(p):
                for root, _dirs, names in os.walk(p):
                    paths.extend(os.path.join(root, n) for n in names)
            else:
                paths.append(p)
        if paths:
            self.filesDropped.emit(paths)
            ev.acceptProposedAction()


def card(title: str = "") -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("Card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(18, 16, 18, 18)
    lay.setSpacing(10)
    if title:
        lbl = QLabel(title.upper())
        lbl.setObjectName("SectionHdr")
        lay.addWidget(lbl)
    return frame, lay
