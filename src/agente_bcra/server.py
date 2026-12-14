"""MCP server that exposes the BCRA data as three tools.

Run it with `python -m agente_bcra.server` (stdio transport) to use it from
Claude Code, Claude Desktop or any other MCP client. The agent starts it the
same way, as a subprocess.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from agente_bcra.bcra import BcraClient, BcraError
from agente_bcra.search import CatalogSearch, from_environment

# Long series are thinned to about this many points, so a one-year daily
# series does not fill the model's context with 250 numbers.
MAX_POINTS = 40


def build_server(client: BcraClient, search: CatalogSearch | None = None) -> MCPServer:
    """Without `search`, search_variables matches keywords only (no embeddings model)."""
    if search is None:
        search = CatalogSearch(client.catalog, "keyword")
    server = MCPServer(
        "bcra",
        instructions="Statistics published by the Banco Central de la República Argentina.",
        # Expected tool errors (a bad date, an unknown id) go back to the model;
        # they do not need to be logged as INFO on every call.
        log_level="WARNING",
    )

    @server.tool()
    def search_variables(query: str) -> str:
        """Search the BCRA catalog of statistical series, in Spanish, by keywords or meaning.

        Returns up to 10 series, the best match first, with their id, unit, frequency
        and latest value. Check the descriptions: the results can include series that
        are only loosely related, and the BCRA may not publish what was asked for.
        Call it first: get_series needs the id it returns.

        Args:
            query: What to look for, in Spanish, for example "tipo de cambio mayorista"
                or "ajuste de alquileres".
        """
        try:
            matches = search.search(query)
        except BcraError as error:
            raise ToolError(str(error)) from error
        if not matches:
            return f"No series match '{query}'. Try other keywords in Spanish."
        return json.dumps([asdict(v) for v in matches], ensure_ascii=False)

    @server.tool()
    def get_series(variable_id: int, start_date: str, end_date: str) -> str:
        """Get the values of one BCRA series between two dates, both included.

        Daily series have no values on weekends and holidays. Monthly series have
        one value per month, dated on the last day of the month. Ranges with many
        values are thinned out, but "first", "last", "min" and "max" are always exact.

        Args:
            variable_id: The series id, from search_variables.
            start_date: First date, as YYYY-MM-DD.
            end_date: Last date, as YYYY-MM-DD.
        """
        start, end = _parse_date(start_date), _parse_date(end_date)
        try:
            points = client.series(variable_id, start, end)
        except BcraError as error:
            raise ToolError(str(error)) from error
        if not points:
            return (
                f"Series {variable_id} has no values between {start_date} and {end_date}. "
                "Check its last_date with search_variables, or widen the range."
            )
        step = max(1, len(points) // MAX_POINTS)
        shown = points[::step]
        result = {
            "variable_id": variable_id,
            "count": len(points),
            "first": asdict(points[0]),
            "last": asdict(points[-1]),
            "min": asdict(min(points, key=lambda p: p.value)),
            "max": asdict(max(points, key=lambda p: p.value)),
            "points": [asdict(p) for p in shown],
        }
        if step > 1:
            result["note"] = f"Showing 1 of every {step} values. Ask for a shorter range for all."
        return json.dumps(result, ensure_ascii=False)

    @server.tool()
    def percent_change(start_value: float, end_value: float) -> str:
        """Percent change from start_value to end_value, rounded to 2 decimals.

        Use it instead of doing the arithmetic yourself.

        Args:
            start_value: The earlier value.
            end_value: The later value.
        """
        if start_value == 0:
            raise ToolError("start_value is 0, so the percent change is undefined.")
        change = (end_value - start_value) / abs(start_value) * 100
        return f"{change:.2f}%"

    return server


def _parse_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise ToolError(f"'{text}' is not a date in YYYY-MM-DD format.") from error


def main() -> None:
    client = BcraClient()
    build_server(client, from_environment(client.catalog)).run()


if __name__ == "__main__":
    main()
