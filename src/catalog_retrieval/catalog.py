"""Catalog documents (one per table, one per column group, one per metric) and the gold tables per intent.

Documents come from contracts/warehouse.yml and semantics/metrics.yml; the gold tables of an intent are the tables
named in its truth_sql (sqlglot), CTE names excluded.
"""

import re
from pathlib import Path

import sqlglot
import yaml
from sqlglot import exp

from aap import ROOT
from aap import contract as contract_mod

METRICS_PATH = ROOT / "semantics" / "metrics.yml"
QUESTIONS_PATH = ROOT / "evals" / "questions.yml"
UNANSWERABLE = "UNANSWERABLE"
NUMERIC = ("INTEGER", "DECIMAL", "DOUBLE", "BIGINT")


def _flat(v):
    return re.sub(r"\s+", " ", str(v)).strip()


def column_role(col):
    name, typ = col["name"], col["type"].upper()
    if name.endswith("_id") or name in ("line_no", "sku"):
        return "keys and identifiers"
    if typ.startswith(("DATE", "TIMESTAMP")):
        return "dates and timestamps"
    if typ.startswith(NUMERIC):
        return "numeric measures"
    return "text attributes"


def _col_text(col):
    tag = f" [{','.join(col['tags'])}]" if col.get("tags") else ""
    return f"{col['name']} ({col['type']}{tag}): {col.get('description', '')}"


def table_text(name, spec):
    """The lines sql_agent.prompts.schema_block writes for one table, so both agent arms see the same format."""
    lines = [f"{name}: {spec.get('description', '')}"]
    for col in spec["columns"]:
        tag = f" [{','.join(col['tags'])}]" if col.get("tags") else ""
        lines.append(f"  - {col['name']} {col['type']}{tag}: {col.get('description', '')}")
    return "\n".join(lines)


def metric_line(name, spec):
    """The line sql_agent.prompts.metrics_block writes for one metric (every key, flattened)."""
    return f"- {name}: " + "; ".join(f"{k}: {_flat(v)}" for k, v in spec.items())


def build_docs(contract=None, metrics_path=METRICS_PATH):
    """Every catalog document as {id, kind, table, tables, text, body}; `table` is None for metrics.

    `text` is what is embedded; `body` is what the agent is shown when the document is retrieved (the table
    document's text is its schema block, a metric's body adds the full definition).
    """
    c = contract or contract_mod.load()
    docs = []
    for t, spec in c["tables"].items():
        cols = spec["columns"]
        txt = table_text(t, spec)
        docs.append({"id": f"table:{t}", "kind": "table", "table": t, "tables": [t], "text": txt, "body": txt})
        groups = {}
        for col in cols:
            groups.setdefault(column_role(col), []).append(col)
        for role, members in groups.items():
            gid = f"columns:{t}:{role.split()[0]}"
            gtxt = f"Table {t}, {role}: " + "; ".join(_col_text(x) for x in members)
            docs.append({"id": gid, "kind": "columns", "table": t, "tables": [t], "text": gtxt, "body": gtxt})
    metrics = yaml.safe_load(Path(metrics_path).read_text())["metrics"]
    for name, m in metrics.items():
        txt = (f"Metric {name}: {_flat(m['description'])} Grain: {_flat(m['grain'])}. Unit: {m['unit']}. "
               f"Computed over tables {', '.join(m['tables'])}.")  # fmt: skip
        docs.append({"id": f"metric:{name}", "kind": "metric", "table": None, "tables": list(m["tables"]),
                     "text": txt, "body": metric_line(name, m)})  # fmt: skip
    return docs


def gold_tables(truth_sql, dialect="duckdb"):
    """Tables a truth_sql reads (lower case, CTE names removed); None when the intent is unanswerable."""
    if truth_sql == UNANSWERABLE:
        return None
    tree = sqlglot.parse_one(truth_sql, read=dialect)
    ctes = {x.alias_or_name.lower() for x in tree.find_all(exp.CTE)}
    return sorted({t.name.lower() for t in tree.find_all(exp.Table)} - ctes)


def load_intents(path=QUESTIONS_PATH):
    doc = yaml.safe_load(Path(path).read_text())
    return doc["intents"] if isinstance(doc, dict) else doc
