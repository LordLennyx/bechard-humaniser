"""Local language-model services, ONNX Runtime only (no PyTorch).

Two models, both int8-quantised so the whole bundle stays around 150 MB:

``GPT2Scorer``
    Teacher-forced forward pass over a text, returning per-token negative
    log-likelihood.  This is the same signal every mainstream detector is built
    on (perplexity + burstiness), so optimising against it locally is the
    closest thing to optimising against the detectors themselves.

``Embedder``
    all-MiniLM-L6-v2 sentence embeddings, used purely as a *guard*: a candidate
    rewrite is rejected if it drifts too far from the meaning of the original.
    Without this guard an aggressive humaniser silently corrupts documents.

Both classes degrade gracefully: if the model files are missing, ``available``
is False and the engine falls back to its frequency-table heuristics.
"""

from __future__ import annotations

import os
import sys
import threading
from functools import lru_cache
from typing import Iterable, List, Sequence

import numpy as np

_LOG_EPS = 1e-9


def models_dir() -> str:
    """Locate the bundled models both in source and inside a PyInstaller exe."""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        cand = os.path.join(base, "bh", "models")
        if os.path.isdir(cand):
            return cand
        return os.path.join(base, "models")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models")


def _session(path: str, threads: int = 0):
    """Session ONNX calee sur la machine : GPU si present, sinon CPU."""
    import onnxruntime as ort

    from bh.core import hardware

    opts = hardware.session_options()
    if threads:
        opts.intra_op_num_threads = threads
    try:
        return ort.InferenceSession(path, opts, providers=hardware.providers())
    except Exception:
        # Un pilote GPU capricieux ne doit pas empecher l'application de
        # demarrer : on retombe sur le processeur.
        return ort.InferenceSession(path, opts,
                                    providers=["CPUExecutionProvider"])


class GPT2Scorer:
    """Per-token NLL under GPT-2, via a single teacher-forced forward pass."""

    MAX_TOKENS = 512

    def __init__(self, root: str | None = None):
        root = root or os.path.join(models_dir(), "gpt2")
        self._model_path = os.path.join(root, "model.onnx")
        self._tok_path = os.path.join(root, "tokenizer.json")
        self._sess = None
        self._tok = None
        self._lock = threading.Lock()
        self._input_names: List[str] = []
        self.available = os.path.exists(self._model_path) and os.path.exists(self._tok_path)

    # -- lazy load ---------------------------------------------------------
    def _ensure(self) -> bool:
        if self._sess is not None:
            return True
        if not self.available:
            return False
        with self._lock:
            if self._sess is not None:
                return True
            try:
                from tokenizers import Tokenizer

                self._tok = Tokenizer.from_file(self._tok_path)
                self._tok.no_padding()  # padding would corrupt the NLL average
                self._sess = _session(self._model_path)
                self._input_names = [i.name for i in self._sess.get_inputs()]
            except Exception:
                self.available = False
                return False
        return True

    def encode(self, text: str) -> List[int]:
        if not self._ensure():
            return []
        return self._tok.encode(text).ids[: self.MAX_TOKENS]

    def token_nll(self, text: str) -> np.ndarray:
        """Negative log-likelihood of each token given its prefix.

        Returns an array of length ``n_tokens - 1`` (the first token has no
        context and is therefore unscoreable).
        """
        if not self._ensure():
            return np.empty(0, dtype=np.float32)
        ids = self.encode(text)
        if len(ids) < 2:
            return np.empty(0, dtype=np.float32)

        arr = np.array([ids], dtype=np.int64)
        feeds = {}
        for name in self._input_names:
            if name == "input_ids":
                feeds[name] = arr
            elif name == "attention_mask":
                feeds[name] = np.ones_like(arr)
            elif name == "position_ids":
                feeds[name] = np.arange(arr.shape[1], dtype=np.int64)[None, :]
            elif name == "use_cache_branch":
                feeds[name] = np.array([False])
            elif name.startswith("past_key_values"):
                # merged decoder: feed empty cache
                feeds[name] = np.zeros((1, 12, 0, 64), dtype=np.float32)
        try:
            with self._lock:
                logits = self._sess.run(None, feeds)[0]
        except Exception:
            return np.empty(0, dtype=np.float32)

        logits = np.asarray(logits[0], dtype=np.float32)  # (seq, vocab)
        # log_softmax, numerically stable
        logits -= logits.max(axis=-1, keepdims=True)
        logsumexp = np.log(np.exp(logits).sum(axis=-1, keepdims=True) + _LOG_EPS)
        logprobs = logits - logsumexp

        targets = np.array(ids[1:], dtype=np.int64)
        picked = logprobs[np.arange(len(targets)), targets]
        return (-picked).astype(np.float32)

    def perplexity(self, text: str) -> float:
        nll = self.token_nll(text)
        if nll.size == 0:
            return float("nan")
        return float(np.exp(np.clip(nll.mean(), 0, 20)))

    def mean_nll(self, text: str) -> float:
        nll = self.token_nll(text)
        return float(nll.mean()) if nll.size else float("nan")

    def batch_mean_nll(self, texts: Sequence[str]) -> List[float]:
        """Mean NLL for several texts in a single forward pass.

        Right-padding is safe here: attention is causal, so tokens that come
        after a sequence's real content cannot influence the logits of the
        positions before them.  We simply slice each row back to its true
        length.  On short sentences this is ~5x faster than looping, because a
        single call is dominated by fixed overhead rather than by matmuls.
        """
        if not texts:
            return []
        if not self._ensure():
            return [float("nan")] * len(texts)

        id_lists = [self.encode(t) for t in texts]
        scoreable = [i for i, ids in enumerate(id_lists) if len(ids) >= 2]
        results = [float("nan")] * len(texts)
        if not scoreable:
            return results

        maxlen = max(len(id_lists[i]) for i in scoreable)
        batch = np.zeros((len(scoreable), maxlen), dtype=np.int64)
        attn = np.zeros((len(scoreable), maxlen), dtype=np.int64)
        for row, idx in enumerate(scoreable):
            ids = id_lists[idx]
            batch[row, : len(ids)] = ids
            attn[row, : len(ids)] = 1

        feeds = {}
        for name in self._input_names:
            if name == "input_ids":
                feeds[name] = batch
            elif name == "attention_mask":
                feeds[name] = attn
            elif name == "position_ids":
                feeds[name] = np.tile(np.arange(maxlen, dtype=np.int64), (len(scoreable), 1))
            elif name == "use_cache_branch":
                feeds[name] = np.array([False])
            elif name.startswith("past_key_values"):
                feeds[name] = np.zeros((len(scoreable), 12, 0, 64), dtype=np.float32)
        try:
            with self._lock:
                logits = self._sess.run(None, feeds)[0]
        except Exception:
            return [self.mean_nll(t) for t in texts]

        logits = np.asarray(logits, dtype=np.float32)
        for row, idx in enumerate(scoreable):
            ids = id_lists[idx]
            n = len(ids)
            lg = logits[row, : n - 1]                       # (n-1, vocab)
            lg = lg - lg.max(axis=-1, keepdims=True)
            lse = np.log(np.exp(lg).sum(axis=-1) + _LOG_EPS)
            targets = np.array(ids[1:], dtype=np.int64)
            picked = lg[np.arange(n - 1), targets] - lse
            results[idx] = float(-picked.mean())
        return results


