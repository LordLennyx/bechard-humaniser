"""Command-line interface.

    bh                          launch the desktop app
    bh doc1.docx doc2.pdf       humanise files
    bh --analyse report.pdf     score without rewriting
    bh --text "some text"       humanise a string, print to stdout
"""

from __future__ import annotations

import argparse
import os
import sys

from bh import io as bhio
from bh.core import metrics
from bh.core.engine import Humanizer, Options, analyze
from bh.pipeline import Pipeline, Progress
from bh.version import APP_NAME, VENDOR, __version__


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bh", description=f"{APP_NAME} - {VENDOR}")
    p.add_argument("files", nargs="*", help="documents to humanise")
    p.add_argument("-o", "--out-dir", help="output folder")
    p.add_argument("-s", "--strength", type=float, default=0.75,
                   help="0.15-1.0 (default 0.75)")
    p.add_argument("-p", "--passes", type=int, default=4)
    p.add_argument("-t", "--target", type=float, default=12.0)
    p.add_argument("-l", "--language", default="auto", choices=["auto", "en", "fr"])
    p.add_argument("-r", "--register", default="auto",
                   choices=["auto", "formal", "neutral", "casual"])
    p.add_argument("--analyse", "--analyze", action="store_true",
                   dest="analyse", help="score only, do not rewrite")
    p.add_argument("--text", help="humanise this string instead of a file")
    p.add_argument("--no-guard", action="store_true",
                   help="disable the semantic similarity guard (not advised)")
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--formats", action="store_true",
                   help="list supported extensions and exit")
    p.add_argument("--version", action="version",
                   version=f"{APP_NAME} {__version__} ({VENDOR})")
    return p


def options_from(args) -> Options:
    return Options(
        language=args.language,
        register=args.register,
        strength=max(0.05, min(1.0, args.strength)),
        max_passes=max(1, args.passes),
        target_score=args.target,
        use_embeddings=not args.no_guard,
        seed=args.seed,
    )


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    if args.formats:
        print(" ".join(bhio.supported_extensions()))
        return 0

    # La ligne de commande est soumise a la meme licence que l'interface.
    # Sans ce controle elle constituerait un contournement : tout le moteur est
    # accessible ici, et il aurait suffi d'appeler ce module pour se passer de
    # l'ecran d'activation.
    from bh.licensing import license as lic_mod
    from bh.licensing.fingerprint import pretty_fingerprint

    active, message, _lic = lic_mod.status()
    if not active:
        sys.stderr.write(
            f"Licence : {message}\n"
            f"Empreinte de ce poste : {pretty_fingerprint()}\n"
            f"Lancez l'application pour saisir votre cle de licence.\n")
        return 2

    if args.text is not None:
        if args.analyse:
            score, m = analyze(args.text, args.language)
            print(f"AI score: {score:.1f} ({metrics.label(score)})")
            return 0
        out, rep = Humanizer(options_from(args)).humanize(args.text)
        sys.stdout.write(out + "\n")
        sys.stderr.write(
            f"[{rep.original_score:.1f} {rep.label_before}] -> "
            f"[{rep.final_score:.1f} {rep.label_after}]  "
            f"{rep.passes} pass(es), {rep.language}\n")
        return 0

    if not args.files:
        from bh.ui.app import main as gui

        return gui([sys.argv[0]])

    if args.analyse:
        for path in args.files:
            try:
                with bhio.open_document(path) as doc:
                    text = "\n\n".join(u.text for u in doc.units() if u.editable)
                score, _m = analyze(text, args.language)
                print(f"{score:6.1f}  {metrics.label(score):13s}  {path}")
            except Exception as exc:
                print(f"    --  ERROR         {path}: {exc}")
        return 0

    def show(frac: float, msg: str):
        bar = "#" * int(frac * 28)
        sys.stderr.write(f"\r  [{bar:<28}] {frac * 100:5.1f}%  {msg[:44]:<44}")
        sys.stderr.flush()

    pipe = Pipeline(options_from(args))
    failures = 0
    for path in args.files:
        print(f"\n{os.path.basename(path)}")
        res = pipe.humanize_file(path, None if not args.out_dir else None,
                                 Progress(show))
        sys.stderr.write("\r" + " " * 90 + "\r")
        if res.ok and not res.skipped_reason:
            print(f"  {res.score_before:.1f} -> {res.score_after:.1f}  "
                  f"({res.label_before} -> {res.label_after})")
            print(f"  {res.units_rewritten}/{res.units_total} blocks, "
                  f"{res.words:,} words, {res.elapsed:.1f}s")
            print(f"  -> {res.output}")
        elif res.ok:
            print(f"  skipped: {res.skipped_reason}")
        else:
            failures += 1
            print(f"  ERROR: {res.message}")
        for w in res.warnings:
            print(f"  note: {w}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
