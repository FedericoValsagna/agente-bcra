"""Command line: `agente-bcra "¿A cuánto cerró el dólar mayorista ayer?"`."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

import anthropic

from agente_bcra.agent import AgentResult, run_agent
from agente_bcra.bcra import BcraClient
from agente_bcra.mcp_tools import open_tools
from agente_bcra.models import ENV_VAR, MODELS, Model, resolve
from agente_bcra.search import from_environment


async def ask(question: str, model: Model) -> AgentResult:
    async with open_tools() as tools:
        try:
            return await run_agent(question, anthropic.AsyncAnthropic(), tools, model=model)
        except Exception as error:
            # Raised inside the MCP client's task group, the error would come out
            # wrapped in an ExceptionGroup. Leave the block first, then raise it.
            failure = error
    raise failure


def explain(error: Exception) -> str | None:
    """A one-line message for the errors a user can fix, or None."""
    if isinstance(error, anthropic.AuthenticationError | anthropic.CredentialsError) or (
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


def build_index() -> None:
    client = BcraClient()
    search = from_environment(client.catalog)
    if search.mode == "keyword":
        sys.exit("AGENTE_BCRA_SEARCH is 'keyword': there is nothing to index.")
    print(f"Embedding {len(client.catalog())} series...", file=sys.stderr)
    search.similarities("")  # embeds the catalog and stores the vectors on disk
    print("Done.", file=sys.stderr)


def add_model_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--model",
        choices=list(MODELS),
        help=f"Claude model to use (default: ${ENV_VAR}, else haiku)",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask about BCRA statistics.")
    parser.add_argument("question", nargs="?")
    parser.add_argument("--trace", action="store_true", help="show every tool call")
    parser.add_argument(
        "--index",
        action="store_true",
        help="embed the whole catalog now (about a minute), so the first search is fast",
    )
    add_model_option(parser)
    args = parser.parse_args()

    if args.index:
        build_index()
        return
    if not args.question:
        parser.error("a question is required (or --index)")

    try:
        result = asyncio.run(ask(args.question, resolve(args.model)))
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
        f"\n[{result.model.id}: {result.turns} model calls, {len(result.tool_calls)} tool calls, "
        f"{usage.input_tokens + usage.cache_read_input_tokens + usage.cache_creation_input_tokens}"
        f" input + {usage.output_tokens} output tokens, US$ {result.cost_usd:.4f}]",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
