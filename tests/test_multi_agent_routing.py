"""multi-agent-routing: routing rule, checker, send-back, replay without fallback, ledger before live calls, statistics,
and the committed runs replayed on a rebuilt warehouse. No model, no network."""

import json
import re
import shutil
from pathlib import Path

import pytest

from aap import ROOT, card, llm
from aap import contract as contract_mod
from aap.budget import BudgetExceeded, Ledger
from aap.trace import Tracer
from multi_agent_routing import checker, prompts, report, runner, stats
from multi_agent_routing import graph as G
from sql_agent.gate import Warehouse

MODULE = "multi-agent-routing"
RES = ROOT / "results" / MODULE
DOCS = (ROOT / "docs" / "multi-agent-routing.md").read_text()

# ---- checker ----


def res(columns, rows, truncated=False):
    return {"columns": columns, "rows": rows, "row_count": len(rows), "truncated": truncated}


def test_checker_flags_empty_truncated_range_and_grain():
    assert checker.findings(res(["n"], [])) and "empty" in checker.findings(res(["n"], []))[0]
    assert any("cut" in f for f in checker.findings(res(["n"], [[1]], truncated=True)))
    assert checker.findings(res(["return_rate"], [[0.12]])) == []
    assert checker.findings(res(["return_rate"], [[12.0]]))  # a percentage written as 12
    assert checker.findings(res(["gross_margin_pct"], [[-1.5]]))
    assert checker.findings(res(["x_share"], [[40.0]]))
    assert checker.findings(res(["usd_rate"], [[1.08]])) == []
    assert any("repeats" in f for f in checker.findings(res(["region", "n"], [["EU", 1], ["EU", 2]])))
    assert checker.findings(res(["region", "n"], [["EU", 1], ["US", 2]])) == []
    assert checker.findings(res(["target_attainment"], [[1.4]]), ("target_attainment",)) == []


# ---- routing rule, send-back, no fallback (fake asker, real warehouse gate) ----


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    from warehouse_data import build as b

    out = tmp_path_factory.mktemp("wh")
    b.build(out)
    return out / "warehouse.duckdb"


def own(db, tmp_path, name="w.duckdb"):
    """A private copy: DuckDB shares one engine per file inside a process and the gate locks its configuration."""
    dst = tmp_path / name
    shutil.copyfile(db, dst)
    return dst


class Fake:
    """Answers the planner with `difficulty` and the SQL node from a script of replies."""

    run = "fake"

    def __init__(self, difficulty, sql_replies):
        self.difficulty, self.sql_replies, self.models = difficulty, list(sql_replies), []

    def __call__(self, msgs, model, params):
        self.models.append(model.model)
        if "difficulty" in params.get("json_schema", {}).get("properties", {}):
            text = self.difficulty if isinstance(self.difficulty, str) and self.difficulty.startswith("{") else \
                json.dumps({"difficulty": self.difficulty, "plan": "p"})  # fmt: skip
        else:
            text = json.dumps({"sql": self.sql_replies.pop(0)})
        return {"text": text, "usage": {"input_tokens": 10, "output_tokens": 5}, "latency_ms": 1.0}


def graph(db, tmp_path, fake):
    tmp_path.mkdir(exist_ok=True)
    return G.RoutedGraph(Warehouse(own(db, tmp_path)), fake, tracer=Tracer(tmp_path / "t.jsonl"), table_order=contract_mod.tables())


COUNT = "SELECT count(*) FROM customers"
EMPTY = "SELECT region, count(*) FROM customers WHERE 1 = 0 GROUP BY region"


@pytest.mark.parametrize("difficulty,sql_model,route", [("simple", "haiku", "cheap"), ("hard", "sonnet", "strong"),
                                                       ("easy", "sonnet", "strong"), ("not json", "sonnet", "strong"),
                                                       ('{"plan": "x"}', "sonnet", "strong")])
def test_planner_decides_the_model_of_the_sql_node(db, tmp_path, difficulty, sql_model, route):
    f = Fake(difficulty, [COUNT])
    r = graph(db, tmp_path, f).ask("How many customers do we have?")
    assert f.models == ["haiku", sql_model] and r["route"] == route and r["sendbacks"] == 0
    assert r["rows"] == [[2000]] or r["rows"] == [(2000,)]
    assert set(r["tokens"]) == {"haiku", sql_model} or r["tokens"]["haiku"]["calls"] == 2


def test_checker_sends_back_once_and_always_to_sonnet(db, tmp_path):
    f = Fake("simple", [EMPTY, COUNT])
    r = graph(db, tmp_path, f).ask("How many customers do we have?")
    assert f.models == ["haiku", "haiku", "sonnet"] and r["sendbacks"] == 1 and r["findings"] == []
    assert r["rows"][0][0] == 2000 and r["model_calls"] == 3


