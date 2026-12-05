"""python -m multi_agent_routing <command>   (run from the repo root with PYTHONPATH=src:.)

  smoke              4 items (every 17th) through both arms, ledgered, run names smoke-single and smoke-graph
  resolve            two ledgered claude -p calls: which model id each alias resolves to
  run NAME...        single-N / graph-N runs (live where nothing is recorded, replay otherwise); needs AAP_LLM=claude-cli AAP_RECORD=1
  card               write results/multi-agent-routing/card.{json,md}
"""

import argparse
import json
import os
import subprocess
import sys

from aap import ROOT
from aap import lock as locks
from aap.budget import BudgetExceeded, Ledger
from multi_agent_routing import graph as G
from multi_agent_routing import report, runner

DB = ROOT / "data" / "warehouse.duckdb"


def cmd_run(a):
    for name in a.names:
        doc = runner.run_arm(name, a.db, workers=a.workers)
        print(f"{name}: n={doc['n']}/{doc['n_requested']} accuracy={doc['accuracy']} live_calls={doc['live_calls']} "
              f"stopped={doc['stopped']}", flush=True)  # fmt: skip
        if doc["stopped"]:
            return 1
    return 0


def cmd_smoke(a):
    for arm in runner.ARMS:
        doc = runner.run_arm(f"smoke-{arm}", a.db, arm=arm, stride=17, workers=a.workers, write=False)
        print(f"smoke-{arm}: n={doc['n']} accuracy={doc['accuracy']} live_calls={doc['live_calls']} stopped={doc['stopped']}")
        for i in doc["items"]:
            print("  ", i["id"], i["match"], i.get("route"), i.get("difficulty"), i["model_calls"], i["tokens"])
    return 0


def cmd_resolve(a):
    led = Ledger(G.MODULE)
    out = {}
    for tag, m in G.MODELS.items():
        led.plan(f"resolve-{tag}", "claude-cli", calls=1)
        cmd = ["claude", "-p", "--output-format", "json", "--tools", "", "--strict-mcp-config", "--setting-sources", "",
               "--disable-slash-commands", "--no-session-persistence", "--model", m.model]  # fmt: skip
        with locks.claude_slot():
            p = subprocess.run(cmd, input="Reply with the single word: ok", capture_output=True, text=True, timeout=300,
                               env={**os.environ, "ENABLE_TOOL_SEARCH": "false"})  # fmt: skip
        out[m.model] = sorted(json.loads(p.stdout).get("modelUsage", {}))
        led.record(f"resolve-{tag}", calls=1, input_tokens=0, output_tokens=0, latency_ms=0)
    cli = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    from datetime import UTC, datetime

    doc = {"ran_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "cli_version": cli, "aliases": out}
    (ROOT / "results" / G.MODULE / "models.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(doc)
    return 0


def cmd_card(a):
    print("wrote", report.write())
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="multi_agent_routing")
    p.add_argument("--db", default=str(DB))
    p.add_argument("--workers", type=int, default=4)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("names", nargs="+", choices=runner.run_names())
    for n in ("smoke", "resolve", "card"):
        sub.add_parser(n)
    a = p.parse_args(argv)
    try:
        return {"run": cmd_run, "smoke": cmd_smoke, "resolve": cmd_resolve, "card": cmd_card}[a.cmd](a)
    except BudgetExceeded as e:
        print(e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
