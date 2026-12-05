"""Read-only SQL gate, the single copy used by the SQL agent and by the MCP server (and packed into the Lambda zip).

One statement, a query at the root, only tables the caller may read, no file/config/env functions, regenerated from
the parsed tree. Layer 1 (this file) refuses before the engine sees the text; layer 2 is the engine: the DuckDB file
is opened READ_ONLY with external access off (tools.open_readonly, sql_agent.gate.open_readonly).
Depends only on sqlglot, because the Lambda package carries nothing else.
"""

import sqlglot
from sqlglot import exp

FORBIDDEN = tuple(
    getattr(exp, n)
    for n in (
        "Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter", "Command", "Pragma", "Set", "Copy",
        "Attach", "Detach", "Install", "Use", "Transaction", "Commit", "Rollback", "Into", "Describe",
        "Summarize", "Show", "LoadData", "Analyze", "Export", "TruncateTable",
    )
    if hasattr(exp, n)
)  # fmt: skip
FORBIDDEN_FUNCTIONS = frozenset(
    "getenv current_setting glob query query_table sniff_csv read_text read_blob read_csv read_csv_auto "
    "read_json read_json_auto read_parquet read_ndjson parquet_scan parquet_metadata iceberg_scan delta_scan "
    "load_extension install_extension".split()
)


# Snowflake (dialect="snowflake"): names refused as functions, prefixes refused as functions, and node types that
# open a door the SELECT-only role would otherwise have to close alone (stages, table functions, dynamic names).
SNOWFLAKE_FORBIDDEN_FUNCTIONS = frozenset(
    "result_scan last_query_id get_ddl get_presigned_url get_stage_location get_absolute_path get_relative_path "
    "infer_schema generator identifier query_history query_history_by_session query_history_by_user "
    "query_history_by_warehouse current_session current_user current_role current_available_roles current_account "
    "current_account_name current_organization_name current_ip_address current_client current_database "
    "current_schema current_warehouse current_statement is_role_in_session is_database_role_in_session "
    "last_transaction all_user_names current_region invoker_role invoker_share current_organization_user "
    "current_secondary_roles to_file try_to_file "
    # Cortex functions called without their SNOWFLAKE.CORTEX. prefix (paid); AI_*, EMBED_TEXT_* and SPLIT_TEXT_* by the prefixes
    "complete try_complete summarize translate sentiment entity_sentiment extract_answer classify_text parse_document "
    "count_tokens finetune".split()
)
SNOWFLAKE_FORBIDDEN_PREFIXES = ("system$", "build_", "stage_", "ai_", "cortex", "snowflake$", "embed_text_", "split_text_", "fl_")
SNOWFLAKE_FORBIDDEN_NODES = tuple(
    getattr(exp, n) for n in ("TableFromRows", "Generator", "DynamicIdentifier", "Put", "Grant", "Call", "Execute")
    if hasattr(exp, n)
)  # fmt: skip


class GateError(ValueError):
    """The query was refused before the engine saw it, or the engine stopped it; `rule` names why."""

    def __init__(self, rule, detail):
        super().__init__(f"{rule}: {detail}")
        self.rule = rule


def check(query, tables, dialect="duckdb"):
    """SQL to run, regenerated from the checked tree. `tables` = names the caller may read.

    dialect="duckdb" (default, the Lambda package and every older module) keeps its behaviour byte for byte;
    dialect="snowflake" parses Snowflake SQL, refuses the Snowflake lists above and compares table names in upper case.
    """
    sf = dialect == "snowflake"
    if not isinstance(query, str) or not query.strip():
        raise GateError("empty", "no query")
    try:
        trees = [t for t in sqlglot.parse(query, read=dialect) if t is not None]
    except sqlglot.errors.SqlglotError as e:
        raise GateError("parse_error", str(e).splitlines()[0]) from None
    trees = [t for t in trees if not (isinstance(t, exp.Semicolon) and t.this is None)]
    if len(trees) != 1:
        raise GateError("multiple_statements", f"{len(trees)} statements, exactly one SELECT allowed")
    tree = trees[0]
    if not isinstance(tree, exp.Query):
        raise GateError("not_a_query", f"{type(tree).__name__} at the root, only SELECT / UNION / EXCEPT / INTERSECT")
    forbidden = FORBIDDEN + (SNOWFLAKE_FORBIDDEN_NODES if sf else ())
    for node in tree.walk():
        if isinstance(node, forbidden):
            raise GateError("forbidden_statement", type(node).__name__)
        if sf and isinstance(node, exp.Dot):  # schema-qualified call: SNOWFLAKE.CORTEX.COMPLETE(...), SNOWFLAKE.ML.*
            parts = [i.name.lower() for i in node.find_all(exp.Identifier)] + [a.name.lower() for a in node.find_all(exp.Anonymous)]
            if "snowflake" in parts or "cortex" in parts:  # names compared without quotes and case
                raise GateError("forbidden_function", ".".join(parts)[:60])
        if isinstance(node, exp.Func):
            name = (node.name if isinstance(node, exp.Anonymous) else node.sql_name()).lower()
            if sf and (name in SNOWFLAKE_FORBIDDEN_FUNCTIONS or name.startswith(SNOWFLAKE_FORBIDDEN_PREFIXES)):
                raise GateError("forbidden_function", name)
            if not sf and (name in FORBIDDEN_FUNCTIONS or name.startswith(("read_", "pragma_", "duckdb_"))):
                raise GateError("forbidden_function", name)
    norm = str.upper if sf else str.lower
    allowed = {norm(t) for t in tables}
    ctes = {norm(c.alias_or_name) for c in tree.find_all(exp.CTE)}
    for t in list(tree.find_all(exp.Table)):
        if not isinstance(t.this, exp.Identifier):
            raise GateError("table_function", f"{t.this.sql(dialect=dialect)[:60]} in FROM, only named tables")
        name = norm(t.name)
        if t.catalog or (t.db.lower() not in ("", "main") if not sf else bool(t.db)):
            raise GateError("unknown_table", f"{t.sql(dialect=dialect)}: no schema or catalog prefix is allowed")
        if not t.db and name in ctes:
            continue
        if name not in allowed or (sf and t.this.args.get("quoted") and t.name != name):
            raise GateError("unknown_table", f"{t.sql(dialect=dialect)}: not one of the warehouse tables")
        t.set("db", None)
        t.set("this", exp.to_identifier(name))
    return tree.sql(dialect=dialect, comments=False)
