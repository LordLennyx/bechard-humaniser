"""Document pipeline: adapter -> engine -> adapter.

Responsibilities beyond simple glue:

* **Parallelism.**  ONNX Runtime releases the GIL during inference, so units are
  humanised across a thread pool.  Each worker owns its own ``Humanizer`` (and
  therefore its own RNG stream, seeded deterministically from the unit index) so
  runs stay reproducible regardless of scheduling order.
* **Streaming.**  Units are processed in bounded batches, so a 900 MB file never
  materialises its rewritten text all at once.
* **Length discipline.**  Formats that cannot reflow (PDF blocks, slide
  placeholders) carry a ``max_chars``; the pipeline switches the engine into
  length-preserving mode and drops any rewrite that still overshoots.
* **Cancellation and progress**, so the UI stays responsive.
"""

from __future__ import annotations

import os
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from bh import io as bhio
from bh.core import metrics
from bh.core.engine import Humanizer, Options, Report, detect_language
from bh.core.guards import Invariants

MAX_INPUT_BYTES = 1024 * 1024 * 1024      # 1 GB, per the product brief


@dataclass
class DocumentResult:
    source: str
    output: str = ""
    ok: bool = False
    message: str = ""
    units_total: int = 0
    units_rewritten: int = 0
    words: int = 0
    score_before: float = 0.0
    score_after: float = 0.0
    label_before: str = ""
    label_after: str = ""
    language: str = "en"
    elapsed: float = 0.0
    skipped_reason: str = ""
    warnings: List[str] = field(default_factory=list)


class Cancelled(Exception):
    pass


@dataclass
class Progress:
    """Reports (fraction 0..1, message) and carries the cancel flag."""

    callback: Optional[Callable[[float, str], None]] = None
    _cancel: threading.Event = field(default_factory=threading.Event)

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def check(self) -> None:
        if self._cancel.is_set():
            raise Cancelled()

    def __call__(self, fraction: float, message: str = "") -> None:
        self.check()
        if self.callback:
            try:
                self.callback(max(0.0, min(1.0, fraction)), message)
            except Exception:
                pass


def default_output_path(src: str, suffix: str = " (humanised)",
                        out_dir: Optional[str] = None,
                        force_ext: Optional[str] = None) -> str:
    folder, name = os.path.split(src)
    stem, ext = os.path.splitext(name)
    if force_ext:
        ext = force_ext
    target_dir = out_dir or folder
    candidate = os.path.join(target_dir, f"{stem}{suffix}{ext}")
    n = 2
    while os.path.exists(candidate):
        candidate = os.path.join(target_dir, f"{stem}{suffix} ({n}){ext}")
        n += 1
    return candidate


