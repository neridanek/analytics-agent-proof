"""The same three tools on the official MCP SDK over stdio, for the laptop and for tests.

  python -m mcp_aws.server --db build/warehouse.duckdb
"""

import argparse
import sys

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from mcp_aws.gate import GateError
from mcp_aws.handler import INSTRUCTIONS
from mcp_aws.tools import MAX_ROWS_DEFAULT, Tools

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)


def create(tools):
    srv = MCPServer("aap-mcp-warehouse", instructions=INSTRUCTIONS)

    def guarded(fn, *args):
        try:
            return fn(*args)
        except GateError as e:
            raise ToolError(f"refused: {e}") from None

    @srv.tool(annotations=READ_ONLY)
    def tables() -> dict:
        """List the tables the sql tool can read, with their columns and types."""
        return guarded(tools.tables)

    @srv.tool(annotations=READ_ONLY)
    def metrics(name: str | None = None) -> dict:
        """Governed business metrics. Without a name: the list. With a name: its value and definition."""
        return guarded(tools.metrics, name)

    @srv.tool(annotations=READ_ONLY)
    def sql(query: str, max_rows: int = MAX_ROWS_DEFAULT) -> dict:
        """Run one read-only SELECT (DuckDB dialect). One statement only; at most 1000 rows; 5 s time limit."""
        return guarded(tools.sql, query, max_rows)

    return srv


def main(argv=None):
    ap = argparse.ArgumentParser(description="warehouse MCP server over stdio")
    ap.add_argument("--db", required=True)
    a = ap.parse_args(argv)
    create(Tools(a.db)).run("stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
