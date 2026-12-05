"""LLM judge calibrated against the SQL truth. The judge never replaces the truth.

The judge (Claude, default alias) sees the question, the schema, the executed SQL and its rows (or the refusal) and
answers {"correct": bool}. Calibration labels come only from the SQL result comparison in `compare`. Intents are split
into dev and test with a fixed seed before any judge call (results/eval-gate/judge-split.json). TPR and TNR on test with
Wilson 95% bounds; a Wilson lower bound of TNR under TNR_FLOOR means the judge cannot gate.
"""

import json
import random
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from aap import ROOT, llm
from aap.budget import BudgetExceeded, Ledger
from eval_gate import runner, stats
from sql_agent import agent as sa
from sql_agent import prompts

SEED = 7
N_DEV_INTENTS = 20
DEV_PER_CLASS = 8
TEST_PER_CLASS = 35
TNR_FLOOR = 0.60
POOL_RUNS = ("haiku-ref-1", "haiku-degraded-1")
JUDGE = sa.CLAUDE
MODULE = runner.MODULE

SYSTEM = """You grade an answer of a data-analyst agent. The agent wrote one SQL query over the warehouse described
below and got the rows shown. Decide whether the rows answer the question correctly: right tables and joins, right
filters and metric definitions, right grain, no double counting. If the agent declined, decide whether declining was
right (the question cannot be answered from these tables) or wrong. You are not given the reference answer. Reply with
JSON only: {"correct": true or false, "reason": "<one sentence>"}."""

SCHEMA = {"type": "object", "properties": {"correct": {"type": "boolean"}, "reason": {"type": "string"}},
          "required": ["correct"]}  # fmt: skip


def split_path(root=ROOT):
    return Path(root) / "results" / MODULE / "judge-split.json"


def make_split(intents, seed=SEED, n_dev=N_DEV_INTENTS):
    ids = sorted(i["id"] for i in intents)
    random.Random(seed).shuffle(ids)
    return {"seed": seed, "dev": sorted(ids[:n_dev]), "test": sorted(ids[n_dev:])}


def write_split(root=ROOT):
    p = split_path(root)
    if p.exists():
        return json.loads(p.read_text())
    s = make_split(runner.load_intents())
    p.write_text(json.dumps(s, indent=1) + "\n")
    return s


def pool_items(root=ROOT):
    out = []
    for n in POOL_RUNS:
        for i in runner.load_run(n, root)["items"]:
            out.append({**i, "run": n})
    return out


def sample(items, ids, per_class, seed=SEED):
    """Up to per_class incorrect answers and as many correct ones from intents in `ids`, fixed seed."""
    rng = random.Random(seed)
    pool = sorted((i for i in items if i["id"] in set(ids)), key=lambda i: (i["run"], i["id"], i["k"]))
    neg = [i for i in pool if not i["match"]]
    pos = [i for i in pool if i["match"]]
    rng.shuffle(neg)
    rng.shuffle(pos)
    k = min(per_class, len(neg), len(pos))
    return sorted(neg[:k] + pos[:k], key=lambda i: (i["run"], i["id"], i["k"]))


def user_message(item):
    if item["sql"] is None:
        body = f"The agent declined: {item['refusal']}"
    else:
        shown = {"columns": item["columns"], "rows": item["rows"], "row_count": item["row_count"],
                 "truncated": item["truncated"]}  # fmt: skip
        body = f"Executed SQL: {item['sql']}\nResult: {json.dumps(shown, default=str)}"
    return f"Question: {item['question']}\n{body}"


def messages(item, schema_text):
    return [{"role": "system", "content": SYSTEM + "\n\n" + schema_text},
            {"role": "user", "content": user_message(item)}]  # fmt: skip


def parse(text):
    """1 correct, 0 incorrect; an unparsed verdict counts as incorrect."""
    try:
        v = sa.parse_json(text).get("correct")
    except ValueError:
        return 0, False
    return (int(v), True) if isinstance(v, bool) else (0, False)


def judge_split(name, items, *, root=ROOT, env=None, workers=4, ledger=None):
    """Judge `items` under run name `name` (replay first, live claude calls planned in the ledger)."""
    import os

    env = dict(os.environ if env is None else env)
    live = llm.mode(env) != "recorded"
    ledger = ledger or Ledger(MODULE, root=root)
    schema_text = prompts.schema_block(None, runner.SEMANTICS)
    lock = threading.Lock()
    stopped = []
    params = {"json_schema": SCHEMA}

    def one(item):
        if stopped:
            return None
        msgs = messages(item, schema_text)
        args = {"module": MODULE, "run": name, "backend": JUDGE.backend, "model": JUDGE.model, "params": params,
                "root": root}  # fmt: skip
        try:
            resp = llm.complete(msgs, env={**env, "AAP_LLM": "recorded"}, **args)
        except llm.RecordingMissing:
            if not live:
                raise
            try:
                with lock:
                    step = f"{name}:{len(ledger.lines)}"
                    ledger.plan(step, "claude-cli", calls=1)
            except BudgetExceeded as e:
                stopped.append(str(e))
                return None
            resp = llm.complete(msgs, env=env, **args)
            with lock:
                ledger.record(step, calls=1, input_tokens=resp["usage"]["input_tokens"],
                              output_tokens=resp["usage"]["output_tokens"], latency_ms=resp["latency_ms"])  # fmt: skip
        verdict, parsed = parse(resp["text"])
        return {"run": item["run"], "id": item["id"], "k": item["k"], "label": int(item["match"]), "verdict": verdict,
                "parsed": parsed}  # fmt: skip

    with ThreadPoolExecutor(max_workers=workers) as pool:
        got = [g for g in pool.map(one, items) if g]
    return {"name": name, "n_requested": len(items), "n": len(got), "stopped": stopped[0] if stopped else None,
            "judged": got}  # fmt: skip


def relabel(judged, key, root=ROOT):
    """The judged verdicts with the calibration label read from another score field of the same answers (post-hoc)."""
    labels = {(n, i["id"], i["k"]): int(i[key]) for n in POOL_RUNS for i in runner.load_run(n, root)["items"]}
    return [{**j, "label": labels[(j["run"], j["id"], j["k"])]} for j in judged]


def rates(judged):
    tp = sum(1 for j in judged if j["label"] and j["verdict"])
    fn = sum(1 for j in judged if j["label"] and not j["verdict"])
    tn = sum(1 for j in judged if not j["label"] and not j["verdict"])
    fp = sum(1 for j in judged if not j["label"] and j["verdict"])
    tpr, tnr = stats.wilson(tp, tp + fn), stats.wilson(tn, tn + fp)
    return {"n": len(judged), "tp": tp, "fn": fn, "tn": tn, "fp": fp, "unparsed": sum(not j["parsed"] for j in judged),
            "tpr": tpr[0], "tpr_lo": tpr[1], "tpr_hi": tpr[2], "tnr": tnr[0], "tnr_lo": tnr[1], "tnr_hi": tnr[2]}  # fmt: skip


def can_gate(r, floor=TNR_FLOOR):
    """(bool, rule). Below the floor the judge cannot gate."""
    if not r["tnr_lo"] >= floor:
        return False, "judge_tnr_below_floor"
    return True, "judge_tnr_at_or_above_floor"
