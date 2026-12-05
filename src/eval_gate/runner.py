"""Runner: every phrasing of every intent through the sql-agent graph, scored against the SQL truth.

One run = one named configuration (`CONFIGS`) = one file `results/eval-gate/runs/<run>.json` plus the model answers in
`recordings/eval-gate/<run>.jsonl`. A live call whose answer is already recorded is replayed (a re-run is free); in
recorded mode a missing answer raises RecordingMissing and nothing falls back. Live `claude -p` calls are planned in
the ledger before they are made; BudgetExceeded stops the run and keeps what was recorded.
"""

import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import yaml

from aap import ROOT, llm
from aap import contract as contract_mod
from aap.budget import BudgetExceeded, Ledger
from aap.trace import Tracer
from eval_gate import compare
from sql_agent import agent as sa
from sql_agent.gate import Warehouse

MODULE = "eval-gate"
MAX_STEPS = 3
ROWS_KEPT = 25
QUESTIONS = ROOT / "evals" / "questions.yml"
SEMANTICS = ROOT / "semantics" / "metrics.yml"
LABEL = {"llamacpp": "real-local-model", "claude-cli": "real-claude-subscription"}

STUB = {"text": json.dumps({"answer": "(not generated: eval-gate scores the executed result)", "explanation": "",
                            "answerable": True}),
        "tool_calls": [], "usage": {"input_tokens": 0, "output_tokens": 0}, "latency_ms": 0.0, "stop": None,
        "replayed": True}  # fmt: skip


@dataclass(frozen=True)
class Config:
    tag: str
    model: sa.Model
    variant: str = "ref"  # ref | degraded
    first_phrasing_only: bool = False
    intent_stride: int = 1  # 3 = every third intent (22 of 66), a fixed subset
    gated: str = ""  # "calibration" | "candidate" | ""


def _qwen(n):
    return sa.Model("llamacpp", "qwen3-8b-q4_k_m", {"temperature": 0.5, "max_tokens": 700, "seed": n,
                                                    "chat_template_kwargs": {"enable_thinking": False}})  # fmt: skip


HAIKU = sa.Model("claude-cli", "haiku", {})
CONFIGS = {
    "haiku-ref-1": Config("haiku", HAIKU, gated="calibration"),
    "haiku-ref-2": Config("haiku", HAIKU, gated="calibration"),
    "haiku-ref-3": Config("haiku", HAIKU, gated="candidate"),
    "haiku-degraded-1": Config("haiku-degraded", HAIKU, variant="degraded", gated="candidate"),
    "haiku-degraded-2": Config("haiku-no-columns", HAIKU, variant="no-columns", first_phrasing_only=True,
                               gated="candidate"),
    "qwen3-8b-1": Config("qwen3-8b", _qwen(1)),
    "qwen3-8b-2": Config("qwen3-8b", _qwen(2)),
    "qwen3-8b-3": Config("qwen3-8b", _qwen(3)),
    "claude-ref-1": Config("claude", sa.CLAUDE, first_phrasing_only=True, intent_stride=3),
    "claude-ref-2": Config("claude", sa.CLAUDE, first_phrasing_only=True, intent_stride=3),
    "claude-ref-3": Config("claude", sa.CLAUDE, first_phrasing_only=True, intent_stride=3),
}
MODEL_TAGS = ("haiku", "qwen3-8b", "claude")  # the models with accuracy rows; haiku-degraded is a prompt variant


def runs_dir(root=ROOT):
    return Path(root) / "results" / MODULE / "runs"


def load_intents(path=QUESTIONS):
    doc = yaml.safe_load(Path(path).read_text())
    return doc["intents"] if isinstance(doc, dict) else doc


def build_items(intents, first_only=False):
    out = []
    for it in intents:
        for k, q in enumerate(it["phrasings"]):
            if first_only and k:
                break
            out.append({"id": it["id"], "k": k, "question": q, "type": it["type"], "tags": it.get("tags", []),
                        "truth_sql": it["truth_sql"]})  # fmt: skip
    return out


def degraded_contract(columns=True):
    c = contract_mod.load()
    for spec in c["tables"].values():
        spec["description"] = ""
        if not columns:
            spec["columns"] = []
        for col in spec["columns"]:
            col["description"] = ""
    return c


def truth_rows(db, intents):
    """{intent id: rows of truth_sql} on an uncapped read-only connection."""
    con = duckdb.connect(str(db), read_only=True)
    try:
        return {i["id"]: ([] if i["truth_sql"] == compare.UNANSWERABLE else con.execute(i["truth_sql"]).fetchall())
                for i in intents}  # fmt: skip
    finally:
        con.close()


