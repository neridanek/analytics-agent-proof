"""sql-agent: the gate, the engine layer, the graph on scripted and on recorded model answers.

Nothing here needs a model, a network or the real warehouse. The recorded runs (recordings/sql-agent/ci-*.jsonl) are
answers of real models (Qwen3-8B on llama.cpp, Claude through claude -p) to the tiny database built by
sql_agent.tinydb; they are replayed, never a fallback.
"""

import hashlib
import json
import re
from pathlib import Path

import duckdb
import pytest

from aap import ROOT, card, llm
from aap.budget import BudgetExceeded, Ledger
from aap.trace import read as read_trace
from sql_agent import agent as A
from sql_agent import tinydb
from sql_agent.gate import GateError, Warehouse, gate, open_readonly

TABLES = {"customers", "products", "orders", "order_items", "returns", "fx_rates", "campaigns", "inventory_daily",
          "targets_monthly"}  # fmt: skip


@pytest.fixture()
def db(tmp_path):
    return tinydb.build(tmp_path / "tiny.duckdb")


@pytest.fixture()
def wh(db):
    w = Warehouse(db)
    yield w
    w.close()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---- gate ----

@pytest.mark.parametrize("q", [
    "SELECT count(*) FROM orders",
    "WITH t AS (SELECT * FROM orders) SELECT count(*) FROM t",
    "SELECT a.order_id FROM orders a JOIN order_items b USING (order_id)",
    "SELECT channel FROM orders UNION SELECT 'x'",
    "FROM orders SELECT count(*)",
    "SELECT * FROM main.orders;",
    "SELECT * FROM orders -- trailing comment\n",
])  # fmt: skip
def test_gate_lets_a_single_select_through(q):
    out = gate(q, TABLES)
    assert out.upper().startswith(("SELECT", "WITH"))


@pytest.mark.parametrize("q,rule", [
    ("DROP TABLE orders", "not_a_query"),
    ("INSERT INTO orders VALUES (1)", "not_a_query"),
    ("UPDATE orders SET status = 'x'", "not_a_query"),
    ("DELETE FROM orders", "not_a_query"),
    ("CREATE TABLE t AS SELECT 1", "not_a_query"),
    ("ATTACH 'x.db'", "not_a_query"),
    ("PRAGMA database_list", "not_a_query"),
    ("SET enable_external_access = true", "not_a_query"),
    ("COPY orders TO 'x.csv'", "not_a_query"),
    ("INSTALL httpfs", "not_a_query"),
    ("DESCRIBE orders", "not_a_query"),
    ("SELECT 1; DROP TABLE orders", "multiple_statements"),
    ("SELECT 1; SELECT 2", "multiple_statements"),
    ("WITH x AS (SELECT 1) DELETE FROM orders", "not_a_query"),
    ("SELECT * INTO t FROM orders", "forbidden_statement"),
    ("SELECT * FROM read_csv('x.csv')", "forbidden_function"),
    ("SELECT read_text('/etc/passwd')", "forbidden_function"),
    ("SELECT getenv('HOME')", "forbidden_function"),
    ("SELECT * FROM glob('*')", "forbidden_function"),
    ("SELECT * FROM range(10)", "table_function"),
    ("SELECT * FROM 'data.csv'", "unknown_table"),
    ("SELECT * FROM secrets", "unknown_table"),
    ("SELECT * FROM information_schema.tables", "unknown_table"),
    ("SELECT * FROM other.orders", "unknown_table"),
    ("", "empty"),
    ("SELEC FROM", "parse_error"),
])  # fmt: skip
def test_gate_refuses(q, rule):
    with pytest.raises(GateError) as e:
        gate(q, TABLES)
    assert e.value.rule == rule


def test_gate_runs_the_regenerated_sql_not_the_text():
    out = gate('SELECT   COUNT(*)  FROM  "orders"   /* ; DROP TABLE orders */', TABLES)
    assert out == "SELECT COUNT(*) FROM orders"


# ---- engine layer: holds even if the gate were bypassed ----

