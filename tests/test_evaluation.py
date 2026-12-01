"""The evaluation script (evaluation/evaluate.py), run in mock mode: no key, no API call."""

import json

from course_plan.drafter import MockDrafter
from evaluation.evaluate import evaluate, main
from evaluation.plans import PLANS


def test_mock_run_finds_every_planted_gap_and_no_false_alarms():
    result = evaluate(MockDrafter(), price=(0, 0), cap=1.0)

    assert result["plans_run"] == len(PLANS) == 12
    assert [row["missed"] for row in result["plans"]] == [[]] * 12
    assert [row["unexpected"] for row in result["plans"]] == [[]] * 12
    assert result["false_alarms"] == 0
    assert result["first_try_pass_rate"] == 1.0
    assert result["retries"] == 0
    assert result["flags"] == 0
    assert result["cost_usd"] == 0
    assert result["stopped_at_cap"] is False
    for key in ("requests", "input_tokens", "output_tokens", "seconds_per_check"):
        assert key in result


class CostlyDrafter(MockDrafter):
    """The mock's answers, but every answer reports a million input tokens."""

    def __init__(self):
        self.usage = []

    def draft(self, kind, course_text, plan_text):
        self.usage.append({"kind": kind, "input_tokens": 1_000_000, "output_tokens": 0})
        return super().draft(kind, course_text, plan_text)


def test_the_run_stops_itself_at_the_cost_cap():
    result = evaluate(CostlyDrafter(), price=(1.00, 1.00), cap=0.50)

    # Plan 1 (clean) makes one request, estimated at well under $0.50 but really $1.00: the run stops after it.
    assert result["plans_run"] == 1
    assert result["cost_usd"] == 1.00
    assert result["stopped_at_cap"] is True


def test_nothing_runs_when_the_cap_is_below_one_plan():
    drafter = CostlyDrafter()

    result = evaluate(drafter, price=(1.00, 1.00), cap=0)

    assert result["plans_run"] == 0
    assert drafter.usage == []


def test_mock_command_prints_the_estimate_and_writes_a_results_file(tmp_path, capsys):
    path = main(["--mock"], results_dir=tmp_path)

    run = json.loads(path.read_text())
    assert path.parent == tmp_path
    assert run["models"]["mock"]["plans_run"] == 12
    assert capsys.readouterr().out.startswith("Worst-case cost estimate")


def test_the_cost_estimate_counts_exactly_the_text_the_openai_drafter_sends(monkeypatch):
    import evaluation.evaluate as evaluation
    from course_plan.drafter import OpenAIDrafter

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-a-real-key")
    sent = []

    class Completions:
        def create(self, messages, **kwargs):
            sent.append(sum(len(m["content"]) for m in messages))
            message = type("Message", (), {"content": json.dumps({"vague": False})})()
            choice = type("Choice", (), {"message": message, "finish_reason": "stop"})()
            return type("Response", (), {"usage": None, "choices": [choice]})()

    drafter = OpenAIDrafter()
    drafter.client = type("Client", (), {"chat": type("Chat", (), {"completions": Completions()})()})()
    plan = PLANS[0]  # clean: one request, the vague-criteria judgement
    evaluation.review(plan["course"], plan["plan"], drafter)
    monkeypatch.setattr(evaluation, "CHARS_PER_TOKEN", 1)  # count characters, so any drift shows

    # $1 per input token, nothing for output: the estimate in dollars is its input tokens.
    assert evaluation.worst_case((1_000_000, 0), plan) == sum(sent) * evaluation.ATTEMPTS
