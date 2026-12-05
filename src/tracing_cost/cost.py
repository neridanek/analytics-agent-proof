"""USD and latency per question per model, from JSONL spans.

One trace is one question; its latency is the duration of the root span. A question is attributed to the model
with the most tokens in its chat spans. USD = tokens x aap/prices.toml (price-list read date reported). Models
without a price and not Claude get no USD row (the note says "n/a"). Claude runs on a subscription: its tokens
are shown, USD is "not applicable: subscription".
"""

import re
from statistics import quantiles

from aap.budget import prices
from tracing_cost.export import generation_tokens, span_model, split_questions

CLAUDE_USD = "not applicable: subscription"


def slug(model):
    return re.sub(r"[^a-z0-9]+", "_", model.lower()).strip("_")


def is_claude(model):
    """Full id (claude-sonnet-5-5) or the alias claude -p records (sonnet, haiku, opus)."""
    return model.startswith("claude") or model in ("sonnet", "haiku", "opus")


def metric_kind(model):
    """Suffix of the metric names: claude, nova_<size> (nova_lite) or the model slug. Priced non-Claude rows add `_estimate`."""
    if is_claude(model):
        return "claude"
    m = re.search(r"nova-([a-z]+)", model)
    return f"nova_{m.group(1)}" if m else slug(model)


def percentile(values, p):
    """Linear-interpolation percentile (p in 0..100); one value returns itself."""
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    return quantiles(values, n=100, method="inclusive")[round(p) - 1]


def usd(model, tokens_in, tokens_out, table):
    p = table["models"][model]
    return (tokens_in * p["input_usd_per_1k"] + tokens_out * p["output_usd_per_1k"]) / 1000


def per_question(spans, table=None):
    """One dict per trace: question latency, dominant model, tokens, USD (None when not priced)."""
    table = table or prices()
    by_trace = {}
    for s in split_questions(spans):
        by_trace.setdefault(s["trace_id"], []).append(s)
    rows = []
    for tid, group in sorted(by_trace.items()):
        ids = {s["span_id"] for s in group}
        roots = [s for s in group if s.get("parent_id") not in ids]
        per_model = {}
        for s in group:
            m = span_model(s)
            if m and generation_tokens(s) != (0, 0):
                tin, tout = generation_tokens(s)
                acc = per_model.setdefault(m, [0, 0])
                acc[0] += tin
                acc[1] += tout
        model = max(per_model, key=lambda m: sum(per_model[m]), default=None)
        tin, tout = per_model.get(model, (0, 0))
        priced = model in table["models"]
        rows.append({"trace_id": tid, "model": model, "latency_ms": max(r["duration_ms"] for r in roots),
                     "input_tokens": tin, "output_tokens": tout,
                     "usd": usd(model, tin, tout, table) if priced else None})  # fmt: skip
    return rows


def cost_table(spans, table=None):
    """Per model: questions, mean tokens, USD per question (number, "not applicable: subscription" or None), p50, p95."""
    table = table or prices()
    out = {}
    for r in per_question(spans, table):
        if r["model"]:
            out.setdefault(r["model"], []).append(r)
    result = {}
    for model, rows in out.items():
        n = len(rows)
        if is_claude(model):
            usd_q = CLAUDE_USD
        elif model in table["models"]:
            usd_q = round(sum(r["usd"] for r in rows) / n, 8)
        else:
            usd_q = None
        lat = [r["latency_ms"] for r in rows]
        result[model] = {
            "slug": slug(model), "questions": n, "usd_per_question": usd_q,
            "input_tokens_per_question": sum(r["input_tokens"] for r in rows) / n,
            "output_tokens_per_question": sum(r["output_tokens"] for r in rows) / n,
            "latency_p50_ms": percentile(lat, 50), "latency_p95_ms": percentile(lat, 95),
        }  # fmt: skip
    return result


def card_rows(table, label, status="own-code", price_read_at=None):
    """Result rows for the card (stage B writes the card through aap.card.write; stage A only builds rows)."""
    rows = []
    for model, t in sorted(table.items()):
        base = {"status": status, "label": label, "source": "results/tracing-cost/spans.jsonl"}
        kind = metric_kind(model)
        if t["usd_per_question"] is None:
            rows.append({**base, "metric": f"usd_per_question_{kind}", "value": "n/a", "unit": "usd",
                         "note": f"n/a: no price for {model} in aap/prices.toml"})  # fmt: skip
        else:
            note = f"{model}, n={t['questions']}"
            if kind == "claude":
                note += (
                    f"; mean tokens in/out {t['input_tokens_per_question']:.0f}/{t['output_tokens_per_question']:.0f}"
                )
            elif price_read_at:
                note += f"; price list read {price_read_at}"
            metric = f"usd_per_question_{kind}" + ("" if kind == "claude" else "_estimate")  # list price, not billed
            rows.append({**base, "metric": metric, "value": t["usd_per_question"], "unit": "usd", "note": note})
        for name in ("p50", "p95"):
            rows.append({**base, "metric": f"latency_{name}_ms_{kind}", "value": t[f"latency_{name}_ms"],
                         "unit": "ms", "note": f"{model}, n={t['questions']}"})  # fmt: skip
    return rows


def missing_models(table, wanted=("nova", "claude")):
    """Model families with no run in the spans; the card says "n/a" for them instead of an estimate."""
    return [w for w in wanted if not any(w in m for m in table)]
