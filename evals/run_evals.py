"""Run the agent on every case in cases.json and grade the answers.

The BCRA data comes from fixtures/ (recorded on 2026-12-12), so the expected
numbers do not change from one day to the next. The Claude API is real, so
each run costs money: US$ 0.004 with Haiku (the default, measured on
2026-12-14); Opus costs 40 times more per token. The cost is printed at the end.

    python evals/run_evals.py                  # all cases, default model
    python evals/run_evals.py --model sonnet   # compare models
    python evals/run_evals.py --case badlar-ambiguous --repeat 3
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "fixtures"
TODAY = date(2026, 12, 12)  # the date the fixtures were recorded

# Before importing the agent: the MCP server subprocess inherits this.
os.environ["AGENTE_BCRA_FIXTURES"] = str(FIXTURES)

import anthropic  # noqa: E402

from agente_bcra.agent import run_agent  # noqa: E402
from agente_bcra.cli import add_model_option, explain  # noqa: E402
from agente_bcra.grading import grade, judge  # noqa: E402
from agente_bcra.mcp_tools import open_tools  # noqa: E402
from agente_bcra.models import Model, resolve  # noqa: E402


async def run(cases: list[dict], repeat: int, model: Model) -> list[dict]:
    llm = anthropic.AsyncAnthropic()
    records: list[dict] = []
    async with open_tools() as tools:
        try:
            for case in cases:
                for attempt in range(1, repeat + 1):
                    records.append(await run_case(case, attempt, llm, tools, model))
                    print_record(records[-1])
        except Exception as error:
            failure = error  # raise it outside the MCP client: see cli.ask
        else:
            return records
    raise failure


async def run_case(case: dict, attempt: int, llm, tools, model: Model) -> dict:
    result = await run_agent(case["question"], llm, tools, today=TODAY, model=model)
    checks = grade(case, result)
    if "judge" in case:
        checks.append(await judge(llm, case["question"], result.answer, case["judge"]))
    return {
        "case": case["id"],
        "model": model.id,
        "attempt": attempt,
        "passed": all(check.passed for check in checks),
        "checks": [vars(check) for check in checks],
        "answer": result.answer,
        "tool_calls": [vars(call) for call in result.tool_calls],
        "turns": result.turns,
        "usage": vars(result.usage),
        "cost_usd": result.cost_usd,
    }


def print_record(record: dict) -> None:
    mark = "PASS" if record["passed"] else "FAIL"
    calls = len(record["tool_calls"])
    print(f"{mark}  {record['case']:<30} {calls} tool calls  US$ {record['cost_usd']:.4f}")
    for check in record["checks"]:
        if not check["passed"]:
            print(f"      x {check['name']}  {check['detail']}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", help="run only this case id")
    parser.add_argument("--repeat", type=int, default=1, help="runs per case, to see variance")
    add_model_option(parser)
    args = parser.parse_args()
    model = resolve(args.model)
    print(f"Model: {model.id}\n")

    cases = json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))
    if args.case:
        cases = [case for case in cases if case["id"] == args.case]
        if not cases:
            sys.exit(f"No case with id {args.case}")

    try:
        records = asyncio.run(run(cases, args.repeat, model))
    except Exception as error:
        message = explain(error)
        if message is None:
            raise
        sys.exit(message)

    passed = sum(record["passed"] for record in records)
    agent_cost = sum(record["cost_usd"] for record in records)
    print(
        f"\n{passed}/{len(records)} passed. Agent cost: US$ {agent_cost:.4f} (judge not included)."
    )

    out_dir = ROOT / "evals" / "results"
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / f"{datetime.now():%Y-%m-%d_%H%M%S}_{args.model or model.id}.json"
    out_file.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Details (answers and every tool call): {out_file.relative_to(ROOT)}")
    sys.exit(0 if passed == len(records) else 1)


if __name__ == "__main__":
    main()