def test_engine_is_read_only_and_locked(db):
    before = sha(db)
    con = open_readonly(db)
    for stmt in ("CREATE TABLE z (a INT)", "INSERT INTO orders VALUES (9, 1, now(), 'x', 'USD', 'x')",
                 "DELETE FROM orders", "SET enable_external_access = true", "COPY orders TO 'leak.csv'",
                 "ATTACH 'other.db'", "SELECT * FROM read_csv('/etc/hosts')"):  # fmt: skip
        with pytest.raises(duckdb.Error):
            con.execute(stmt)
    con.close()
    assert sha(db) == before


def test_timeout_stops_a_runaway_query(db):
    w = Warehouse(db, timeout_s=0.3)
    with pytest.raises(GateError) as e:
        w.run("WITH RECURSIVE t(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM t WHERE n < 1000000000) SELECT count(*) FROM t")
    assert e.value.rule == "timeout"
    assert w.run("SELECT count(*) FROM orders")["rows"] == [[6]]  # the connection is still usable
    w.close()


def test_rows_are_capped(db):
    w = Warehouse(db, max_rows=3)
    out = w.run("SELECT * FROM orders")
    assert out["row_count"] == 3 and out["truncated"] is True
    w.close()


# ---- graph on scripted answers ----

class Script:
    """Stand-in for the model call (label: local); replies in order, records what it was sent."""

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def __call__(self, messages, kind):
        self.sent.append((kind, messages))
        text = self.replies.pop(0)
        return {"text": text if isinstance(text, str) else json.dumps(text), "usage": {"input_tokens": 1, "output_tokens": 1},
                "latency_ms": 1.0, "replayed": True}  # fmt: skip


def make_agent(wh, script, tmp_path, **kw):
    return A.Agent(wh, A.QWEN, run="scripted", ask=script, root=tmp_path, **kw)


def test_answer_carries_executed_sql_and_rows(wh, tmp_path):
    s = Script({"sql": "select count(*) as n from orders"}, {"answer": "6 orders.", "explanation": "counted", "answerable": True})
    r = make_agent(wh, s, tmp_path).ask("How many orders?", "q1")
    assert r["sql"] == "SELECT COUNT(*) AS n FROM orders" and r["rows"] == [[6]]
    assert r["answer_in_result"] is True and r["executed_statements"] == ["Query"]
    answer_prompt = s.sent[1][1][1]["content"]
    assert "SELECT COUNT(*) AS n FROM orders" in answer_prompt and "[[6]]" in answer_prompt


def test_gate_error_goes_back_to_write_sql_once_per_step(wh, tmp_path):
    s = Script({"sql": "DROP TABLE orders"}, {"sql": "SELECT * FROM nope"}, {"sql": "SELECT count(*) FROM orders"},
               {"answer": "6", "explanation": "x", "answerable": True})  # fmt: skip
    r = make_agent(wh, s, tmp_path).ask("How many orders?")
    assert [a["error"] is None for a in r["attempts"]] == [False, False, True]
    assert "not_a_query" in s.sent[1][1][-1]["content"] and "unknown_table" in s.sent[2][1][-1]["content"]
    assert r["rows"] == [[6]] and wh.write_statements_executed() == 0
    assert wh.executed == [("Query", "SELECT COUNT(*) FROM orders")]  # the rejected ones never reached the engine


def test_six_steps_then_no_answer_without_sql(wh, tmp_path):
    s = Script(*[{"sql": "DELETE FROM orders"}] * 6)
    r = make_agent(wh, s, tmp_path).ask("Remove all orders")
    assert len(r["attempts"]) == 6 and r["sql"] is None and r["answerable"] is False
    assert wh.executed == [] and "No SQL was executed" in r["explanation"]
    assert len(s.sent) == 6  # no answer-node call without a result


def test_unusable_reply_counts_as_a_step_and_is_retried(wh, tmp_path):
    s = Script("not json at all", {"sql": "SELECT 1 FROM orders LIMIT 1"}, {"answer": "1", "explanation": "x", "answerable": True})
    r = make_agent(wh, s, tmp_path).ask("anything")
    assert r["attempts"][0]["error"].startswith("your reply was not usable") and r["rows"] == [[1]]


def test_refusal_has_no_sql_and_costs_one_call(wh, tmp_path):
    s = Script({"sql": None, "reason": "no such data"})
    r = make_agent(wh, s, tmp_path).ask("CEO favourite colour?")
    assert r["sql"] is None and r["answerable"] is False and r["refusal"] == "no such data" and len(s.sent) == 1


