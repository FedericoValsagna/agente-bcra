"""Small client for the BCRA public statistics API (v4.0).

Set the AGENTE_BCRA_FIXTURES environment variable to a folder with recorded
responses to read them instead of calling the API. Tests and evals do this so
their results do not change every day.
"""

from __future__ import annotations

import json
import os
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

BASE_URL = "https://api.bcra.gob.ar/estadisticas/v4.0/Monetarias"
TIMEOUT_SECONDS = 15
USER_AGENT = "agente-bcra/0.1"
FREQUENCIES = {"D": "daily", "M": "monthly"}
STOPWORDS = {"del", "los", "las", "por", "para", "con", "que", "una", "uno"}


class BcraError(Exception):
    """The API answered with an error, could not be reached, or the request was invalid."""


@dataclass(frozen=True)
class Variable:
    id: int
    description: str
    unit: str
    frequency: str
    last_date: str
    last_value: float


@dataclass(frozen=True)
class Point:
    date: str
    value: float


class BcraClient:
    def __init__(self, fixtures_dir: str | Path | None = None) -> None:
        if fixtures_dir is None:
            fixtures_dir = os.environ.get("AGENTE_BCRA_FIXTURES") or None
        self._fixtures = Path(fixtures_dir) if fixtures_dir else None
        self._catalog: list[Variable] | None = None

    def catalog(self) -> list[Variable]:
        """All the series the API publishes. Downloaded once and kept in memory."""
        if self._catalog is None:
            if self._fixtures:
                rows = _read_json(self._fixtures / "catalog.json")["results"]
            else:
                rows = self._fetch_catalog()
            self._catalog = [_to_variable(row) for row in rows]
        return self._catalog

    def search(self, text: str, limit: int = 10) -> list[Variable]:
        """Series whose description contains the most words of `text` (accents ignored)."""
        words = [w for w in _normalize(text).split() if len(w) >= 3 and w not in STOPWORDS]
        if not words:
            return []
        scored = []
        for variable in self.catalog():
            description = _normalize(variable.description)
            hits = sum(1 for word in words if word in description)
            if hits:
                scored.append((hits, variable))
        scored.sort(key=lambda pair: (-pair[0], pair[1].id))
        return [variable for _, variable in scored[:limit]]

    def series(self, variable_id: int, start: date, end: date) -> list[Point]:
        """Values of one series between two dates (inclusive), oldest first."""
        if end < start:
            raise BcraError("end_date is earlier than start_date.")
        if self._fixtures:
            path = self._fixtures / "series" / f"{variable_id}.json"
            if not path.exists():
                raise BcraError(f"No recorded data for variable {variable_id}.")
            payload = _read_json(path)
        else:
            query = urllib.parse.urlencode(
                {"desde": start.isoformat(), "hasta": end.isoformat(), "limit": 3000}
            )
            payload = _get(f"{BASE_URL}/{variable_id}?{query}")

        results = payload.get("results") or [{"detalle": []}]
        points = [
            Point(row["fecha"], float(row["valor"]))
            for row in results[0]["detalle"]
            if start.isoformat() <= row["fecha"] <= end.isoformat()
        ]
        points.sort(key=lambda point: point.date)
        return points

    def _fetch_catalog(self) -> list[dict]:
        rows: list[dict] = []
        while True:
            query = urllib.parse.urlencode({"limit": 1000, "offset": len(rows)})
            payload = _get(f"{BASE_URL}?{query}")
            batch = payload.get("results", [])
            rows.extend(batch)
            # "count" is how many series are left from this offset on, not the total.
            if not batch or len(batch) >= payload["metadata"]["resultset"]["count"]:
                return rows


def _get(url: str) -> dict:
    # The API answers 403 to Python's default User-Agent.
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        try:
            detail = "; ".join(json.load(error).get("errorMessages", []))
        except ValueError:
            detail = ""
        raise BcraError(f"The BCRA API answered {error.code}. {detail}".strip()) from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise BcraError(f"Could not reach the BCRA API: {error}") from error


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _to_variable(row: dict) -> Variable:
    return Variable(
        id=row["idVariable"],
        description=" ".join(row["descripcion"].split()),  # the API pads some with spaces
        unit=row["unidadExpresion"],
        frequency=FREQUENCIES.get(row["periodicidad"], row["periodicidad"]),
        last_date=row["ultFechaInformada"],
        last_value=row["ultValorInformado"],
    )


def _normalize(text: str) -> str:
    """Lowercase and without accents, so "inflacion" matches "Inflación"."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))