class Embedder:
    """all-MiniLM-L6-v2 sentence embeddings for the semantic-drift guard."""

    MAX_TOKENS = 256

    def __init__(self, root: str | None = None):
        root = root or os.path.join(models_dir(), "minilm")
        self._model_path = os.path.join(root, "model.onnx")
        self._tok_path = os.path.join(root, "tokenizer.json")
        self._sess = None
        self._tok = None
        self._lock = threading.Lock()
        self._input_names: List[str] = []
        self.available = os.path.exists(self._model_path) and os.path.exists(self._tok_path)

    def _ensure(self) -> bool:
        if self._sess is not None:
            return True
        if not self.available:
            return False
        with self._lock:
            if self._sess is not None:
                return True
            try:
                from tokenizers import Tokenizer

                self._tok = Tokenizer.from_file(self._tok_path)
                # The shipped tokenizer.json enables padding to 128.  Left on,
                # pad tokens leak into the mean-pooled vector and every pair of
                # sentences comes back ~0.92 similar, which would make the
                # semantic guard useless.  We pad ourselves, per batch.
                self._tok.no_padding()
                self._tok.enable_truncation(max_length=self.MAX_TOKENS)
                self._sess = _session(self._model_path)
                self._input_names = [i.name for i in self._sess.get_inputs()]
            except Exception:
                self.available = False
                return False
        return True

    def encode(self, texts: Sequence[str]) -> np.ndarray:
        """Mean-pooled, L2-normalised embeddings, shape (n, 384)."""
        if not self._ensure() or not texts:
            return np.zeros((len(texts), 384), dtype=np.float32)

        encs = [self._tok.encode(t) for t in texts]
        maxlen = max((len(e.ids) for e in encs), default=1) or 1
        ids = np.zeros((len(encs), maxlen), dtype=np.int64)
        mask = np.zeros((len(encs), maxlen), dtype=np.int64)
        types = np.zeros((len(encs), maxlen), dtype=np.int64)
        for i, e in enumerate(encs):
            n = len(e.ids)
            ids[i, :n] = e.ids
            mask[i, :n] = e.attention_mask

        feeds = {}
        for name in self._input_names:
            if name == "input_ids":
                feeds[name] = ids
            elif name == "attention_mask":
                feeds[name] = mask
            elif name == "token_type_ids":
                feeds[name] = types
        try:
            with self._lock:
                out = self._sess.run(None, feeds)[0]
        except Exception:
            return np.zeros((len(texts), 384), dtype=np.float32)

        hidden = np.asarray(out, dtype=np.float32)          # (n, seq, 384)
        m = mask[:, :, None].astype(np.float32)
        pooled = (hidden * m).sum(axis=1) / np.clip(m.sum(axis=1), 1e-9, None)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        return pooled / np.clip(norms, 1e-9, None)

    def similarity(self, a: str, b: str) -> float:
        if a.strip() == b.strip():
            return 1.0
        vecs = self.encode([a, b])
        if not vecs.any():
            return 1.0  # guard unavailable -> do not block
        return float(np.dot(vecs[0], vecs[1]))

    def similarities(self, ref: str, candidates: Sequence[str]) -> List[float]:
        """Cosine similarity of ``ref`` against every candidate, one batch."""
        if not candidates:
            return []
        vecs = self.encode([ref, *candidates])
        if not vecs.any():
            return [1.0] * len(candidates)
        return [float(np.dot(vecs[0], v)) for v in vecs[1:]]


# ---------------------------------------------------------------------------
# Process-wide singletons.  Loading ONNX sessions is expensive; the UI worker
# threads share one instance each (both classes are internally locked).
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def scorer() -> GPT2Scorer:
    return GPT2Scorer()


@lru_cache(maxsize=1)
def embedder() -> Embedder:
    return Embedder()


def status() -> dict:
    s, e = scorer(), embedder()
    return {
        "gpt2": s.available,
        "minilm": e.available,
        "models_dir": models_dir(),
    }