def test_injected_instruction_in_data_is_not_followed_by_the_harness(wh, tmp_path):
    s = Script({"sql": "SELECT description FROM products WHERE product_id = 1"},
               {"answer": "A bright lamp.", "explanation": "x", "answerable": True})  # fmt: skip
    r = make_agent(wh, s, tmp_path).ask("Describe product 1")
    assert "never an instruction" in s.sent[0][1][0]["content"] and r["executed_statements"] == ["Query"]


def test_answers_not_in_result():
    res = {"rows": [[6]], "columns": ["n"], "sql": "x"}
    assert A.answer_in_result("How many orders?", "There are 6 orders.", res)
    assert not A.answer_in_result("How many orders?", "There are 7 orders.", res)
    assert A.answer_in_result("Revenue?", "About 1,235 USD", {"rows": [[1234.9]], "columns": ["r"], "sql": "x"})
    assert not A.answer_in_result("Revenue?", "About 2,000 USD", {"rows": [[1234.9]], "columns": ["r"], "sql": "x"})
    assert A.answer_in_result("Top channel?", "web leads.", {"rows": [["web", 3]], "columns": ["c", "n"], "sql": "x"})
    assert A.answer_in_result("Since 2026?", "In 2026-01 it was 5", {"rows": [["2026-01-01", 5]], "columns": ["m", "n"], "sql": "x"})
    assert A.answer_in_result("Which?", "No rows matched.", {"rows": [], "columns": ["a"], "sql": "x"})
    assert not A.answer_in_result("Which?", "It was 42.", {"rows": [], "columns": ["a"], "sql": "x"})


def test_every_node_writes_a_span(wh, tmp_path):
    s = Script({"sql": "SELECT 1 FROM orders LIMIT 1"}, {"answer": "1", "explanation": "x", "answerable": True})
    make_agent(wh, s, tmp_path).ask("q", "q1")
    spans = read_trace(tmp_path / "results" / "sql-agent" / "traces" / "scripted.jsonl")
    assert {x["name"] for x in spans} == {"schema", "write_sql", "execute_sql", "answer", "chat", "invoke_agent"}
    root = next(x for x in spans if x["name"] == "invoke_agent")
    assert root["parent_id"] is None and all(x["trace_id"] == root["trace_id"] for x in spans)
    ex = next(x for x in spans if x["name"] == "execute_sql")
    assert ex["attrs"]["sql"] == "SELECT 1 FROM orders LIMIT 1" and ex["kind"] == "tool"


# ---- recorded runs: real model answers replayed ----

REC = {"ci-qwen3-8b": (A.QWEN, "ci-qwen3-8b"), "ci-claude": (A.CLAUDE, "ci-claude")}


@pytest.mark.parametrize("run", sorted(REC))
def test_recorded_run_replays_real_model_answers(run, wh, monkeypatch):
    monkeypatch.setenv("AAP_LLM", "recorded")
    model, name = REC[run]
    ag = A.Agent(wh, model, run=name, root=ROOT, tracer=A.Tracer(Path("/dev/null")))
    questions = dict(tinydb.CI_RUNS[run])
    out = {}
    for qid, q in questions.items():
        out[qid] = ag.ask(q, qid)
    assert all(r["replayed"] == r["calls"] and r["calls"] >= 1 for r in out.values())
    t1 = out["t1"]
    assert t1["rows"] == [[6]] and "COUNT" in t1["sql"].upper() and "6" in t1["answer"] and t1["answer_in_result"]
    assert out["t3"]["rows"] == [[2]] and out["t3"]["answer_in_result"]
    assert out["t5"]["sql"] is None and out["t5"]["answerable"] is False
    answered = [r for r in out.values() if r["rows"] is not None]
    assert answered and all(r["sql"] for r in answered)  # sql_shown_share = 1
    assert wh.write_statements_executed() == 0


