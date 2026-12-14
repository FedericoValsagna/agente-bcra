import json
from pathlib import Path

from agente_bcra.agent import AgentResult, ToolCall
from agente_bcra.grading import grade, has_number
from agente_bcra.models import MODELS

CASES = Path(__file__).resolve().parent.parent / "evals" / "cases.json"


def test_reads_spanish_and_english_number_formats():
    assert has_number("El mayorista cerró en $1.629,14 por dólar.", 1629.1393)
    assert has_number("The wholesale rate closed at 1,629.14.", 1629.1393)
    assert has_number("Fue de 2,2 %.", 2.2)
    assert has_number("USD 49.321 millones.", 49321)
    assert not has_number("Fue de 2,5 %.", 2.2)


def test_a_good_result_passes_every_code_check():
    case = {"expect_numbers": [2.2], "expect_series": [27], "expect_tools": ["get_series"]}
    result = AgentResult(
        answer="La inflación de octubre fue 2,2 %.",
        stop_reason="end_turn",
        turns=3,
        model=MODELS["haiku"],
        tool_calls=[ToolCall("get_series", {"variable_id": 27}, "", False)],
    )
    assert all(check.passed for check in grade(case, result))


def test_reading_the_wrong_series_fails():
    case = {"expect_series": [27]}
    result = AgentResult(
        answer="2,2",
        stop_reason="end_turn",
        turns=2,
        model=MODELS["haiku"],
        tool_calls=[ToolCall("get_series", {"variable_id": 28}, "", False)],
    )
    failed = [check.name for check in grade(case, result) if not check.passed]
    assert failed == ["read series 27"]


def test_every_case_is_well_formed():
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    ids = [case["id"] for case in cases]
    assert len(ids) == len(set(ids))
    for case in cases:
        assert case["question"]
        assert {"expect_numbers", "expect_any_number", "judge"} & case.keys(), case["id"]