class Asker:
    """The `ask` of the agent graph: replay first, live only when allowed, ledger before every live claude call."""

    def __init__(self, cfg, run, env, root, ledger, module=MODULE):
        self.cfg, self.run, self.env, self.root, self.ledger = cfg, run, env, Path(root), ledger
        self.module = module  # the ledger and recordings folder; eval-gate by default, snowflake-warehouse reuses this class
        self.live = llm.mode(env) != "recorded"
        self.lock = threading.Lock()
        self.live_calls = 0

    def __call__(self, messages, kind):
        if kind == "answer":
            return dict(STUB)
        m = self.cfg.model
        args = {"module": self.module, "run": self.run, "backend": m.backend, "model": m.model, "params": m.params(kind),
                "root": self.root}  # fmt: skip
        try:
            return llm.complete(messages, env={**self.env, "AAP_LLM": "recorded"}, **args)
        except llm.RecordingMissing:
            if not self.live:
                raise
        if m.backend == "bedrock":
            raise sa.BedrockDisabled("AWS credit is $0.00 (2026-11-29): no live Bedrock call")
        step = None
        if m.backend == "claude-cli":
            with self.lock:
                step = f"{self.run}:{len(self.ledger.lines)}"
                self.ledger.plan(step, "claude-cli", calls=1)
        resp = llm.complete(messages, env=self.env, **args)
        with self.lock:
            self.live_calls += 1
            if step:
                self.ledger.record(step, calls=1, input_tokens=resp["usage"]["input_tokens"],
                                   output_tokens=resp["usage"]["output_tokens"], latency_ms=resp["latency_ms"])  # fmt: skip
        return resp


def record_item(item, rec, truth):
    ok = compare.score(item["type"], item["truth_sql"], truth, rec)
    ok_lenient = compare.score(item["type"], item["truth_sql"], truth, rec, lenient=True)  # post-hoc, see compare.py
    answered = rec["sql"] is not None
    return {"id": item["id"], "k": item["k"], "type": item["type"], "tags": item["tags"], "match": ok,
            "match_posthoc_lenient": ok_lenient, "question": item["question"], "refusal": rec["refusal"],
            "sql": rec["sql"], "columns": rec["columns"],
            "rows": None if rec["rows"] is None else rec["rows"][:ROWS_KEPT], "row_count": rec["row_count"],
            "truncated": rec["truncated"], "model_calls": rec["calls"] - (1 if answered else 0),
            "attempts": len(rec["attempts"]), "latency_ms": round(rec["latency_ms"], 1)}  # fmt: skip


def run_config(name, db, *, root=ROOT, env=None, workers=4, ledger=None, intents=None, write=True):
    """Run one configuration. Returns the run document; writes results/eval-gate/runs/<name>.json when `write`."""
    cfg = CONFIGS[name]
    env = dict(os.environ if env is None else env)
    root = Path(root)
    intents = intents or load_intents()
    items = build_items(intents[:: cfg.intent_stride], cfg.first_phrasing_only)
    truth = truth_rows(db, intents)
    ledger = ledger or Ledger(MODULE, root=root)
    asker = Asker(cfg, name, env, root, ledger)
    contract = degraded_contract(columns=cfg.variant != "no-columns") if cfg.variant != "ref" else None
    semantics = SEMANTICS if cfg.variant == "ref" else None
    wh = Warehouse(db)  # one connection (DuckDB shares the instance); its lock serialises the queries
    stop = threading.Event()
    stopped = []
    trace = root / "results" / MODULE / "traces" / f"{name}.jsonl"

    def one(item):
        if stop.is_set():
            return None
        ag = sa.Agent(wh, cfg.model, run=name, semantics=semantics, contract=contract, tracer=Tracer(trace, env=env),
                      env=env, root=root, ask=asker, max_steps=MAX_STEPS)  # fmt: skip
        try:
            rec = ag.ask(item["question"], f"{item['id']}#{item['k']}")
        except BudgetExceeded as e:
            stopped.append(str(e))
            stop.set()
            return None
        return record_item(item, rec, truth[item["id"]])

    w = 1 if cfg.model.backend == "llamacpp" else workers
    try:
        with ThreadPoolExecutor(max_workers=w) as pool:
            got = list(pool.map(one, items))
    finally:
        wh.close()
    done = [g for g in got if g]
    doc = {"run": name, "tag": cfg.tag, "variant": cfg.variant, "backend": cfg.model.backend,
           "model": cfg.model.model, "params": cfg.model.base_params, "label": LABEL[cfg.model.backend],
           "ran_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "n_requested": len(items), "n": len(done),
           "stopped": stopped[0] if stopped else None, "live_calls": asker.live_calls,
           "accuracy": sum(g["match"] for g in done) / len(done) if done else None, "items": done}  # fmt: skip
    if write and not stopped:
        d = runs_dir(root)
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{name}.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    return doc


def load_run(name, root=ROOT):
    return json.loads((runs_dir(root) / f"{name}.json").read_text())