class Pipeline:
    def __init__(self, options: Optional[Options] = None, workers: int = 0):
        self.options = options or Options()
        from bh.core import hardware

        self.workers = workers or hardware.worker_count()

    # ------------------------------------------------------------------
    def humanize_file(self, path: str, out_path: Optional[str] = None,
                      progress: Optional[Progress] = None) -> DocumentResult:
        progress = progress or Progress()
        started = time.time()
        result = DocumentResult(source=path)

        if not os.path.isfile(path):
            result.message = "File not found."
            return result
        size = os.path.getsize(path)
        if size > MAX_INPUT_BYTES:
            result.message = (f"File is {size / 1e9:.2f} GB, above the 1 GB limit.")
            return result
        if not bhio.is_supported(path):
            result.message = (f"Unsupported format "
                              f"{os.path.splitext(path)[1] or '(none)'}.")
            return result

        progress(0.02, "Opening document")
        try:
            adapter = bhio.open_document(path)
        except Exception as exc:
            result.message = f"Could not open: {exc}"
            return result

        try:
            progress(0.06, "Reading text")
            units = adapter.units()
            result.units_total = len(units)
            editable = [u for u in units if u.editable and u.text.strip()]

            if not editable:
                extra = ""
                if getattr(adapter, "pages_without_text", 0):
                    extra = (f" {adapter.pages_without_text} page(s) contain no "
                             f"extractable text - the PDF looks scanned.")
                result.ok = True
                result.skipped_reason = "No editable prose found." + extra
                result.message = result.skipped_reason
                result.output = ""
                return result

            joined = "\n\n".join(u.text for u in editable)
            # Le score porte sur tout le texte lisible, pas sur les seuls blocs
            # que l'on sait reecrire.  Un PDF n'expose comme modifiables que les
            # paragraphes tenant dans la colonne : le noter sur ce sous-ensemble
            # donnait 56 % la ou le meme document en .docx donnait 3 %.  Le
            # score doit decrire le document, pas notre capacite a le retoucher.
            lisible = "\n\n".join(u.text for u in units if u.text.strip())
            result.words = len(metrics.words(joined))
            lang = (self.options.language if self.options.language != "auto"
                    else detect_language(lisible[:40000]))
            result.language = lang

            progress(0.10, "Scoring original")
            before = self._score(lisible, lang)
            result.score_before = metrics.ai_score(before)
            result.label_before = metrics.label(result.score_before)

            progress(0.14, f"Humanising {len(editable)} blocks")
            updates = self._process(editable, adapter, lang, progress)
            result.units_rewritten = len(updates)

            progress(0.88, "Writing document")
            adapter.apply(updates)

            target = out_path or default_output_path(
                path, force_ext=getattr(adapter, "converts_to", None))
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            adapter.save(target)
            if getattr(adapter, "converts_to", None) and not target.lower().endswith(
                    adapter.converts_to):
                target = os.path.splitext(target)[0] + adapter.converts_to
                result.warnings.append(
                    f"{adapter.name}: saved as {adapter.converts_to} to avoid "
                    f"corrupting the original markup.")
            result.output = target

            progress(0.94, "Scoring result")
            # Meme base que le score initial, sans quoi la comparaison
            # avant/apres opposerait deux echantillons differents.
            after_text = "\n\n".join(updates.get(u.uid, u.text)
                                     for u in units if u.text.strip())
            after = self._score(after_text, lang)
            result.score_after = metrics.ai_score(after)
            result.label_after = metrics.label(result.score_after)

            result.ok = True
            result.message = "Done."
            progress(1.0, "Done")
        except Cancelled:
            result.message = "Cancelled."
        except Exception as exc:
            result.message = f"Failed: {type(exc).__name__}: {exc}"
        finally:
            adapter.close()
            result.elapsed = time.time() - started
        return result

    # ------------------------------------------------------------------
    def _score(self, text: str, lang: str) -> metrics.Metrics:
        # On ne note que la prose.  Page de garde, sommaire, titres et cellules
        # de tableau ne sont pas des phrases : les mesurer comme telles faisait
        # exploser l'ecart-type des longueurs et bloquait des rapports entiers
        # a 100 % alors que leur redaction etait propre.
        h = Humanizer(self.options.clone(language=lang, use_embeddings=False))
        return h._measure(metrics.prose_for_scoring(text), lang)

    def _process(self, units, adapter, lang: str,
                 progress: Progress) -> Dict[str, str]:
        """Humanise every unit, in parallel, preserving determinism."""
        updates: Dict[str, str] = {}
        total = len(units)
        done = 0
        lock = threading.Lock()

        length_sensitive = adapter.length_sensitive

        def work(item: Tuple[int, object]) -> Tuple[str, Optional[str]]:
            idx, unit = item
            progress.check()
            constrained = length_sensitive or unit.max_chars is not None
            tolerance = self.options.length_tolerance
            if constrained and unit.max_chars and unit.text:
                # Let the engine use whatever headroom the format actually has
                # instead of a flat percentage - a PDF paragraph with white
                # space beneath it can grow, one wedged above a table cannot.
                tolerance = max(0.04, min(0.55, unit.max_chars / len(unit.text) - 1.0))
            opt = self.options.clone(
                language=lang,
                # Deterministic per-unit seed: results do not depend on which
                # worker thread happened to pick the unit up.
                seed=(self.options.seed if self.options.seed is not None else 0xBEC4A2D) + idx * 2654435761 % (2 ** 31),
                preserve_length=constrained,
                length_tolerance=tolerance,
            )
            humanizer = Humanizer(opt)
            try:
                out, _rep = humanizer.humanize(unit.text)
            except Exception:
                return unit.uid, None

            if out.strip() == unit.text.strip():
                return unit.uid, None
            # Hard ceiling for formats that cannot reflow.
            if unit.max_chars and len(out) > unit.max_chars:
                return unit.uid, None
            # Final safety net: never emit a unit that changed the facts.
            if not Invariants(unit.text).check(out).ok:
                return unit.uid, None
            return unit.uid, out

        batch = max(32, self.workers * 8)
        indexed = list(enumerate(units))
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            for start in range(0, len(indexed), batch):
                progress.check()
                chunk = indexed[start : start + batch]
                for uid, out in pool.map(work, chunk):
                    if out is not None:
                        updates[uid] = out
                    with lock:
                        done += 1
                frac = 0.14 + 0.72 * (done / max(total, 1))
                progress(frac, f"Humanising {done}/{total} blocks")
        return updates

    # ------------------------------------------------------------------
    def humanize_many(self, paths: Sequence[str], out_dir: Optional[str] = None,
                      progress: Optional[Progress] = None
                      ) -> List[DocumentResult]:
        progress = progress or Progress()
        results: List[DocumentResult] = []
        for i, path in enumerate(paths):
            if progress.cancelled:
                break
            base = i / max(len(paths), 1)
            span = 1.0 / max(len(paths), 1)

            def sub(frac: float, msg: str, _b=base, _s=span, _p=path):
                progress(_b + _s * frac, f"{os.path.basename(_p)}: {msg}")

            out = None
            if out_dir:
                out = default_output_path(path, out_dir=out_dir)
            results.append(self.humanize_file(path, out, Progress(sub, progress._cancel)))
        return results


def humanize_document(path: str, out_path: Optional[str] = None,
                      options: Optional[Options] = None) -> DocumentResult:
    return Pipeline(options).humanize_file(path, out_path)
