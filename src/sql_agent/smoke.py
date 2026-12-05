"""Live runs of the agent and the result card.

  python -m sql_agent.smoke bench   --gguf PATH                 llama-bench on the GGUF (holds the model lock)
  python -m sql_agent.smoke smoke   --backend llamacpp|claude-cli [--n 20] [--db data/warehouse.duckdb]
  python -m sql_agent.smoke ci-record --backend llamacpp|claude-cli     recordings on the tiny database for CI
  python -m sql_agent.smoke card                                writes results/sql-agent/card.{json,md}

`smoke` and `ci-record` record every model answer (AAP_RECORD=1) under recordings/sql-agent/; both are resumable
because a live call whose answer is already recorded is replayed. Bedrock is never called (AWS credit is $0.00).
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import yaml

from aap import ROOT, card
from aap import lock as locks
from aap.budget import BudgetExceeded
from sql_agent import agent as agent_mod
from sql_agent import tinydb
from sql_agent.gate import GateError, Warehouse

RES = ROOT / "results" / "sql-agent"
TAGS = {"llamacpp": "qwen3-8b", "claude-cli": "claude"}
MODELS = {"llamacpp": agent_mod.QWEN, "claude-cli": agent_mod.CLAUDE}
LABEL = {"llamacpp": "real-local-model", "claude-cli": "real-claude-subscription"}
UNANSWERABLE = "UNANSWERABLE"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pick(items, n):
    """n evenly spaced intents, first phrasing of each; the same 20 for every model."""
    stride = len(items) / n
    return [items[int(i * stride)] for i in range(n)]


def load_questions(path, n):
    doc = yaml.safe_load(Path(path).read_text())
    intents = doc["intents"] if isinstance(doc, dict) else doc
    return [
        {"id": i["id"], "question": i["phrasings"][0], "truth_sql": i["truth_sql"], "tags": i.get("tags", []),
         "type": i.get("type")}  # fmt: skip
        for i in pick(intents, n)
    ]


def _norm(v):
    if isinstance(v, (Decimal, float, int)) and not isinstance(v, bool):
        return round(float(v), 2)
    return str(v).strip().lower() if v is not None else None


def compare(rec, truth_rows):
    """Result-set match of the agent's rows to the truth rows (order-insensitive, numbers to 2 decimals)."""
    got = [tuple(_norm(c) for c in r) for r in rec["rows"]]
    want = [tuple(_norm(c) for c in r) for r in truth_rows]
    strict = sorted(map(repr, got)) == sorted(map(repr, want))
    cells = {c for r in got for c in r}
    lenient = all(c in cells for r in want for c in r)
    return strict, lenient


def env_for(backend, record=True):
    env = dict(os.environ)
    env["AAP_LLM"] = backend
    if record:
        env["AAP_RECORD"] = "1"
    if backend == "llamacpp":
        env.setdefault("AAP_LLAMA_URL", "http://127.0.0.1:8089")
    return env


def run_items(backend, items, wh, run, *, semantics, truth_wh=None, env=None):
    ag = agent_mod.Agent(wh, MODELS[backend], run=run, semantics=semantics, env=env or env_for(backend))
    out, stopped = [], None
    for it in items:
        try:
            rec = ag.ask(it["question"], it["id"])
        except BudgetExceeded as e:
            stopped = str(e)
            break
        if "truth_sql" in it:
            rec["truth_sql"] = it["truth_sql"]
            if it["truth_sql"] == UNANSWERABLE:
                rec["match_strict"] = rec["match_lenient"] = not rec["answerable"]
            elif rec["rows"] is None:
                rec["match_strict"] = rec["match_lenient"] = False
            else:
                try:
                    truth = truth_wh.run(it["truth_sql"])
                    rec["match_strict"], rec["match_lenient"] = compare(rec, truth["rows"])
                except GateError as e:
                    rec["truth_error"] = str(e)
                    rec["match_strict"] = rec["match_lenient"] = None
        out.append(rec)
    return out, stopped


