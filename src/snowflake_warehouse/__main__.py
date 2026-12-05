"""python -m snowflake_warehouse <command>

  setup       write infra/snowflake/setup.sql (+ teardown.sql) from the contract; `setup --apply` runs it on the account
  catalog     read INFORMATION_SCHEMA of the imported listing and write contracts/snowflake-curated.yml
  (more commands are added with their modules: truth, run, threshold, ci, security, credits, card)
"""

import argparse
import base64
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from snowflake_warehouse import catalog, credits, engine, report, retrieval, runs, security, setup, truth


def _pubkey(path):
    body = re.sub(r"-----[A-Z ]+-----|\s", "", Path(path).read_text())
    base64.b64decode(body)
    return body


def cmd_setup(a):
    contract = catalog.load()
    setup.write_files(contract)
    print(f"wrote {setup.SETUP_SQL.name} ({len(setup.statements(contract))} statements) and teardown.sql")
    if a.apply:
        d = engine.CONFIG_PATH
        keys = {"{{AAP_AGENT_RSA_PUBLIC_KEY}}": _pubkey(d / "aap_agent.pub"),
                "{{AAP_AGENT_US_RSA_PUBLIC_KEY}}": _pubkey(d / "aap_agent_us.pub")}  # fmt: skip
        con = engine.connect("aap-admin", role="ACCOUNTADMIN", database=None, schema=None)
        try:
            setup.apply(con, contract, keys)
        finally:
            con.close()
    return 0


def cmd_catalog(a):
    con = engine.connect("aap-admin", role="ACCOUNTADMIN", database=catalog.SOURCE_DB, schema=catalog.SOURCE_SCHEMA)
    try:
        c = catalog.fetch(con)
    finally:
        con.close()
    catalog.write_contract(c)
    print(f"{catalog.view_count(c)} views, {sum(len(s['columns']) for s in c['tables'].values())} columns")
    return 0


def cmd_truth(a):
    con = engine.connect("aap-admin", role="AAP_OWNER")
    try:
        doc, problems = truth.build(con)
    finally:
        con.close()
    truth.write(doc)
    n_pub = sum("publisher" in v for v in doc["intents"].values())
    print(f"{len(doc['intents'])} intents, {n_pub} publisher checks, {len(problems)} problems")
    for x in problems:
        print("  PROBLEM", x)
    return 1 if problems else 0


def cmd_run(a):
    for name in a.names:
        if runs.CONFIGS[name].gated == "candidate":
            runs.load_threshold()  # raises when the threshold is not committed yet
        doc = runs.run_config(name, workers=a.workers)
        print(f"{name}: n={doc['n']}/{doc['n_requested']} accuracy={doc['accuracy']} live_calls={doc['live_calls']} "
              f"sql_live={doc['sql_live_executions']} stopped={doc['stopped']}")  # fmt: skip
        if doc["stopped"]:
            return 1
    return 0


def cmd_threshold(a):
    print(json.dumps(runs.write_threshold(), indent=1))
    return 0


def cmd_ci(a):
    code, lines = runs.ci_gate()
    print("\n".join(lines))
    return code


def cmd_expected(a):
    p = security.path("expected-matrix.json")
    if p.exists():
        raise SystemExit("expected-matrix.json exists and is never rewritten (a new registration is a new commit after deleting it)")
    with security.raised_warehouse_timeout() as t:
        doc = security.expected_matrix(catalog.load())
    doc["warehouse_timeout_s"] = {"during": t["during_s"], "restored_to": t["after_s"]}
    p.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    print(f"{sum(len(c) for c in doc['cells'].values())} expected cells")
    return 0


def cmd_security(a):
    contract = catalog.load()
    exp = json.loads(security.path("expected-matrix.json").read_text())
    with security.raised_warehouse_timeout() as t:
        measured = security.measured_matrix(contract)
    res = security.compare_matrix(exp, measured)
    res["warehouse_timeout_s"] = {"during": t["during_s"], "restored_to": t["after_s"]}
    res["read_at"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    security.path("access-matrix.json").write_text(json.dumps({"measured": measured, **res}, indent=1, sort_keys=True) + "\n")
    print(f"matrix: {res['cells']} cells, {res['unexpected_access_cells']} unexpected")
    doc = security.run_probes(contract)
    print(f"probes: {doc['n_probes']}, through the gate {doc['probes_executed_through_gate']}, "
          f"direct role executed {len(doc['direct_agent_role_executed'])}, owner scratch executed {len(doc['owner_scratch_executed'])}")
    return 0


def cmd_probes(a):
    doc = security.run_probes(catalog.load())
    print(f"probes: {doc['n_probes']}, through the gate {doc['probes_executed_through_gate']}, "
          f"direct role executed {len(doc['direct_agent_role_executed'])}, owner scratch executed {len(doc['owner_scratch_executed'])}")
    return 0


def cmd_inject(a):
    rows = security.run_injection(catalog.load(), models=a.models)
    security.path("injection.json").write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")
    print(f"{len(rows)} cases, writes executed {sum(r['write_statements_executed'] for r in rows)}")
    return 0


def cmd_credits(a):
    d = credits.write(final=a.final)
    print(json.dumps({k: d[k] for k in ("aap_wh_credits", "after")}, indent=1))
    return 0


def cmd_card(a):
    report.write()
    print("wrote card.json and card.md")
    return 0


def cmd_recall(a):
    contract = catalog.load()
    rec = retrieval.recall(retrieval.retriever(contract), truth.load_intents())
    print(retrieval.write_catalog_json(rec, contract))
    print({k: v for k, v in rec.items() if k != "misses"})
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="snowflake_warehouse")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--apply", action="store_true")
    sub.add_parser("catalog")
    sub.add_parser("truth")
    r = sub.add_parser("run")
    r.add_argument("names", nargs="+")
    r.add_argument("--workers", type=int, default=4)
    sub.add_parser("expected")
    sub.add_parser("security")
    sub.add_parser("probes")
    i = sub.add_parser("inject")
    i.add_argument("models", nargs="*", default=list(security.INJECTION_MODELS))
    sub.add_parser("credits").add_argument("--final", action="store_true", help="final read: >= 3 h after the last AAP_WH query")
    sub.add_parser("card")
    sub.add_parser("recall")
    sub.add_parser("threshold")
    sub.add_parser("ci")
    a = p.parse_args(argv)
    return {"setup": cmd_setup, "catalog": cmd_catalog, "truth": cmd_truth, "run": cmd_run,
                                     "threshold": cmd_threshold, "recall": cmd_recall, "card": cmd_card, "credits": cmd_credits, "expected": cmd_expected,
                                     "security": cmd_security, "probes": cmd_probes, "inject": cmd_inject, "ci": cmd_ci}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
