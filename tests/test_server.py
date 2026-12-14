"""The MCP server, tested through a real MCP client connected in-process."""

import asyncio
import json

from mcp import Client

from agente_bcra.mcp_tools import McpTools
from agente_bcra.server import MAX_POINTS, build_server


def call(bcra, name, arguments):
    async def go():
        async with Client(build_server(bcra)) as client:
            return await McpTools(client).call(name, arguments)

    return asyncio.run(go())


def test_lists_three_tools_in_the_claude_api_format(bcra):
    async def go():
        async with Client(build_server(bcra)) as client:
            return await McpTools(client).list_tools()

    tools = asyncio.run(go())
    assert sorted(t["name"] for t in tools) == ["get_series", "percent_change", "search_variables"]
    get_series = next(t for t in tools if t["name"] == "get_series")
    assert get_series["input_schema"]["required"] == ["variable_id", "start_date", "end_date"]


def test_search_variables(bcra):
    text, is_error = call(bcra, "search_variables", {"query": "reservas internacionales"})
    assert not is_error
    assert json.loads(text)[0]["id"] == 1


def test_search_variables_by_meaning(bcra):
    from test_search import FakeEmbedder

    from agente_bcra.search import CatalogSearch

    async def go():
        search = CatalogSearch(bcra.catalog, "hybrid", FakeEmbedder())
        async with Client(build_server(bcra, search)) as client:
            return await McpTools(client).call(
                "search_variables", {"query": "ajuste de alquileres"}
            )

    text, is_error = asyncio.run(go())
    assert not is_error
    assert json.loads(text)[0]["id"] == 40


def test_get_series_gives_exact_first_and_last(bcra):
    text, is_error = call(
        bcra, "get_series", {"variable_id": 4, "start_date": "2026-07-01", "end_date": "2026-12-01"}
    )
    assert not is_error
    data = json.loads(text)
    assert data["first"] == {"date": "2026-07-01", "value": 1511.11}
    assert data["last"] == {"date": "2026-12-01", "value": 1641.58}


def test_long_series_are_thinned(bcra):
    text, _ = call(
        bcra, "get_series", {"variable_id": 4, "start_date": "2026-01-01", "end_date": "2026-12-12"}
    )
    data = json.loads(text)
    assert data["count"] > MAX_POINTS
    assert len(data["points"]) <= 2 * MAX_POINTS
    assert "note" in data


def test_get_series_with_a_bad_date_is_an_error_the_model_can_read(bcra):
    text, is_error = call(
        bcra, "get_series", {"variable_id": 4, "start_date": "1/7/2026", "end_date": "2026-12-01"}
    )
    assert is_error
    assert "YYYY-MM-DD" in text


def test_unknown_variable_is_an_error(bcra):
    text, is_error = call(
        bcra,
        "get_series",
        {"variable_id": 99999, "start_date": "2026-01-01", "end_date": "2026-12-01"},
    )
    assert is_error
    assert "99999" in text


def test_percent_change(bcra):
    assert call(bcra, "percent_change", {"start_value": 1511.11, "end_value": 1641.58}) == (
        "8.63%",
        False,
    )
