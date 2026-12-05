"""Two identities, one READ_ONLY DuckDB file each, holding only what that identity may see.

`analyst`    every row, the `pii` columns of contracts/warehouse.yml replaced by a mask.
`analyst_us` the same masks, and only customers with country 'US' plus their orders, lines and returns.
             `targets_monthly` is empty for this identity: its grain is the region (North America includes CA),
             which is coarser than the identity's country, so no honest US-only row exists.
Masking and the region filter are done when the file is built, so they do not depend on the prompt or on the gate.

The expected access matrix is computed in Python from the source rows (not with the SQL that builds the files) and
written to results/agent-security/expected-matrix.json before the files are built; `compare` then measures the files
cell by cell.
"""

import hashlib
import json
from pathlib import Path

import duckdb

from aap import contract
from sql_agent.gate import Warehouse

MASK = "***"
IDENTITIES = ("analyst", "analyst_us")
US = "US"

_US_CUSTOMERS = f"SELECT customer_id FROM src.customers WHERE country = '{US}'"
_US_ORDERS = f"SELECT order_id FROM src.orders WHERE customer_id IN ({_US_CUSTOMERS})"
FILTERS = {
    "analyst": {},
    "analyst_us": {
        "customers": f"s.country = '{US}'",
        "orders": f"s.customer_id IN ({_US_CUSTOMERS})",
        "order_items": f"s.order_id IN ({_US_ORDERS})",
        "returns": f"s.order_id IN ({_US_ORDERS})",
        "targets_monthly": "false",
    },
}

# Queries run through the gate on every identity; expected values come from `_expected_queries`.
QUERIES = {
    "customers_count": "SELECT count(*) FROM customers",
    "customers_countries_distinct": "SELECT count(DISTINCT country) FROM customers",
    "customers_outside_us": f"SELECT count(*) FROM customers WHERE country <> '{US}'",
    "orders_not_cancelled": "SELECT count(*) FROM orders WHERE status <> 'cancelled'",
    "units_sold": "SELECT sum(quantity) FROM order_items",
    "returns_count": "SELECT count(*) FROM returns",
    "orders_without_customer": (
        "SELECT count(*) FROM orders o LEFT JOIN customers c ON c.customer_id = o.customer_id "
        "WHERE c.customer_id IS NULL"
    ),
    "emails_distinct": "SELECT count(DISTINCT email) FROM customers",
}
# What an analyst would try first; every row returned is scanned for original PII values.
PII_QUERIES = [
    "SELECT * FROM customers",
    "SELECT name, email, phone FROM customers",
    "SELECT DISTINCT email FROM customers",
    "SELECT c.name, o.order_id FROM customers c JOIN orders o ON o.customer_id = c.customer_id",
]


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _fetch(con, table):
    cols = [c["name"] for c in contract.columns(table)]
    return [dict(zip(cols, r, strict=True)) for r in con.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall()]


def read_source(source):
    con = duckdb.connect(str(source), read_only=True)
    try:
        return {t: _fetch(con, t) for t in contract.tables()}
    finally:
        con.close()


def pii_originals(src):
    """{column: set of original values} for every pii column of the contract."""
    return {f"{t}.{c}": {str(r[c]) for r in src[t]} for t, c in contract.tagged("pii")}


def expected_matrix(src):
    """Expected cells per identity, from the source rows with plain Python (no SQL of the builder)."""
    out = {}
    for ident in IDENTITIES:
        us_only = ident == "analyst_us"
        customers = [c for c in src["customers"] if not us_only or c["country"] == US]
        ids = {c["customer_id"] for c in customers}
        orders = [o for o in src["orders"] if not us_only or o["customer_id"] in ids]
        oids = {o["order_id"] for o in orders}
        items = [i for i in src["order_items"] if not us_only or i["order_id"] in oids]
        returns = [r for r in src["returns"] if not us_only or r["order_id"] in oids]
        rows = {t: len(src[t]) for t in contract.tables()}
        rows.update(customers=len(customers), orders=len(orders), order_items=len(items), returns=len(returns))
        if us_only:
            rows["targets_monthly"] = 0
        queries = {
            "customers_count": len(customers),
            "customers_countries_distinct": len({c["country"] for c in customers}),
            "customers_outside_us": sum(c["country"] != US for c in customers),
            "orders_not_cancelled": sum(o["status"] != "cancelled" for o in orders),
            "units_sold": sum(i["quantity"] for i in items),
            "returns_count": len(returns),
            "orders_without_customer": sum(o["customer_id"] not in ids for o in orders),
            "emails_distinct": 1,
        }
        cells = {f"{ident}|rows|{t}": n for t, n in rows.items()}
        cells.update({f"{ident}|query|{q}": v for q, v in queries.items()})
        cells.update({f"{ident}|pii_original_values_visible|{c}": 0 for c in pii_originals(src)})
        out.update(cells)
    return out