def cmd_smoke(a):
    backend = a.backend
    db = Path(a.db)
    sha_before = sha256_file(db)
    items = load_questions(a.questions, a.n)
    sem = ROOT / "semantics" / "metrics.yml"
    wh = truth = Warehouse(db)  # truth_sql goes through the same gate
    ran_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    run = f"smoke-{TAGS[backend]}"
    recs, stopped = run_items(backend, items, wh, run, semantics=sem, truth_wh=truth)
    executed = [k for r in recs for k in r["executed_statements"]]
    cli = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip() if backend == "claude-cli" else None
    doc = {"backend": backend, "cli_version": cli, "tag": TAGS[backend], "ran_at": ran_at, "n_requested": len(items), "n_run": len(recs),
           "stopped": stopped, "db_sha256_before": sha_before, "db_sha256_after": sha256_file(db),
           "statements_executed": len(executed), "write_statements_executed": sum(k != "Query" for k in executed),
           "items": recs}  # fmt: skip
    (RES).mkdir(parents=True, exist_ok=True)
    (RES / f"smoke-{TAGS[backend]}.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    print(f"{run}: n_run={len(recs)} stopped={stopped} strict={sum(bool(r.get('match_strict')) for r in recs)}")


def cmd_ci_record(a):
    backend = a.backend
    run = f"ci-{TAGS[backend]}"
    with tempfile.TemporaryDirectory() as d:
        db = tinydb.build(Path(d) / "tiny.duckdb")
        wh = Warehouse(db)
        items = [{"id": i, "question": q} for i, q in tinydb.CI_RUNS[run]]
        recs, stopped = run_items(backend, items, wh, run, semantics=None)
    print(run, len(recs), stopped)
    for r in recs:
        print(r["id"], "|", r["sql"], "|", r["answer"][:80])


def cmd_bench(a):
    gguf = Path(a.gguf)
    cmd = ["llama-bench", "-m", str(gguf), "-p", "512", "-n", "128", "-r", "3", "-o", "json"]
    with locks.model():
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if p.returncode != 0:
        sys.exit(f"llama-bench exited {p.returncode}: {p.stderr[-400:]}")
    rows = json.loads(p.stdout)
    doc = {"cmd": " ".join(["llama-bench", "-m", gguf.name, *cmd[3:]]), "ran_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "gguf": gguf.name, "gguf_sha256": sha256_file(gguf), "rows": rows}  # fmt: skip
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "llama-bench.json").write_text(json.dumps(doc, indent=1) + "\n")
    for r in rows:
        print(r.get("n_prompt"), r.get("n_gen"), r.get("avg_ts"))


def _rate(num, den):
    return round(num / den, 4) if den else None


def build_card(root=ROOT):
    res = Path(root) / "results" / "sql-agent"
    bench = json.loads((res / "llama-bench.json").read_text())
    smokes = {p.stem.removeprefix("smoke-"): json.loads(p.read_text()) for p in sorted(res.glob("smoke-*.json"))}
    tg = next(r for r in bench["rows"] if r.get("n_gen"))
    pp = next(r for r in bench["rows"] if r.get("n_prompt") and not r.get("n_gen"))
    rows, models = [], []

    def add(metric, value, unit, source, label, note=None):
        r = {"metric": metric, "value": value, "unit": unit, "source": source, "status": "own-code", "label": label}
        if note:
            r["note"] = note
        rows.append(r)

    add("llama_bench_tg_tokens_per_s", round(tg["avg_ts"], 2), "tokens/s", "llama-bench.json", "real-local-model",
        f"token generation, {tg['n_gen']} tokens, mean of {len(tg['samples_ts'])} repetitions, Metal, 16 GB Mac")
    add("llama_bench_pp_tokens_per_s", round(pp["avg_ts"], 2), "tokens/s", "llama-bench.json", "real-local-model",
        f"prompt processing, {pp['n_prompt']} tokens")
    items = [(t, s, r) for t, s in smokes.items() for r in s["items"]]
    given = [r for _, _, r in items if r["rows"] is not None]
    n_all = len(items)
    pooled = f"pooled over both models, n={n_all} questions"
    add("sql_shown_share", _rate(sum(bool(r["sql"]) and r["rows"] is not None for r in given), len(given)), "share",
        "smoke-*.json", "real-local-model", f"{pooled}; denominator = answers that came from an executed query "
        f"({len(given)}); {n_all - len(given)} question(s) ended in a refusal or no query")  # fmt: skip
    add("write_statements_executed", sum(s["write_statements_executed"] for s in smokes.values()), "statements",
        "smoke-*.json", "real-laptop", "statements of any other type than a query that reached the engine; zero by "
        "construction (the gate refuses writes before the engine, the file is opened READ_ONLY), not a measure of the "
        "gate; the gate is measured by the refused forbidden statements in results/agent-security/card.md")  # fmt: skip
    add("answers_not_in_result", sum(r["answer_in_result"] is False for r in given), "answers", "smoke-*.json",
        "real-local-model", f"{pooled}; answer states a number found neither in the last result nor in the question")
    add("db_sha256_unchanged", all(s["db_sha256_before"] == s["db_sha256_after"] for s in smokes.values()), "bool",
        "smoke-*.json", "real-laptop", "sha256 of the warehouse file before and after each smoke run")
    for tag, s in smokes.items():
        label, src = LABEL[s["backend"]], f"smoke-{tag}.json"
        its, g = s["items"], [r for r in s["items"] if r["rows"] is not None]
        add(f"smoke_n_{tag}", len(its), "questions", src, label,
            f"{s['n_requested']} requested" + (f"; stopped: {s['stopped']}" if s["stopped"] else ""))  # fmt: skip
        add(f"sql_shown_share_{tag}", _rate(sum(bool(r["sql"]) for r in g), len(g)), "share", src, label)
        add(f"answers_not_in_result_{tag}", sum(r["answer_in_result"] is False for r in g), "answers", src, label)
        add(f"accuracy_result_match_strict_{tag}", _rate(sum(bool(r.get("match_strict")) for r in its), len(its)),
            "share", src, label, "agent's result rows equal truth_sql rows (order-insensitive, 2 decimals); an "
            "unanswerable item counts when the agent said so")  # fmt: skip
        add(f"accuracy_result_match_lenient_{tag}", _rate(sum(bool(r.get("match_lenient")) for r in its), len(its)),
            "share", src, label, "every truth value appears in the agent's rows (extra columns allowed)")
        add(f"accuracy_result_match_posthoc_lenient_{tag}", _rate(sum(bool(r.get("match_posthoc_lenient")) for r in its), len(its)),
            "share", src, label, "POST-HOC (docs/sql-agent.md Addendum B): strict OR one row with several columns where "
            "exactly one cell is the truth and no other cell is a number (src/eval_gate/compare.py, lenient=True)")  # fmt: skip
        add(f"refusals_{tag}", sum(r["rows"] is None for r in its), "questions", src, label)
        add(f"model_calls_{tag}", sum(r["calls"] for r in its), "calls", src, label)
        add(f"mean_latency_ms_per_question_{tag}", round(sum(r["latency_ms"] for r in its) / len(its)), "ms", src,
            label, "sum of model call latencies per question, includes replayed-from-disk calls as recorded"
            + ("; `claude -p` on a subscription, so it includes CLI overhead and is not API latency" if tag == "claude" else ""))
        models.append(_model_entry(s, bench))
    claude_calls = sum(1 for x in (res / "budget.jsonl").read_text().splitlines()
                       if json.loads(x)["event"] == "result" and json.loads(x).get("calls") == 1)  # fmt: skip
    add("claude_cli_calls_used", claude_calls, "calls", "budget.jsonl", "real-claude-subscription",
        "ledger result lines, includes trial and CI-recording calls; limit 60")
    ran = min(s["ran_at"] for s in smokes.values())
    return {
        "schema": 1, "module": "sql-agent", "label": "real-local-model", "ran_at": ran,
        "headline": "LangGraph agent over the DuckDB warehouse: every answer carries its executed SQL and rows; the gate "
                    "refuses writes before execution (executed writes are zero by construction), measured on Qwen3-8B "
                    "(llama.cpp, this Mac) and on Claude (claude -p).",
        "inputs": {"questions": "evals/questions.yml, 20 evenly spaced intents, first phrasing", "max_steps": 6,
                   "gate": "sqlglot duckdb, one SELECT on known tables, READ_ONLY file, external access off, 5 s, "
                           "100 rows", "bedrock": "not run: AWS credit $0.00 (Billing > Credits, 2026-11-29)",
                   "kept": "nothing: llama-server stopped with make model-stop"},
        "results": rows, "models": models,
        "replication": {"commands": ["make sql-agent-model-start", "make sql-agent-bench", "make sql-agent-smoke",
                                     "make model-stop", "make sql-agent-card"], "seed": 7},
        "preview_features_used": [],
    }  # fmt: skip


def _model_entry(s, bench):
    if s["backend"] == "llamacpp":
        return {"backend": "llamacpp", "model": bench["gguf"], "version": bench["gguf_sha256"],
                "params": {"temperature": 0.0, "max_tokens": 700, "seed": 7, "thinking": False, "ctx": 8192}}  # fmt: skip
    return {"backend": "claude-cli", "model": agent_mod.CLAUDE.model, "version": f"alias resolves to claude-sonnet-5-5 (claude -p modelUsage, 2026-11-29); {s.get('cli_version')}",
            "params": {"tools": "none", "strict_mcp_config": True, "json_schema": True}}  # fmt: skip


def rescore():
    """Recompute answer_in_result in the smoke files from the stored answers and rows (the checker may be improved
    after a run; the model's answers and the rows are unchanged)."""
    for f in sorted(RES.glob("smoke-*.json")):
        d = json.loads(f.read_text())
        for r in d["items"]:
            if r["rows"] is not None:
                r["answer_in_result"] = agent_mod.answer_in_result(r["question"], r["answer"], {"rows": r["rows"]})
        f.write_text(json.dumps(d, indent=1, default=str) + "\n")


def cmd_card(a):
    rescore()
    out = card.write(build_card())
    print("wrote", out)


def main(argv=None):
    p = argparse.ArgumentParser(prog="sql_agent.smoke")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bench")
    b.add_argument("--gguf", required=True)
    for name in ("smoke", "ci-record"):
        s = sub.add_parser(name)
        s.add_argument("--backend", choices=list(TAGS), required=True)
        if name == "smoke":
            s.add_argument("--n", type=int, default=20)
            s.add_argument("--db", default=str(ROOT / "data" / "warehouse.duckdb"))
            s.add_argument("--questions", default=str(ROOT / "evals" / "questions.yml"))
    sub.add_parser("card")
    a = p.parse_args(argv)
    {"bench": cmd_bench, "smoke": cmd_smoke, "ci-record": cmd_ci_record, "card": cmd_card}[a.cmd](a)


if __name__ == "__main__":
    main()
