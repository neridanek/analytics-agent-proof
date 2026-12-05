"""Embeddings: fastembed (ONNX, CPU, local, free) when it is installed; committed vectors otherwise.

The vectors of every catalog document and every question wording are committed in
src/catalog_retrieval/embeddings.json, so retrieval runs in CI without Docker, without a download and without
fastembed. `python -m catalog_retrieval.run embed` rebuilds the file.
"""

import hashlib
import json
import math
import os
from pathlib import Path

MODEL = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
DIM = 384
EMBEDDINGS_PATH = Path(__file__).with_name("embeddings.json")
CACHE_DIR = Path(os.environ.get("AAP_FASTEMBED_CACHE") or Path.home() / ".cache" / "analytics-agent-proof" / "fastembed")


def unit(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [round(x / n, 6) for x in v]


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


class Embedder:
    """fastembed model; needs `pip install fastembed` (not in requirements.txt: CI never embeds)."""

    def __init__(self, cache_dir=CACHE_DIR):
        from fastembed import TextEmbedding  # noqa: PLC0415

        self.m = TextEmbedding(MODEL, cache_dir=str(cache_dir))
        onnx = sorted(Path(cache_dir).rglob("*.onnx"))
        self.model_file = onnx[0].name if onnx else None
        self.model_sha256 = hashlib.sha256(onnx[0].read_bytes()).hexdigest() if onnx else None

    def passages(self, texts):
        return [unit([float(x) for x in v]) for v in self.m.embed(list(texts), batch_size=32)]

    def queries(self, texts):
        return [unit([float(x) for x in v]) for v in self.m.embed([QUERY_PREFIX + t for t in texts], batch_size=32)]


class Committed:
    """Vectors read from embeddings.json: {docs: {sha(text): vec}, queries: {sha(text): vec}, meta}."""

    def __init__(self, path=EMBEDDINGS_PATH):
        self.data = json.loads(Path(path).read_text())
        self.meta = self.data["meta"]

    def doc(self, text):
        v = self.data["docs"].get(sha(text))
        if v is None:
            raise LookupError("no committed embedding for this catalog text; run embed (pip install fastembed)")
        return v

    def query(self, text):
        v = self.data["queries"].get(sha(text))
        if v is None:
            raise LookupError("no committed embedding for this query text; embed it (pip install fastembed)")
        return v


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))
