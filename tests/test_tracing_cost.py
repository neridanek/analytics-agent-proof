import json
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from aap import trace  # noqa: E402
from aap.budget import BudgetExceeded, Ledger  # noqa: E402
from tracing_cost import cost, export, keys, limits, readback  # noqa: E402

NOVA = "amazon.nova-lite-v1:0"
CLAUDE = "claude-sonnet-5-5"


def make_spans(path, runs):
    """runs: [(model, tokens_in, tokens_out)]; one question each: invoke_agent > chat + execute_tool."""
    for i, (model, tin, tout) in enumerate(runs):
        t = trace.Tracer(path, trace_id=f"{i + 1:032x}")
        with t.span("invoke_agent", question=f"synthetic question {i}"):
            with t.span("chat", model=model, **{"gen_ai.request.model": model, "gen_ai.usage.input_tokens": tin,
                                                "gen_ai.usage.output_tokens": tout}):  # fmt: skip
                pass
            with t.span("execute_tool", sql="SELECT 1") as a:
                a["result"] = "1 row"
    return trace.read(path)


class Fake:
    """Stand-in for Langfuse Cloud: in-memory span exporter for the write path, mock HTTP for the read path."""

    def __init__(self, key):
        self.exporter = InMemorySpanExporter()
        self.http_calls, self.scores = [], []
        self.client = Langfuse(public_key=key, secret_key="sk-test", base_url="http://langfuse.invalid",
                               span_exporter=self.exporter, httpx_client=httpx.Client(transport=httpx.MockTransport(self._h)),
                               flush_interval=0.05)  # fmt: skip

    def _h(self, request):
        self.http_calls.append(request.url.path)
        if request.url.path == "/api/public/scores":
            self.scores.append(json.loads(request.content))
            return httpx.Response(200, json={})
        assert request.url.path == "/api/public/v2/observations"
        tid = request.url.params["traceId"]
        data = []
        for s in self.exporter.get_finished_spans():
            if f"{s.context.trace_id:032x}" != tid:
                continue
            a = s.attributes
            data.append({"id": f"{s.context.span_id:016x}", "traceId": tid, "startTime": "2026-01-01T00:00:00Z", "projectId": "p", "type": "GENERATION" if a.get("langfuse.observation.type") == "generation" else "SPAN",
                         "usageDetails": json.loads(a.get("langfuse.observation.usage_details", "{}"))})  # fmt: skip
        return httpx.Response(200, json={"data": data, "meta": {}})


@pytest.fixture
def fake(request):
    f = Fake(f"pk-test-{request.node.name}")
    yield f
    f.client.shutdown()


def test_export_keeps_structure_times_tokens_and_cost(tmp_path, fake):
    spans = make_spans(tmp_path / "s.jsonl", [(NOVA, 1000, 200), (CLAUDE, 3000, 400)])
    led = Ledger("tracing-cost", root=tmp_path)
    res = export.export(spans, fake.client, led, scores={spans[0]["trace_id"]: {"name": "eval", "value": 1.0}},
                        cost_fn=lambda s: 0.5 if span_is_nova(s) else None)  # fmt: skip
    done = {
        s.name: s for s in fake.exporter.get_finished_spans() if s.context.trace_id == int(spans[0]["trace_id"], 16)
    }
    assert set(done) == {"invoke_agent", "chat", "execute_tool"}
    by_jsonl = {s["name"]: s for s in spans if s["trace_id"] == spans[0]["trace_id"]}
    for name, s in done.items():
        assert s.start_time == export.to_ns(by_jsonl[name]["start"])
        assert s.end_time == export.end_ns(by_jsonl[name])
    root, chat = done["invoke_agent"], done["chat"]
    assert root.attributes["langfuse.internal.as_root"] is True and "langfuse.internal.as_root" not in chat.attributes
    assert chat.parent.span_id == root.context.span_id
    assert chat.attributes["langfuse.observation.type"] == "generation"
    assert json.loads(chat.attributes["langfuse.observation.usage_details"]) == {"input": 1000, "output": 200}
    assert json.loads(chat.attributes["langfuse.observation.cost_details"]) == {"total": 0.5}
    assert "langfuse.observation.cost_details" not in next(
        s for s in fake.exporter.get_finished_spans() if s.name == "chat" and s.context.trace_id == 2
    ).attributes  # fmt: skip
    assert res["units"] == 6 + 2 + 1 and res["spans"] == 6 and res["scores"] == 1
    sent = fake.scores[0][0]
    assert sent["name"] == "eval" and sent["traceId"] == spans[0]["trace_id"] and sent["value"] == 1.0
    assert [x["event"] for x in led.lines] == ["plan", "result"]
    assert led.lines[0]["ceiling"] == 9


def span_is_nova(s):
    return s["attrs"]["model"].startswith("amazon.")


def test_readback_equals_jsonl_and_flags_a_difference(tmp_path, fake):
    spans = make_spans(tmp_path / "s.jsonl", [(NOVA, 1000, 200), (NOVA, 500, 50)])
    export.export(spans, fake.client, Ledger("tracing-cost", root=tmp_path))
    assert readback.compare(spans, fake.client)["equal"] is True
    chats = [s for s in spans if s["name"] == "chat"]
    chats[1]["attrs"]["gen_ai.usage.input_tokens"] += 1  # JSONL says one more token than Langfuse holds
    res = readback.compare(spans, fake.client)
    assert res["equal"] is False and len(res["diffs"]) == 1
    assert set(fake.http_calls) == {"/api/public/v2/observations"}  # no score sent in this test


def test_missing_trace_in_langfuse_is_not_equal(tmp_path, fake):
    spans = make_spans(tmp_path / "s.jsonl", [(NOVA, 10, 5)])
    assert readback.compare(spans, fake.client)["equal"] is False  # nothing exported


