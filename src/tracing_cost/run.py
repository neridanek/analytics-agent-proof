"""Stage B: real sql-agent traces to Langfuse Cloud, read back, compared with the JSONL, card.

  python -m tracing_cost run      combine the sql-agent smoke traces, send, read back, write export.json + readback.json
  python -m tracing_cost card     build results/tracing-cost/card.{json,md} offline from the files above

The traces are the live smoke runs of sql-agent (replayed = false on every chat span); this module makes no model call.
"""

import json
import time
from datetime import UTC, datetime

from aap import ROOT, card, trace
from aap.budget import Ledger, prices
from tracing_cost import cost, export, limits, readback

RES = ROOT / "results" / "tracing-cost"
SRC = ROOT / "results" / "sql-agent"
RUNS = ("smoke-claude", "smoke-qwen3-8b")
SPANS = RES / "spans.jsonl"
HOST_NOTE = "cloud.langfuse.com EU"
CAPS = limits.DEFAULT_CAPS
CF_MODELS = ("amazon.nova-lite-v1:0", "amazon.nova-micro-v1:0")
CF_BASIS = "qwen3-8b-q4_k_m"
READ_PAUSE_S = 2.1


def combine():
    spans = [s for r in RUNS for s in trace.read(SRC / "traces" / f"{r}.jsonl")]
    SPANS.parent.mkdir(parents=True, exist_ok=True)
    SPANS.write_text("".join(json.dumps(s, sort_keys=True) + "\n" for s in spans))
    return spans


def scores_for(qspans):
    """Eval result of each question (result rows equal truth rows, from the sql-agent smoke files) as a score."""
    strict = {}
    for r in RUNS:
        d = json.loads((SRC / f"{r}.json").read_text())
        for it in d["items"]:
            strict[(d["backend"], it["id"])] = it.get("match_strict")
    out = {}
    for s in qspans:
        a = s["attrs"]
        if s["name"] == "invoke_agent" and strict.get((a["backend"], a["question_id"])) is not None:
            out[s["trace_id"]] = {"name": "result_match_strict", "value": 1.0 if strict[(a["backend"], a["question_id"])] else 0.0,
                                  "comment": f"{a['backend']}: agent rows equal truth_sql rows"}  # fmt: skip
    return out


