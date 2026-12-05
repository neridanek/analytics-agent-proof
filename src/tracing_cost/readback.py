"""Read the exported traces back through the Langfuse public API and compare them with the JSONL.

Uses Langfuse.iter_observation_pages (GET /api/public/v2/observations, real-time read path). Compared per trace:
number of observations and the sums of input and output tokens.
"""

import time

from tracing_cost.export import generation_tokens

FIELDS = "core,basic,usage,model"


def jsonl_summary(spans):
    out = {}
    for s in spans:
        t = out.setdefault(s["trace_id"], {"observations": 0, "input_tokens": 0, "output_tokens": 0})
        tin, tout = generation_tokens(s)
        t["observations"] += 1
        t["input_tokens"] += tin
        t["output_tokens"] += tout
    return out


def read_back(client, trace_ids, pause_s=0.0):
    """Per trace: observations and token sums as Langfuse stores them (usage_details input / output)."""
    out = {}
    for tid in trace_ids:
        t = {"observations": 0, "input_tokens": 0, "output_tokens": 0}
        time.sleep(pause_s)  # Hobby: Observations API v2 allows 30 requests a minute
        for page in client.iter_observation_pages(trace_id=tid, fields=FIELDS, limit=1000):
            for o in page.data:
                u = o.usage_details or {}
                t["observations"] += 1
                t["input_tokens"] += int(u.get("input", 0))
                t["output_tokens"] += int(u.get("output", 0))
        out[tid] = t
    return out


def compare(spans, client, pause_s=0.0):
    """langfuse_traces_equal_jsonl: True only when every JSONL trace is in Langfuse with equal counts and sums."""
    want = jsonl_summary(spans)
    got = read_back(client, sorted(want), pause_s)
    diffs = {tid: {"jsonl": want[tid], "langfuse": got[tid]} for tid in want if want[tid] != got[tid]}
    return {"equal": not diffs, "traces": len(want), "diffs": diffs}