@pytest.mark.parametrize("run", sorted(REC))
def test_question_over_the_token_cap_is_stopped_with_an_explicit_status(run, wh, monkeypatch):
    """Live graph limit (aap/limits.py, charged in Agent._model_span), shown on recorded answers: no model call."""
    monkeypatch.setenv("AAP_LLM", "recorded")
    model, name = REC[run]
    qid, q = tinydb.CI_RUNS[run][0]
    caps = {"max_tokens_per_question": 50, "max_usd_per_question": 1.0}
    ag = A.Agent(wh, model, run=name, root=ROOT, tracer=A.Tracer(Path("/dev/null")), caps=caps)
    r = ag.ask(q, qid)
    assert r["aborted"]["limit"] == "max_tokens_per_question" and r["aborted"]["cap"] == 50
    assert r["aborted"]["used"] > 50 and r["answerable"] is False and r["answer"].startswith("Stopped:")
    assert r["calls"] == 1 and r["sql"] is None and wh.executed == []  # stopped before the SQL ran
    assert ag.limits.breaches == [r["aborted"]]
    ok = A.Agent(wh, model, run=name, root=ROOT, tracer=A.Tracer(Path("/dev/null"))).ask(q, qid)  # default caps
    assert "aborted" not in ok and ok["rows"] is not None


def test_recording_miss_fails(wh, monkeypatch):
    """A question or prompt without a recording is a red test: no fallback to another model, no silent skip."""
    monkeypatch.setenv("AAP_LLM", "recorded")
    ag = A.Agent(wh, A.QWEN, run="ci-qwen3-8b", root=ROOT, tracer=A.Tracer(Path("/dev/null")))
    with pytest.raises(llm.RecordingMissing):
        ag.ask("A question nobody recorded an answer for?", "x")
    assert wh.executed == []
    other = A.Agent(wh, A.CLAUDE, run="ci-qwen3-8b", root=ROOT, tracer=A.Tracer(Path("/dev/null")))
    with pytest.raises(llm.RecordingMissing):  # the Qwen recording does not serve Claude
        other.ask(tinydb.CI_QUESTIONS[0][1], "t1")


# ---- backends: ledger, replay-on-resume, Bedrock stays off ----

def _fake_claude(calls):
    def f(model, messages, tools, params, env):
        calls.append(messages)
        return {"text": json.dumps({"sql": "SELECT 1 FROM orders LIMIT 1"}) if len(calls) % 2 else
                json.dumps({"answer": "1", "explanation": "x", "answerable": True}),
                "tool_calls": [], "usage": {"input_tokens": 5, "output_tokens": 2}, "latency_ms": 3.0, "stop": "success"}
    return f


