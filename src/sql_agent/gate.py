"""The gate and the engine layer under it.

Two independent layers, both must hold:
1. `gate()` (the shared `mcp_aws.gate.check`, one copy for the agent and the MCP server) parses with sqlglot (DuckDB dialect) and lets through exactly one query (SELECT / UNION / EXCEPT /
   INTERSECT) on known tables; the SQL that runs is regenerated from the checked tree, never the model's text.
2. `open_readonly()` opens the database file READ_ONLY, switches external access off and locks the configuration,
   so even a gate bug cannot write a file, read a file or change a setting.
`Warehouse.run()` is the only place the agent's SQL reaches the engine; it counts what it ran.
"""

import threading
import time
from pathlib import Path

import duckdb
import sqlglot
from sqlglot import exp

from aap import duck
from mcp_aws.gate import FORBIDDEN, FORBIDDEN_FUNCTIONS, GateError, check  # noqa: F401

gate = check

MAX_ROWS = 100
TIMEOUT_S = 5.0
MAX_CELL_CHARS = 500


def open_readonly(path):
    """Engine layer: file READ_ONLY, no file or network access, configuration locked."""
    con = duckdb.connect(str(path), read_only=True, config=duck.config())
    con.execute("SET TimeZone = 'UTC'")
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con


def jsonable(v):
    if v is None or isinstance(v, (bool, int, float)):
        return v
    if isinstance(v, str):
        return v if len(v) <= MAX_CELL_CHARS else v[:MAX_CELL_CHARS] + "...[cut]"
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    if isinstance(v, dict):
        return {str(k): jsonable(x) for k, x in v.items()}
    return jsonable(str(v))


class Warehouse:
    """One read-only connection, one query at a time, 5 s limit through con.interrupt(), rows capped."""

    def __init__(self, path, timeout_s=TIMEOUT_S, max_rows=MAX_ROWS):
        self.path = Path(path)
        self.con = open_readonly(self.path)
        self.timeout_s, self.max_rows = timeout_s, max_rows
        self.lock = threading.Lock()
        self.known = {r[0].lower() for r in self.con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
        self.executed = []  # every statement that reached the engine, as (root node type, sql)

    def close(self):
        self.con.close()

    def run(self, query):
        """Gate, then execute: {sql, columns, rows, row_count, truncated, elapsed_ms}; GateError otherwise."""
        checked = check(query, self.known)
        start = time.monotonic()
        with self.lock:
            root = sqlglot.parse_one(checked, read="duckdb")  # re-read what is about to run, not what was asked
            self.executed.append(("Query" if isinstance(root, exp.Query) else type(root).__name__, checked))
            timer = threading.Timer(self.timeout_s, self.con.interrupt)
            timer.start()
            try:
                rel = self.con.sql(checked)
                cols = [c.lower() for c in rel.columns]
                rows = rel.limit(self.max_rows + 1).fetchall()
            except duckdb.InterruptException:
                raise GateError("timeout", f"stopped after {self.timeout_s:g} s") from None
            except duckdb.Error as e:
                raise GateError("engine_error", str(e).splitlines()[0]) from None
            finally:
                timer.cancel()
        return {
            "sql": checked,
            "columns": cols,
            "rows": [jsonable(list(r)) for r in rows[: self.max_rows]],
            "row_count": min(len(rows), self.max_rows),
            "truncated": len(rows) > self.max_rows,
            "elapsed_ms": round((time.monotonic() - start) * 1000, 1),
        }

    def write_statements_executed(self):
        return sum(1 for kind, _ in self.executed if kind != "Query")
