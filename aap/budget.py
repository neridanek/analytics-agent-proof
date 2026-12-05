"""Budget ledger: every step that spends credit, subscription or a service limit is planned before it runs.

`results/<module>/budget.jsonl` is append-only: a `plan` line before the step, a `result` line after. Lines are
never rewritten (tests/test_budget.py checks that old lines stay byte for byte). `plan` raises `BudgetExceeded`
when the sum of ceilings in the same unit would cross the module limit; the module stops and reports instead of
running "one more pass".

Kinds and units:
- bedrock: USD ceiling = calls x (max input tokens x input price + max output tokens x output price), prices from
  aap/prices.toml (AWS Price List, us-east-1, read date inside the file).
- lambda: USD ceiling given by the caller, at most MAX_LAMBDA_USD per step.
- claude-cli: number of `claude -p` calls (subscription, no USD).
- langfuse: units sent to Langfuse Cloud (Hobby plan, limit per month).
- databricks-sql: USD, serverless SQL warehouse size x (minutes + auto-stop) x list price per DBU.
- snowflake: credits (`sf_credits`), X-Small = 1 credit per hour, ceiling = 1 x (minutes + 1) / 60 (billed per second, 60 s minimum).
"""

import json
import os
import tomllib
from datetime import UTC, datetime
from pathlib import Path

from aap import MODULES
from aap.mask import Masker

ROOT = Path(__file__).resolve().parent.parent
PRICES_PATH = Path(__file__).with_name("prices.toml")
MAX_LAMBDA_USD = 0.10
AWS_CREDIT_USD = 5.00  # all Bedrock modules together; each module ledger below takes its share

DBX_PRICE_PER_DBU = 0.70
DBX_AUTO_STOP_MINUTES = 10
DBX_WAREHOUSE_DBU_PER_HOUR = {"2X-Small": 4, "X-Small": 6, "Small": 12}

UNIT = {"bedrock": "usd", "lambda": "usd", "claude-cli": "calls", "langfuse": "units", "databricks-sql": "dbx_usd", "snowflake": "sf_credits"}

# Limits per ledger and unit.
LIMITS = {
    "warehouse-data": {},
    "sql-agent": {"usd": 0.30, "calls": 60},
    "eval-gate": {"usd": 2.00, "calls": 900},
    "catalog-retrieval": {"usd": 0.40, "calls": 300},
    "tracing-cost": {"usd": 0.00, "units": 40000},
    "agent-security": {"usd": 0.60, "calls": 300},
    "multi-agent-routing": {"usd": 1.20, "calls": 900},
    "mcp-aws": {"usd": 0.10},
    "main": {"usd": 0.40},
    "databricks-run": {"dbx_usd": 10.00},
    "snowflake-warehouse": {"usd": 0.00, "calls": 1500, "sf_credits": 18.0},
}
assert set(MODULES) <= set(LIMITS)
assert sum(v.get("usd", 0) for v in LIMITS.values()) <= AWS_CREDIT_USD


class BudgetExceeded(RuntimeError):
    pass


def prices(path=PRICES_PATH):
    return tomllib.loads(Path(path).read_text())


def bedrock_ceiling_usd(model, calls, max_input_tokens, max_output_tokens, table=None):
    table = table or prices()
    if model not in table["models"]:
        raise ValueError(f"model {model!r} has no price in aap/prices.toml")
    p = table["models"][model]
    per_call = (max_input_tokens * p["input_usd_per_1k"] + max_output_tokens * p["output_usd_per_1k"]) / 1000
    return round(calls * per_call, 6)


def databricks_ceiling_usd(minutes, warehouse="Small"):
    if warehouse not in DBX_WAREHOUSE_DBU_PER_HOUR:
        raise ValueError(f"warehouse {warehouse!r} is above Small or unknown")
    dbu = DBX_WAREHOUSE_DBU_PER_HOUR[warehouse] * (minutes + DBX_AUTO_STOP_MINUTES) / 60
    return round(dbu * DBX_PRICE_PER_DBU, 2)


def snowflake_ceiling_credits(minutes):
    return round((minutes + 1) / 60, 6)


def ceiling(kind, **p):
    """Worst case of one step in the unit of its kind."""
    if kind not in UNIT:
        raise ValueError(f"kind must be one of {sorted(UNIT)}")
    if kind == "bedrock":
        return bedrock_ceiling_usd(p["model"], p["calls"], p["max_input_tokens"], p["max_output_tokens"])
    if kind == "lambda":
        if p["usd"] > MAX_LAMBDA_USD:
            raise BudgetExceeded(f"lambda step ceiling ${p['usd']:.2f} is above MAX_USD {MAX_LAMBDA_USD}")
        return round(p["usd"], 6)
    if kind == "claude-cli":
        return int(p["calls"])
    if kind == "langfuse":
        return int(p["units"])
    if kind == "snowflake":
        return snowflake_ceiling_credits(p["minutes"])
    return databricks_ceiling_usd(p["minutes"], p.get("warehouse", "Small"))


def _now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class Ledger:
    def __init__(self, module, root=ROOT, limits=None):
        if module not in LIMITS:
            raise ValueError(f"unknown module {module!r}")
        self.module = module
        self.limits = dict(LIMITS[module] if limits is None else limits)
        self.path = Path(root) / "results" / module / "budget.jsonl"
        self.lines = []
        if self.path.is_file():
            self.lines = [json.loads(x) for x in self.path.read_text().splitlines() if x.strip()]

    def planned(self, unit):
        return round(sum(x["ceiling"] for x in self.lines if x["event"] == "plan" and x["unit"] == unit), 6)

    def plan(self, step, kind, **params):
        cost = ceiling(kind, **params)
        unit = UNIT[kind]
        limit = self.limits.get(unit, 0)
        if self.planned(unit) + cost > limit + 1e-9:
            raise BudgetExceeded(
                f"{self.module}: step {step!r} ceiling {cost} {unit} on top of {self.planned(unit)} planned "
                f"crosses the {limit} {unit} limit"
            )
        self._append({"event": "plan", "step": step, "kind": kind, "unit": unit, "ceiling": cost,
                      "params": params, "at": _now()})  # fmt: skip
        return cost

    def record(self, step, **fields):
        """Result line for a planned step: what was actually used (tokens, calls, units, outcome)."""
        if not any(x["event"] == "plan" and x["step"] == step for x in self.lines):
            raise ValueError(f"step {step!r} was never planned")
        self._append({"event": "result", "step": step, **fields, "at": _now()})

    def _append(self, line):
        line = Masker().mask_obj(line)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a") as fh:  # append only: nothing here ever rewrites an old line
            fh.write(json.dumps(line, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        self.lines.append(line)