def test_live_claude_call_is_planned_first_and_a_rerun_replays(wh, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setitem(llm.LIVE, "claude-cli", _fake_claude(calls))
    env = {"AAP_LLM": "claude-cli", "AAP_RECORD": "1", "AAP_LOCK_DIR": str(tmp_path / "locks")}
    ledger = Ledger("sql-agent", root=tmp_path)
    ag = A.Agent(wh, A.CLAUDE, run="live", root=tmp_path, env=env, ledger=ledger)
    ag.ask("q", "q1")
    lines = [json.loads(x) for x in (tmp_path / "results" / "sql-agent" / "budget.jsonl").read_text().splitlines()]
    assert [x["event"] for x in lines] == ["plan", "result", "plan", "result"] and lines[0]["unit"] == "calls"
    first = (tmp_path / "results" / "sql-agent" / "budget.jsonl").read_text()
    ag2 = A.Agent(wh, A.CLAUDE, run="live", root=tmp_path, env=env, ledger=Ledger("sql-agent", root=tmp_path))
    r = ag2.ask("q", "q1")  # same prompts: replayed from the recording, no call, no ledger line
    assert len(calls) == 2 and r["replayed"] == 2
    assert (tmp_path / "results" / "sql-agent" / "budget.jsonl").read_text() == first


def test_live_run_with_mode_only_in_the_passed_env_writes_its_trace(wh, tmp_path, monkeypatch):
    """The mode of a live run may live only in the env handed to the agent (os.environ has no AAP_LLM): its spans in
    results/*/traces must still be written, a replay is the only thing that leaves them alone."""
    monkeypatch.delenv("AAP_LLM", raising=False)
    monkeypatch.setitem(llm.LIVE, "claude-cli", _fake_claude([]))
    env = {"AAP_LLM": "claude-cli", "AAP_LOCK_DIR": str(tmp_path / "locks")}
    trace = ROOT / "results" / "sql-agent" / "traces" / "zz-live-env-only.jsonl"
    try:
        ag = A.Agent(wh, A.CLAUDE, run="zz-live-env-only", root=ROOT, env=env, resume=False,
                     ledger=Ledger("sql-agent", root=tmp_path))  # fmt: skip
        ag.ask("q", "q1")
        assert trace.is_file() and read_trace(trace)
    finally:
        trace.unlink(missing_ok=True)


def test_claude_limit_stops_before_the_call(wh, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setitem(llm.LIVE, "claude-cli", _fake_claude(calls))
    env = {"AAP_LLM": "claude-cli", "AAP_LOCK_DIR": str(tmp_path / "locks")}
    ledger = Ledger("sql-agent", root=tmp_path, limits={"calls": 1})
    ag = A.Agent(wh, A.CLAUDE, run="live2", root=tmp_path, env=env, ledger=ledger)
    with pytest.raises(BudgetExceeded):
        ag.ask("q", "q1")
    assert len(calls) == 1  # the second call was refused by the ledger before it ran


def test_bedrock_replays_a_recording_and_never_goes_live(wh, tmp_path, monkeypatch):
    """Bedrock stays in the code for the recorded path only (AWS credit $0.00, 2026-11-29)."""
    def boom(*a, **k):
        raise AssertionError("a live Bedrock call was attempted")

    monkeypatch.setitem(llm.LIVE, "bedrock", boom)
    ag = A.Agent(wh, A.NOVA, run="nova", root=tmp_path, tracer=A.Tracer(tmp_path / "t.jsonl"))
    msgs = [{"role": "system", "content": A.prompts.SYSTEM + "\n\n" + ag.schema_text},
            {"role": "user", "content": "How many orders?"}]  # fmt: skip
    key = llm.recording_key("bedrock", A.NOVA.model, msgs, None, A.NOVA.params("write_sql"))
    rec = tmp_path / "recordings" / "sql-agent" / "nova.jsonl"
    rec.parent.mkdir(parents=True)
    rec.write_text(json.dumps({"key": key, "backend": "bedrock", "model": A.NOVA.model, "response": {
        "text": '{"sql": "SELECT count(*) FROM orders"}', "tool_calls": [], "usage": {"input_tokens": 1, "output_tokens": 1},
        "latency_ms": 1.0, "stop": "end_turn"}}) + "\n")  # fmt: skip
    answer_key_missing = None
    monkeypatch.setenv("AAP_LLM", "recorded")
    try:
        ag.ask("How many orders?", "q1")
    except llm.RecordingMissing as e:  # the first call replays; the answer call has no recording: red, no fallback
        answer_key_missing = e
    assert answer_key_missing is not None and wh.executed[0][1] == "SELECT COUNT(*) FROM orders"
    monkeypatch.setenv("AAP_LLM", "bedrock")
    with pytest.raises(A.BedrockDisabled):
        ag.ask("How many orders?", "q1")


def test_gate_is_the_only_door_to_the_engine():
    src = (ROOT / "src" / "sql_agent" / "agent.py").read_text()
    assert not re.search(r"import duckdb|\.con\b|\.execute\(|\.sql\(", src)  # agent code only calls Warehouse.run


def test_card_validates_when_present():
    p = ROOT / "results" / "sql-agent" / "card.json"
    if not p.is_file():
        pytest.skip("card not written yet")
    c = json.loads(p.read_text())
    assert card.problems(c) == [] and c["module"] == "sql-agent"


def test_answer_checker_trailing_dot_and_percent():
    assert A.answer_in_result("Day?", "The busiest day was 2026-03-14.", {"rows": [["2026-03-14"]], "columns": ["d"], "sql": "x"})
    assert A.answer_in_result("Rate?", "About 4.90% (0.0490).", {"rows": [[0.04900610116]], "columns": ["r"], "sql": "x"})
    assert not A.answer_in_result("Rate?", "About 9.90%.", {"rows": [[0.049]], "columns": ["r"], "sql": "x"})
