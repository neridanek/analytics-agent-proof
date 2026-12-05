"""Eval runs on the Snowflake warehouse: the sql-agent graph and the eval-gate scorer, other data.

Same statistics and rules as eval-gate (threshold = lower bound of the calibration runs minus 2 points, written once
before the candidates). What differs: the engine (`SnowflakeWarehouse`, role AAP_ANALYST), the prompt constants for
Snowflake, the schema block (top-K views of the retriever instead of the whole catalog) and the truth (results/
snowflake-warehouse/truth.json, frozen with the read date, so replay never needs the account).

Candidates, fixed before the calibration (see docs/snowflake-warehouse.md): `haiku-degraded-1` shows the views without column
descriptions, `haiku-degraded-2` retrieves one view instead of five. All Haiku runs use the same list of question wordings.
"""

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from aap import ROOT, llm
from aap.budget import BudgetExceeded, Ledger
from aap.trace import Tracer
from catalog_retrieval.retrieval import K_TABLES
from eval_gate import compare, gate, runner, stats
from snowflake_warehouse import MODULE, catalog, retrieval, truth
from snowflake_warehouse.engine import RecordingMissing, SnowflakeWarehouse
from sql_agent import agent as sa
from sql_agent import prompts

ROLE = "AAP_ANALYST"
CONNECTION = "aap-agent"
MAX_STEPS = 3
HAIKU = runner.HAIKU
Config = runner.Config
CONFIGS = {
    "haiku-ref-1": Config("haiku", HAIKU, gated="calibration"),
    "haiku-ref-2": Config("haiku", HAIKU, gated="calibration"),
    "haiku-ref-3": Config("haiku", HAIKU, gated="candidate"),
    "haiku-degraded-1": Config("haiku-no-column-descriptions", HAIKU, variant="no-col-desc", gated="candidate"),
    "haiku-degraded-2": Config("haiku-top-1-retrieval", HAIKU, variant="top1", gated="candidate"),
    "sonnet-ref-1": Config("sonnet", sa.CLAUDE, first_phrasing_only=True, intent_stride=3),
    "sonnet-ref-2": Config("sonnet", sa.CLAUDE, first_phrasing_only=True, intent_stride=3),
    "sonnet-ref-3": Config("sonnet", sa.CLAUDE, first_phrasing_only=True, intent_stride=3),
    "qwen3-8b-1": Config("qwen3-8b", runner._qwen(1), first_phrasing_only=True),
    "qwen3-8b-2": Config("qwen3-8b", runner._qwen(2), first_phrasing_only=True),
    "qwen3-8b-3": Config("qwen3-8b", runner._qwen(3), first_phrasing_only=True),
}
CALIBRATION = ("haiku-ref-1", "haiku-ref-2")
REFERENCE = "haiku-ref-3"
NO_DESCRIPTIONS = "haiku-degraded-1"  # reported
DEGRADED = "haiku-degraded-2"  # the one the gate must reject
MODEL_TAGS = ("haiku", "sonnet", "qwen3-8b")


def runs_dir(root=ROOT):
    return Path(root) / "results" / MODULE / "runs"


def threshold_path(root=ROOT):
    return Path(root) / "results" / MODULE / "threshold.json"


class SfAgent(sa.Agent):
    """The sql-agent graph with the Snowflake prompt and a schema block made of the retrieved views."""

    def __init__(self, *args, rtv, contract, k=K_TABLES, descriptions=True, **kw):
        super().__init__(*args, contract={"tables": {}}, **kw)
        self.rtv, self.sf_contract, self.k, self.descriptions = rtv, contract, k, descriptions
        self.retrieved = []

    def n_schema(self, s):
        self.retrieved = self.rtv.retrieve(s["question"])["tables_ranked"][: self.k]
        with self.tracer.span("schema", views=len(self.retrieved)):
            block = "Views:\n" + "\n".join(
                retrieval.view_text(t, self.sf_contract["tables"][t], self.descriptions) for t in self.retrieved)
            msgs = [{"role": "system", "content": prompts.SYSTEM_SNOWFLAKE + "\n\n" + block + "\n" + prompts.CONVENTIONS_SNOWFLAKE},
                    {"role": "user", "content": s["question"]}]  # fmt: skip
        return {"messages": msgs, "step": 0, "attempts": []}


def load_run(name, root=ROOT):
    return json.loads((runs_dir(root) / f"{name}.json").read_text())