def test_second_send_back_never_happens_and_a_failed_second_try_keeps_the_first_result(db, tmp_path):
    f = Fake("simple", [EMPTY] + ["DROP TABLE customers"] * 3)  # the second try never gives executable SQL
    r = graph(db, tmp_path, f).ask("How many customers do we have?")
    assert r["sendbacks"] == 1 and r["row_count"] == 0 and r["sql"] and "1 = 0" in r["sql"]
    f = Fake("simple", [EMPTY, EMPTY])
    r = graph(db, tmp_path / "b", f).ask("How many customers do we have?")
    assert r["sendbacks"] == 1 and f.models.count("sonnet") == 1 and r["findings"]  # no third pass


def test_a_refusal_is_not_checked_and_not_sent_back(db, tmp_path):
    f = Fake("hard", [None])
    r = graph(db, tmp_path, f).ask('What was our customer satisfaction (NPS) score in Q1 2026?')
    assert r["sql"] is None and r["refusal"] and r["sendbacks"] == 0 and f.models == ["haiku", "sonnet"]


def test_the_planner_never_sees_the_question_set_tags():
    assert "tag" not in prompts.PLANNER_SYSTEM.lower()
    assert prompts.planner_user("q", ["orders"], ["m"]) == "Question: q\nCandidate tables: orders\nCandidate metrics: m"


# ---- asker: replay first, ledger before a live call, no fallback, no Bedrock ----

MSGS = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}]


def asker(tmp_path, env, limits=None):
    ledger = Ledger(MODULE, root=tmp_path, limits=limits or {"calls": 900})
    return G.Asker("t-run", env, tmp_path, ledger, live=llm.mode(env) != "recorded"), ledger


def test_recorded_mode_without_a_recording_raises_and_never_calls_a_model(tmp_path, monkeypatch):
    a, ledger = asker(tmp_path, {"AAP_LLM": "recorded"})
    monkeypatch.setitem(llm.LIVE, "claude-cli", lambda *x: pytest.fail("a model was called"))
    with pytest.raises(llm.RecordingMissing):
        a(MSGS, G.HAIKU, {})
    assert ledger.lines == []


def test_recording_miss_fails():
    with pytest.raises(llm.RecordingMissing):
        llm.complete(MSGS, module=MODULE, run="graph-1", backend="claude-cli", model="haiku", params={"x": 1},
                     env={"AAP_LLM": "recorded"})  # fmt: skip


def test_live_call_is_planned_before_it_runs_then_recorded_then_replayed(tmp_path, monkeypatch):
    seen = []

    def fake(model, messages, tools, params, env):
        seen.append(len(Ledger(MODULE, root=tmp_path).lines))
        return {"text": "{}", "tool_calls": [], "usage": {"input_tokens": 3, "output_tokens": 2}, "latency_ms": 1.0,
                "stop": None}  # fmt: skip

    monkeypatch.setitem(llm.LIVE, "claude-cli", fake)
    env = {"AAP_LLM": "claude-cli", "AAP_RECORD": "1", "AAP_LOCK_DIR": str(tmp_path / "locks")}
    a, ledger = asker(tmp_path, env)
    assert a(MSGS, G.SONNET, {})["replayed"] is False and seen == [1] and a.live_calls == 1
    assert [x["event"] for x in ledger.lines] == ["plan", "result"]
    assert a(MSGS, G.SONNET, {})["replayed"] is True and len(ledger.lines) == 2 and len(seen) == 1


def test_budget_exceeded_stops_before_the_call(tmp_path, monkeypatch):
    monkeypatch.setitem(llm.LIVE, "claude-cli", lambda *x: pytest.fail("called over the ceiling"))
    a, _ = asker(tmp_path, {"AAP_LLM": "claude-cli", "AAP_LOCK_DIR": str(tmp_path / "l")}, limits={"calls": 0})
    with pytest.raises(BudgetExceeded):
        a(MSGS, G.HAIKU, {})


def test_no_other_backend_is_called_live(tmp_path):
    a, _ = asker(tmp_path, {"AAP_LLM": "bedrock"})
    with pytest.raises(RuntimeError, match="no Bedrock"):
        a(MSGS, G.sa.Model("bedrock", "x", {}), {})


# ---- statistics and the pre-registration ----


def run_items(correct):
    return [{"id": f"i{k}", "match": c, "tags": []} for k, c in enumerate(correct)]


def test_paired_ci_is_deterministic_and_the_verdict_follows_the_lower_bound():
    s = [run_items([1, 1, 0, 1, 0, 1, 1, 0] * 8)]
    same = stats.paired_ci(s, s)
    assert same == stats.paired_ci(s, s) and same["mean"] == 0 and same["lo"] == same["hi"] == 0
    assert stats.verdict(same) == "PASS"
    worse = [run_items([0, 1, 0, 1, 0, 0, 1, 0] * 8)]
    ci = stats.paired_ci(s, worse)
    assert ci["mean"] < 0 and ci["lo"] <= ci["mean"] <= ci["hi"]
    assert stats.verdict({"lo": -0.10 - 1e-9}) == "FAIL" and stats.verdict({"lo": -0.0999}) == "PASS"
    assert stats.pair_counts(s, worse)["only_single"] > 0


