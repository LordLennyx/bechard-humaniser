# -*- coding: utf-8 -*-
"""Deux defauts de fidelite au document, tous deux trouves sur un rapport reel.

1. **Lecture des PDF.** La colonne de texte etait deduite avec ``min(x0)`` sur
   tous les blocs de la page. Un seul element pleine largeur - en-tete, pied de
   page, tableau - ramenait la marge gauche a zero, et le test de colonne
   rejetait ensuite chaque paragraphe. Un rapport de 109 pages donnait zero
   bloc modifiable : l'application le declarait vide.

2. **Images Word.** ``run.text = ...`` remplace TOUS les enfants du run par un
   noeud de texte. Un run portant une image inline la perdait donc des qu'on y
   reecrivait : cinq figures sur dix-huit disparaissaient sans un mot.

Une troisieme correction a ete tentee puis retiree : ne noter que les
paragraphes reconnus comme de la prose. Elle supprimait bien un faux positif,
mais faisait retomber TOUT document reel a 3 % - la note ne distinguait plus
rien. Voir le commentaire en tete de bh/core/metrics.py.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from bh.core import metrics as M

resultats = []


def check(nom, condition, detail=""):
    resultats.append((nom, bool(condition)))
    print(f"  {'OK  ' if condition else 'ECHEC'}  {nom}" + (f"   {detail}" if detail else ""))


PROSE = (
    "L'analyse structuree des donnees des agences, associee a une methode "
    "automatique de detection d'anomalies, permet d'obtenir une vision claire "
    "de l'activite et d'identifier les operations inhabituelles."
)

PARAGRAPHES = [
    PROSE,
    "La population de l'etude est constituee des acteurs intervenant dans le "
    "fonctionnement, la gestion et la supervision des activites d'une "
    "institution de microfinance implantee en zone urbaine.",
    "Les entretiens ont ete menes aupres de douze agents, sur trois sites "
    "differents, entre mars et juin, puis retranscrits mot pour mot avant "
    "d'etre codes.",
    "Cette approche presente une limite : les donnees collectees dependent de "
    "la memoire des personnes interrogees, et rien ne garantit qu'elles "
    "couvrent les periodes de forte activite.",
    "Le tableau de bord affiche les operations du jour, celles de la semaine "
    "ecoulee, et signale toute transaction dont le montant depasse de trois "
    "fois la moyenne observee sur le compte concerne.",
    "Nous avons retenu ce modele parce qu'il tolere les valeurs manquantes, "
    "frequentes dans les relevés d'agence, sans qu'il faille imputer quoi que "
    "ce soit.",
]

STRUCTURE = [
    "UNIVERSITE DE YAOUNDE I",
    "ECOLE NATIONALE SUPERIEURE POLYTECHNIQUE",
    "2.\tProblematique de l'etude\t3",
    "TABLE DES MATIERES ............................ 4",
    "Tableau 1.2 : Synthese de l'etat de l'art .......... 27",
    "Outils de l'etude",
    "DEDICACE",
]


def main():
    print("\n1. Colonne de texte d'un PDF, robuste aux debordements")
    import fitz

    chemin = os.path.join(os.environ.get("TEMP", "."), "bh_colonne.pdf")
    doc_pdf = fitz.open()
    for _ in range(3):
        page = doc_pdf.new_page()
        # Corps de texte a x=85, plus un en-tete pleine largeur a x=14 :
        # c'est exactement ce qui faussait la detection.
        page.insert_textbox(fitz.Rect(14, 20, 580, 40),
                            "En-tete du document sur toute la largeur",
                            fontsize=9)
        page.insert_textbox(fitz.Rect(85, 60, 520, 700),
                            (PROSE + " ") * 6, fontsize=12)
    doc_pdf.save(chemin)
    doc_pdf.close()

    from bh.io.pdf import PdfAdapter

    ad = PdfAdapter(chemin)
    ad.open()
    col_left, col_width = ad._text_column()
    check("la marge gauche suit le corps de texte, pas l'en-tete",
          70 <= col_left <= 100, f"x0 = {col_left:.0f}")
    unites = ad.units()
    modifiables = [u for u in unites if u.editable and u.text.strip()]
    check("les paragraphes du corps restent modifiables", len(modifiables) > 0,
          f"{len(modifiables)} bloc(s) sur {len(unites)}")
    ad.close()
    try:
        os.remove(chemin)
    except OSError:
        pass

    print("\n2. Une figure survit a la reecriture de son paragraphe")
    # ``run.text = ...`` remplace TOUS les enfants du run par du texte : une
    # image inline logee dans le meme run disparaissait sans un mot. Sur un
    # rapport reel, cinq figures sur dix-huit etaient perdues.
    import docx
    from docx.shared import Inches
    from bh.io.office import _rewrite_runs

    chemin = os.path.join(os.environ.get("TEMP", "."), "bh_figure.docx")
    image = os.path.join(os.environ.get("TEMP", "."), "bh_point.png")
    with open(image, "wb") as fh:
        # Un PNG 1x1 valide, ecrit en dur pour ne dependre d'aucune ressource.
        fh.write(bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
            "890000000a49444154789c6360000002000100fdff03fa0000000049454e44ae"
            "426082"))
    d = docx.Document()
    p = d.add_paragraph()
    p.add_run("Voici le texte introductif de ce paragraphe illustre. ")
    p.add_run().add_picture(image, width=Inches(0.4))
    d.save(chemin)

    d2 = docx.Document(chemin)
    para = d2.paragraphs[0]
    ecrit = _rewrite_runs(list(para.runs), "Voici un autre texte introductif.")
    d2.save(chemin)

    import zipfile

    with zipfile.ZipFile(chemin) as z:
        xml = z.read("word/document.xml").decode("utf8", "replace")
    check("le paragraphe a bien ete reecrit", ecrit)
    check("la figure est toujours la", xml.count("<w:drawing>") == 1)
    check("le nouveau texte est en place", "un autre texte" in xml)
    for f in (chemin, image):
        try:
            os.remove(f)
        except OSError:
            pass

    print("\n3. La note distingue encore un document genere d'un document humain")
    # Le garde-fou qui manquait.
    #
    # Une modification de la notation - ne mesurer que les paragraphes reconnus
    # comme de la prose - a fait retomber TOUS les documents reels a 3 %. Les
    # tests de l'epoque ne l'ont pas vu : ils portaient sur des extraits de 130
    # a 350 mots, satures de marqueurs, qui restent a 100 % quoi qu'on fasse.
    # Il faut donc noter de vrais documents, longs, des deux classes.
    from bh.core.engine import analyze
    from bh import io as bhio

    def score_document(chemin):
        adaptateur = bhio.open_document(chemin)
        try:
            texte = "\n\n".join(u.text for u in adaptateur.units() if u.editable)
        finally:
            adaptateur.close()
        return analyze(texte)[0]

    racine = os.path.dirname(os.path.abspath(__file__))
    genere = os.path.join(racine, "fixtures", "ia_memoire.docx")
    if os.path.exists(genere):
        note = score_document(genere)
        check("un memoire entierement genere reste au-dessus de 60 %",
              note >= 60.0, f"{note:.1f} %")

    humains = []
    for dossier in ("human", "human_fr"):
        d = os.path.join(os.path.dirname(racine), "calib", dossier)
        if not os.path.isdir(d):
            continue
        for nom in sorted(os.listdir(d)):
            if nom.endswith(".txt"):
                t = open(os.path.join(d, nom), encoding="utf-8",
                         errors="replace").read()
                if len(M.words(t)) >= 400:
                    humains.append(analyze(t)[0])
    if humains:
        check("aucun texte humain au-dessus de 30 %", max(humains) <= 30.0,
              f"maximum {max(humains):.1f} % sur {len(humains)} textes")
        # Sans cet ecart, la note ne sert a rien meme si les deux bornes
        # ci-dessus sont respectees.
        if os.path.exists(genere):
            check("l'ecart entre les deux classes depasse 50 points",
                  note - max(humains) > 50.0,
                  f"{note - max(humains):.1f} points")

    rates = [n for n, ok in resultats if not ok]
    print(f"\n{'=' * 62}")
    print(f"{len(resultats) - len(rates)}/{len(resultats)} verifications passees")
    if rates:
        print("ECHECS : " + ", ".join(rates))
    return 1 if rates else 0


if __name__ == "__main__":
    raise SystemExit(main())
