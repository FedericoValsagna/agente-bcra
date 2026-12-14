# 2. Tools served over MCP

## Context

The agent needs tools for the BCRA data. They could be plain Python functions
inside the agent.

## Decision

The tools live in an MCP server (`server.py`). The agent starts it as a
subprocess and talks to it over stdio, like any other MCP client.

## Consequences

- The same tools work from Claude Code or Claude Desktop with no extra code
  (`claude mcp add bcra -- python -m agente_bcra.server`).
- The MCP server validates the arguments against each tool's schema, and MCP
  tool definitions map almost one to one onto the Claude API's
  (`mcp_tools.py`, a few lines).
- Cost: one subprocess per run, and an async MCP client. Tests avoid the
  subprocess by connecting the client to the server in-process.
