# agente-bcra

An agent that answers questions about Argentine economic data (exchange rates,
inflation, reserves, interest rates) with live data from the public API of the
BCRA, Argentina's central bank.

For example, to answer "¿Cuánto subió el dólar minorista entre el 1 de julio y
el 1 de diciembre?" the agent has to find the retail dollar among ~4,000 series
(`search_variables`), read it between those dates (`get_series`) and compute
the change (`percent_change`).

It is a small project to learn how to build an agent properly: a tool-use loop
on the Claude API, tools served over MCP, and evals that say whether a change
made it better or worse.

## How it works

```
 question ──> agent.py ──────────────> Claude API (claude-opus-5-5)
               │  tool-use loop          asks for tools / answers
               │
               └── MCP client ──stdio──> server.py (MCP server) ──> BCRA API
                                          search_variables
                                          get_series
                                          percent_change
```

- **`agent.py`**: the loop. It sends the question and the tool list to Claude,
  runs the tools Claude asks for (in parallel when it asks for several), sends
  the results back, and stops when Claude answers. It counts tokens and cost,
  turns tool failures into error results Claude can read, and stops after 8
  model calls so it never loops forever.
- **`server.py`**: an MCP server with three tools. The agent starts it as a
  subprocess, but it also works on its own from Claude Code or Claude Desktop.
- **`bcra.py`**: the BCRA API client, standard library only. It can read
  recorded responses (`fixtures/`) instead of the network.
- **`evals/`**: 9 questions with known answers, graded by code and, for what
  code cannot check, by a small LLM judge (`grading.py`).

Why these choices: [docs/adr](docs/adr).

## Run it

Python 3.11 or later.

```bash
pip install -e ".[dev]"
ant auth login        # or set ANTHROPIC_API_KEY
agente-bcra "¿A cuánto cerró ayer el dólar mayorista?"
agente-bcra --trace "¿Cuál fue la inflación de octubre?"   # shows each tool call
```

### Use the tools from Claude Code (MCP)

```bash
claude mcp add bcra -- python -m agente_bcra.server
```

## Tests and evals

```bash
pytest          # 24 tests, no API key needed: the Claude API is faked
python evals/run_evals.py                          # all cases, real Claude API
python evals/run_evals.py --case badlar-ambiguous --repeat 5   # how stable is one case?
```

The tests check the BCRA client, the MCP tools (through a real MCP client
connected in-process) and the agent loop (with a scripted fake model): tool
results go back with the right ids, parallel calls come back in one message,
a crashing tool does not crash the agent, the turn limit holds, cost adds up.

The evals run the real model against BCRA data recorded on 2026-12-12, so the
expected numbers never change. Each case checks the answer and also *how* it
got there: did it read the right series, did it use `percent_change` instead of
doing math in its head, how many tool calls it took. They include questions
the agent should not answer with a number: the informal "blue" dollar rate
(the BCRA does not publish it) and a series that does not exist. Every run saves
the answers and every tool call in `evals/results/`.

<!-- Add the results table here after the first run: pass rate, cost per question. -->

## Limitations

- Only the BCRA "Monetarias" API (the same series as the BCRA's main statistics page).
- `search_variables` is keyword search. It is enough for ~4,000 series with
  descriptive names; for more, embeddings would be the next step.
- One question at a time: there is no conversation memory.
