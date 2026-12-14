from datetime import date

import pytest

from agente_bcra.bcra import BcraError


def test_search_puts_the_best_match_first(bcra):
    assert bcra.search("tipo de cambio mayorista")[0].id == 5


def test_search_ignores_accents(bcra):
    ids = [v.id for v in bcra.search("inflacion mensual")]
    assert ids[0] == 27


def test_search_without_useful_words_returns_nothing(bcra):
    assert bcra.search("de la") == []


def test_series_is_filtered_by_date_and_sorted(bcra):
    points = bcra.series(5, date(2026, 12, 9), date(2026, 12, 11))
    assert [p.date for p in points] == ["2026-12-09", "2026-12-10", "2026-12-11"]
    assert points[-1].value == pytest.approx(1629.1393)


def test_series_rejects_an_inverted_range(bcra):
    with pytest.raises(BcraError):
        bcra.series(5, date(2026, 12, 11), date(2026, 12, 1))


def test_unknown_series_raises(bcra):
    with pytest.raises(BcraError):
        bcra.series(99999, date(2026, 1, 1), date(2026, 12, 1))
