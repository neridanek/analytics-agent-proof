"""Export aap.trace JSONL spans to Langfuse with the Langfuse Python SDK (installed 5.2.0).

Units are counted before anything is sent and planned in aap.budget.Ledger (kind langfuse). The count is the
conservative one: every span, every trace and every score is one unit (UNVERIFIED against the pricing page until
stage B reads it with a date).

Original timestamps: Langfuse.start_observation takes no start time, so the span is started through the client's
OpenTelemetry tracer with start_time and wrapped back into an observation by the client itself. These are private
members (`_otel_tracer`, `_create_remote_parent_span`, `_create_observation_from_otel_span`); they are used only in
`_start`, and tests/test_tracing_cost.py checks that the exported start and end times equal the JSONL.
"""

import hashlib
from datetime import UTC, datetime, timedelta

from langfuse._client.attributes import LangfuseOtelSpanAttributes
from opentelemetry import trace as otel_trace_api

from aap.mask import Masker

OBSERVATION_TYPE = {"invoke_agent": "agent", "chat": "generation", "execute_tool": "tool"}
INPUT_KEYS = ("input", "question", "db.query.text", "sql", "gen_ai.prompt")
OUTPUT_KEYS = ("output", "answer", "result", "gen_ai.completion")
IN_TOKEN_KEYS = ("gen_ai.usage.input_tokens", "input_tokens")
OUT_TOKEN_KEYS = ("gen_ai.usage.output_tokens", "output_tokens")
MODEL_KEYS = ("gen_ai.request.model", "model")


def _first(attrs, keys):
    for k in keys:
        if attrs.get(k) is not None:
            return attrs[k]
    return None


def span_tokens(span):
    """(input, output) tokens of one span, 0 when it carries none."""
    a = span.get("attrs") or {}
    return int(_first(a, IN_TOKEN_KEYS) or 0), int(_first(a, OUT_TOKEN_KEYS) or 0)


def span_model(span):
    return _first(span.get("attrs") or {}, MODEL_KEYS)


def observation_type(span):
    return OBSERVATION_TYPE.get(span["name"].split()[0], "span")


def generation_tokens(span):
    """Tokens of a model call. Only chat spans count: the root span repeats the sum of its chats (double count)."""
    return span_tokens(span) if observation_type(span) == "generation" else (0, 0)


def split_questions(spans):
    """One trace per question. aap.trace may write several questions under one trace_id (one Tracer per run);
    every span gets the trace id of its root span's subtree, derived from sha256(trace_id + root span_id). The
    original id is kept in attrs.jsonl_trace_id. The JSONL file itself is not changed."""
    by_id = {s["span_id"]: s for s in spans}

    def root(s):
        while s.get("parent_id") in by_id:
            s = by_id[s["parent_id"]]
        return s

    out = []
    for s in spans:
        r = root(s)
        tid = hashlib.sha256(f"{r['trace_id']}:{r['span_id']}".encode()).hexdigest()[:32]
        out.append({**s, "trace_id": tid, "attrs": {**(s.get("attrs") or {}), "jsonl_trace_id": s["trace_id"]}})
    return out


def to_ns(iso):
    micros = (datetime.fromisoformat(iso.replace("Z", "+00:00")) - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(
        microseconds=1
    )
    return micros * 1000


def end_ns(span):
    return to_ns(span["start"]) + round(span["duration_ms"] * 1_000_000)


def count_units(spans, scores=()):
    """Units one export will use: spans + distinct traces + scores."""
    return len(spans) + len({s["trace_id"] for s in spans}) + len(scores)


def parents_first(spans):
    """JSONL is written when a span ends, so children come before parents; the export needs the opposite."""
    by_id = {s["span_id"]: s for s in spans}

    def depth(s):
        d = 0
        while s.get("parent_id") in by_id:
            s, d = by_id[s["parent_id"]], d + 1
        return d

    return sorted(spans, key=lambda s: (depth(s), s["start"]))


def _start(client, trace_id, parent_id, name, as_type, start_ns, **fields):
    parent = client._create_remote_parent_span(trace_id=trace_id, parent_span_id=parent_id)
    with otel_trace_api.use_span(parent):
        otel_span = client._otel_tracer.start_span(name=name, start_time=start_ns)
    if parent_id is None:
        otel_span.set_attribute(LangfuseOtelSpanAttributes.AS_ROOT, True)
    return client._create_observation_from_otel_span(otel_span=otel_span, as_type=as_type, **fields)


def _fields(span, as_type, cost_usd, masker):
    a = span.get("attrs") or {}
    f = {
        "input": _first(a, INPUT_KEYS),
        "output": _first(a, OUTPUT_KEYS),
        "metadata": masker.mask_obj({"jsonl_span_id": span["span_id"], "duration_ms": span["duration_ms"], **a}),
    }
    if span["status"] != "ok":
        f.update(level="ERROR", status_message=span["status"])
    if as_type == "generation":
        tin, tout = span_tokens(span)
        f["model"] = span_model(span)
        f["usage_details"] = {"input": tin, "output": tout}
        if cost_usd is not None:
            f["cost_details"] = {"total": cost_usd}
    return {k: v for k, v in f.items() if v is not None}


def export(spans, client, ledger, step="export", scores=None, cost_fn=None, masker=None):
    """Send spans (and per-trace scores) to Langfuse. Plans the units first; BudgetExceeded stops before sending.

    scores: {trace_id: {"name": str, "value": float|str, "comment": str}} (the eval result of that question).
    cost_fn: span -> USD or None, stored as the generation cost; Claude spans return None.
    Returns {"units", "traces", "spans", "scores", "ids"} with ids = {jsonl span_id: langfuse observation id}.
    """
    scores = scores or {}
    masker = masker or Masker()
    units = count_units(spans, scores)
    ledger.plan(step, "langfuse", units=units)
    ids = {}
    for s in parents_first(spans):
        as_type = observation_type(s)
        cost = cost_fn(s) if cost_fn and as_type == "generation" else None
        obs = _start(client, s["trace_id"], ids.get(s.get("parent_id")), s["name"], as_type,
                     to_ns(s["start"]), **_fields(s, as_type, cost, masker))  # fmt: skip
        obs.end(end_time=end_ns(s))
        ids[s["span_id"]] = obs.id
    for trace_id, sc in scores.items():
        client.create_score(trace_id=trace_id, name=sc["name"], value=sc["value"], comment=sc.get("comment"),
                            data_type="NUMERIC" if isinstance(sc["value"], int | float) else "CATEGORICAL")  # fmt: skip
    client.flush()
    out = {"units": units, "traces": len({s["trace_id"] for s in spans}), "spans": len(spans),
           "scores": len(scores), "ids": ids}  # fmt: skip
    ledger.record(step, **{k: v for k, v in out.items() if k != "ids"})
    return out
