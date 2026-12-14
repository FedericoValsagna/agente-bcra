# 3. Deterministic code wherever it can do the job

## Context

A model can get arithmetic wrong, and its answers vary between runs. Live data
changes every day.

## Decision

- Arithmetic is a tool (`percent_change`), not something the model does in its
  head. The system prompt says to use it, and an eval checks that it does.
- Long series are thinned in the tool, and the tool always returns the exact
  first, last, minimum and maximum values. The model gets what it needs to
  answer without 250 numbers in its context.
- Evals read BCRA responses recorded on 2026-12-12 (`fixtures/`), so the
  expected answers are fixed. Only the model varies, and `--repeat` measures
  how much.
- Evals grade with code first (numbers in the answer, series read, tool calls
  made). An LLM judge (a small, cheap model) checks only what code cannot,
  such as "says the BCRA does not publish this".

## Consequences

- The fixtures will age. Re-recording them means updating the expected numbers
  in `evals/cases.json`.
