# -*- coding: utf-8 -*-
"""Un document structure ne doit pas etre pris pour du texte genere.

Deux defauts reels, tous deux causes par une statistique globale contaminee
par des elements qui ne sont pas de la prose :

1. **Notation.** Sur un rapport de 109 pages, page de garde, sommaire, titres
   et cellules de tableau etaient mesures comme des phrases. L'ecart-type des
   longueurs montait a 23,74 (plafond humain 21,00) et le document restait
   bloque a 100 % alors qu'aucune autre composante ne sortait de sa bande.

2. **Lecture des PDF.** La colonne de texte etait deduite avec ``min(x0)`` sur
   tous les blocs de la page. Un seul element pleine largeur - en-tete, pied de
   page, tableau - ramenait la marge gauche a zero, et le test de colonne
   rejetait ensuite chaque paragraphe. Le meme rapport en PDF donnait zero bloc
   modifiable : l'application le declarait vide.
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
    print("\n1. Reconnaissance de la prose")
    check("un paragraphe est de la prose", M.is_prose(PROSE))
    for ligne in STRUCTURE:
        check(f"rejete : {ligne[:40]!r}", not M.is_prose(ligne))

    print("\n2. Une enumeration reste de la prose")
    # Un paragraphe long qui se termine par un point-virgule : exiger un point
    # final ecartait des blocs de soixante mots parfaitement redigés.
    enumeration = (
        "une chambre magmatique alimentee par du magma venant du manteau et "
        "jouant le role de reservoir dans lequel le magma peut evoluer "
        "chimiquement avant de remonter vers la surface par une cheminee ;"
    )
    check("paragraphe long termine par un point-virgule", M.is_prose(enumeration),
          f"{len(M.words(enumeration))} mots")
    check("phrase courte sans ponctuation finale rejetee",
          not M.is_prose("Nature et outils de l'etude retenus"))

    print("\n3. La structure ne fausse plus les longueurs de phrase")
    # On teste le mecanisme, pas un score de bout en bout : un corpus de test
    # assez petit pour tenir dans un fichier est forcement degenere, et son
    # score ne prouve rien. La grandeur en cause est l'ecart-type des longueurs
    # de phrase, que les lignes de structure font gonfler.
    doc = "\n".join(STRUCTURE * 6 + PARAGRAPHES * 3)
    from bh.core.engine import Humanizer, Options

    h = Humanizer(Options(language="fr", use_embeddings=False))
    avec = h._measure(doc, "fr")
    sans = h._measure(M.prose_for_scoring(doc), "fr")
    check("la structure gonflait l'ecart-type des longueurs",
          sans.sd_sent_len < avec.sd_sent_len,
          f"sd_sent_len {avec.sd_sent_len:.2f} -> {sans.sd_sent_len:.2f}")

    garde = M.prose_for_scoring(doc)
    check("aucune ligne de structure ne subsiste",
          not any(ligne in garde for ligne in STRUCTURE),
          f"{len(M.words(garde))} mots retenus sur {len(M.words(doc))}")

    print("\n4. Repli quand il n'y a pas de prose")
    maigre = "Titre\nAutre titre\nEncore un titre"
    check("un texte sans prose est note tel quel",
          M.prose_for_scoring(maigre) == maigre)
    check("un texte de prose pure passe intact",
          M.prose_for_scoring(PROSE).strip() == PROSE.strip())

    print("\n5. Colonne de texte d'un PDF, robuste aux debordements")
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

    print("\n6. Une figure survit a la reecriture de son paragraphe")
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

    rates = [n for n, ok in resultats if not ok]
    print(f"\n{'=' * 62}")
    print(f"{len(resultats) - len(rates)}/{len(resultats)} verifications passees")
    if rates:
        print("ECHECS : " + ", ".join(rates))
    return 1 if rates else 0


if __name__ == "__main__":
    raise SystemExit(main())