def test_margin_and_plan_are_in_the_docs_before_the_runs():
    assert stats.MARGIN == 0.10 and "**Margin: 10 percentage points**" in DOCS
    assert "Pre-registration" in DOCS and "first phrasing of each of the 66 intents" in DOCS
    assert "price-list" in DOCS and "platform.claude.com/docs/en/about-claude/pricing" in DOCS
    assert DOCS.index("Pre-registration") < DOCS.index("Addendum A")


def test_prices_file_names_url_and_read_date():
    p = (ROOT / "src" / "multi_agent_routing" / "prices.toml").read_text()
    assert "platform.claude.com/docs/en/about-claude/pricing" in p and "2026-11-29" in p
    assert stats.usd({"haiku": {"input_tokens": 1_000_000, "output_tokens": 1_000_000}}) == pytest.approx(0.60)
    assert stats.usd({"sonnet": {"input_tokens": 1_000_000, "output_tokens": 1_000_000}}) == pytest.approx(12.0)


# ---- committed runs, replayed on a rebuilt warehouse ----


@pytest.mark.parametrize("name", runner.run_names())
def test_committed_runs_replay_to_the_stored_results(name, db, tmp_path):
    stored = runner.load_run(name)
    again = runner.run_arm(name, own(db, tmp_path), env={"AAP_LLM": "recorded"}, root=ROOT, write=False,
                           ledger=Ledger(MODULE, root=tmp_path))  # fmt: skip
    assert again["live_calls"] == 0 and again["n"] == stored["n"] == 66 and stored["stopped"] is None
    for a, b in zip(again["items"], stored["items"], strict=True):
        assert (a["id"], a["match"], a["route"], a["model_calls"], a["tokens"]) == \
               (b["id"], b["match"], b["route"], b["model_calls"], b["tokens"])  # fmt: skip


def test_a_changed_planner_prompt_is_a_missing_recording(db, tmp_path, monkeypatch):
    monkeypatch.setattr(prompts, "PLANNER_SYSTEM", prompts.PLANNER_SYSTEM + " Be brief.")
    with pytest.raises(llm.RecordingMissing):
        runner.run_arm("graph-1", own(db, tmp_path), env={"AAP_LLM": "recorded"}, root=ROOT, write=False, workers=1,
                       ledger=Ledger(MODULE, root=tmp_path))  # fmt: skip


def test_both_arms_answered_the_same_items():
    for n in runner.RUNS:
        s, g = runner.load_run(f"single-{n}"), runner.load_run(f"graph-{n}")
        assert [i["id"] for i in s["items"]] == [i["id"] for i in g["items"]]
        assert all(i["route"] in ("cheap", "strong") for i in g["items"])


def test_card_is_built_from_the_result_files_and_valid():
    c = report.build_card(ROOT)
    assert card.problems(c) == []
    committed = json.loads((RES / "card.json").read_text())
    assert committed["results"] == json.loads(json.dumps(c["results"]))
    names = [r["metric"] for r in c["results"]]
    for m in ("paired_accuracy_diff_ci95", "noninferiority_verdict", "routed_to_cheap_share", "usd_per_question_routed",
              "tokens_per_question_routed"):  # fmt: skip
        assert names.count(m) == 1
    usd = next(r for r in c["results"] if r["metric"] == "usd_per_question_routed")
    assert "price-list" in usd["note"] and "platform.claude.com" in usd["note"] and "2026-11-29" in usd["note"]


def test_ledger_is_append_only_claude_cli_only_and_within_the_ceiling():
    lines = [json.loads(x) for x in (RES / "budget.jsonl").read_text().splitlines()]
    planned = sum(x["ceiling"] for x in lines if x["event"] == "plan" and x["unit"] == "calls")
    assert planned <= 900 and all(x["event"] in ("plan", "result") for x in lines)
    assert all(x["kind"] == "claude-cli" for x in lines if x["event"] == "plan")
    done = sum(1 for x in lines if x["event"] == "result")
    assert done == planned  # every planned call has its result line


def test_every_recorded_call_is_claude_cli_haiku_or_sonnet():
    for f in Path(ROOT / "recordings" / MODULE).glob("*.jsonl"):
        for line in f.read_text().splitlines():
            e = json.loads(line)
            assert e["backend"] == "claude-cli" and e["model"] in ("haiku", "sonnet")


def test_docs_name_every_registered_run():
    assert re.search(r"3 pairs", DOCS) and "single-1..3" in DOCS
