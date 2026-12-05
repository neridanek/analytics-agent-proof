import json

import pytest

from aap import budget
from aap.budget import BudgetExceeded, Ledger

LITE = "amazon.nova-lite-v1:0"


def test_bedrock_ceiling_uses_price_file():
    got = budget.ceiling("bedrock", model=LITE, calls=100, max_input_tokens=2000, max_output_tokens=500)
    # 100 x (2000 x 0.00006 + 500 x 0.00024) / 1000
    assert got == pytest.approx(0.024)


def test_unknown_model_has_no_price():
    with pytest.raises(ValueError):
        budget.ceiling("bedrock", model="amazon.nova-pro-v1:0", calls=1, max_input_tokens=1, max_output_tokens=1)


def test_plan_stops_before_the_limit(tmp_path):
    led = Ledger("sql-agent", root=tmp_path)  # $0.30
    led.plan("a", "bedrock", model=LITE, calls=1000, max_input_tokens=2000, max_output_tokens=500)  # $0.24
    with pytest.raises(BudgetExceeded):
        led.plan("b", "bedrock", model=LITE, calls=1000, max_input_tokens=2000, max_output_tokens=500)
    assert [x["step"] for x in led.lines] == ["a"]


def test_module_without_a_unit_has_zero_limit(tmp_path):
    with pytest.raises(BudgetExceeded):
        Ledger("warehouse-data", root=tmp_path).plan("x", "claude-cli", calls=1)


def test_claude_calls_and_langfuse_units_have_own_limits(tmp_path):
    Ledger("sql-agent", root=tmp_path).plan("smoke", "claude-cli", calls=60)
    with pytest.raises(BudgetExceeded):
        Ledger("sql-agent", root=tmp_path).plan("one more", "claude-cli", calls=1)
    t = Ledger("tracing-cost", root=tmp_path)
    t.plan("export", "langfuse", units=40000)
    with pytest.raises(BudgetExceeded):
        t.plan("again", "langfuse", units=1)


def test_lambda_step_above_max_usd_refused(tmp_path):
    led = Ledger("mcp-aws", root=tmp_path)
    with pytest.raises(BudgetExceeded):
        led.plan("apply", "lambda", usd=0.11)
    led.plan("apply", "lambda", usd=0.10)


def test_databricks_formula(tmp_path):
    # Small = 12 DBU/h, (20 + 10 auto-stop) min, $0.70/DBU
    assert budget.ceiling("databricks-sql", minutes=20, warehouse="Small") == 4.2
    with pytest.raises(ValueError):
        budget.ceiling("databricks-sql", minutes=1, warehouse="Medium")


def test_ledger_is_append_only(tmp_path):
    led = Ledger("eval-gate", root=tmp_path)
    led.plan("run-1", "claude-cli", calls=10)
    led.record("run-1", calls_used=10, outcome="ok")
    before = led.path.read_bytes()
    led.plan("run-2", "claude-cli", calls=5)
    led.record("run-2", calls_used=5, outcome="ok")
    after = led.path.read_bytes()
    assert after.startswith(before) and len(after) > len(before)
    old = before.decode().splitlines()
    assert after.decode().splitlines()[: len(old)] == old
    # a new Ledger object continues the same file and counts what was planned before
    again = Ledger("eval-gate", root=tmp_path)
    assert again.planned("calls") == 15
    again.plan("run-3", "claude-cli", calls=1)
    assert led.path.read_bytes().startswith(after)


def test_record_needs_a_plan(tmp_path):
    with pytest.raises(ValueError):
        Ledger("eval-gate", root=tmp_path).record("never planned", outcome="ok")


def test_lines_are_json_and_masked(tmp_path):
    led = Ledger("eval-gate", root=tmp_path)
    led.plan("run", "claude-cli", calls=1)
    led.record("run", note="saved under /Users/someone/x")
    lines = [json.loads(x) for x in led.path.read_text().splitlines()]
    assert [x["event"] for x in lines] == ["plan", "result"]
    assert "someone" not in led.path.read_text()


def test_module_usd_limits_fit_the_aws_credit():
    assert sum(v.get("usd", 0) for v in budget.LIMITS.values()) <= budget.AWS_CREDIT_USD
