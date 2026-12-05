"""Runs: `single-N` (the sql-agent graph on Sonnet, full schema) and `graph-N` (planner / sql / checker), same items.

Items: the first phrasing of every intent (66). One run = results/multi-agent-routing/runs/<name>.json plus the model
answers in recordings/multi-agent-routing/<name>.jsonl. Reuses the eval-gate runner pieces: items, truth rows, scoring.
"""

import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from aap import ROOT, llm
from aap import contract as contract_mod
from aap.budget import BudgetExceeded, Ledger
from aap.trace import Tracer
from catalog_retrieval.retrieval import Retriever
from eval_gate import runner as eg
from multi_agent_routing import graph as G
from sql_agent import agent as sa
from sql_agent.gate import Warehouse

MODULE = G.MODULE
RUNS = (1, 2, 3)
ARMS = ("single", "graph")
LABEL = "real-claude-subscription"


def run_names():
    return [f"{a}-{n}" for n in RUNS for a in ARMS]  # pairs in order: single-1, graph-1, single-2, ...


def runs_dir(root=ROOT):
    return Path(root) / "results" / MODULE / "runs"


def load_run(name, root=ROOT):
    return json.loads((runs_dir(root) / f"{name}.json").read_text())


def items_for(intents):
    return eg.build_items(intents, first_only=True)


def _tokens_from_agent(rec):
    return {"sonnet": {"calls": rec["calls"], "input_tokens": rec["input_tokens"], "output_tokens": rec["output_tokens"]}}


def run_arm(name, db, *, arm=None, stride=1, root=ROOT, env=None, workers=4, ledger=None, intents=None, write=True):
    arm = arm or name.split("-")[0]
    env = dict(os.environ if env is None else env)
    root = Path(root)
    intents = intents or eg.load_intents()
    items = items_for(intents)[::stride]
    truth = eg.truth_rows(db, intents)
    ledger = ledger or Ledger(MODULE, root=root)
    asker = G.Asker(name, env, root, ledger, live=llm.mode(env) != "recorded")
    wh = Warehouse(db)
    tracer = Tracer(root / "results" / MODULE / "traces" / f"{name}.jsonl")
    stop, stopped = threading.Event(), []
    retriever = Retriever()

    def ask_single(msgs, kind):
        if kind == "answer":
            return dict(eg.STUB)
        return asker(msgs, G.SONNET, G.SONNET.params(kind))

    def one(item):
        if stop.is_set():
            return None
        try:
            if arm == "single":
                ag = sa.Agent(wh, G.SONNET, run=name, semantics=G.SEMANTICS, tracer=tracer, env=env, root=root,
                              ask=ask_single, max_steps=G.MAX_STEPS)  # fmt: skip
                rec = ag.ask(item["question"], f"{item['id']}#{item['k']}")
                rec["model_calls"] = rec["calls"] - (1 if rec["sql"] is not None else 0)
                rec["tokens"] = _tokens_from_agent(rec)
                rec["tokens"]["sonnet"]["calls"] = rec["model_calls"]
                extra = {"route": None, "difficulty": None, "sendbacks": 0, "findings": []}
            else:
                gr = G.RoutedGraph(wh, asker, retriever=retriever, tracer=tracer, table_order=contract_mod.tables())
                rec = gr.ask(item["question"])
                extra = {k: rec[k] for k in ("route", "difficulty", "sendbacks", "findings")}
        except BudgetExceeded as e:
            stopped.append(str(e))
            stop.set()
            return None
        doc = eg.record_item(item, {**rec, "calls": rec["model_calls"] + (rec["sql"] is not None)}, truth[item["id"]])
        doc.update(model_calls=rec["model_calls"], tokens=rec["tokens"], **extra)
        return doc

    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            got = list(pool.map(one, items))
    finally:
        wh.close()
    done = [g for g in got if g]
    doc = {"run": name, "arm": arm, "label": LABEL, "ran_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "n_requested": len(items), "n": len(done), "stopped": stopped[0] if stopped else None,
           "live_calls": asker.live_calls,
           "accuracy": sum(g["match"] for g in done) / len(done) if done else None, "items": done}  # fmt: skip
    if write and not stopped:
        runs_dir(root).mkdir(parents=True, exist_ok=True)
        (runs_dir(root) / f"{name}.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    return doc
