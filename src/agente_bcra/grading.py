"""Checks for the evals: is the answer right, did the agent use the right tools?

Most checks are plain code. Only what code cannot check well (did the answer
say the data does not exist? did it name the series?) goes to an LLM judge.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

from agente_bcra.agent import AgentResult

JUDGE_MODEL = "claude-haiku-5-5"
NUMBER = re.compile(r"\d[\d.,]*")


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""


def numbers_in(text: str) -> set[float]:
    """Every number in the text, read both the Spanish way (1.629,14) and the English way
    (1,629.14), since the answer can use either."""
    found: set[float] = set()
    for token in NUMBER.findall(text):
        token = token.rstrip(".,")
        for reading in (token.replace(",", ""), token.replace(".", "").replace(",", ".")):
            try:
                found.add(float(reading))
            except ValueError:
                pass
    return found


def has_number(text: str, expected: float, rel_tol: float = 0.005) -> bool:
    return any(math.isclose(n, expected, rel_tol=rel_tol) for n in numbers_in(text))


def grade(case: dict[str, Any], result: AgentResult) -> list[Check]:
    """The code checks a case asks for. The judge check is separate: see `judge`."""
    checks = []
    answer = result.answer

    for expected in case.get("expect_numbers", []):
        checks.append(Check(f"number {expected}", has_number(answer, expected)))

    if "expect_any_number" in case:
        options = case["expect_any_number"]
        found = [n for n in options if has_number(answer, n)]
        checks.append(Check(f"one of {options}", bool(found)))

    used_tools = {call.name for call in result.tool_calls}
    for tool in case.get("expect_tools", []):
        checks.append(Check(f"called {tool}", tool in used_tools))

    series_ids = {
        call.arguments.get("variable_id") for call in result.tool_calls if call.name == "get_series"
    }
    for variable_id in case.get("expect_series", []):
        checks.append(
            Check(f"read series {variable_id}", variable_id in series_ids, f"read {series_ids}")
        )

    max_calls = case.get("max_tool_calls", 6)
    checks.append(
        Check(
            f"at most {max_calls} tool calls",
            len(result.tool_calls) <= max_calls,
            f"{len(result.tool_calls)} calls",
        )
    )
    checks.append(Check("finished normally", result.stop_reason == "end_turn", result.stop_reason))
    return checks


JUDGE_PROMPT = """\
You grade the answer of an assistant that answers questions with data from the \
Argentine central bank (BCRA).

<question>{question}</question>
<answer>{answer}</answer>
<criterion>{criterion}</criterion>

Does the answer meet the criterion? Judge only the criterion, nothing else. \
Reply with PASS or FAIL on the first line and one sentence explaining why on the second."""


async def judge(llm: Any, question: str, answer: str, criterion: str) -> Check:
    """Ask a small, cheap model whether the answer meets one criterion."""
    response = await llm.messages.create(
        model=JUDGE_MODEL,
        max_tokens=2000,
        output_config={"effort": "low"},
        messages=[
            {
                "role": "user",
                "content": JUDGE_PROMPT.format(
                    question=question, answer=answer, criterion=criterion
                ),
            }
        ],
    )
    text = "\n".join(b.text for b in response.content if b.type == "text").strip()
    verdict, _, reason = text.partition("\n")
    return Check(f"judge: {criterion}", verdict.strip().upper() == "PASS", reason.strip())
