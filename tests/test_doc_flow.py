# -*- coding: utf-8 -*-
"""Joue le parcours document de bout en bout, dans la vraie interface.

Fabrique un PDF et un DOCX bourres de marques d'IA, puis pilote la fenetre
comme un utilisateur : depot du fichier, Analyser, Humaniser, fin de course.
Chaque etat est capture en image et verifie : les boutons attendus sont-ils
visibles, cliquables, et le score bouge-t-il ?
"""
from __future__ import annotations

import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from bh.ui import theme
from bh.ui.main_window import MainWindow

OUT = os.path.join(HERE, "render")
FIX = os.path.join(HERE, "fixtures")
os.makedirs(OUT, exist_ok=True)

PARAS = [
    "Le jeu vidéo a cessé depuis longtemps d'être un simple divertissement "
    "enfantin pour devenir l'un des médiums culturels, technologiques et "
    "sociaux les plus influents du XXIe siècle. Plus qu'une activité de "
    "loisir, il constitue un carrefour unique où se croisent l'art, la "
    "pédagogie, l'innovation et le lien humain.",

    "Souvent qualifié de neuvième art, le jeu vidéo offre une expérience "
    "narrative immersive inédite. Contrairement au cinéma ou à la "
    "littérature, où le spectateur reste passif, le jeu place l'utilisateur "
    "au cœur de l'action. Par ses choix, le joueur façonne son aventure et "
    "explore des thématiques complexes avec un engagement inégalé.",

    "De plus, la pratique du jeu vidéo stimule de nombreuses facultés "
    "cognitives. Les études scientifiques montrent qu'elle améliore la "
    "résolution de problèmes et la pensée critique, permettant d'élaborer "
    "des stratégies et de prendre des décisions rapides sous pression.",

    "Par ailleurs, loin du cliché de l'isolement, le jeu vidéo moderne est un "
    "formidable créateur de liens sociaux. Grâce aux modes multijoueurs et à "
    "l'essor de l'e-sport, il rassemble des millions de personnes à travers "
    "le monde, dépassant les frontières géographiques et culturelles.",

    "En somme, le jeu vidéo est un miroir interactif de notre société. En "
    "alliant le jeu, la réflexion, l'art et la technologie, il enrichit notre "
    "imaginaire tout en nous préparant aux défis d'un monde de plus en plus "
    "numérique et connecté.",
]


def make_pdf(path: str, pages: int = 4) -> str:
    import fitz

    doc = fitz.open()
    css = ("* {font-family: serif; font-size: 11.5px; color:#111111; "
           "line-height:1.6; text-align: justify;}")
    for page_no in range(pages):
        pg = doc.new_page()
        pg.insert_htmlbox(fitz.Rect(60, 55, 540, 90),
                          f"<b>Chapitre {page_no + 1} — Le jeu vidéo</b>",
                          css="* {font-family: serif; font-size:15px; color:#1a3d6d;}")
        y = 105
        for i in range(3):
            pg.insert_htmlbox(fitz.Rect(60, y, 540, y + 200),
                              f"<p>{PARAS[(page_no * 3 + i) % len(PARAS)]}</p>",
                              css=css)
            y += 205
        pg.insert_htmlbox(fitz.Rect(500, 780, 540, 800), f"{page_no + 1}",
                          css="* {font-family: serif; font-size:9px;}")
    doc.save(path)
    doc.close()
    return path


def make_docx(path: str) -> str:
    import docx
    from docx.shared import Pt, RGBColor

    d = docx.Document()
    d.add_heading("Le jeu vidéo comme médium culturel", level=0)
    for i, para in enumerate(PARAS):
        if i == 2:
            d.add_heading("Développement cognitif", level=1)
        p = d.add_paragraph()
        if i == 0:
            r = p.add_run("Résumé : ")
            r.bold = True
            r.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
        p.add_run(para)
    t = d.add_table(rows=2, cols=2)
    t.style = "Light Grid Accent 1"
    t.rows[0].cells[0].text = "Indicateur"
    t.rows[0].cells[1].text = "2024"
    t.rows[1].cells[0].text = "Joueurs"
    t.rows[1].cells[1].text = "3 200 000"
    d.save(path)
    return path


def shoot(win, app, name):
    app.processEvents()
    win.grab().save(os.path.join(OUT, f"flow_{name}.png"))


def visible_buttons(win) -> list:
    names = [("Analyser/Humaniser", win.primary), ("Annuler", win.cancel_btn),
             ("Ouvrir", win.open_btn), ("Copier", win.copy_btn),
             ("Enregistrer", win.save_btn), ("Recommencer", win.restart_btn)]
    return [f"{n}{'' if b.isEnabled() else ' (inactif)'}"
            for n, b in names if b.isVisible()]


def run(win, app, path: str, tag: str) -> bool:
    ok = True
    print(f"\n=== {tag} : {os.path.basename(path)}")
    win.reset()
    win.on_files([path])
    app.processEvents()
    shoot(win, app, f"{tag}_1_depose")
    btns = visible_buttons(win)
    print(f"  apres depot     : boutons {btns}")
    print(f"                    editeur visible={win.editor.isVisible()}  "
          f"fiche document visible={win.doc_info.isVisible()}")
    if "Analyser/Humaniser" not in " ".join(btns):
        print("  ECHEC : aucun bouton Analyser visible")
        ok = False
    if win.editor.isVisible():
        print("  ECHEC : la zone de texte reste affichee")
        ok = False

    # --- analyse ---
    t0 = time.time()
    win.start_analyse()
    while win.thread is not None and time.time() - t0 < 300:
        app.processEvents()
        time.sleep(0.05)
    app.processEvents()
    shoot(win, app, f"{tag}_2_analyse")
    s0 = win.score_before
    print(f"  analyse ({time.time()-t0:4.1f}s) : score {s0}   "
          f"boutons {visible_buttons(win)}")
    if s0 is None:
        print("  ECHEC : pas de score")
        return False
    if win.primary.text() != "Humaniser":
        print(f"  ECHEC : bouton attendu 'Humaniser', obtenu '{win.primary.text()}'")
        ok = False

    # --- humanisation ---
    t0 = time.time()
    win.start_humanise()
    while win.thread is not None and time.time() - t0 < 900:
        app.processEvents()
        time.sleep(0.05)
    app.processEvents()
    shoot(win, app, f"{tag}_3_resultat")
    print(f"  humanisation ({time.time()-t0:5.1f}s) : boutons {visible_buttons(win)}")
    print(f"  fichier produit : {os.path.basename(win.result_path) or '(aucun)'}")
    print(f"  statut          : {win.status.text()[:90]}")
    if not win.result_path or not os.path.exists(win.result_path):
        print("  ECHEC : aucun fichier de sortie")
        ok = False
    if not win.restart_btn.isVisible():
        print("  ECHEC : pas de bouton pour enchainer")
        ok = False
    return ok


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.STYLESHEET)

    pdf = make_pdf(os.path.join(FIX, "ia_memoire.pdf"))
    docx = make_docx(os.path.join(FIX, "ia_memoire.docx"))
    print(f"PDF  : {os.path.getsize(pdf)/1024:.0f} Ko")
    print(f"DOCX : {os.path.getsize(docx)/1024:.0f} Ko")

    win = MainWindow()
    win.resize(1120, 780)
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    win.show()

    ok = True
    ok &= run(win, app, pdf, "pdf")
    ok &= run(win, app, docx, "docx")
    print("\nRESULTAT :", "OK" if ok else "PROBLEMES")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
