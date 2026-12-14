"""Catalog search: by keywords, by meaning (with a fake embeddings model) and hybrid."""

import numpy as np
import pytest

from agente_bcra.search import CatalogSearch, VectorCache, _fuse

# Each "concept" is one dimension of the fake vectors: a text gets a 1 in every
# concept one of its words belongs to. Enough to tell meaning apart from words.
CONCEPTS = [
    {"inflación", "precios", "costo"},
    {"locación", "alquileres", "alquiler"},
    {"dólar", "dólares"},
]


class FakeEmbedder:
    model = "fake/concepts"

    def __init__(self):
        self.documents_embedded = 0

    def embed_documents(self, texts):
        self.documents_embedded += len(texts)
        return np.array([self._vector(t) for t in texts])

    def embed_query(self, text):
        return self._vector(text)

    def _vector(self, text):
        words = set(text.lower().replace("(", " ").replace(".", " ").split())
        # The last dimension keeps texts with no known concept from being all zeros.
        return np.array([float(bool(words & c)) for c in CONCEPTS] + [0.1])


@pytest.fixture
def keyword(bcra):
    return CatalogSearch(bcra.catalog, "keyword")


def test_keywords_put_the_best_match_first(keyword):
    assert keyword.search("tipo de cambio mayorista")[0].id == 5


def test_keywords_ignore_accents(keyword):
    assert keyword.search("inflacion mensual")[0].id == 27


def test_keywords_without_useful_words_find_nothing(keyword):
    assert keyword.search("de la") == []


def test_keywords_miss_a_series_described_with_other_words(keyword):
    assert keyword.search("ajuste de alquileres") == []


def test_meaning_finds_it(bcra):
    search = CatalogSearch(bcra.catalog, "semantic", FakeEmbedder())
    assert search.search("ajuste de alquileres")[0].id == 40


def test_the_unit_is_part_of_what_is_embedded(bcra):
    # "dólar" is only in the unit of the exchange rate series, not in their description.
    search = CatalogSearch(bcra.catalog, "semantic", FakeEmbedder())
    assert {v.id for v in search.search("dólares", limit=2)} == {4, 5}


def test_hybrid_keeps_exact_keyword_matches_and_adds_meaning(bcra):
    search = CatalogSearch(bcra.catalog, "hybrid", FakeEmbedder())
    assert search.search("tasa BADLAR")[0].id in {7, 35}
    assert search.search("ajuste de alquileres")[0].id == 40


def test_fusion_favours_what_both_rankings_agree_on(bcra):
    a, b, c = bcra.catalog()[:3]
    assert _fuse([[a, b], [b, c]])[0] == b


def test_semantic_modes_need_an_embedder(bcra):
    with pytest.raises(ValueError):
        CatalogSearch(bcra.catalog, "hybrid")
    with pytest.raises(ValueError):
        CatalogSearch(bcra.catalog, "fuzzy", FakeEmbedder())


def test_catalog_is_embedded_once_per_process(bcra):
    embedder = FakeEmbedder()
    search = CatalogSearch(bcra.catalog, "semantic", embedder)
    search.search("inflación")
    search.search("dólar")
    assert embedder.documents_embedded == len(bcra.catalog())


def test_vector_cache_only_embeds_new_texts(tmp_path):
    cache, embedder = VectorCache(tmp_path), FakeEmbedder()
    first = cache.embed(embedder, ["Inflación mensual.", "Base monetaria"])
    again = cache.embed(embedder, ["Base monetaria", "Inflación mensual.", "Dólar"])
    assert embedder.documents_embedded == 3
    assert np.array_equal(again[1], first[0])
