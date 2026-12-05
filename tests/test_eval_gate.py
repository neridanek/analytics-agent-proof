"""eval-gate: scoring by type, statistics, gate rules, replay without fallback, ledger before live calls, judge rules.

No model, no network. The committed-artifact tests rebuild the warehouse into a temp dir (about 4 s) and replay the
recordings in recordings/eval-gate/ (answers of real models) through the agent graph.
"""

import json
import random
from pathlib import Path

import pytest

from aap import ROOT, llm
from aap.budget import BudgetExceeded, Ledger
from eval_gate import compare, gate, judge, runner, stats
from sql_agent import agent as sa

# ---- scoring by type ----


def rec(rows, refusal=None, truncated=False):
    return {"rows": rows, "refusal": refusal, "truncated": truncated}


def test_table_is_order_insensitive_and_ignores_column_names():
    truth = [("web", 10), ("store", 4)]
    assert compare.score("table", "SELECT 1", truth, rec([["store", 4], ["web", 10]]))
    assert not compare.score("table", "SELECT 1", truth, rec([["store", 4], ["web", 11]]))
    assert not compare.score("table", "SELECT 1", truth, rec([["web", 10]]))


def test_decimals_come_back_as_text_from_the_gate_and_still_match():
    from decimal import Decimal

    assert compare.score("number", "SELECT 1", [(Decimal("1234.5600"),)], rec([["1234.56"]]))
    assert compare.score("number", "SELECT 1", [(12.5,)], rec([[12.504]]))
    assert not compare.score("number", "SELECT 1", [(12.5,)], rec([[12.6]]))


def test_scalar_needs_one_row_and_one_column():
    assert not compare.score("number", "SELECT 1", [(5,)], rec([[5, "extra"]]))
    assert not compare.score("number", "SELECT 1", [(5,)], rec([[5], [5]]))
    assert compare.score("string", "SELECT 1", [("SKU-001",)], rec([[" sku-001 "]]))
    assert compare.score("bool", "SELECT 1", [(True,)], rec([[True]]))
    assert not compare.score("bool", "SELECT 1", [(True,)], rec([[1]]))


def lrec(rows, columns):
    return {"rows": rows, "refusal": None, "truncated": False, "columns": columns}


def test_lenient_passes_a_hit_with_an_extra_text_column_and_strict_still_fails_it():
    r = lrec([["SKU-0071", "Rugged Sneaker 71", "237.17"]], ["sku", "name", "list_price_usd"])
    assert not compare.score("string", "SELECT 1", [("SKU-0071",)], r)
    assert compare.score("string", "SELECT 1", [("SKU-0071",)], r, lenient=True)
    d = lrec([["2026-03-31", "GBP", 1.3171]], ["rate_date", "currency", "usd_rate"])
    assert not compare.score("number", "SELECT 1", [(1.3171,)], d)
    assert compare.score("number", "SELECT 1", [(1.3171,)], d, lenient=True)
    keyed = lrec([[55, "101.68", "EUR"]], ["return_id", "refund_amount", "currency"])  # an id column is not a metric
    assert compare.score("number", "SELECT 1", [(101.68,)], keyed, lenient=True)


def test_lenient_refuses_several_numbers_with_one_accidental_hit():
    r = lrec([[30, 42, 826, 0.05]], ["return_events", "units_returned", "units_sold", "return_rate"])
    assert not compare.score("number", "SELECT 1", [(30,)], r, lenient=True)
    assert not compare.score("number", "SELECT 1", [(30,)], lrec([[30, "42.00"]], ["a", "b"]), lenient=True)  # numeric text too
    assert not compare.score("number", "SELECT 1", [(30,)], lrec([[30, 30]], ["a", "b"]), lenient=True)  # two hits
    assert not compare.score("number", "SELECT 1", [(30,)], lrec([[31, "x"]], ["a", "b"]), lenient=True)  # no hit


def test_lenient_changes_nothing_else():
    assert not compare.score("number", "SELECT 1", [(5,)], lrec([[5, "x"], [5, "y"]], ["a", "b"]), lenient=True)  # 2 rows
    assert not compare.score("bool", "SELECT 1", [(True,)], lrec([[True, "x"]], ["a", "b"]), lenient=True)
    assert not compare.score("table", "SELECT 1", [("a",)], lrec([["a", "b"]], ["x", "y"]), lenient=True)
    assert compare.score("number", "SELECT 1", [(5,)], lrec([[5]], ["a"]), lenient=True)  # strict pass stays a pass
    assert not compare.score("string", compare.UNANSWERABLE, [], lrec([["a", "b"]], ["x", "y"]), lenient=True)


