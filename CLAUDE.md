# agente-bcra

Agent that answers questions about BCRA (Argentine central bank) statistics.
Architecture and decisions: README.md and docs/adr/.

## Layout
- `src/agente_bcra/agent.py`: the tool-use loop (Claude Messages API). No MCP or BCRA code here.
- `src/agente_bcra/server.py`: MCP server with the tools. Tool docstrings are the descriptions
  Claude reads: change them with care, and run the evals after.
- `src/agente_bcra/bcra.py`: BCRA API client, standard library only.
- `evals/`: cases with known answers over `fixtures/` (data recorded 2026-12-12).

## Commands
- `pytest`: unit tests, no API key needed. Must pass before every commit.
- `ruff check . && ruff format .`
- `python evals/run_evals.py`: real Claude API, costs money. Run it after changing the
  system prompt, a tool description or the loop, and compare with the last file in
  `evals/results/`.

## Rules
- Arithmetic belongs in tools, not in the model's answer (ADR 3).
- Never hardcode a BCRA value outside `fixtures/` and `evals/cases.json`.
- Tool failures the model can fix (bad date, unknown id) raise `ToolError` with a message
  that says how to fix them.
