# Bechard Humaniser

**Lennyx IT** · v1.0.0 · Application Windows

Bechard Humaniser prend un document, en retire les marques d'écriture
automatique, et rend le **même document** — mêmes styles, même mise en page,
mêmes tableaux, mêmes images. Seuls les mots changent.

Tout se passe sur la machine. Aucun texte n'est envoyé sur Internet, aucun
compte n'est nécessaire, aucune clé d'API n'existe dans le produit.

> Logiciel commercial. Le code est publié pour consultation ; il n'est pas
> libre de droits. Voir [Licence](#licence).

---

## Le principe : nettoyer, pas réécrire

La plupart des « humaniseurs » réécrivent les phrases. C'est une mauvaise idée :
la réécriture abîme le sens, casse l'accord grammatical, et introduit des
erreurs que l'auteur ne verra pas avant qu'il soit trop tard.

BH fait l'inverse. Il **identifie** les marques d'origine machine, puis il les
**retire** :

| Marque | Exemple |
|---|---|
| Vocabulaire type | *leverage*, *robuste*, *paysage en constante évolution* |
| Tournures de remplissage | *il est important de noter que*, *dans le monde d'aujourd'hui* |
| Connecteurs en tête de phrase | *De plus*, *En outre*, *Par ailleurs* |
| Ponctuation typographique | tirets cadratins, guillemets courbes, espaces insécables |
| Caractères invisibles | espaces de largeur nulle laissées par certains modèles |

L'ordre des mots n'est pas touché. Ce qui reste est votre texte.

---

## Ce qui a été mesuré

Le développement a été guidé par la mesure, pas par l'intuition. Trois
résultats méritent d'être connus parce qu'ils contredisent le discours
habituel — le détail est dans [FINDINGS.md](FINDINGS.md).

**1. Un détecteur local équivalent à GPTZero n'est pas réalisable.**
La perplexité GPT-2 tourne à l'envers sur du texte moderne : le Wikipedia
humain obtient 0,377 de probabilité au premier rang contre 0,305 pour du texte
de modèle — AUC 0,46, c'est-à-dire le hasard. Six détecteurs publics ont été
testés ; trois attribuent 100 % « IA » à du Conan Doyle de 1892. ZeroGPT
lui-même donne 87 % à Conan Doyle et 71 % à Wikipedia.

**2. Nettoyer vaut exactement réécrire, sans les dégâts.**
Sur le même document : 100 % → 3 % dans les deux cas. La réécriture n'apportait
rien de plus que la suppression des marqueurs, et coûtait des erreurs
d'accord.

**3. Le GPU est plus lent que le processeur ici.**
DirectML a été mesuré sur une RTX 4050 : 72 ms par phrase contre 25 ms sur
CPU, et le processus tombe sur une corruption de tas lorsque plusieurs
sessions travaillent en parallèle. GPT-2 small est trop petit pour amortir la
latence de lancement des noyaux. Le réglage CPU retenu — 6 workers × 4 fils —
fait 8,8 s là où le pire réglage fait 18,8 s, pour une sortie identique.

---

## Formats acceptés

Word, PDF, PowerPoint, Excel, OpenDocument, RTF, EPUB, HTML, Markdown, CSV,
texte brut, et une vingtaine d'autres — 33 extensions au total, jusqu'à 1 Go
par fichier.

La préservation de la mise en page se fait au niveau du *run* pour les formats
OOXML, et par redécoupage-réinsertion pour le PDF. Un PDF scanné ne contient
pas de texte : l'application le signale au lieu d'échouer en silence.

---

## Architecture

```
bh/
  core/      moteur : mesure, nettoyage, garde-fous sémantiques, matériel
  io/        lecture-écriture par format, mise en page préservée
  lexicon/   marqueurs FR et EN, accord en genre
  licensing/ vérification de licence Ed25519, empreinte machine
  ui/        interface PySide6, écran unique
  models/    GPT-2 et MiniLM au format ONNX (non versionnés, 565 Mo)
  pipeline.py  orchestration, parallélisme, annulation
calib/       bancs d'essai et études de calibration
tests/       tests de bout en bout, tous formats
build/       recettes PyInstaller et script d'installation Inno Setup
```

### Garde-fous

Une modification n'est retenue que si elle passe trois contrôles :

- **invariants** — les négations, nombres, directions et modalités doivent
  former le même multiensemble avant et après ;
- **dérive sémantique** — similarité cosinus MiniLM au-dessus d'un seuil ;
- **cohérence de paragraphe** — un contrôle de composition qui rattrape les
  dégâts n'apparaissant qu'après plusieurs passes.

Toute unité qui échoue revient à son état d'origine.

---

## Installation depuis les sources

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m spacy download en_core_web_sm
.venv\Scripts\python -m spacy download fr_core_news_sm
```

Les modèles ONNX ne sont pas versionnés (565 Mo). Récupérez-les avec :

```bash
.venv\Scripts\python outils\telecharger_modeles.py
```

Lancement :

```bash
.venv\Scripts\python -m bh.ui.app
```

L'application exige une licence signée. En développement, `BH_PUBLIC_KEY` et
`BH_LICENSE_DIR` permettent de travailler sans toucher à une installation
réelle.

### Compilation

```bash
.venv\Scripts\python -m PyInstaller build\bh.spec --noconfirm
ISCC.exe build\setup.iss
```

---

## Tests

```bash
.venv\Scripts\python -m bh.ui.app --selftest    # contrôle du binaire figé
.venv\Scripts\python tests\test_roundtrip.py    # tous les formats
.venv\Scripts\python tests\test_doc_flow.py     # parcours complet de l'écran
```

Le contrôle intégré exerce l'interface graphique, pas seulement le moteur :
une version antérieure a été livrée avec une erreur de syntaxe dans la fenêtre
principale, tous les contrôles au vert et l'application morte au lancement.
Un contrôle qui ne sait pas voir une fenêtre cassée n'est pas un contrôle.

---

## Licence

© Lennyx IT. Tous droits réservés.

Ce dépôt est publié pour consultation. Il ne confère aucun droit d'utilisation,
de reproduction, de modification ni de redistribution du logiciel ou de son
code. L'usage de l'application est régi par les conditions fournies avec le
produit.

Les modèles utilisés — GPT-2 et all-MiniLM-L6-v2 — appartiennent à leurs
auteurs respectifs et conservent leurs propres licences.
