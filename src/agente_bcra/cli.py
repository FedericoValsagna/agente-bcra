"""Command line: `agente-bcra "¿A cuánto cerró el dólar mayorista ayer?"`."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

import anthropic

from agente_bcra.agent import AgentResult, run_agent
from agente_bcra.mcp_tools import open_tools


async def ask(question: str) -> AgentResult:
    async with open_tools() as tools:
        try:
            return await run_agent(question, anthropic.AsyncAnthropic(), tools)
        except Exception as error:
            # Raised inside the MCP client's task group, the error would come out
            # wrapped in an ExceptionGroup. Leave the block first, then raise it.
            failure = error
    raise failure


def explain(error: Exception) -> str | None:
    """A one-line message for the errors a user can fix, or None."""
    if isinstance(error, anthropic.AuthenticationError) or (
        isinstance(error, TypeError) and "authentication method" in str(error)
    ):
        return "No valid credentials: run `ant auth login`, or set ANTHROPIC_API_KEY."
    if isinstance(error, anthropic.RateLimitError):
        return "Rate limited by the Claude API, even after retries. Try again later."
    if isinstance(error, anthropic.APIStatusError):
        return f"Claude API error {error.status_code}: {error.message}"
    if isinstance(error, anthropic.APIConnectionError):
        return "Could not reach the Claude API. Check the internet connection."
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask about BCRA statistics.")
    parser.add_argument("question")
    parser.add_argument("--trace", action="store_true", help="show every tool call")
    args = parser.parse_args()

    try:
        result = asyncio.run(ask(args.question))
    except Exception as error:
        message = explain(error)
        if message is None:
            raise
        sys.exit(message)

    if args.trace:
        for call in result.tool_calls:
            mark = "ERROR " if call.is_error else ""
            print(f"-> {mark}{call.name}({json.dumps(call.arguments, ensure_ascii=False)})")
            print(f"   {call.output[:300]}")
        print()
    print(result.answer)
    usage = result.usage
    print(
        f"\n[{result.turns} model calls, {len(result.tool_calls)} tool calls, "
        f"{usage.input_tokens + usage.cache_read_input_tokens + usage.cache_creation_input_tokens}"
        f" input + {usage.output_tokens} output tokens, US$ {usage.cost_usd:.4f}]",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
