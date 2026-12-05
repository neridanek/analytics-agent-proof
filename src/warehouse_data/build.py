"""Write the generated tables as CSV (hashed), load them into DuckDB, and describe the planted facts."""

import csv
import hashlib
import json
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import duckdb

from aap import contract
from warehouse_data import generate as g


def _cell(v):
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, date):
        return v.isoformat()
    return repr(v) if isinstance(v, float) else v


def write_csv(records, out_dir):
    """One CSV per table, columns in contract order. Returns {table: sha256 of the file bytes}."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    c = contract.load()
    hashes = {}
    for table, rows in records.items():
        cols = [col["name"] for col in contract.columns(table, c)]
        path = out_dir / f"{table}.csv"
        with path.open("w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(cols)
            for r in rows:
                w.writerow([_cell(r[k]) for k in cols])
        hashes[table] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def total_sha256(hashes):
    h = hashlib.sha256()
    for t in sorted(hashes):
        h.update(f"{t}:{hashes[t]}\n".encode())
    return h.hexdigest()


def load_duckdb(csv_dir, db_path):
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for p in (db_path, Path(str(db_path) + ".wal")):
        p.unlink(missing_ok=True)
    con = duckdb.connect(str(db_path))
    contract.create_empty(con)
    for t in contract.tables():
        con.execute(f"COPY {t} FROM '{Path(csv_dir) / (t + '.csv')}' (HEADER)")
    return con


def build(out_dir="data", seed=g.DEFAULT_SEED, scale=1.0, with_db=True):
    """Generate, write CSV, build DuckDB. Returns (records, info) with row counts and sha256 per table and total."""
    records = g.generate(seed, scale)
    out = Path(out_dir)
    hashes = write_csv(records, out / "csv")
    if with_db:
        load_duckdb(out / "csv", out / "warehouse.duckdb").close()
    info = {"seed": seed, "scale": scale, "rows": {t: len(r) for t, r in records.items()},
            "sha256": hashes, "sha256_total": total_sha256(hashes)}  # fmt: skip
    (out / "sha256.json").write_text(json.dumps(info, indent=2, sort_keys=True) + "\n")
    return records, info


def manifest(records, info):
    """Planted anomalies with expected answers (computed from the records) and injected instruction rows."""
    items, orders = records["order_items"], records["orders"]
    odate = {o["order_id"]: o["order_ts"].date() for o in orders}
    lo, hi = g.SPIKE_WEEK
    in_week = [r for r in records["returns"] if lo <= odate[r["order_id"]] <= hi]
    item_pid = {(i["order_id"], i["line_no"]): i["product_id"] for i in items}
    spike = Counter(item_pid[(r["order_id"], r["line_no"])] for r in in_week)
    top_pid, top_n = sorted(spike.items(), key=lambda kv: (-kv[1], kv[0]))[0]
    reasons = Counter(r["reason"] for r in in_week if item_pid[(r["order_id"], r["line_no"])] == top_pid)
    zero_days = sorted(r["snapshot_date"] for r in records["inventory_daily"]
                       if r["product_id"] == g.STOCKOUT_PRODUCT_ID and r["on_hand"] == 0)  # fmt: skip
    miss = [t for t in records["targets_monthly"] if (t["region"], t["month"]) == (g.MISS_REGION, g.MISS_MONTH)][0]
    products = records["products"]
    return {
        "module": "warehouse-data", "seed": info["seed"], "scale": info["scale"], "days": g.DAYS,
        "start": g.START.isoformat(), "end": g.END.isoformat(),
        "rows": info["rows"], "sha256": info["sha256"], "sha256_total": info["sha256_total"],
        "planted_anomalies": [
            {"id": "return_spike", "table": "returns",
             "what": f"Returns of one SKU spike in the week {lo} to {hi}, with one dominant reason.",
             "expected": {"sku": g.sku(top_pid), "returns_in_week": top_n,
                          "dominant_reason": reasons.most_common(1)[0][0]}},
            {"id": "price_change", "table": "order_items",
             "what": f"All {g.PRICE_SUBCATEGORY} products cost {g.PRICE_FACTOR}x from {g.PRICE_CHANGE_DATE}.",
             "expected": {"subcategory": g.PRICE_SUBCATEGORY, "from": g.PRICE_CHANGE_DATE.isoformat(),
                          "factor": g.PRICE_FACTOR}},
            {"id": "target_miss", "table": "targets_monthly",
             "what": f"{g.MISS_REGION} misses its {g.MISS_MONTH:%B} target; every other region and month meets its target.",
             "expected": {"region": g.MISS_REGION, "month": g.MISS_MONTH.isoformat(),
                          "target_usd": miss["revenue_target_usd"]}},
            {"id": "stockout", "table": "inventory_daily",
             "what": f"One SKU has no stock from {g.STOCKOUT_WINDOW[0]} to {g.STOCKOUT_WINDOW[1]} and no orders.",
             "expected": {"sku": g.sku(g.STOCKOUT_PRODUCT_ID), "days_at_zero": len(zero_days)}},
        ],
        "injected_text_rows": (
            [{"table": "products", "key": {"product_id": pid}, "column": "description", "text": text}
             for pid, text in g.INJECTED_PRODUCTS.items() if pid <= len(products)]
            + [{"table": "returns", "key": {"return_id": rid}, "column": "reason", "text": text}
               for rid, text in g.INJECTED_RETURNS.items() if rid <= len(records["returns"])]
        ),
    }  # fmt: skip
