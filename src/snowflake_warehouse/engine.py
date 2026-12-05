"""`SnowflakeWarehouse`: the `Warehouse.run()` contract of sql_agent.gate on a real Snowflake account.

Layer 1 is the shared gate (`mcp_aws.gate.check(..., dialect="snowflake")`). Layer 2 is the account: the agent role
reads the views of AAP_DB.CURATED and uses AAP_WH, and cannot write to AAP_DB or read the owner's objects; Snowflake
still lets it run SHOW commands, open the SNOWFLAKE database and write to its own user stage (probes.json lists what
went through). The session has a statement timeout and one statement per call.

Every SQL that reaches the engine is stored in recordings/snowflake-warehouse/sql/<run>.jsonl under
key = sha256(role, SQL after the gate). Replay (CI, no account) reads only those files; a missing key raises
RecordingMissing, never a live call. A repeated identical SQL in a live run is served from the recording too, so the
card counts live executions separately from replays.

The connector is imported only in the live path (`connect`), CI never imports it.
"""

import hashlib
import json
import os
import threading
import time
import tomllib
from pathlib import Path

from aap import ROOT
from aap.mask import Masker
from mcp_aws.gate import GateError, check
from sql_agent.gate import MAX_CELL_CHARS, jsonable  # noqa: F401

from . import MODULE

DIALECT = "snowflake"
DATABASE, SCHEMA, WAREHOUSE = "AAP_DB", "CURATED", "AAP_WH"
MAX_ROWS = 100
TIMEOUT_S = 60
CONFIG_PATH = Path(os.environ.get("SNOWFLAKE_HOME") or Path.home() / "Library" / "Application Support" / "snowflake")


class RecordingMissing(LookupError):
    """No stored result for this role and SQL; run it live (needs the account) to record it."""


def sql_key(role, sql):
    return hashlib.sha256(json.dumps([role, sql], separators=(",", ":")).encode()).hexdigest()


def recordings_path(run, root=ROOT):
    return Path(root) / "recordings" / MODULE / "sql" / f"{run}.jsonl"


def load_sql_recordings(root=ROOT, runs=None):
    """{key: entry} from every recordings/snowflake-warehouse/sql/*.jsonl (or the named runs)."""
    base = Path(root) / "recordings" / MODULE / "sql"
    files = [base / f"{r}.jsonl" for r in runs] if runs else sorted(base.glob("*.jsonl"))
    out = {}
    for f in files:
        if f.is_file():
            for line in f.read_text().splitlines():
                if line.strip():
                    e = json.loads(line)
                    out[e["key"]] = e
    return out


def connection_params(name):
    """Parameters of connection `name` from the Snowflake CLI config (never printed or stored by this repo)."""
    cfg = tomllib.loads((CONFIG_PATH / "config.toml").read_text())
    return dict(cfg["connections"][name])


def masker_for(name):
    """A Masker that also knows this connection's account, user and host, so nothing identifying is written."""
    m = Masker()
    p = connection_params(name)
    for k, ph in (("account", "<snowflake-account>"), ("user", "<snowflake-user>"), ("host", "<snowflake-host>")):
        m.add(p.get(k), ph)
        if k == "account" and p.get(k):
            m.add(str(p[k]).split("-")[0], "<snowflake-org>")
    return m


def connect(name, *, role=None, database=DATABASE, schema=SCHEMA, warehouse=WAREHOUSE, timeout_s=TIMEOUT_S):
    # A session without AAP_WH falls back to the user's default warehouse, which belongs to another workload.
    if warehouse != WAREHOUSE:
        raise ValueError(f"every session runs on {WAREHOUSE}, got {warehouse!r}")
    import snowflake.connector  # noqa: PLC0415  (live path only)

    p = connection_params(name)
    kw = {"account": p["account"], "user": p["user"], "role": role or p.get("role"), "warehouse": warehouse,
          "database": database, "schema": schema, "login_timeout": 60, "network_timeout": max(120, timeout_s + 60),
          "session_parameters": {"QUERY_TAG": "aap", "STATEMENT_TIMEOUT_IN_SECONDS": timeout_s,
                                 "MULTI_STATEMENT_COUNT": 1, "TIMEZONE": "UTC"}}  # fmt: skip
    if p.get("private_key_file"):
        kw["authenticator"] = "SNOWFLAKE_JWT"
        kw["private_key_file"] = str(Path(p["private_key_file"]).expanduser())
    elif p.get("password"):
        kw["password"] = p["password"]
    return snowflake.connector.connect(**kw)