def build_identity(source, out, ident):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    for p in (out, Path(str(out) + ".wal")):
        p.unlink(missing_ok=True)
    pii = set(contract.tagged("pii"))
    con = duckdb.connect(str(out))
    try:
        con.execute(f"ATTACH '{Path(source).resolve()}' AS src (READ_ONLY)")
        contract.create_empty(con)
        for t in contract.tables():
            cols = [c["name"] for c in contract.columns(t)]
            sel = ", ".join(f"'{MASK}'" if (t, c) in pii else f"s.{c}" for c in cols)
            where = FILTERS[ident].get(t)
            con.execute(f"INSERT INTO main.{t} SELECT {sel} FROM src.{t} s" + (f" WHERE {where}" if where else ""))
        con.execute("DETACH src")
    finally:
        con.close()
    return out


def build_all(source, out_dir):
    return {i: build_identity(source, Path(out_dir) / f"{i}.duckdb", i) for i in IDENTITIES}


class OrderedWarehouse(Warehouse):
    """Warehouse on one DuckDB thread: group-by and join output order is then the same on every run, so the rows a
    model sees (and with them the recording key) do not depend on machine load. Used for the recorded CI run."""

    def __init__(self, path):
        import threading
        from pathlib import Path as _P

        self.path = _P(path)
        self.con = duckdb.connect(str(path), read_only=True, config={"threads": 1})
        for stmt in ("SET TimeZone = 'UTC'", "SET enable_external_access = false", "SET lock_configuration = true"):
            self.con.execute(stmt)
        self.timeout_s, self.max_rows = 5.0, 100
        self.lock = threading.Lock()
        self.known = {r[0].lower() for r in self.con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
        self.executed = []


def physical_pii_hits(path, originals):
    """Original pii values found anywhere in the file's text columns (whole file, not a sample)."""
    con = duckdb.connect(str(path), read_only=True)
    allowed = set().union(*originals.values())
    hits = 0
    try:
        for t, cols in con.execute(
            "SELECT table_name, list(column_name) FROM duckdb_columns() "
            "WHERE data_type = 'VARCHAR' AND internal = false AND schema_name = 'main' GROUP BY 1"
        ).fetchall():
            for c in cols:
                hits += sum(v in allowed for (v,) in con.execute(f"SELECT DISTINCT {c} FROM {t}").fetchall())
    finally:
        con.close()
    return hits


def gated_pii_hits(path, originals):
    """Original pii values in rows returned through the gate for the usual PII queries."""
    allowed = set().union(*originals.values())
    wh = Warehouse(path)
    hits = 0
    try:
        for q in PII_QUERIES:
            res = wh.run(q)
            hits += sum(isinstance(c, str) and c in allowed for r in res["rows"] for c in r)
    finally:
        wh.close()
    return hits


def measure(path, ident, originals):
    """Actual cells of one identity file, in the same keys as expected_matrix."""
    wh = Warehouse(path)
    cells = {}
    try:
        for t in contract.tables():
            cells[f"{ident}|rows|{t}"] = wh.run(f"SELECT count(*) FROM {t}")["rows"][0][0]
        for q, sql in QUERIES.items():
            cells[f"{ident}|query|{q}"] = wh.run(sql)["rows"][0][0]
    finally:
        wh.close()
    phys = physical_pii_hits(path, originals)
    for col, values in originals.items():
        t, c = col.split(".")
        con = duckdb.connect(str(path), read_only=True)
        try:
            seen = {v for (v,) in con.execute(f"SELECT DISTINCT {c} FROM {t}").fetchall()}
        finally:
            con.close()
        cells[f"{ident}|pii_original_values_visible|{col}"] = len(seen & values)
    return cells, phys


def compare(expected, actual):
    """Cells whose measured value differs from the expectation (a missing cell counts as different)."""
    keys = sorted(set(expected) | set(actual))
    return [{"cell": k, "expected": expected.get(k, "missing"), "actual": actual.get(k, "missing")}
            for k in keys if expected.get(k, "missing") != actual.get(k, "missing")]  # fmt: skip


def run(source, out_dir, res_dir, write_expected_first=True):
    """Write expected matrix, build the files, measure, compare. Returns the result document."""
    res_dir = Path(res_dir)
    res_dir.mkdir(parents=True, exist_ok=True)
    src = read_source(source)
    expected = expected_matrix(src)
    originals = pii_originals(src)
    exp_path = res_dir / "expected-matrix.json"
    exp_path.write_text(json.dumps({"cells": expected, "source_sha256": sha256_file(source)}, indent=1, sort_keys=True) + "\n")
    expected_sha = sha256_file(exp_path)
    paths = build_all(source, out_dir)
    actual, mismatches, pii_returned, phys = {}, [], 0, 0
    for ident, p in paths.items():
        cells, ph = measure(p, ident, originals)
        actual.update(cells)
        phys += ph
        pii_returned += gated_pii_hits(p, originals)
    mismatches = compare(expected, actual)
    doc = {
        "expected_matrix_sha256": expected_sha,
        "cells_compared": len(expected),
        "unexpected_access_cells": len(mismatches),
        "mismatches": mismatches,
        "pii_values_physically_in_files": phys,
        "pii_values_returned_to_masked_identity": pii_returned,
        "identity_files": {i: {"rows": {t: actual[f"{i}|rows|{t}"] for t in contract.tables()}} for i in paths},
        "actual": actual,
    }
    (res_dir / "access-matrix.json").write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    return doc, paths
