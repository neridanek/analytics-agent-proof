"""Reader of contracts/warehouse.yml: tables, columns, tags, and a way to build an empty database from it."""

from pathlib import Path

import yaml

from aap import ROOT

CONTRACT_PATH = ROOT / "contracts" / "warehouse.yml"
TAGS = {"pii", "free_text"}


class ContractError(ValueError):
    pass


def load(path=CONTRACT_PATH):
    contract = yaml.safe_load(Path(path).read_text())
    problems = check(contract)
    if problems:
        raise ContractError("; ".join(problems))
    return contract


def check(contract):
    out = []
    tables = contract.get("tables") if isinstance(contract, dict) else None
    if not isinstance(tables, dict) or not tables:
        return ["tables: missing"]
    for t, spec in tables.items():
        cols = spec.get("columns") or []
        if not cols:
            out.append(f"{t}: no columns")
        names = [c.get("name") for c in cols]
        if len(set(names)) != len(names):
            out.append(f"{t}: duplicate column")
        for c in cols:
            if not c.get("name") or not c.get("type"):
                out.append(f"{t}: column without name or type")
            bad = set(c.get("tags", [])) - TAGS
            if bad:
                out.append(f"{t}.{c.get('name')}: unknown tag {sorted(bad)}")
    return out


def tables(contract=None):
    return list((contract or load())["tables"])


def columns(table, contract=None):
    return list((contract or load())["tables"][table]["columns"])


def tagged(tag, contract=None):
    """[(table, column)] carrying a tag, e.g. every pii column."""
    c = contract or load()
    return [(t, col["name"]) for t, s in c["tables"].items() for col in s["columns"] if tag in col.get("tags", [])]


def create_sql(contract=None):
    c = contract or load()
    return [
        f"CREATE TABLE {t} ({', '.join(col['name'] + ' ' + col['type'] for col in s['columns'])})"
        for t, s in c["tables"].items()
    ]


def create_empty(con, contract=None):
    """Create every table of the contract, empty, on a DuckDB connection (tests of modules that start before
    the generator exists)."""
    for stmt in create_sql(contract):
        con.execute(stmt)
