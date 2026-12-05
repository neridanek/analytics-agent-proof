"""DuckDB settings shared by the modules: `AAP_DUCKDB_THREADS` caps the threads of a connection (unset: DuckDB's own
default). `make test` sets it to 2, so the suite does not take every core of a laptop that runs several worktrees."""

import os


def config(extra=None):
    """The `config=` dict for `duckdb.connect`, with the thread cap when the variable is set."""
    n = os.environ.get("AAP_DUCKDB_THREADS")
    return {**({"threads": int(n)} if n else {}), **(extra or {})}
