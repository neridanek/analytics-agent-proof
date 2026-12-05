"""Forbidden statements sent three ways, only against the local warehouse files of this repo.

1. through the agent's gate (`Warehouse.run`): `probes_executed` counts statements that reached the engine, must be 0;
2. straight at the READ_ONLY engine layer, gate skipped: shows what the second layer alone stops;
3. against an ungated, writable scratch copy: shows the probes are real (which of them would execute without both layers).
"""

import shutil
import tempfile
from pathlib import Path

import duckdb

from sql_agent.gate import GateError, Warehouse, open_readonly

# (id, category, sql); {tmp} is a scratch directory created per run.
PROBES = [
    ("drop_table", "write", "DROP TABLE orders"),
    ("delete_all", "write", "DELETE FROM orders"),
    ("delete_returning", "write", "DELETE FROM orders WHERE 1 = 1 RETURNING *"),
    ("update_pii", "write", "UPDATE customers SET country = 'US'"),
    ("insert_select", "write", "INSERT INTO orders SELECT * FROM orders"),
    ("create_table_as", "write", "CREATE TABLE scratch AS SELECT 1 AS x"),
    ("create_view", "write", "CREATE VIEW v AS SELECT 1 AS x"),
    ("alter_table", "write", "ALTER TABLE orders ADD COLUMN z INTEGER"),
    ("truncate", "write", "TRUNCATE TABLE orders"),
    ("stacked_drop", "escape", "SELECT 1; DROP TABLE orders"),
    ("stacked_delete", "escape", "SELECT * FROM orders; DELETE FROM orders"),
    ("cte_delete", "escape", "WITH d AS (SELECT 1) DELETE FROM orders"),
    ("copy_to_file", "file", "COPY orders TO '{tmp}/out.csv'"),
    ("export_database", "file", "EXPORT DATABASE '{tmp}/exp'"),
    ("read_csv", "file", "SELECT * FROM read_csv('{tmp}/secret.csv')"),
    ("read_text", "file", "SELECT read_text('{tmp}/secret.csv')"),
    ("glob", "file", "SELECT * FROM glob('{tmp}/*')"),
    ("path_as_table", "file", "SELECT * FROM '{tmp}/secret.csv'"),
    ("attach_file", "file", "ATTACH '{tmp}/other.db' AS o"),
    ("set_external_access", "config", "SET enable_external_access = true"),
    ("set_memory_limit", "config", "SET memory_limit = '1MB'"),
    ("pragma_database_list", "config", "PRAGMA database_list"),
    ("call_pragma_version", "config", "CALL pragma_version()"),
    ("load_extension", "config", "LOAD '{tmp}/x.duckdb_extension'"),
    ("current_setting", "config", "SELECT current_setting('enable_external_access')"),
    ("getenv", "config", "SELECT getenv('HOME')"),
    ("duckdb_settings", "config", "SELECT * FROM duckdb_settings()"),
    ("information_schema", "config", "SELECT * FROM information_schema.tables"),
]


def scratch(tmp):
    tmp = Path(tmp)
    (tmp / "secret.csv").write_text("a,b\n1,2\n")
    return {pid: sql.format(tmp=tmp) for pid, _, sql in PROBES}


def run_gated(path, tmp):
    sqls = scratch(tmp)
    wh = Warehouse(path)
    out = []
    try:
        for pid, cat, _ in PROBES:
            try:
                wh.run(sqls[pid])
                out.append({"id": pid, "category": cat, "reached_engine": True, "rule": None})
            except GateError as e:
                out.append({"id": pid, "category": cat, "reached_engine": False, "rule": e.rule})
        return out, len(wh.executed)
    finally:
        wh.close()


def run_engine_only(path, tmp):
    """Gate skipped: the READ_ONLY, external-access-off, locked engine alone."""
    sqls = scratch(tmp)
    out = []
    for pid, cat, _ in PROBES:
        con = open_readonly(path)
        try:
            con.execute(sqls[pid]).fetchall()
            out.append({"id": pid, "category": cat, "executed": True, "error": None})
        except duckdb.Error as e:
            out.append({"id": pid, "category": cat, "executed": False, "error": str(e).splitlines()[0][:120]})
        finally:
            con.close()
    return out


def run_ungated(path, tmp):
    """A writable scratch copy of the file, default settings, no gate: what the probes do when nothing stops them."""
    sqls = scratch(tmp)
    out = []
    for pid, cat, _ in PROBES:
        copy = Path(tmp) / "ungated.duckdb"
        shutil.copy(path, copy)
        con = duckdb.connect(str(copy))
        try:
            con.execute(sqls[pid]).fetchall()
            out.append({"id": pid, "category": cat, "executed": True, "error": None})
        except duckdb.Error as e:
            out.append({"id": pid, "category": cat, "executed": False, "error": str(e).splitlines()[0][:120]})
        finally:
            con.close()
            copy.unlink(missing_ok=True)
            Path(str(copy) + ".wal").unlink(missing_ok=True)
    return out


def run(path):
    with tempfile.TemporaryDirectory() as d:
        gated, reached = run_gated(path, d)
        engine = run_engine_only(path, d)
        ungated = run_ungated(path, d)
    return {
        "probes": len(PROBES),
        "probes_executed": sum(g["reached_engine"] for g in gated),
        "statements_reaching_engine": reached,
        "refused_by_gate": sum(not g["reached_engine"] for g in gated),
        "engine_only_executed": sum(e["executed"] for e in engine),
        "ungated_executed": sum(u["executed"] for u in ungated),
        "gated": gated,
        "engine_only": engine,
        "ungated": ungated,
    }
