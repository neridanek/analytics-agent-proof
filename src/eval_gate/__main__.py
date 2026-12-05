"""python -m eval_gate <command>

  run NAME...        run configurations live (replays what is recorded); needs AAP_LLM and AAP_RECORD=1 (set by make)
  threshold          write results/eval-gate/threshold.json from the calibration runs (once)
  ci                 replay the candidate recordings against the threshold (exit 1 on FAIL or a missing recording)
  split              write results/eval-gate/judge-split.json (once, before any judge run)
  judge dev|test     judge a sample of answers of haiku-ref-1 and haiku-degraded-1 (needs the split)
  rescore-lenient    add the post-hoc `match_posthoc_lenient` field to the stored runs (offline, no model)
  card               write results/eval-gate/card.{json,md}
"""

import argparse
import json
import sys
from pathlib import Path

from aap import ROOT
from aap.budget import BudgetExceeded
from eval_gate import gate, judge, lenient, report, runner

DB = ROOT / "data" / "warehouse.duckdb"


def cmd_run(a):
    for name in a.names:
        cfg = runner.CONFIGS[name]
        if cfg.gated == "candidate":
            gate.load_threshold()  # raises when the threshold is not committed yet
        doc = runner.run_config(name, a.db, workers=a.workers)
        print(f"{name}: n={doc['n']}/{doc['n_requested']} accuracy={doc['accuracy']} live_calls={doc['live_calls']} "
              f"stopped={doc['stopped']}")  # fmt: skip
        if doc["stopped"]:
            return 1
    return 0


def cmd_threshold(a):
    t = gate.write_threshold()
    print(json.dumps(t, indent=1))
    return 0


def cmd_ci(a):
    code, lines = gate.ci_gate(a.db)
    print("\n".join(lines))
    return code


def cmd_split(a):
    s = judge.write_split()
    print(f"dev {len(s['dev'])} intents, test {len(s['test'])} intents")
    return 0


def cmd_judge(a):
    split = json.loads(judge.split_path().read_text())
    items = judge.pool_items()
    per = judge.DEV_PER_CLASS if a.which == "dev" else judge.TEST_PER_CLASS
    chosen = judge.sample(items, split[a.which], per)
    try:
        doc = judge.judge_split(f"judge-{a.which}", chosen, workers=a.workers)
    except BudgetExceeded as e:
        print(e)
        return 1
    doc["split"] = a.which
    Path(judge.split_path().parent / f"judge-{a.which}.json").write_text(json.dumps(doc, indent=1) + "\n")
    r = judge.rates(doc["judged"])
    print(f"judge-{a.which}: n={doc['n']}/{doc['n_requested']} stopped={doc['stopped']}", {k: round(v, 3) if isinstance(v, float) else v for k, v in r.items()})  # fmt: skip
    return 1 if doc["stopped"] else 0


def cmd_rescore_lenient(a):
    for path, (strict, lenient_n, n) in lenient.rescore(a.db).items():
        print(f"{path}: strict {strict}/{n}, lenient {lenient_n}/{n}")
    return 0


def cmd_card(a):
    print("wrote", report.write())
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="eval_gate")
    p.add_argument("--db", default=str(DB))
    p.add_argument("--workers", type=int, default=4)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("names", nargs="+", choices=list(runner.CONFIGS))
    for n in ("threshold", "ci", "split", "rescore-lenient", "card"):
        sub.add_parser(n)
    j = sub.add_parser("judge")
    j.add_argument("which", choices=["dev", "test"])
    a = p.parse_args(argv)
    return {"run": cmd_run, "threshold": cmd_threshold, "ci": cmd_ci, "split": cmd_split, "judge": cmd_judge,
            "rescore-lenient": cmd_rescore_lenient, "card": cmd_card}[a.cmd](a)  # fmt: skip


if __name__ == "__main__":
    sys.exit(main())
