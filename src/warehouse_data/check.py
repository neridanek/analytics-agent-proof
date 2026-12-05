"""Run every truth_sql on DuckDB, compare with the oracle, and write manifest, check report and the result card."""

import json
import math
import tempfile
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import duckdb

from aap import ROOT, card
from warehouse_data import build as b
from warehouse_data import generate as g
from warehouse_data.intents import load_questions
from warehouse_data.oracle import ORACLES, UNANSWERABLE, World

REL_TOL = 1e-6


def _norm(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v.isoformat(sep=" ")
    if isinstance(v, date):
        return v.isoformat()
    return v


def sql_truth(con, q):
    if q["truth_sql"] == UNANSWERABLE:
        return UNANSWERABLE
    rows = [tuple(_norm(c) for c in r) for r in con.execute(q["truth_sql"]).fetchall()]
    t = q["type"]
    if t in ("number", "string", "bool"):
        if len(rows) != 1 or len(rows[0]) != 1:
            raise ValueError(f"{q['id']}: scalar question returned {len(rows)} row(s)")
        return rows[0][0]
    if t == "set":
        return {r[0] for r in rows}
    return rows


def _close(a, b):
    if isinstance(a, bool) or isinstance(b, bool) or isinstance(a, str) or isinstance(b, str):
        return a == b
    return math.isclose(a, b, rel_tol=REL_TOL, abs_tol=1e-9)


def _row_key(r):
    return tuple(c for c in r if not isinstance(c, float))


def equal(kind, a, b):
    if kind == "table":
        if len(a) != len(b):
            return False
        a, b = sorted(a, key=_row_key), sorted(b, key=_row_key)
        return all(len(x) == len(y) and all(_close(p, q) for p, q in zip(x, y, strict=True)) for x, y in zip(a, b, strict=True))
    if kind == "set":
        return a == b
    return _close(a, b)


def _plain(v):
    if isinstance(v, set):
        return sorted(v)
    if isinstance(v, list):
        return [list(r) for r in sorted(v, key=lambda r: tuple(str(c) for c in r))]
    return v


def compare_all(records, con, questions):
    world = World(records)
    out = []
    for q in questions:
        truth, oracle = sql_truth(con, q), ORACLES[q["oracle"]](world)
        if q["type"] == "table":
            oracle = [tuple(r) for r in oracle]
        out.append({"id": q["id"], "type": q["type"], "equal": bool(equal(q["type"], truth, oracle)),
                    "truth": _plain(truth), "oracle": _plain(oracle)})  # fmt: skip
    return out


def run(out_dir=ROOT / "results" / "warehouse-data", seed=g.DEFAULT_SEED, scale=1.0):
    """Build twice (two scratch dirs) to prove byte-equal output, then check intents and write manifest, report, card."""
    ran_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    with tempfile.TemporaryDirectory() as t1, tempfile.TemporaryDirectory() as t2:
        _, info1 = b.build(t1, seed, scale, with_db=False)
        records, info2 = b.build(t2, seed, scale, with_db=False)
        same = info1["sha256"] == info2["sha256"]
    data_dir = ROOT / "data"
    records, info = b.build(data_dir, seed, scale)
    same = same and info["sha256"] == info2["sha256"]
    questions = load_questions()
    con = duckdb.connect(str(data_dir / "warehouse.duckdb"), read_only=True)
    results = compare_all(records, con, questions)
    con.close()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = b.manifest(records, info)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True, default=str) + "\n")
    (out_dir / "check.json").write_text(json.dumps(results, indent=1, sort_keys=True, default=str) + "\n")
    all_equal = all(r["equal"] for r in results)
    counts = [len(q["phrasings"]) for q in questions]
    own = {"status": "own-code", "label": "real-laptop"}
    rows = [
        {"metric": "days", "value": g.DAYS, "unit": "days", "source": "results/warehouse-data/manifest.json", **own},
        {"metric": "tables", "value": len(records), "unit": "tables", "source": "results/warehouse-data/manifest.json", **own},
        {"metric": "bytes_sha256_equal_two_runs", "value": same, "unit": "bool",
         "source": "results/warehouse-data/manifest.json", **own,
         "note": "two builds with the same seed into separate directories, sha256 of every table file compared"},
        {"metric": "intents", "value": len(questions), "unit": "intents", "source": "evals/questions.yml", **own},
        {"metric": "phrasings_total", "value": sum(counts), "unit": "phrasings", "source": "evals/questions.yml", **own},
        {"metric": "phrasings_min", "value": min(counts), "unit": "phrasings", "source": "evals/questions.yml", **own},
        {"metric": "phrasings_max", "value": max(counts), "unit": "phrasings", "source": "evals/questions.yml", **own},
        {"metric": "unanswerable_intents", "value": sum("unanswerable" in q["tags"] for q in questions), "unit": "intents",
         "source": "evals/questions.yml", **own},
        {"metric": "truth_sql_equals_oracle", "value": all_equal, "unit": "bool",
         "source": "results/warehouse-data/check.json", **own,
         "note": f"{sum(r['equal'] for r in results)} of {len(results)} intents: truth_sql on DuckDB equals the Python oracle"},
        *[{"metric": f"rows_{t}", "value": n, "unit": "rows", "source": "results/warehouse-data/manifest.json", **own}
          for t, n in info["rows"].items()],
    ]  # fmt: skip
    c = {
        "schema": 1, "module": "warehouse-data", "label": "real-laptop",
        "headline": f"Synthetic 9-table warehouse, {g.DAYS} days, {info['rows']['orders']} orders, byte-identical across two builds; "
                    f"{len(questions)} intents in {sum(counts)} phrasings, SQL truth equals the oracle on {sum(r['equal'] for r in results)} of {len(results)}.",
        "ran_at": ran_at,
        "inputs": {"seed": seed, "scale": scale, "start": g.START.isoformat(), "end": g.END.isoformat(), "kept": "data/ is gitignored and rebuilt by make warehouse-data-build"},
        "results": rows, "models": [],
        "replication": {"commands": ["make venv", "make warehouse-data-build", "make warehouse-data-check"], "seed": seed},
        "preview_features_used": [],
    }  # fmt: skip
    card.write(c)
    return results, c
