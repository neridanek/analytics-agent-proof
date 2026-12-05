"""analytics-agent-proof: harness shared by the modules (cards, budget ledger, masking, model access)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MODULES = (
    "warehouse-data",
    "sql-agent",
    "eval-gate",
    "catalog-retrieval",
    "tracing-cost",
    "agent-security",
    "multi-agent-routing",
    "mcp-aws",
    "snowflake-warehouse",
)
# Result cards may also come from the optional Databricks run.
CARD_MODULES = (*MODULES, "databricks-run")
