"""Finds the catalog series that answer a query: by keywords, by meaning, or both.

Keyword search needs the words of the description ("inflación"). Semantic search
compares embeddings, so it also finds a series described with other words
("ajuste de alquileres" finds "Índice para Contratos de Locación"). Hybrid search,
the default, merges both rankings with reciprocal rank fusion.
Why each choice: docs/adr/0004-busqueda-semantica.md.
"""

from __future__ import annotations

import hashlib
import os
import unicodedata
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

import numpy as np

from agente_bcra.bcra import Variable

MODES = ("keyword", "semantic", "hybrid")
DEFAULT_MODE = "hybrid"
# Chosen with evals/retrieval.py: the best of four multilingual models (ADR 4).
DEFAULT_EMBEDDING_MODEL = "intfloat/multilingual-e5-large"
CACHE_DIR = Path.home() / ".cache" / "agente-bcra"
# The usual constant of reciprocal rank fusion: it keeps the first places of
# either ranking from weighing much more than the next ones.
RRF_K = 60
STOPWORDS = {"del", "los", "las", "por", "para", "con", "que", "una", "uno"}


class Embedder(Protocol):
    """Turns texts into vectors. Similar meanings give vectors with a high cosine.

    Queries and documents are separate because some models embed them differently
    (e5 models expect a "query: " or "passage: " prefix)."""

    model: str

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray: ...

    def embed_query(self, text: str) -> np.ndarray: ...


class FastEmbedEmbedder:
    """A local embeddings model (ONNX, via fastembed): no API key and no cost.

    The model is downloaded the first time (2.2 GB for e5-large) and loaded on
    the first search, so starting the MCP server stays fast.
    """

    def __init__(self, model: str | None = None) -> None:
        self.model = (
            model or os.environ.get("AGENTE_BCRA_EMBEDDING_MODEL") or (DEFAULT_EMBEDDING_MODEL)
        )
        self._encoder = None

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        return np.array(list(self._load().passage_embed(list(texts))))

    def embed_query(self, text: str) -> np.ndarray:
        [vector] = self._load().query_embed(text)
        return np.asarray(vector)

    def _load(self):
        if self._encoder is None:
            from fastembed import TextEmbedding  # heavy import, only when needed

            self._encoder = TextEmbedding(self.model, cache_dir=str(CACHE_DIR / "models"))
        return self._encoder


class VectorCache:
    """Document vectors on disk, keyed by a hash of the text, one file per model.

    The live catalog has about 4,000 series and embedding all of them takes over a
    minute, so it is done once; afterwards only new or changed descriptions are."""

    def __init__(self, directory: Path | None = None) -> None:
        self._directory = directory or CACHE_DIR / "vectors"

    def embed(self, embedder: Embedder, texts: Sequence[str]) -> np.ndarray:
        path = self._directory / (embedder.model.replace("/", "--") + ".npz")
        known: dict[str, np.ndarray] = {}
        if path.exists():
            with np.load(path) as stored:
                known = dict(zip(stored["keys"].tolist(), stored["vectors"], strict=True))
        keys = [hashlib.sha256(text.encode()).hexdigest() for text in texts]
        missing = [i for i, key in enumerate(keys) if key not in known]
        if missing:
            vectors = embedder.embed_documents([texts[i] for i in missing])
            known.update({keys[i]: vector for i, vector in zip(missing, vectors, strict=True)})
            self._directory.mkdir(parents=True, exist_ok=True)
            np.savez(path, keys=np.array(list(known)), vectors=np.array(list(known.values())))
        return np.array([known[key] for key in keys])


class CatalogSearch:
    def __init__(
        self,
        catalog: Callable[[], list[Variable]],
        mode: str = DEFAULT_MODE,
        embedder: Embedder | None = None,
        cache: VectorCache | None = None,
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"Unknown search mode '{mode}'. Use one of: {', '.join(MODES)}.")
        if mode != "keyword" and embedder is None:
            raise ValueError(f"The '{mode}' search mode needs an embedder.")
        self.mode = mode
        self._catalog = catalog
        self._embedder = embedder
        self._cache = cache
        self._vectors: np.ndarray | None = None

    def search(self, query: str, limit: int = 10) -> list[Variable]:
        if self.mode == "keyword":
            return self.by_keywords(query)[:limit]
        if self.mode == "semantic":
            return self.by_meaning(query)[:limit]
        return _fuse([self.by_keywords(query), self.by_meaning(query)])[:limit]

    def by_keywords(self, query: str) -> list[Variable]:
        """Series whose description contains the most words of the query (accents ignored)."""
        words = [w for w in _normalize(query).split() if len(w) >= 3 and w not in STOPWORDS]
        if not words:
            return []
        scored = []
        for variable in self._catalog():
            description = _normalize(variable.description)
            hits = sum(1 for word in words if word in description)
            if hits:
                scored.append((hits, variable))
        scored.sort(key=lambda pair: (-pair[0], pair[1].id))
        return [variable for _, variable in scored]

    def by_meaning(self, query: str) -> list[Variable]:
        """Every series, the closest in meaning to the query first."""
        return [variable for _, variable in self.similarities(query)]

    def similarities(self, query: str) -> list[tuple[float, Variable]]:
        """Every series with its cosine similarity to the query, highest first."""
        assert self._embedder is not None
        catalog = self._catalog()
        if self._vectors is None:
            texts = [_document(v) for v in catalog]
            vectors = (
                self._cache.embed(self._embedder, texts)
                if self._cache
                else self._embedder.embed_documents(texts)
            )
            self._vectors = _unit(np.asarray(vectors, dtype=float))
        scores = self._vectors @ _unit(np.asarray(self._embedder.embed_query(query), dtype=float))
        scored = [(float(s), v) for s, v in zip(scores, catalog, strict=True)]
        scored.sort(key=lambda pair: (-pair[0], pair[1].id))
        return scored


def from_environment(catalog: Callable[[], list[Variable]]) -> CatalogSearch:
    """The search the MCP server uses. AGENTE_BCRA_SEARCH picks the mode."""
    mode = os.environ.get("AGENTE_BCRA_SEARCH") or DEFAULT_MODE
    if mode == "keyword":
        return CatalogSearch(catalog, mode)
    return CatalogSearch(catalog, mode, FastEmbedEmbedder(), VectorCache())


def _document(variable: Variable) -> str:
    """The text embedded for a series. The unit adds meaning the description lacks:
    the dollar series only say "dólar" in theirs ("Pesos argentinos por dólar...")."""
    return f"{variable.description} ({variable.unit})"


def _fuse(rankings: list[list[Variable]]) -> list[Variable]:
    """Reciprocal rank fusion: each ranking gives 1 / (RRF_K + position) to each series."""
    scores: dict[int, float] = {}
    by_id: dict[int, Variable] = {}
    for ranking in rankings:
        for position, variable in enumerate(ranking, start=1):
            scores[variable.id] = scores.get(variable.id, 0.0) + 1 / (RRF_K + position)
            by_id[variable.id] = variable
    order = sorted(scores, key=lambda vid: (-scores[vid], vid))
    return [by_id[vid] for vid in order]


def _unit(vectors: np.ndarray) -> np.ndarray:
    """Scaled to length 1, so a dot product is the cosine similarity."""
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)


def _normalize(text: str) -> str:
    """Lowercase and without accents, so "inflacion" matches "Inflación"."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))
