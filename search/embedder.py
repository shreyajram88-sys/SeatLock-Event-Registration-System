"""The local embedding model. Free of Django, so the image build can fetch it."""

import os
from functools import lru_cache
from pathlib import Path

MODEL = "BAAI/bge-small-en-v1.5"
DIMENSIONS = 384
CACHE = os.environ.get("FASTEMBED_CACHE_PATH") or str(Path(__file__).parent.parent / ".models")


@lru_cache(maxsize=None)
def _model(download: bool):
    # Imported here: it is heavy, and only needed once something is embedded.
    from fastembed import TextEmbedding

    return TextEmbedding(MODEL, cache_dir=CACHE, threads=1, local_files_only=not download)


def download() -> None:
    _model(True)


def embed_documents(texts: list[str]) -> list[list[float]]:
    return [vector.tolist() for vector in _model(True).passage_embed(texts)]


def embed_query(text: str) -> list[float]:
    # Never downloads: a search request must not wait for a model to arrive.
    return next(iter(_model(False).query_embed(text))).tolist()
