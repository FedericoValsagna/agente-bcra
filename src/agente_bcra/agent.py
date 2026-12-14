"""The agent: a tool-use loop on the Claude Messages API.

The loop is written by hand, instead of using the SDK's tool runner, so that
every step can be traced and its tokens counted, and to show how tool calling
works underneath: Claude asks for tools, we run them, we send the results back,
and we repeat until Claude answers.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol

from agente_bcra.models import Model, resolve

MAX_TURNS = 8  # model calls per question; a guard against loops that never end
MAX_TOKENS = 16000

SYSTEM_PROMPT = """\
You answer questions about Argentine monetary and financial statistics with data \
from the public API of the BCRA (Banco Central de la República Argentina), which \
you reach through your tools.

How to work:
- Find the series with search_variables before calling get_series. Some series look \
alike (for example, the BADLAR rate exists as a nominal and as an effective annual \
rate): pick the one that fits the question and say which one you used.
- Use only numbers that come from tool results. If the data is not there, say so. \
Never fill in a number from memory.
- For the change between two values, call percent_change instead of doing the \
arithmetic yourself.
- If the date asked about has no value (weekend, holiday, not published yet), use \
the closest earlier date and say which date you used.
- The BCRA does not publish everything people ask about, for example the informal \
("blue") dollar rate. When a question is outside what the BCRA publishes, say so.

Answer in the language of the question and keep it short: the number, its unit, \
its date and the series it comes from. In Spanish, write numbers the Argentine way \
(1.629,14)."""


class ToolBackend(Protocol):
    """Where the tools live. In the app it is the MCP server; in tests, a fake."""

    async def list_tools(self) -> list[dict[str, Any]]: ...

    async def call(self, name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        """Run a tool. Returns its text output and whether it failed."""
        ...


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0

    def add(self, usage: Any) -> None:
        for name in vars(self):
            setattr(self, name, getattr(self, name) + (getattr(usage, name, 0) or 0))

    def cost_usd(self, model: Model) -> float:
        return (
            self.input_tokens * model.input
            + self.output_tokens * model.output
            + self.cache_creation_input_tokens * model.cache_write
            + self.cache_read_input_tokens * model.cache_read
        ) / 1_000_000


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    output: str
    is_error: bool


@dataclass
class AgentResult:
    answer: str
    stop_reason: str
    turns: int
    model: Model
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)

    @property
    def cost_usd(self) -> float:
        return self.usage.cost_usd(self.model)


async def run_agent(
    question: str,
    llm: Any,
    tools: ToolBackend,
    *,
    today: date | None = None,
    model: Model | None = None,
    effort: str = "medium",
    max_turns: int = MAX_TURNS,
) -> AgentResult:
    """Answer one question. `llm` is an anthropic.AsyncAnthropic client (or a fake).

    `model` defaults to the one configured in models.py (Haiku, unless
    AGENTE_BCRA_MODEL says otherwise)."""
    model = model or resolve()
    today = today or date.today()
    # If a safety check declines the request, the API retries it on another
    # model inside the same call instead of just stopping (not on Haiku).
    fallback = (
        {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        if model.fallbacks
        else {}
    )
    tool_definitions = await tools.list_tools()
    # The date goes in the user message, not in the system prompt, so the
    # system prompt stays the same every day and can be cached.
    messages: list[dict[str, Any]] = [
        {"role": "user", "content": f"Today is {today.isoformat()}.\n\n{question}"}
    ]
    result = AgentResult(answer="", stop_reason="", turns=0, model=model)

    for turn in range(1, max_turns + 1):
        response = await llm.beta.messages.create(
            model=model.id,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            tools=tool_definitions,
            messages=messages,
            output_config={"effort": effort},
            cache_control={"type": "ephemeral"},
            **fallback,
        )
        result.turns = turn
        result.usage.add(response.usage)
        result.stop_reason = response.stop_reason

        if response.stop_reason == "refusal":
            result.answer = "The model declined to answer this question."
            return result

        # Thinking blocks and tool calls go back to the API unchanged.
        messages.append({"role": "assistant", "content": response.content})
        tool_uses = [block for block in response.content if block.type == "tool_use"]

        if response.stop_reason != "tool_use" or not tool_uses:
            result.answer = _text_of(response)
            if response.stop_reason == "max_tokens":
                result.answer += "\n\n[The answer was cut off: it reached max_tokens.]"
            return result

        # Claude can ask for several tools at once: run them in parallel and
        # send all the results back in a single message.
        outputs = await asyncio.gather(*(_safe_call(tools, b.name, b.input) for b in tool_uses))
        tool_results = []
        for block, (output, is_error) in zip(tool_uses, outputs, strict=True):
            result.tool_calls.append(ToolCall(block.name, dict(block.input), output, is_error))
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output,
                    "is_error": is_error,
                }
            )
        messages.append({"role": "user", "content": tool_results})

    result.stop_reason = "max_turns"
    result.answer = f"Stopped after {max_turns} model calls without a final answer."
    return result


async def _safe_call(tools: ToolBackend, name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
    """A tool that crashes becomes an error result Claude can read, not a crashed agent."""
    try:
        return await tools.call(name, arguments)
    except Exception as error:  # noqa: BLE001 - any failure is reported back to the model
        return f"The tool {name} failed: {error}", True


def _text_of(response: Any) -> str:
    return "\n".join(block.text for block in response.content if block.type == "text").strip()