def test_set_compares_first_column_values():
    assert compare.score("set", "SELECT 1", [("a",), ("b",)], rec([["b", 3], ["a", 1]]))
    assert not compare.score("set", "SELECT 1", [("a",), ("b",)], rec([["a", 1]]))


def test_unanswerable_passes_only_on_a_refusal():
    u = compare.UNANSWERABLE
    assert compare.score("string", u, [], rec(None, refusal="no such column"))
    assert not compare.score("string", u, [], rec([[42]]))
    assert not compare.score("string", u, [], rec(None, refusal=None))  # tries exhausted is not a refusal


def test_prose_is_never_compared():
    assert not compare.score("number", "SELECT 1", [(5,)], {"rows": None, "refusal": None, "answer": "5"})


def test_truncated_result_is_wrong():
    assert not compare.score("table", "SELECT 1", [("a",)], rec([["a"]], truncated=True))


# ---- statistics ----


def items(pattern):
    """pattern: {intent: [bool per phrasing]}"""
    return [{"id": k, "k": j, "match": m, "tags": ["t"] if k < "m" else ["u"]} for k, v in pattern.items() for j, m in enumerate(v)]


def test_bootstrap_is_deterministic_and_brackets_the_mean():
    run = items({c: [i % 3 != 0, i % 2 == 0] for i, c in enumerate("abcdefghijkl")})
    a, b = stats.bootstrap([run], resamples=500), stats.bootstrap([run], resamples=500)
    assert a == b
    assert a["lo"] <= a["mean"] <= a["hi"] and 0 <= a["lo"] and a["hi"] <= 1
    assert stats.bootstrap([run], seed=8, resamples=500) != a


def test_bootstrap_resamples_intents_not_phrasings():
    # all phrasings of an intent agree, so the interval is wide; an all-correct set has zero width
    wide = items({c: [i % 2 == 0] * 3 for i, c in enumerate("abcdefghij")})
    ci = stats.bootstrap([wide], resamples=500)
    assert ci["hi"] - ci["lo"] > 0.3
    full = stats.bootstrap([items({c: [True, True] for c in "abcdefghij"})], resamples=200)
    assert full["lo"] == full["hi"] == 1.0


def test_spread_and_tags():
    r1, r2 = items({"a": [True, False], "n": [True]}), items({"a": [False, False], "n": [True]})
    sp = stats.spread([r1, r2])
    assert sp["runs"] == 2 and sp["min"] == pytest.approx(1 / 3) and sp["max"] == pytest.approx(2 / 3)
    assert sp["std"] == pytest.approx(0.2357, abs=1e-3)
    tags = stats.by_tag([r1, r2])
    assert tags["t"]["n"] == 4 and tags["u"]["accuracy"] == 1.0


def test_wilson_known_values():
    p, lo, hi = stats.wilson(8, 10)
    assert p == 0.8 and lo == pytest.approx(0.4902, abs=1e-3) and hi == pytest.approx(0.9433, abs=1e-3)
    assert stats.wilson(0, 0)[0] != stats.wilson(0, 0)[0]  # nan


# ---- gate ----


def test_threshold_is_lower_bound_minus_margin():
    run = items({c: [i % 4 != 0] * 2 for i, c in enumerate("abcdefghijklmnop")})
    t = gate.compute_threshold([run, run])
    assert t["threshold"] == pytest.approx(t["lower95"] - 0.02)
    assert gate.verdict(t["threshold"], t["threshold"])["pass"]
    assert not gate.verdict(t["threshold"] - 0.001, t["threshold"])["pass"]


def test_threshold_is_refused_once_a_candidate_exists(tmp_path):
    (tmp_path / "results" / "eval-gate" / "runs").mkdir(parents=True)
    (tmp_path / "results" / "eval-gate" / "runs" / f"{gate.REFERENCE}.json").write_text("{}")
    with pytest.raises(RuntimeError, match="must be written before"):
        gate.write_threshold(tmp_path)


def test_candidate_run_needs_the_threshold(tmp_path):
    with pytest.raises(FileNotFoundError, match="threshold"):
        gate.load_threshold(tmp_path)


# ---- the asker: replay first, ledger before a live call, no fallback ----


def asker(tmp_path, env, limits=None, model=runner.HAIKU):
    cfg = runner.Config("haiku", model)
    ledger = Ledger("eval-gate", root=tmp_path, limits=limits or {"calls": 900})
    return runner.Asker(cfg, "t-run", env, tmp_path, ledger), ledger


MSGS = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}]


def test_recorded_mode_without_a_recording_raises_and_never_calls_a_model(tmp_path, monkeypatch):
    a, ledger = asker(tmp_path, {"AAP_LLM": "recorded"})
    monkeypatch.setattr(llm, "_claude_cli", lambda *x: pytest.fail("a model was called"))
    monkeypatch.setitem(llm.LIVE, "claude-cli", lambda *x: pytest.fail("a model was called"))
    with pytest.raises(llm.RecordingMissing):
        a(MSGS, "write_sql")
    assert ledger.lines == []


