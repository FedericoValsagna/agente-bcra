"""The agent loop, with a scripted fake in place of the Claude API."""

import asyncio
import copy
from types import SimpleNamespace as NS

import pytest

from agente_bcra.agent import run_agent
from agente_bcra.models import MODELS, resolve


def text(value):
    return NS(type="text", text=value)


def tool_use(id, name, input):
    return NS(type="tool_use", id=id, name=name, input=input)


def response(stop_reason, *content, input_tokens=100, output_tokens=20):
    return NS(
        stop_reason=stop_reason,
        content=list(content),
        usage=NS(input_tokens=input_tokens, output_tokens=output_tokens),
    )


class FakeLLM:
    """Returns the scripted responses in order and records every request."""

    def __init__(self, *responses):
        self._responses = list(responses)
        self.requests = []
        self.beta = NS(messages=NS(create=self._create))

    async def _create(self, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        return self._responses.pop(0)


class FakeTools:
    def __init__(self, outputs=None, fail=()):
        self.outputs = outputs or {}
        self.fail = fail
        self.calls = []

    async def list_tools(self):
        return [{"name": "get_series", "description": "", "input_schema": {"type": "object"}}]

    async def call(self, name, arguments):
        self.calls.append((name, arguments))
        if name in self.fail:
            raise ConnectionError("server gone")
        return self.outputs.get(name, "ok"), False


def run(llm, tools, **kwargs):
    return asyncio.run(run_agent("¿Inflación de octubre?", llm, tools, **kwargs))


def test_runs_the_tool_and_sends_the_result_back():
    llm = FakeLLM(
        response("tool_use", tool_use("t1", "get_series", {"variable_id": 27})),
        response("end_turn", text("Fue 2,2 %.")),
    )
    tools = FakeTools({"get_series": '{"last": 2.2}'})

    result = run(llm, tools)

    assert result.answer == "Fue 2,2 %."
    assert tools.calls == [("get_series", {"variable_id": 27})]
    second_request = llm.requests[1]["messages"]
    assert [m["role"] for m in second_request] == ["user", "assistant", "user"]
    assert second_request[2]["content"] == [
        {"type": "tool_result", "tool_use_id": "t1", "content": '{"last": 2.2}', "is_error": False}
    ]


def test_parallel_tool_calls_go_back_in_one_message():
    llm = FakeLLM(
        response(
            "tool_use",
            tool_use("a", "get_series", {"variable_id": 27}),
            tool_use("b", "get_series", {"variable_id": 28}),
        ),
        response("end_turn", text("listo")),
    )

    run(llm, FakeTools())

    last_message = llm.requests[1]["messages"][-1]
    assert [r["tool_use_id"] for r in last_message["content"]] == ["a", "b"]


def test_a_crashing_tool_becomes_an_error_result():
    llm = FakeLLM(
        response("tool_use", tool_use("t1", "get_series", {})),
        response("end_turn", text("No pude obtener el dato.")),
    )

    result = run(llm, FakeTools(fail={"get_series"}))

    sent = llm.requests[1]["messages"][-1]["content"][0]
    assert sent["is_error"] is True
    assert "server gone" in sent["content"]
    assert result.tool_calls[0].is_error


def test_stops_after_max_turns():
    llm = FakeLLM(*[response("tool_use", tool_use(f"t{i}", "get_series", {})) for i in range(3)])

    result = run(llm, FakeTools(), max_turns=3)

    assert result.stop_reason == "max_turns"
    assert len(llm.requests) == 3


def test_refusal_returns_without_reading_content():
    result = run(FakeLLM(response("refusal")), FakeTools())

    assert result.stop_reason == "refusal"
    assert "declined" in result.answer


def test_adds_up_tokens_and_cost():
    llm = FakeLLM(
        response(
            "tool_use", tool_use("t1", "get_series", {}), input_tokens=1000, output_tokens=100
        ),
        response("end_turn", text("ok"), input_tokens=2000, output_tokens=200),
    )

    result = run(llm, FakeTools(), model=MODELS["opus"])

    assert result.usage.input_tokens == 3000
    assert result.usage.output_tokens == 300
    # 3000 * $4 + 300 * $20 per million tokens
    assert result.cost_usd == pytest.approx((3000 * 4 + 300 * 20) / 1_000_000)


def test_uses_haiku_unless_configured(monkeypatch):
    monkeypatch.delenv("AGENTE_BCRA_MODEL", raising=False)
    llm = FakeLLM(response("end_turn", text("ok")))

    run(llm, FakeTools())

    assert llm.requests[0]["model"] == "claude-haiku-5-5"


def test_the_environment_variable_picks_the_model(monkeypatch):
    monkeypatch.setenv("AGENTE_BCRA_MODEL", "sonnet")
    llm = FakeLLM(response("end_turn", text("ok")))

    run(llm, FakeTools())

    assert llm.requests[0]["model"] == "claude-sonnet-5-5"


def test_fallbacks_are_sent_only_to_models_that_support_them():
    haiku, opus = (
        FakeLLM(response("end_turn", text("ok"))),
        FakeLLM(response("end_turn", text("ok"))),
    )

    run(haiku, FakeTools(), model=MODELS["haiku"])
    run(opus, FakeTools(), model=MODELS["opus"])

    assert "fallbacks" not in haiku.requests[0]
    assert opus.requests[0]["fallbacks"] == "default"


def test_an_unknown_model_name_is_rejected():
    with pytest.raises(ValueError, match="haiku, sonnet, opus"):
        resolve("gpt")


def test_todays_date_goes_in_the_message_not_in_the_system_prompt():
    from datetime import date

    llm = FakeLLM(response("end_turn", text("ok")))

    run(llm, FakeTools(), today=date(2026, 12, 12))

    request = llm.requests[0]
    assert "2026-12-12" in request["messages"][0]["content"]
    assert "2026" not in request["system"]
