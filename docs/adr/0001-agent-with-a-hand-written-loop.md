# 1. An agent, with a hand-written loop

## Context

A question like "how much did the dollar go up since July?" takes several steps
that depend on each other: find which of ~4,000 series is the retail dollar,
read it between two dates, compute the change. The steps change with the
question, so a fixed script would need a parser for every way of asking.

## Decision

An agent: Claude chooses which tools to call and in what order.

The loop is written by hand on the Messages API, not with the SDK's tool runner:

- Each tool call and its result are recorded, and tokens and cost are added up
  per question. The evals need this to check *how* an answer was reached.
- Tool failures become `is_error` results Claude can read and recover from.
- It is short (about 60 lines) and shows what a tool runner does underneath.

## Consequences

- The loop must handle what the tool runner would: sending thinking blocks back
  unchanged, returning parallel tool results in one message, and stop reasons
  (`refusal`, `max_tokens`). Each of these has a test in `tests/test_agent.py`.
- A turn limit (8 model calls) guards against a loop that never ends.
- Alternative not taken: Claude Managed Agents, where Anthropic hosts the loop.
  It would remove this code, but the point of the project is to own the loop.
