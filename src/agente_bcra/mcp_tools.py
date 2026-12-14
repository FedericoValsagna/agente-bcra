"""Connects the agent to the MCP server: lists its tools and calls them."""

from __future__ import annotations

import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from mcp import Client, StdioServerParameters


class McpTools:
    """The ToolBackend the agent uses: an adapter over an MCP client."""

    def __init__(self, client: Client) -> None:
        self._client = client

    async def list_tools(self) -> list[dict[str, Any]]:
        listing = await self._client.list_tools()
        # MCP and the Claude API describe tools almost the same way:
        # name, description and a JSON Schema for the arguments.
        return [
            {"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
            for t in listing.tools
        ]

    async def call(self, name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        result = await self._client.call_tool(name, arguments)
        text = "\n".join(c.text for c in result.content if c.type == "text")
        return text, bool(result.is_error)


@asynccontextmanager
async def open_tools() -> AsyncIterator[McpTools]:
    """Start the MCP server as a subprocess (stdio) and connect to it."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "agente_bcra.server"],
        env=dict(os.environ),  # passes AGENTE_BCRA_FIXTURES on to the server
    )
    async with Client(params) as client:
        yield McpTools(client)