def cmd_run():
    from langfuse import Langfuse

    from tracing_cost import keys

    spans = combine()
    q = export.split_questions(spans)
    sc = scores_for(q)
    k = keys.read_keys()
    client = Langfuse(public_key=k["public_key"], secret_key=k["secret_key"], base_url=k["base_url"])
    try:
        sent = export.export(q, client, Ledger("tracing-cost"), scores=sc)
        sent.pop("ids")
        sent["sent_at"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        (RES / "export.json").write_text(json.dumps(sent, indent=1, sort_keys=True) + "\n")
        print(json.dumps(sent))
        time.sleep(15)  # ingestion is asynchronous
        res = readback.compare(q, client, READ_PAUSE_S)
        res["jsonl_tokens"] = readback.jsonl_summary(q)
        res["read_at"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        slim = {x: res[x] for x in ("equal", "traces", "diffs", "read_at")}
        slim["observations"] = sum(v["observations"] for v in res["jsonl_tokens"].values())
        slim["input_tokens"] = sum(v["input_tokens"] for v in res["jsonl_tokens"].values())
        slim["output_tokens"] = sum(v["output_tokens"] for v in res["jsonl_tokens"].values())
        (RES / "readback.json").write_text(json.dumps(slim, indent=1, sort_keys=True) + "\n")
        print(json.dumps(slim))
        return 0 if res["equal"] else 1
    finally:
        client.shutdown()


def counterfactual(table, tbl):
    """USD per question if the Qwen3-8B tokens had gone to Nova at list price. Nova was never called."""
    t = table[CF_BASIS]
    out = {}
    for m in CF_MODELS:
        p = tbl["models"][m]
        out[m] = round((t["input_tokens_per_question"] * p["input_usd_per_1k"]
                        + t["output_tokens_per_question"] * p["output_usd_per_1k"]) / 1000, 8)  # fmt: skip
    return out


def breaches(spans):
    """Replay the per-question caps over the recorded chat spans (the live graph enforces the same caps, see aap/limits.py)."""
    lim, n_q = limits.QuestionLimits(**CAPS), 0
    for s in export.split_questions(spans):
        if s["name"] == "invoke_agent":
            n_q += 1
    by_q = {}
    for s in export.split_questions(spans):
        if export.observation_type(s) == "generation":
            by_q.setdefault(s["trace_id"], []).append(sum(export.generation_tokens(s)))
    for i, (_, calls) in enumerate(sorted(by_q.items())):
        lim.next_question()
        for t in calls:
            try:
                lim.charge(i, t)
            except limits.QuestionLimitExceeded:
                break
    return n_q, lim.breaches


def build_card():
    spans = trace.read(SPANS)
    tbl = prices()
    table = cost.cost_table(spans, tbl)
    ex = json.loads((RES / "export.json").read_text())
    rb = json.loads((RES / "readback.json").read_text())
    n_q, br = breaches(spans)
    price_read = tbl["meta"]["read_at"]
    rows = []

    def add(metric, value, unit, source, label, note=None):
        r = {"metric": metric, "value": value, "unit": unit, "source": source, "status": "own-code", "label": label}
        if note:
            r["note"] = note
        rows.append(r)

    lf = "real-langfuse-cloud"
    add("langfuse_traces_equal_jsonl", rb["equal"], "bool", "readback.json", lf,
        f"read back through the public API ({HOST_NOTE}) at {rb['read_at']}: per trace the number of observations and "
        "the sums of input and output tokens equal the JSONL")  # fmt: skip
    add("langfuse_traces_sent", ex["traces"], "traces", "export.json", lf, "one trace per question")
    add("langfuse_traces_read_back", rb["traces"], "traces", "readback.json", lf, "traces with equal counts and token sums")
    add("langfuse_observations_sent", ex["spans"], "observations", "export.json", lf)
    add("langfuse_observations_read_back", rb["observations"], "observations", "readback.json", lf)
    add("langfuse_scores_sent", ex["scores"], "scores", "export.json", lf, "result_match_strict per question")
    add("langfuse_units_used", ex["units"], "units", "export.json", lf,
        "counted before sending as spans + traces + scores (Hobby: 50 000 units a month, 30-day retention, read on the "
        "pricing page 2026-11-29); the account's own usage meter was not read")  # fmt: skip
    for model, t in sorted(table.items()):
        kind = cost.metric_kind(model)
        run_label = "real-claude-subscription" if kind == "claude" else "real-local-model"
        n = t["questions"]
        if kind == "claude":
            add("usd_per_question_claude", cost.CLAUDE_USD, "usd", "spans.jsonl", run_label,
                f"{model} via claude -p, n={n}; mean tokens in/out {t['input_tokens_per_question']:.0f}/"
                f"{t['output_tokens_per_question']:.0f}; subscription, not billed")  # fmt: skip
        else:
            add(f"usd_per_question_{kind}", "n/a", "usd", "spans.jsonl", run_label,
                f"{model}, n={n}; local model, mean tokens in/out {t['input_tokens_per_question']:.0f}/"
                f"{t['output_tokens_per_question']:.0f}; no price: electricity not counted")  # fmt: skip
        for p in ("p50", "p95"):
            add(f"latency_{p}_ms_{kind}", round(t[f"latency_{p}_ms"], 1), "ms", "spans.jsonl", run_label,
                f"{model}, n={n}, duration of the invoke_agent span per question"
                + ("; Claude went through the `claude -p` CLI on a subscription, so this includes CLI start-up and "
                   "overhead, is not API latency and is not a production path" if kind == "claude" else ""))  # fmt: skip
    for m, v in counterfactual(table, tbl).items():
        add(f"usd_per_question_{cost.metric_kind(m)}_estimate", v, "usd", "spans.jsonl + aap/prices.toml", "real-local-model",
            f"COUNTERFACTUAL list-price estimate, not a measurement: the mean {CF_BASIS} tokens per question times "
            f"{m} price read {price_read}; Bedrock was never called (AWS credit $0.00)")  # fmt: skip
    add("question_limit_breaches", len(br), "breaches", "spans.jsonl", "real-laptop",
        f"replay of max_tokens_per_question={CAPS['max_tokens_per_question']} and max_usd_per_question="
        f"{CAPS['max_usd_per_question']} over {n_q} recorded questions (tokens summed per question); the same caps "
        "are enforced in the live sql-agent graph (aap/limits.py, sql_agent/agent.py), after each model call")  # fmt: skip
    models = [
        {"backend": "claude-cli", "model": "sonnet", "version": "alias as recorded in results/sql-agent/smoke-claude.json",
         "params": {"tools": "none"}},
        {"backend": "llamacpp", "model": CF_BASIS, "version": "see results/sql-agent/card.json",
         "params": {"temperature": 0.0, "max_tokens": 700}},
    ]  # fmt: skip
    return {
        "schema": 1, "module": "tracing-cost", "label": "real-langfuse-cloud", "ran_at": ex["sent_at"],
        "headline": f"{ex['traces']} real sql-agent question traces sent to Langfuse Cloud ({HOST_NOTE}), read back "
                    "through the API and equal to the JSONL; cost and p50/p95 latency per question per model.",
        "inputs": {"traces": "results/sql-agent/traces/smoke-claude.jsonl and smoke-qwen3-8b.jsonl (live runs on the "
                             "synthetic warehouse, 20 questions each)", "price_list_read_at": price_read,
                   "caps": CAPS, "new_model_calls": 0, "bedrock": "not run: AWS credit $0.00",
                   "kept": "Langfuse project kept (Hobby, 30-day retention) so a reviewer can open the traces; "
                           "after 30 days the data expires"},
        "results": rows, "models": models,
        "replication": {"commands": ["make tracing-cost-run", "make tracing-cost-card"], "seed": 0},
        "preview_features_used": [],
    }  # fmt: skip


def cmd_card():
    print("wrote", card.write(build_card()))


def main(cmd):
    return {"run": cmd_run, "card": lambda: cmd_card() or 0}[cmd]()
