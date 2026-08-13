# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Bechard Humaniser.

Two things need explicit help:

* **spaCy models** ship as installed packages with a data directory; PyInstaller
  does not follow that indirection, so the model packages are collected whole.
* **ONNX models** are plain files referenced at runtime through
  ``bh.core.lm.models_dir()``, which resolves ``sys._MEIPASS`` when frozen.

Everything else is standard.  The build is one-folder rather than one-file:
the ONNX weights are ~565 MB and a one-file build would unpack all of that to a
temp directory on every launch, adding half a minute to start-up.
"""

import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
sys.path.insert(0, ROOT)

from bh.version import APP_NAME, VENDOR, __version__  # noqa: E402

block_cipher = None

datas = []
binaries = []
hiddenimports = []

# --- our own model files ---------------------------------------------------
models = os.path.join(ROOT, "bh", "models")
for folder in ("gpt2", "minilm"):
    src = os.path.join(models, folder)
    if os.path.isdir(src):
        for name in os.listdir(src):
            datas.append((os.path.join(src, name), f"bh/models/{folder}"))

# --- documents destines a l'utilisateur ------------------------------------
# Ils sont places a la racine du dossier d'installation, pas dans _internal :
# ce sont les deux fichiers qu'un client peut vouloir ouvrir, et le script
# Inno Setup les reference (page de conditions, page d'information finale).
#
# Ils viennent de build/docs et non d'un depot manuel dans dist : PyInstaller
# efface dist a chaque compilation, et un fichier ajoute a la main disparait
# silencieusement - ce qui a deja fait echouer la compilation de l'installeur.
for nom in ("LISEZ-MOI.txt", "CONDITIONS.txt"):
    chemin = os.path.join(ROOT, "build", "docs", nom)
    if os.path.exists(chemin):
        datas.append((chemin, "."))

# --- spaCy and its language models ----------------------------------------
for pkg in ("spacy", "thinc", "srsly", "catalogue", "cymem", "preshed",
            "murmurhash", "wasabi", "blis", "confection", "spacy_legacy",
            "spacy_loggers", "weasel", "cloudpathlib", "language_data",
            "langcodes", "marisa_trie"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

for model in ("en_core_web_sm", "fr_core_news_sm"):
    try:
        d, b, h = collect_all(model)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

# --- tokenizers / onnxruntime / cryptographie -----------------------------
# ``cryptography`` porte une bibliotheque native (Rust) que PyInstaller ne
# trouve pas seul : sans elle, l'application se lance mais refuse toute
# licence, ce qui est le pire des symptomes possibles.
for pkg in ("tokenizers", "onnxruntime", "cryptography", "psutil"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

# --- document libraries with package data ---------------------------------
for pkg in ("docx", "pptx", "openpyxl", "odf", "ebooklib", "fitz",
            "charset_normalizer"):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass

hiddenimports += [m for m in collect_submodules("bh")
                  if m != "bh.licensing.signer"]
hiddenimports += [
    "cryptography.hazmat.primitives.asymmetric.ed25519",
    "cryptography.hazmat.primitives.serialization",
    "cryptography.hazmat.bindings._rust",
    "psutil", "winreg",
]
hiddenimports += [
    "docx", "pptx", "openpyxl", "fitz", "odf", "odf.opendocument", "odf.text",
    "odf.style", "ebooklib", "ebooklib.epub", "bs4", "lxml", "lxml.etree",
    "lxml._elementpath", "striprtf", "striprtf.striprtf",
    "charset_normalizer", "numpy", "httpx",
    "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets",
]

excludes = [
    # Outils de l'editeur : ils n'ont rien a faire chez un client.
    "keygen", "bh.licensing.signer",
    "tkinter", "matplotlib", "scipy", "pandas", "IPython", "jupyter",
    "notebook", "pytest", "sphinx", "torch", "tensorflow", "transformers",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
    "PySide6.QtMultimedia", "PySide6.QtQuick", "PySide6.QtQml",
    "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtBluetooth",
    "PySide6.QtPositioning", "PySide6.QtSerialPort", "PySide6.QtTest",
    "PySide6.QtSql", "PySide6.QtNetworkAuth", "PySide6.QtDesigner",
]

a = Analysis(
    [os.path.join(ROOT, "bh", "ui", "app.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Bechard Humaniser",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(ROOT, "build", "bh.ico") if os.path.exists(
        os.path.join(ROOT, "build", "bh.ico")) else None,
    version=os.path.join(ROOT, "build", "version_info.txt") if os.path.exists(
        os.path.join(ROOT, "build", "version_info.txt")) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Bechard Humaniser",
)