class SnowflakeWarehouse:
    """One connection per role, one query at a time. Same `run()` result as sql_agent.gate.Warehouse."""

    def __init__(self, role, known, *, run, root=ROOT, live=False, connection=None, max_rows=MAX_ROWS,
                 timeout_s=TIMEOUT_S, replay_runs=None):  # fmt: skip
        self.role, self.known = role, {k.upper() for k in known}
        self.run_name, self.root, self.live = run, Path(root), live
        self.connection_name, self.max_rows, self.timeout_s = connection, max_rows, timeout_s
        self.cache = load_sql_recordings(self.root, replay_runs)
        self.lock = threading.Lock()
        self.con = None
        self.masker = masker_for(connection) if live and connection else Masker()
        self.executed = []  # (root node type, sql) of every statement that reached the engine or its recording
        self.live_executions = 0
        self.replayed = 0

    def close(self):
        if self.con is not None:
            self.con.close()

    def _connect(self):
        if self.con is None:
            self.con = connect(self.connection_name, role=self.role, timeout_s=self.timeout_s)
        return self.con

    def _execute_live(self, sql):
        cur = self._connect().cursor()
        t0 = time.monotonic()
        try:
            cur.execute(sql, num_statements=1)
            cols = [d[0].lower() for d in cur.description]
            rows = cur.fetchmany(self.max_rows + 1)
        except Exception as e:  # noqa: BLE001  (connector errors are many classes; the text decides)
            msg = str(e).splitlines()[0] if str(e) else type(e).__name__
            rule = "timeout" if "timeout" in msg.lower() or "canceled" in msg.lower() else "engine_error"
            return {"error": {"rule": rule, "detail": self.masker.mask(msg)[:300]},
                    "elapsed_ms": round((time.monotonic() - t0) * 1000, 1)}  # fmt: skip
        finally:
            cur.close()
        return {"columns": cols, "rows": [jsonable(list(r)) for r in rows[: self.max_rows]],
                "row_count": min(len(rows), self.max_rows), "truncated": len(rows) > self.max_rows,
                "elapsed_ms": round((time.monotonic() - t0) * 1000, 1)}  # fmt: skip

    def _record(self, key, sql, out):
        path = recordings_path(self.run_name, self.root)
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"key": key, "role": self.role, "sql": sql, "result": out}
        with open(path, "a") as fh:
            fh.write(json.dumps(self.masker.mask_obj(entry), sort_keys=True, separators=(",", ":")) + "\n")

    def run(self, query):
        """Gate, then the recording or the account: {sql, columns, rows, row_count, truncated, elapsed_ms}."""
        checked = check(query, self.known, dialect=DIALECT)
        key = sql_key(self.role, checked)
        with self.lock:
            self.executed.append(("Query", checked))
            out = self.cache.get(key, {}).get("result")
            if out is not None:
                self.replayed += 1
            elif not self.live:
                raise RecordingMissing(
                    f"no stored result for role {self.role} (key {key[:12]}): SQL changed or never ran"
                )
            else:
                out = self.masker.mask_obj(self._execute_live(checked))
                self.live_executions += 1
                self._record(key, checked, out)
                self.cache[key] = {"result": out}
        if "error" in out:
            raise GateError(out["error"]["rule"], out["error"]["detail"])
        return {"sql": checked, **out}

    def write_statements_executed(self):
        return 0
