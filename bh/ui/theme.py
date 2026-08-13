"""Identite visuelle Lennyx IT pour Bechard Humaniser.

Theme clair : fond blanc casse, cartes blanches, ombres douces, un bleu franc
comme couleur d'accent.
"""

from __future__ import annotations

# --- palette ---------------------------------------------------------------
BG          = "#f4f7fb"      # fond de fenetre
BG_CARD     = "#ffffff"      # cartes
BG_SOFT     = "#eef3fa"      # zones secondaires
BG_INPUT    = "#ffffff"
BORDER      = "#d7e0ec"
BORDER_SOFT = "#e8eef6"

TEXT        = "#152238"
TEXT_DIM    = "#5a6b83"
TEXT_FAINT  = "#8b9bb0"

ACCENT      = "#1f7ae0"
ACCENT_DEEP = "#1560b4"
ACCENT_SOFT = "#e3f0ff"

GOOD        = "#12a150"
GOOD_SOFT   = "#e6f7ee"
WARN        = "#e0a800"
MID         = "#f07a1a"
BAD         = "#e03131"
BAD_SOFT    = "#fdecec"

FONT = "Segoe UI, Inter, system-ui, sans-serif"
MONO = "Cascadia Mono, Consolas, monospace"


def score_color(score: float) -> str:
    """Vert quand le texte passe pour humain, rouge quand il sent la machine."""
    if score < 20:
        return GOOD
    if score < 40:
        return "#6aa84f"
    if score < 60:
        return WARN
    if score < 80:
        return MID
    return BAD


def score_band(score: float) -> str:
    if score < 20:
        return "Texte humain"
    if score < 40:
        return "Probablement humain"
    if score < 60:
        return "Signaux mixtes"
    if score < 80:
        return "Probablement IA"
    return "Généré par IA"


STYLESHEET = f"""
* {{
    font-family: {FONT};
    font-size: 14px;
    color: {TEXT};
    outline: none;
}}
QWidget#Root, QMainWindow, QDialog {{ background: {BG}; }}

QLabel#Title      {{ font-size: 23px; font-weight: 700; color: {TEXT}; }}
QLabel#Subtitle   {{ font-size: 12px; color: {TEXT_FAINT}; }}
QLabel#SectionHdr {{ font-size: 11px; font-weight: 700; color: {TEXT_FAINT};
                     letter-spacing: 1.1px; }}
QLabel#Hint       {{ color: {TEXT_DIM}; font-size: 12px; }}
QLabel#Big        {{ font-size: 17px; font-weight: 600; }}

QFrame#Card {{
    background: {BG_CARD};
    border: 1px solid {BORDER_SOFT};
    border-radius: 14px;
}}
QFrame#Divider {{ background: {BORDER_SOFT}; max-height: 1px; border: none; }}

/* ---- boutons ---- */
QPushButton {{
    background: {BG_CARD};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 9px 18px;
    color: {TEXT};
    font-weight: 500;
}}
QPushButton:hover   {{ background: {BG_SOFT}; border-color: #bfd0e4; }}
QPushButton:pressed {{ background: #e2eaf4; }}
QPushButton:disabled {{ color: #b3bfcf; background: #f7f9fc; border-color: {BORDER_SOFT}; }}

QPushButton#Primary {{
    background: {ACCENT};
    border: 1px solid {ACCENT};
    color: #ffffff;
    font-weight: 600;
    font-size: 15px;
    padding: 12px 30px;
    border-radius: 10px;
}}
QPushButton#Primary:hover    {{ background: {ACCENT_DEEP}; border-color: {ACCENT_DEEP}; }}
QPushButton#Primary:disabled {{ background: #b9d4f2; border-color: #b9d4f2; color: #ffffff; }}

QPushButton#Success {{
    background: {GOOD}; border: 1px solid {GOOD}; color: #ffffff;
    font-weight: 600; font-size: 15px; padding: 12px 30px; border-radius: 10px;
}}
QPushButton#Success:hover {{ background: #0e8944; }}

QPushButton#Danger {{ border-color: #f1b0b0; color: {BAD}; }}
QPushButton#Danger:hover {{ background: {BAD_SOFT}; }}

QPushButton#Ghost {{ background: transparent; border: none; color: {ACCENT};
                     padding: 5px 10px; font-weight: 600; }}
QPushButton#Ghost:hover {{ color: {ACCENT_DEEP}; }}

/* ---- champs ---- */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {{
    background: {BG_INPUT};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 9px 12px;
    selection-background-color: {ACCENT_SOFT};
    selection-color: {TEXT};
}}
QPlainTextEdit {{ font-size: 14px; line-height: 150%; }}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
    border-color: {ACCENT};
}}
QComboBox, QSpinBox {{ min-height: 24px; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{
    background: {BG_CARD}; border: 1px solid {BORDER};
    selection-background-color: {ACCENT_SOFT}; selection-color: {TEXT};
    padding: 4px; outline: none;
}}
QSpinBox {{ padding-right: 22px; }}
QSpinBox::up-button, QSpinBox::down-button {{
    background: {BG_SOFT}; border: none; width: 18px;
}}
QSpinBox::up-button   {{ subcontrol-position: top right; border-top-right-radius: 8px; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; border-bottom-right-radius: 8px; }}

/* ---- curseur ---- */
QSlider::groove:horizontal {{ height: 6px; background: {BORDER}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 3px; }}
QSlider::handle:horizontal {{
    background: #ffffff; border: 2px solid {ACCENT};
    width: 16px; height: 16px; margin: -7px 0; border-radius: 10px;
}}

/* ---- progression ---- */
QProgressBar {{
    background: {BG_SOFT}; border: none;
    border-radius: 6px; height: 10px; text-align: center; color: transparent;
}}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 6px; }}

/* ---- defilement ---- */
QListWidget, QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollArea > QWidget {{ background: transparent; }}
QAbstractScrollArea {{ background: transparent; }}

QScrollBar:vertical {{ background: transparent; width: 11px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #c8d4e4; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #adbdd2; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #c8d4e4; border-radius: 5px; min-width: 30px; }}

/* ---- cases ---- */
QCheckBox {{ spacing: 9px; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border-radius: 5px;
    border: 1px solid {BORDER}; background: #ffffff;
}}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}

QToolTip {{
    background: #ffffff; color: {TEXT};
    border: 1px solid {BORDER}; padding: 8px 10px; border-radius: 8px;
}}

QStatusBar {{ background: transparent; color: {TEXT_DIM}; }}
QStatusBar::item {{ border: none; }}
"""
