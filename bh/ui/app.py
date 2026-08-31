"""Application entry point."""

from __future__ import annotations

import os
import sys


def _make_icon():
    """Draw the BH mark at runtime so no binary asset has to ship."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap

    from bh.ui import theme

    icon = QIcon()
    for size in (16, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.ACCENT_DEEP))
        r = size * 0.14
        p.drawRoundedRect(QRectF(0, 0, size, size), r, r)
        p.setPen(QColor("#ffffff"))
        f = QFont("Segoe UI", int(size * 0.44))
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, "BH")
        p.end()
        icon.addPixmap(pm)
    return icon


def _selftest() -> int:
    """Headless check that the frozen bundle really works.

    A windowed PyInstaller build has no console, so a missing hidden import
    shows up as a silent exit rather than a traceback.  This writes a report
    next to the executable instead.
    """
    import io
    import traceback

    base = os.path.dirname(sys.executable if getattr(sys, "frozen", False)
                           else os.path.abspath(__file__))
    log = os.path.join(base, "selftest.log")
    lines = []
    ok = True

    def check(name, fn):
        nonlocal ok
        try:
            lines.append(f"[ OK ] {name}: {fn()}")
        except Exception as exc:
            ok = False
            lines.append(f"[FAIL] {name}: {type(exc).__name__}: {exc}")
            lines.append(traceback.format_exc())

    lines.append(f"frozen={getattr(sys, 'frozen', False)}  base={base}")

    from bh.core import lm

    def model_files():
        """Les modeles doivent etre la, et le controle doit tomber sinon.

        Ce controle se contentait d'afficher ``lm.status()`` : il passait au
        vert avec un paquet depourvu de modeles, parce que leur absence
        degrade en silence.  Une compilation interrompue a ainsi produit un
        installeur sans les 575 Mo de modeles, valide par un selftest PASS.
        """
        etat = lm.status()
        manquants = [nom for nom in ("gpt2", "minilm") if not etat.get(nom)]
        if manquants:
            raise RuntimeError(
                f"modeles absents : {', '.join(manquants)} — "
                f"cherches dans {etat.get('models_dir')}")
        return etat

    check("model files", model_files)

    def gpt2_perplexity():
        valeur = lm.scorer().mean_nll(
            "The quick brown fox jumps over the lazy dog every single morning.")
        # NaN signifie « modele indisponible » : round() l'accepterait sans
        # broncher et le controle passerait.
        if valeur != valeur:
            raise RuntimeError("GPT-2 ne rend aucune valeur (modele absent ?)")
        return round(valeur, 3)

    check("gpt2 perplexity", gpt2_perplexity)
    check("minilm similarity", lambda: round(lm.embedder().similarity(
        "The cat sat on the mat.", "A cat was sitting on the rug."), 3))

    from bh.core.engine import Humanizer, Options, nlp_for
    check("spacy en", lambda: type(nlp_for("en")).__name__)
    check("spacy fr", lambda: type(nlp_for("fr")).__name__)

    def run_engine():
        text = ("In today's rapidly evolving digital landscape, it is important "
                "to note that organizations must leverage robust frameworks "
                "that facilitate seamless integration. Moreover, this "
                "comprehensive approach plays a crucial role in fostering "
                "innovation across diverse teams.")
        out, rep = Humanizer(Options(strength=0.75, max_passes=3, seed=1)).humanize(text)
        return f"{rep.original_score:.1f} -> {rep.final_score:.1f} | {out[:70]}..."

    check("engine", run_engine)

    from bh import io as bhio
    check("formats", lambda: len(bhio.supported_extensions()))

    # The GUI must be exercised here, not just the engine.
    #
    # An earlier build shipped with a syntax error in main_window.py.  Every
    # check above passed, this script reported PASS, and the application then
    # died on launch with "No module named 'bh.ui.main_window'" - PyInstaller
    # had silently dropped the module it could not compile.  A self-test that
    # cannot catch a broken window is not a self-test.
    def build_window():
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication

        from bh.ui import theme
        from bh.ui.main_window import MainWindow

        from bh.ui.settings_dialog import SettingsDialog

        app = QApplication.instance() or QApplication([])
        app.setStyleSheet(theme.STYLESHEET)
        win = MainWindow()
        win.setAttribute(Qt.WA_DontShowOnScreen, True)
        win.show()
        app.processEvents()

        # Walk the three states the single-screen flow can be in, so a broken
        # one cannot ship silently.
        win.editor.setPlainText("Un texte de test suffisamment long pour que "
                                "l'application accepte de l'analyser sans "
                                "protester, avec plusieurs phrases.")
        app.processEvents()
        win.score_before = 90.0
        win.dial.set_score(90.0, animate=False)
        win._show_result(20.0)
        app.processEvents()

        dlg = SettingsDialog(win.settings, win)
        dlg.setAttribute(Qt.WA_DontShowOnScreen, True)
        dlg.show()
        app.processEvents()
        dlg.close()
        win.close()
        return "ecran principal + reglages rendus"

    check("desktop UI", build_window)

    def licensing():
        """Chaine complete : empreinte, signature, verification, refus.

        Le module ``cryptography`` embarque des bibliotheques natives ; s'il
        manquait dans le paquet, l'application se lancerait puis refuserait
        toute cle, sans expliquer pourquoi.

        La cle de controle est fabriquee ici directement, sans passer par
        ``bh.licensing.signer`` : ce module appartient au generateur de cles et
        ne fait pas partie de ce qui est distribue.
        """
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey)

        from bh.licensing import license as lic_mod
        from bh.licensing.fingerprint import machine_fingerprint

        fp = machine_fingerprint()
        priv = Ed25519PrivateKey.generate()
        pub = priv.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw).hex()
        sample = lic_mod.License(licensee="Selftest", machine=fp,
                                 issued="2026-01-01", edition="Standard",
                                 serial="BH-TEST-TEST-TEST")
        payload = sample.payload()
        key = lic_mod.format_key(payload, priv.sign(payload))

        previous = os.environ.get("BH_PUBLIC_KEY")
        os.environ["BH_PUBLIC_KEY"] = pub
        try:
            good = lic_mod.verify(key, machine=fp).licensee
            try:
                lic_mod.verify(key, machine="0" * 20)
                refused = False
            except lic_mod.LicenseError:
                refused = True
        finally:
            if previous is None:
                os.environ.pop("BH_PUBLIC_KEY", None)
            else:
                os.environ["BH_PUBLIC_KEY"] = previous

        if good != "Selftest" or not refused:
            raise RuntimeError("la verification de licence ne se comporte pas "
                               "comme prevu")
        embedded = lic_mod.public_key_hex()
        return (f"empreinte {fp} · signature verifiee · autre poste refuse · "
                f"cle publique embarquee : {'oui' if embedded else 'non (build de developpement)'}")

    check("licensing", licensing)

    def activation_window():
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication

        from bh.ui.activation_dialog import ActivationDialog

        app = QApplication.instance() or QApplication([])
        dlg = ActivationDialog(current_error="Contrôle du rendu.")
        dlg.setAttribute(Qt.WA_DontShowOnScreen, True)
        dlg.show()
        app.processEvents()
        dlg.close()
        return "fenetre d'activation rendue"

    check("activation UI", activation_window)

    def roundtrip():
        import tempfile
        import docx
        tmp = tempfile.mkdtemp()
        src = os.path.join(tmp, "t.docx")
        d = docx.Document()
        d.add_paragraph("In today's rapidly evolving digital landscape, it is "
                        "important to note that organizations must leverage "
                        "robust frameworks that facilitate seamless integration "
                        "of these cutting-edge technologies.")
        d.save(src)
        from bh.pipeline import Pipeline
        res = Pipeline(Options(strength=0.7, max_passes=2, seed=1)).humanize_file(src)
        return f"{res.ok} {res.score_before:.1f}->{res.score_after:.1f} {os.path.basename(res.output)}"

    check("docx pipeline", roundtrip)

    lines.append("RESULT: " + ("PASS" if ok else "FAIL"))
    io.open(log, "w", encoding="utf-8").write("\n".join(lines))
    return 0 if ok else 1


def _ensure_licensed() -> bool:
    """Bloque le lancement tant qu'aucune licence valable n'est installee.

    Aucune exception : sans licence signee par l'editeur, l'application ne
    s'ouvre pas.  Une version anterieure laissait passer les compilations
    depourvues de cle publique, au motif qu'il n'y avait alors rien a verifier ;
    c'etait une porte ouverte, puisqu'il suffisait d'effacer un fichier pour
    deverrouiller le produit.

    Pendant le developpement, ``BH_PUBLIC_KEY`` et ``BH_LICENSE_DIR`` permettent
    de travailler sans toucher a l'installation reelle.
    """
    from bh.licensing import license as lic_mod

    active, message, _lic = lic_mod.status()
    if active:
        return True

    from bh.ui.activation_dialog import ActivationDialog

    dlg = ActivationDialog(current_error="" if "Aucune licence" in message
                           else message)
    return bool(dlg.exec())


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)

    if "--selftest" in argv:
        return _selftest()

    # Qt must not try to talk to a high-DPI-unaware desktop scaling mode.
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from bh.ui import theme
    from bh.ui.main_window import MainWindow
    from bh.version import APP_NAME, VENDOR, __version__

    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(VENDOR)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.STYLESHEET)
    app.setWindowIcon(_make_icon())

    if not _ensure_licensed():
        return 0

    win = MainWindow()
    win.show()

    # Files passed on the command line land straight in the queue.
    extras = [a for a in argv[1:] if os.path.isfile(a)]
    if extras:
        win.add_files(extras)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