def test_live_call_is_planned_before_it_runs_then_recorded_then_replayed(tmp_path, monkeypatch):
    seen = []

    def fake(model, messages, tools, params, env):
        seen.append(len(Ledger("eval-gate", root=tmp_path).lines))  # the plan line is already on disk
        return {"text": '{"sql": "SELECT 1"}', "tool_calls": [], "usage": {"input_tokens": 3, "output_tokens": 2},
                "latency_ms": 1.0, "stop": None}  # fmt: skip

    monkeypatch.setitem(llm.LIVE, "claude-cli", fake)
    env = {"AAP_LLM": "claude-cli", "AAP_RECORD": "1", "AAP_LOCK_DIR": str(tmp_path / "locks")}
    a, ledger = asker(tmp_path, env)
    r1 = a(MSGS, "write_sql")
    assert seen == [1] and r1["replayed"] is False and a.live_calls == 1
    assert [x["event"] for x in ledger.lines] == ["plan", "result"]
    r2 = a(MSGS, "write_sql")  # same request: replayed from the recording, no second call, no new ledger line
    assert r2["replayed"] is True and len(ledger.lines) == 2 and len(seen) == 1


def test_budget_exceeded_stops_before_the_call(tmp_path, monkeypatch):
    monkeypatch.setitem(llm.LIVE, "claude-cli", lambda *x: pytest.fail("called over the ceiling"))
    a, _ = asker(tmp_path, {"AAP_LLM": "claude-cli", "AAP_LOCK_DIR": str(tmp_path / "l")}, limits={"calls": 0})
    with pytest.raises(BudgetExceeded):
        a(MSGS, "write_sql")


def test_answer_node_is_a_stub_and_makes_no_call(tmp_path, monkeypatch):
    monkeypatch.setitem(llm.LIVE, "claude-cli", lambda *x: pytest.fail("called"))
    a, ledger = asker(tmp_path, {"AAP_LLM": "claude-cli"})
    assert a(MSGS, "answer")["usage"]["input_tokens"] == 0 and ledger.lines == []


def test_bedrock_is_never_called(tmp_path):
    a, _ = asker(tmp_path, {"AAP_LLM": "bedrock"}, model=sa.NOVA)
    with pytest.raises(sa.BedrockDisabled):
        a(MSGS, "write_sql")
    assert "bedrock" not in {c.model.backend for c in runner.CONFIGS.values()}


def test_degraded_prompt_drops_descriptions_but_keeps_names_and_types():
    from sql_agent import prompts

    d = prompts.schema_block(runner.degraded_contract(), None)
    full = prompts.schema_block(None, runner.SEMANTICS)
    assert "order_items" in d and "unit_price" in d and "Metric definitions" not in d
    assert len(d) < 0.7 * len(full)


# ---- judge ----


def test_split_is_deterministic_and_disjoint():
    ints = runner.load_intents()
    s = judge.make_split(ints)
    assert s == judge.make_split(ints)
    assert not set(s["dev"]) & set(s["test"]) and len(s["dev"]) + len(s["test"]) == len(ints)
    assert s["dev"] != sorted(i["id"] for i in ints)[: len(s["dev"])]  # shuffled, not the first ids


def test_sample_is_class_balanced_and_fixed():
    pool = [{"id": f"i{n}", "k": 0, "run": "r", "match": n % 3 == 0} for n in range(60)]
    s = judge.sample(pool, [f"i{n}" for n in range(60)], 15)
    assert sum(i["match"] for i in s) == 15 == sum(not i["match"] for i in s)
    assert s == judge.sample(pool, [f"i{n}" for n in range(60)], 15)


def test_unparsed_verdict_counts_as_incorrect_and_rates_use_wilson():
    assert judge.parse("not json") == (0, False) and judge.parse('{"correct": "yes"}') == (0, False)
    assert judge.parse('{"correct": true, "reason": "x"}') == (1, True)
    judged = [{"label": 1, "verdict": 1, "parsed": True}] * 8 + [{"label": 1, "verdict": 0, "parsed": True}] * 2 \
        + [{"label": 0, "verdict": 0, "parsed": True}] * 9 + [{"label": 0, "verdict": 1, "parsed": False}]  # fmt: skip
    r = judge.rates(judged)
    assert (r["tpr"], r["tnr"], r["unparsed"]) == (0.8, 0.9, 1)
    assert r["tnr_lo"] == pytest.approx(stats.wilson(9, 10)[1])


