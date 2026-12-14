from datetime import date

import pytest

from agente_bcra.bcra import BcraError


def test_catalog_descriptions_have_no_padding(bcra):
    assert all(v.description == v.description.strip() for v in bcra.catalog())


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