def test_units_over_the_limit_stop_before_sending(tmp_path, fake):
    spans = make_spans(tmp_path / "s.jsonl", [(NOVA, 10, 5)])
    led = Ledger("tracing-cost", root=tmp_path, limits={"units": 3})
    with pytest.raises(BudgetExceeded):
        export.export(spans, fake.client, led)
    fake.client.flush()
    assert fake.exporter.get_finished_spans() == () and led.lines == []


def test_children_before_parents_in_jsonl_still_link(tmp_path):
    spans = [{"trace_id": "a" * 32, "span_id": "c1", "parent_id": "p1", "name": "chat", "start": "2026-01-01T00:00:01.000000Z",
              "duration_ms": 1, "status": "ok", "attrs": {}},
             {"trace_id": "a" * 32, "span_id": "p1", "parent_id": None, "name": "invoke_agent", "start": "2026-01-01T00:00:00.000000Z",
              "duration_ms": 5, "status": "ok", "attrs": {}}]  # fmt: skip
    assert [s["span_id"] for s in export.parents_first(spans)] == ["p1", "c1"]


def test_cost_table_nova_claude_and_missing_price(tmp_path):
    spans = make_spans(
        tmp_path / "s.jsonl", [(NOVA, 2000, 500), (NOVA, 1000, 100), (CLAUDE, 3000, 400), ("some-local.gguf", 5, 5)]
    )
    t = cost.cost_table(spans)
    # (2000 x 0.00006 + 500 x 0.00024)/1000 = 0.00024 ; (1000 x 0.00006 + 100 x 0.00024)/1000 = 0.000084
    assert t[NOVA]["usd_per_question"] == pytest.approx((0.00024 + 0.000084) / 2)
    assert t[CLAUDE]["usd_per_question"] == "not applicable: subscription"
    assert t[CLAUDE]["input_tokens_per_question"] == 3000
    assert t["some-local.gguf"]["usd_per_question"] is None
    rows = {r["metric"]: r for r in cost.card_rows(t, "local", price_read_at="2026-11-29")}
    assert isinstance(rows["usd_per_question_nova_lite_estimate"]["value"], float)
    assert rows["usd_per_question_claude"]["value"] == "not applicable: subscription"
    assert (
        rows["usd_per_question_some_local_gguf"]["value"] == "n/a"
        and "n/a" in rows["usd_per_question_some_local_gguf"]["note"]
    )
    assert sum(m.startswith("latency_p95_ms_") for m in rows) == 3
    assert cost.missing_models(t, ("nova", "claude", "llama")) == ["llama"]


def test_percentiles():
    assert cost.percentile([10], 95) == 10 and cost.percentile([], 50) is None
    v = list(range(1, 101))
    assert cost.percentile(v, 50) == pytest.approx(50.5) and cost.percentile(v, 95) == pytest.approx(95.05)


def test_question_limits_count_breaches():
    lim = limits.QuestionLimits(max_tokens_per_question=1000, max_usd_per_question=0.01)
    lim.charge("q1", 600, 0.001)
    with pytest.raises(limits.QuestionLimitExceeded):
        lim.charge("q1", 600, 0.001)
    lim.next_question()
    with pytest.raises(limits.QuestionLimitExceeded):
        lim.charge("q2", 10, 0.02)
    assert [b["limit"] for b in lim.breaches] == ["max_tokens_per_question", "max_usd_per_question"]


def test_keys_from_keychain_only(monkeypatch):
    seen = []

    def run(cmd, **kw):
        seen.append(cmd)
        val = {"public-key": "pk-x", "secret-key": "sk-x", "base-url": ""}[cmd[cmd.index("-a") + 1]]
        return subprocess.CompletedProcess(cmd, 0, stdout=val + "\n")

    got = keys.read_keys(run)
    assert got == {"public_key": "pk-x", "secret_key": "sk-x", "base_url": keys.DEFAULT_BASE_URL}
    assert all(c[:5] == ["security", "find-generic-password", "-s", "aap-langfuse", "-a"] for c in seen)
    with pytest.raises(RuntimeError):
        keys.read_keys(lambda cmd, **kw: subprocess.CompletedProcess(cmd, 44, stdout=""))


def test_split_questions_and_generation_only_tokens(tmp_path):
    t = trace.Tracer(tmp_path / "s.jsonl", trace_id="e" * 32)  # one Tracer, two questions: one trace id in the file
    for q in ("a", "b"):
        with t.span("invoke_agent", question_id=q, model="sonnet", input_tokens=500, output_tokens=5):
            with t.span("chat", model="sonnet", input_tokens=500, output_tokens=5):
                pass
    spans = export.split_questions(trace.read(tmp_path / "s.jsonl"))
    assert len({s["trace_id"] for s in spans}) == 2
    assert all(s["attrs"]["jsonl_trace_id"] == "e" * 32 for s in spans)
    # the root repeats its chat's tokens; only the chat counts
    assert sum(sum(readback.jsonl_summary(spans)[k][f] for f in ("input_tokens", "output_tokens"))
               for k in readback.jsonl_summary(spans)) == 2 * 505  # fmt: skip
    t2 = cost.cost_table(trace.read(tmp_path / "s.jsonl"))
    assert t2["sonnet"]["questions"] == 2 and t2["sonnet"]["usd_per_question"] == cost.CLAUDE_USD


def test_committed_card_rebuilds_offline():
    from tracing_cost import run

    root = Path(__file__).resolve().parent.parent
    if not (root / "results" / "tracing-cost" / "export.json").is_file():
        pytest.skip("stage B files not present")
    assert json.loads((root / "results" / "tracing-cost" / "card.json").read_text()) == run.build_card()