def test_judge_below_the_tnr_floor_cannot_gate():
    lenient = judge.rates([{"label": 0, "verdict": 1, "parsed": True}] * 30 + [{"label": 1, "verdict": 1, "parsed": True}] * 30)
    assert judge.can_gate(lenient) == (False, "judge_tnr_below_floor")
    strict = judge.rates([{"label": 0, "verdict": 0, "parsed": True}] * 40 + [{"label": 1, "verdict": 1, "parsed": True}] * 40)
    assert judge.can_gate(strict)[0] is True


def test_judge_message_never_carries_the_truth():
    item = {"id": "x", "question": "How many?", "sql": "SELECT 1", "columns": ["a"], "rows": [[1]], "row_count": 1,
            "truncated": False, "refusal": None, "truth_sql": "SELECT secret"}  # fmt: skip
    msgs = judge.messages(item, "schema")
    assert "secret" not in json.dumps(msgs)


# ---- committed runs and recordings ----

RUNS = ROOT / "results" / "eval-gate" / "runs"


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    from warehouse_data import build as b

    out = tmp_path_factory.mktemp("wh")
    b.build(out)
    return out / "warehouse.duckdb"


def test_replay_of_the_candidates_gives_the_committed_verdicts(db):
    code, lines = gate.ci_gate(db)
    assert code == 0, lines
    thr = gate.load_threshold()["threshold"]
    ref, deg = runner.load_run(gate.REFERENCE), runner.load_run(gate.DEGRADED)
    assert ref["accuracy"] >= thr > deg["accuracy"]


def test_a_changed_prompt_is_a_missing_recording(db, monkeypatch):
    from sql_agent import prompts

    monkeypatch.setattr(prompts, "SYSTEM", prompts.SYSTEM + " Be brief.")
    code, lines = gate.ci_gate(db)
    assert code == 1 and "missing recording" in lines[0]


def test_replayed_run_equals_the_stored_run(db):
    stored = runner.load_run(gate.REFERENCE)
    again = gate.replay(gate.REFERENCE, db)
    assert [i["match"] for i in again["items"]] == [i["match"] for i in stored["items"]]
    assert [i["match_posthoc_lenient"] for i in again["items"]] == [i["match_posthoc_lenient"] for i in stored["items"]]


def test_threshold_was_computed_from_calibration_runs_only():
    t = gate.load_threshold()
    assert t["computed_from"] == list(gate.CALIBRATION) and t["margin_pp"] == gate.MARGIN_PP
    docs = [runner.load_run(n) for n in gate.CALIBRATION]
    again = gate.compute_threshold([d["items"] for d in docs])
    assert again["threshold"] == pytest.approx(t["threshold"])


def test_runs_cover_every_phrasing_and_score_matches_the_comparer(db):
    intents = runner.load_intents()
    want = len(runner.build_items(intents))
    truth = runner.truth_rows(db, intents)
    by_id = {i["id"]: i for i in intents}
    for name in ("haiku-ref-1", "haiku-ref-2", gate.REFERENCE, gate.DESCRIPTIONS_ONLY, "qwen3-8b-1", "qwen3-8b-2",
                 "qwen3-8b-3", gate.DEGRADED):
        d = runner.load_run(name)
        n = len(intents) if runner.CONFIGS[name].first_phrasing_only else want
        assert d["n"] == n == len(d["items"]) and d["stopped"] is None
    d = runner.load_run("haiku-ref-1")
    for i in random.Random(1).sample(d["items"], 40):
        it = by_id[i["id"]]
        assert compare.score(it["type"], it["truth_sql"], truth[i["id"]], i) == i["match"]
    for name in ("haiku-ref-1", "qwen3-8b-1", "claude-ref-1"):  # the post-hoc field: never below strict, equals the rule
        for i in runner.load_run(name)["items"]:
            it = by_id[i["id"]]
            assert i["match_posthoc_lenient"] >= i["match"]
            if it["type"] in ("number", "string"):
                assert compare.score(it["type"], it["truth_sql"], truth[i["id"]], i, lenient=True) == i["match_posthoc_lenient"]


def test_budget_ledger_is_append_only_and_within_the_ceiling():
    lines = [json.loads(x) for x in (ROOT / "results" / "eval-gate" / "budget.jsonl").read_text().splitlines()]
    planned = sum(x["ceiling"] for x in lines if x["event"] == "plan" and x["unit"] == "calls")
    assert planned <= 900
    assert all(x["event"] in ("plan", "result") for x in lines)


def test_no_recording_holds_a_bedrock_call():
    for f in Path(ROOT / "recordings" / "eval-gate").glob("*.jsonl"):
        for line in f.read_text().splitlines():
            assert json.loads(line)["backend"] in ("claude-cli", "llamacpp")
