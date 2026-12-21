"""One local cosine index. Persist numeric data only and bind it to the notes."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from zipfile import BadZipFile

from .config import MODEL_ID, REVISION, VECTOR_PATH
from .library import NOTES

TEXTS = [note.search_text() for note in NOTES]
SIGNATURE = hashlib.sha256(json.dumps([MODEL_ID, REVISION, TEXTS]).encode()).hexdigest()
_DIM = 384


def load_encoder():
    # No remote code, model downloads, or telemetry in the question path.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        MODEL_ID,
        revision=REVISION,
        local_files_only=True,
        device="cpu",
        model_kwargs={"use_safetensors": True},
    )


def encode(encoder, texts):
    return encoder.encode(texts, normalize_embeddings=True, show_progress_bar=False)


def read_matrix(path):
    import numpy as np

    with np.load(path, allow_pickle=False) as data:
        if data["signature"].item() != SIGNATURE:
            raise ValueError("Index is out of date")
        x = data["vectors"]
        if (
            x.shape != (len(NOTES), _DIM)
            or x.dtype != np.float32
            or not np.allclose(np.linalg.norm(x, axis=1), 1.0, atol=1e-4)
            or hashlib.sha256(x.tobytes()).hexdigest() != data["checksum"].item()
        ):
            raise ValueError("Invalid index")
        return x


def rebuild(encoder, path=VECTOR_PATH):
    import numpy as np

    matrix = encode(encoder, TEXTS)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=".npz", delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        np.savez_compressed(
            temp,
            signature=SIGNATURE,
            vectors=matrix,
            checksum=hashlib.sha256(matrix.tobytes()).hexdigest(),
        )
        read_matrix(temp)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return matrix


class SemanticSearch:
    """Load once per process, only on demand. A missing cache cannot break local search."""

    def __init__(self):
        self.lock = Lock()
        self.index = None
        self.failed = False

    def _encoder(self):
        # Call only under self.lock. Case analysis does not need a FAISS index
        # and must never write any case-derived data to the family notes cache.
        if not hasattr(self, "encoder"):
            self.encoder = load_encoder()
        return self.encoder

    def embed(self, texts):
        with self.lock:
            return encode(self._encoder(), texts)

    def _init(self):
        import faiss

        encoder = self._encoder()
        try:
            matrix = read_matrix(VECTOR_PATH)
        except (OSError, ValueError, KeyError, EOFError, BadZipFile):
            matrix = rebuild(encoder)
        index = faiss.IndexFlatIP(_DIM)
        index.add(matrix)
        self.encoder, self.index = encoder, index

    def rank_passages(self, query, passages):
        """Score only shortlisted, current passages. No cached user questions or private vectors."""
        with self.lock:
            if self.failed:
                return []
            try:
                if self.index is None:
                    self._init()
                matrix = encode(self.encoder, [query, *passages])
                return (matrix[1:] @ matrix[0]).tolist()
            except Exception:
                return []

    def scores(self, query):
        with self.lock:
            if self.failed:
                return {}
            try:
                if self.index is None:
                    self._init()
                scores, ids = self.index.search(encode(self.encoder, [query]), len(NOTES))
                return {NOTES[int(i)]: float(s) for s, i in zip(scores[0], ids[0])}
            except Exception:
                self.failed = True
                return {}


semantic = SemanticSearch()
