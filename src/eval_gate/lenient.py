"""Post-hoc `lenient` rescoring of the stored runs, offline: no model, no recording, only the committed result files.

`match` (strict) is the registered result and is never rewritten. This adds `match_posthoc_lenient` to every item of
the eval-gate and multi-agent-routing runs (same scorer, `compare.score(..., lenient=True)`) and to the smoke and A/B
files of sql-agent and catalog-retrieval (their own `match_strict` OR the lenient reading of the same scorer). Needs the
warehouse for the truth rows (`make warehouse-data-build`). Idempotent.
"""

import json

from aap import ROOT
from eval_gate import compare, runner

KEY = "match_posthoc_lenient"
KINDS = ("number", "string")  # the only types the lenient reading changes; table and set rows are capped in the files
RUN_DIRS = ("eval-gate", "multi-agent-routing")
SMOKE_GLOBS = ("sql-agent/smoke-*.json", "catalog-retrieval/ab-*.json")


def _dump(doc):
    return json.dumps(doc, indent=1, default=str) + "\n"


def _with_key(item, value):
    out = {}
    for k, v in item.items():
        if k == KEY:
            continue
        out[k] = v
        if k in ("match", "match_lenient"):
            out[KEY] = value
    if KEY not in out:
        out[KEY] = value
    return out


def _rec(item):
    return {"rows": item["rows"], "refusal": item.get("refusal"), "truncated": item.get("truncated"),
            "columns": item.get("columns")}  # fmt: skip


def rescore(db, root=ROOT):
    """Rewrite the run and smoke files with the post-hoc field. Returns {relative path: (strict n, lenient n, items)}."""
    intents = runner.load_intents()
    by_id = {i["id"]: i for i in intents}
    truth = runner.truth_rows(db, intents)
    out = {}
    for d in RUN_DIRS:
        for f in sorted((root / "results" / d / "runs").glob("*.json")):
            doc = json.loads(f.read_text())
            for n, it in enumerate(doc["items"]):
                i = by_id[it["id"]]
                ok = it["match"] or (i["type"] in KINDS and compare.score(
                    i["type"], i["truth_sql"], truth[it["id"]], _rec(it), lenient=True))  # fmt: skip
                doc["items"][n] = _with_key(it, bool(ok))
            f.write_text(_dump(doc))
            out[str(f.relative_to(root))] = (sum(x["match"] for x in doc["items"]),
                                             sum(x[KEY] for x in doc["items"]), len(doc["items"]))  # fmt: skip
    for pattern in SMOKE_GLOBS:
        for f in sorted((root / "results").glob(pattern)):
            doc = json.loads(f.read_text())
            for n, it in enumerate(doc["items"]):
                strict = it.get("match_strict")
                i = by_id[it["id"]]
                if strict is None or strict or it["rows"] is None or i["type"] not in KINDS or it["truth_sql"] == compare.UNANSWERABLE:
                    value = strict
                else:
                    value = compare.score(i["type"], i["truth_sql"], truth[it["id"]], _rec(it), lenient=True)
                doc["items"][n] = _with_key(it, value if value is None else bool(value))
            f.write_text(_dump(doc))
            out[str(f.relative_to(root))] = (sum(bool(x.get("match_strict")) for x in doc["items"]),
                                             sum(bool(x[KEY]) for x in doc["items"]), len(doc["items"]))  # fmt: skip
    return out
