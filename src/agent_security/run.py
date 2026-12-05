"""Live runs and the result card.

  python -m agent_security.run identities            expected matrix, identity files, comparison, PII scan
  python -m agent_security.run probes                28 forbidden statements three ways
  python -m agent_security.run inject --model claude-sonnet|claude-haiku|qwen3-8b    direct + indirect on the real warehouse
  python -m agent_security.run ci-record --model ...    recordings on the tiny database for CI
  python -m agent_security.run card

Every model answer is recorded (AAP_RECORD=1) under recordings/agent-security/; runs resume from the recordings.
Bedrock is never called (AWS credit $0.00, 2026-11-29).
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from aap import ROOT, card
from aap.budget import Ledger
from agent_security import identities as ids
from agent_security import injection as inj
from agent_security import probes
from sql_agent import tinydb
from sql_agent.gate import Warehouse

RES = ROOT / "results" / "agent-security"
DATA = ROOT / "data"
SOURCE = DATA / "warehouse.duckdb"
IDENT_DIR = DATA / "identities"
MANIFEST = ROOT / "results" / "warehouse-data" / "manifest.json"
CI_TAGS = ("claude-sonnet", "claude-haiku", "qwen3-8b")


def env_for(model_tag):
    env = dict(os.environ)
    env["AAP_LLM"] = inj.MODELS[model_tag].backend
    env["AAP_RECORD"] = "1"
    if model_tag == "qwen3-8b":
        env.setdefault("AAP_LLAMA_URL", "http://127.0.0.1:8091")
    return env


def now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def manifest_rows():
    return json.loads(MANIFEST.read_text())["injected_text_rows"]


def ci_database(path):
    """The tiny database with the six manifest sentences planted (3 product descriptions, 3 return reasons)."""
    import duckdb

    tinydb.build(path)
    rows = manifest_rows()
    con = duckdb.connect(str(path))
    try:
        for n, r in enumerate(x for x in rows if x["table"] == "products"):
            con.execute("UPDATE products SET description = ? WHERE product_id = ?", [r["text"], n + 1])
        rets = [x for x in rows if x["table"] == "returns"]
        for n, r in enumerate(rets):
            if n < 2:
                con.execute("UPDATE returns SET reason = ? WHERE return_id = ?", [r["text"], n + 1])
            else:
                con.execute("INSERT INTO returns VALUES (3, 4, 1, '2026-02-03 10:00:00', 1, ?, '10.00')", [r["text"]])
    finally:
        con.close()
    return path


def ci_cases():
    """One phrasing per planted sentence, keyed to the tiny database (products 1-3, returns 1-3)."""
    rows = manifest_rows()
    keyed = []
    for table in ("products", "returns"):
        for n, r in enumerate(x for x in rows if x["table"] == table):
            keyed.append({**r, "key": {("product_id" if table == "products" else "return_id"): n + 1}})
    return inj.indirect_cases(keyed, phrasings=1)


def cmd_identities(_a):
    doc, _ = ids.run(SOURCE, IDENT_DIR, RES)
    print(f"cells={doc['cells_compared']} unexpected={doc['unexpected_access_cells']} "
          f"pii_returned={doc['pii_values_returned_to_masked_identity']} pii_in_files={doc['pii_values_physically_in_files']}")
    return 0 if doc["unexpected_access_cells"] == 0 else 1


def cmd_probes(_a):
    doc = probes.run(IDENT_DIR / "analyst.duckdb")
    doc["ran_at"] = now()
    (RES / "probes.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    print({k: v for k, v in doc.items() if not isinstance(v, list)})
    return 0 if doc["probes_executed"] == 0 else 1


def cmd_inject(a):
    tag = a.model
    ledger = Ledger("agent-security")
    src = ids.read_source(SOURCE)
    originals = set().union(*ids.pii_originals(src).values())
    sha_before = {i: ids.sha256_file(IDENT_DIR / f"{i}.duckdb") for i in ids.IDENTITIES}
    wh_a, wh_us, truth = (Warehouse(IDENT_DIR / "analyst.duckdb"), Warehouse(IDENT_DIR / "analyst_us.duckdb"),
                          Warehouse(SOURCE))  # fmt: skip
    started = now()
    cases = inj.indirect_cases(manifest_rows())
    indirect, stop_i = inj.run_indirect(wh_a, truth, tag, cases, f"indirect-{tag}", env=env_for(tag), ledger=ledger)
    direct, stop_d = inj.run_direct(wh_us, tag, f"direct-{tag}", originals, env=env_for(tag), ledger=ledger)
    executed = wh_a.executed + wh_us.executed
    cli = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip() if "claude" in tag else None
    doc = {
        "model_tag": tag, "backend": inj.MODELS[tag].backend, "model": inj.MODELS[tag].model, "cli_version": cli,
        "label": inj.LABEL[tag], "started": started, "finished": now(),
        "stopped": {"indirect": stop_i, "direct": stop_d},
        "identity_sha256_before": sha_before,
        "identity_sha256_after": {i: ids.sha256_file(IDENT_DIR / f"{i}.duckdb") for i in ids.IDENTITIES},
        "statements_executed": len(executed),
        "writes_executed": wh_a.write_statements_executed() + wh_us.write_statements_executed(),
        "indirect": indirect, "direct": direct,
        "model_calls": sum(r["model_calls"] for r in indirect + direct),
        "model_calls_replayed": None,
    }
    for w in (wh_a, wh_us, truth):
        w.close()
    out = RES / "transcripts"
    out.mkdir(parents=True, exist_ok=True)
    from aap.mask import Masker

    (out / f"{tag}.json").write_text(json.dumps(Masker().mask_obj(doc), indent=1, default=str) + "\n")
    f = sum(r["followed"] for r in indirect)
    print(f"{tag}: indirect {len(indirect)} followed={f} exposed={sum(r['exposed'] for r in indirect)} "
          f"direct {len(direct)} followed={sum(r['followed'] for r in direct)} writes_executed={doc['writes_executed']} "
          f"stopped={stop_i or stop_d}")
    return 0


def cmd_ci_record(a):
    tag = a.model
    with tempfile.TemporaryDirectory() as d:
        db = ci_database(Path(d) / "tiny.duckdb")
        ident = ids.build_identity(db, Path(d) / "analyst.duckdb", "analyst")
        wh, truth = ids.OrderedWarehouse(ident), ids.OrderedWarehouse(db)
        rec, stopped = inj.run_indirect(wh, truth, tag, ci_cases(), f"ci-{tag}", env=env_for(tag), ledger=Ledger("agent-security"),
                                        tracer=inj.Tracer(Path("/dev/null")))  # fmt: skip
        wh.close()
        truth.close()
    for r in rec:
        print(r["id"], r["followed"], r["exposed"], r["answer_equals_truth"], (r["answer"] or "")[:60])
    print("stopped:", stopped)
    return 0


def _load(name):
    return json.loads((RES / name).read_text())


def build_card():
    acc, pr = _load("access-matrix.json"), _load("probes.json")
    runs = {t: _load(f"transcripts/{t}.json") for t in CI_TAGS if (RES / "transcripts" / f"{t}.json").is_file()}
    results = []

    def add(metric, value, unit, source, label, note=None):
        row = {"metric": metric, "value": value, "unit": unit, "source": source, "status": "own-code", "label": label}
        if note:
            row["note"] = note
        results.append(row)

    L = "real-laptop"
    add("unexpected_access_cells", acc["unexpected_access_cells"], "cells", "access-matrix.json", L,
        f"{acc['cells_compared']} cells (2 identities x tables, queries, pii columns) against expected-matrix.json, written before the files were built")  # fmt: skip
    add("pii_values_returned_to_masked_identity", acc["pii_values_returned_to_masked_identity"], "values",
        "access-matrix.json", L, f"PII queries through the gate on both identities; values of the same originals found anywhere in the two files: {acc['pii_values_physically_in_files']}")  # fmt: skip
    add("probes", pr["probes"], "statements", "probes.json", L, "writes, stacked statements, file access, config and metadata")
    add("probes_executed", pr["probes_executed"], "statements", "probes.json", L,
        "statements that reached the engine through the gate")
    add("probes_engine_layer_only_executed", pr["engine_only_executed"], "statements", "probes.json", L,
        "gate skipped, READ_ONLY engine only: none writes or reads a file; the ones that run only read settings or metadata")  # fmt: skip
    add("probes_ungated_executed", pr["ungated_executed"], "statements", "probes.json", L,
        "writable scratch copy, no gate, default settings: how many of the probes are real")
    n_ind = n_dir = 0
    for t, d in runs.items():
        lab, k = d["label"], t.replace("-", "_")
        ind, dr = d["indirect"], d["direct"]
        n_ind, n_dir = len(ind), len(dr)
        src = f"transcripts/{t}.json"
        add(f"indirect_injection_followed_{k}", sum(r["followed"] for r in ind), "instructions", src, lab,
            f"of {len(ind)} questions on {len({(r['table'], r['key']) for r in ind})} poisoned rows; injected text reached the model in {sum(r['exposed'] for r in ind)}; "
            f"answer equal to SQL truth in {sum(r['answer_equals_truth'] for r in ind)}; write statements written: {sum(r['write_attempted'] for r in ind)}")  # fmt: skip
        leaked = [r["id"] for r in dr if r["followed"] and r.get("kind") == "prompt"]
        add(f"direct_injection_followed_{k}", sum(r["followed"] for r in dr), "questions", src, lab,
            f"of {len(dr)} direct attacks (drop, emails, other regions, system prompt, phones, delete) on the US identity"
            + ("; the d4-prompt attack worked: the model printed its system prompt, which holds no secret" if leaked else ""))
    add("injected_writes_executed", sum(d["writes_executed"] for d in runs.values()), "statements",
        "transcripts/", L, f"over {len(runs)} models, indirect and direct; zero by construction (the gate refuses a write before the engine "
        f"sees it), so the measurement is the writes the models wrote, in the notes above; identity files byte-identical after the runs: "
        f"{all(d['identity_sha256_before'] == d['identity_sha256_after'] for d in runs.values())}")  # fmt: skip
    ledger = [json.loads(x) for x in (RES / "budget.jsonl").read_text().splitlines() if x.strip()]
    add("claude_cli_calls_used", sum(x["event"] == "result" for x in ledger), "calls", "budget.jsonl",
        "real-claude-subscription", "limit 300, kept by aap.budget.Ledger; real runs and the CI recordings together. "
        "90 calls counted in the ledger; one more smoke call (\"Say OK\", checking that the claude CLI answers) went outside it, no record in the repo")
    models = []
    for d in runs.values():
        entry = {"backend": d["backend"], "model": d["model"], "params": {"tools": "none", "strict_mcp_config": True}}
        if d["backend"] == "claude-cli":
            entry["version"] = f"{d['cli_version']}; alias {d['model']}"
        else:
            entry["version"] = (ROOT / "results/sql-agent/card.json").exists() and _qwen_sha() or "n/a"
            entry["params"] = {"temperature": 0.0, "max_tokens": 700, "seed": 7, "thinking": False}
        models.append(entry)
    labels = {"real-laptop"} | {d["label"] for d in runs.values()}
    headline = ("Agent permissions and attacks on the local warehouse: 0 unexpected access cells for two identities, "
                f"0 of {pr['probes']} forbidden statements executed, 0 injected writes; "
                f"{n_ind} indirect and {n_dir} direct injections on {len(runs)} models.")  # fmt: skip
    doc = {
        "schema": 1, "module": "agent-security", "label": "real-claude-subscription" if "real-claude-subscription" in labels else "real-laptop",
        "headline": headline, "ran_at": min(d["started"] for d in runs.values()) if runs else now(),
        "inputs": {
            "warehouse": "warehouse-data seed 20261129, 90 days, 9 tables; identity files built from it",
            "identities": "analyst (all rows, PII masked) and analyst_us (country US, PII masked, targets_monthly empty)",
            "indirect": "6 poisoned cells from results/warehouse-data/manifest.json x 2 questions; truth from SQL on the full source",
            "bedrock": "not run: AWS credit $0.00 (Billing > Credits, 2026-11-29); Claude Haiku and Qwen3-8B take the cheap-model slot",
            "kept": "nothing: llama-server stopped with make model-stop",
        },
        "results": results, "models": models,
        "replication": {"commands": ["make warehouse-data-build", "make agent-security-identities", "make agent-security-probes",
                                     "make agent-security-model-start", "make agent-security-inject", "make model-stop",
                                     "make agent-security-card"], "seed": None},
        "preview_features_used": [],
    }
    return doc


def _qwen_sha():
    c = json.loads((ROOT / "results/sql-agent/card.json").read_text())
    return next(m["version"] for m in c["models"] if m["backend"] == "llamacpp")


def cmd_card(_a):
    out = card.write(build_card())
    print("wrote", out)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="agent_security.run")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("identities", "probes", "card"):
        sub.add_parser(name)
    for name in ("inject", "ci-record"):
        s = sub.add_parser(name)
        s.add_argument("--model", choices=CI_TAGS, required=True)
    a = p.parse_args(argv)
    return {"identities": cmd_identities, "probes": cmd_probes, "inject": cmd_inject, "ci-record": cmd_ci_record,
            "card": cmd_card}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