def run_config(name, *, root=ROOT, env=None, workers=4, ledger=None, intents=None, write=True):
    """One configuration over the frozen truth. Live SQL only when the model is live too (AAP_LLM is a backend)."""
    cfg = CONFIGS[name]
    env = dict(os.environ if env is None else env)
    root = Path(root)
    live = llm.mode(env) != "recorded"
    intents = intents or truth.load_intents()
    tdoc = truth.load(root / "results" / MODULE / "truth.json")["intents"]
    items = runner.build_items(intents[:: cfg.intent_stride], cfg.first_phrasing_only)
    contract = catalog.load(root / "contracts" / "snowflake-curated.yml")
    rtv = retrieval.retriever(contract, root / "src" / "snowflake_warehouse" / "embeddings.json")
    ledger = ledger or Ledger(MODULE, root=root)
    asker = runner.Asker(cfg, name, env, root, ledger, module=MODULE)
    wh = SnowflakeWarehouse(ROLE, contract["tables"], run=name, root=root, live=live, connection=CONNECTION)
    step = None
    if live:
        minutes = round(len(items) * 30 / 60 / (1 if cfg.model.backend == "llamacpp" else workers)) + 2
        step = f"{name}:warehouse:{len(ledger.lines)}"
        ledger.plan(step, "snowflake", minutes=minutes)
    started = time.monotonic()
    stop, stopped = threading.Event(), []
    trace = root / "results" / MODULE / "traces" / f"{name}.jsonl"
    k = 1 if cfg.variant == "top1" else K_TABLES

    def one(item):
        if stop.is_set():
            return None
        ag = SfAgent(wh, cfg.model, run=name, rtv=rtv, contract=contract, k=k, descriptions=cfg.variant != "no-col-desc",
                     tracer=Tracer(trace, env=env), env=env, root=root, ask=asker, max_steps=MAX_STEPS)  # fmt: skip
        try:
            rec = ag.ask(item["question"], f"{item['id']}#{item['k']}")
        except BudgetExceeded as e:
            stopped.append(str(e))
            stop.set()
            return None
        out = runner.record_item(item, rec, tdoc[item["id"]].get("rows", []))
        out["retrieved"] = ag.retrieved
        return out

    w = 1 if cfg.model.backend == "llamacpp" else workers
    try:
        with ThreadPoolExecutor(max_workers=w) as pool:
            got = list(pool.map(one, items))
    finally:
        wh.close()
    done = [g for g in got if g]
    minutes = round((time.monotonic() - started) / 60, 2)
    if step:
        ledger.record(step, minutes=minutes, sql_live=wh.live_executions, sql_replayed=wh.replayed)
    doc = {"run": name, "tag": cfg.tag, "variant": cfg.variant, "backend": cfg.model.backend, "model": cfg.model.model,
           "params": cfg.model.base_params, "label": runner.LABEL[cfg.model.backend], "role": ROLE,
           "ran_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "n_requested": len(items), "n": len(done),
           "stopped": stopped[0] if stopped else None, "live_calls": asker.live_calls,
           "sql_live_executions": wh.live_executions, "sql_replayed": wh.replayed, "wall_minutes": minutes,
           "accuracy": sum(g["match"] for g in done) / len(done) if done else None, "items": done}  # fmt: skip
    if write and not stopped:
        d = runs_dir(root)
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{name}.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    return doc


def write_threshold(root=ROOT):
    for c in (REFERENCE, NO_DESCRIPTIONS, DEGRADED):
        if (runs_dir(root) / f"{c}.json").exists() or llm.recordings_dir(MODULE, root).joinpath(f"{c}.jsonl").exists():
            raise RuntimeError(f"candidate run {c} already exists: the threshold must be written before it")
    docs = [load_run(n, root) for n in CALIBRATION]
    t = gate.compute_threshold([d["items"] for d in docs])
    t = {**t, "computed_from": list(CALIBRATION), "n_items_per_run": len(docs[0]["items"])}
    p = threshold_path(root)
    if p.exists():
        raise RuntimeError("threshold.json exists and is never rewritten")
    p.write_text(json.dumps(t, indent=1, sort_keys=True) + "\n")
    return t


def load_threshold(root=ROOT):
    p = threshold_path(root)
    if not p.is_file():
        raise FileNotFoundError("results/snowflake-warehouse/threshold.json is missing: no candidate run before it is committed")
    return json.loads(p.read_text())


def replay(name, root=ROOT):
    return run_config(name, root=root, env={"AAP_LLM": "recorded"}, write=False)


def ci_gate(root=ROOT):
    """(exit code, lines): replay of the candidates from recordings, no account, no model."""
    out = []
    try:
        thr = load_threshold(root)["threshold"]
        ref, top1, nodesc = replay(REFERENCE, root), replay(DEGRADED, root), replay(NO_DESCRIPTIONS, root)
    except (llm.RecordingMissing, RecordingMissing, FileNotFoundError) as e:
        return 1, [f"gate FAIL (missing recording or threshold): {e}"]
    out.append(f"threshold {thr:.4f}")
    for label, doc in (("reference", ref), ("degraded (top-1 retrieval)", top1), ("degraded (no column descriptions)", nodesc)):
        verdict = "PASS" if doc["accuracy"] >= thr else "below threshold"
        out.append(f"{label}: accuracy {doc['accuracy']:.4f} -> {verdict}")
    for name, doc in ((REFERENCE, ref), (DEGRADED, top1), (NO_DESCRIPTIONS, nodesc)):
        stored = load_run(name, root)["accuracy"]
        if abs(stored - doc["accuracy"]) > 1e-12:
            out.append(f"replay of {name} gives {doc['accuracy']}, stored {stored}: scorer, truth or recordings changed")
            return 1, out
    out.append("the gate only fails a candidate below the threshold; degraded candidates are reported, see the card")
    return (0 if ref["accuracy"] >= thr else 1), out


def pooled(names, root=ROOT):
    return [load_run(n, root)["items"] for n in names]


def tag_summary(root=ROOT):
    """{tag: {runs, accuracies, bootstrap interval}} from the stored run files."""
    out = {}
    for tag, names in {"haiku": ("haiku-ref-1", "haiku-ref-2", "haiku-ref-3"),
                       "sonnet": ("sonnet-ref-1", "sonnet-ref-2", "sonnet-ref-3"),
                       "qwen3-8b": ("qwen3-8b-1", "qwen3-8b-2", "qwen3-8b-3")}.items():  # fmt: skip
        have = [n for n in names if (runs_dir(root) / f"{n}.json").exists()]
        if have:
            runs = pooled(have, root)
            out[tag] = {"runs": have, "spread": stats.spread(runs), "ci": stats.bootstrap(runs)}
    return out


def compare_help():
    return compare.UNANSWERABLE
