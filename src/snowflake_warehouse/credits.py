"""Credits of the module read from the account meters (not from the ledger): balance, AAP_WH metering, AAP_RM state.

results/snowflake-warehouse/credits.json keeps `balance_before` (first read, never overwritten) and the latest `after` read.
WAREHOUSE_METERING_HISTORY lags up to 3 hours, so a read right after a run can undercount; `read_at` says when.
"""

import json
from datetime import UTC, datetime

from aap import ROOT
from snowflake_warehouse import MODULE, engine

PRICE_USD_PER_CREDIT = 3.90  # USAGE_IN_CURRENCY_DAILY, compute, Enterprise, AWS_EU_CENTRAL_1, 2026-11-28 and 2026-11-29


def _rows(cur, sql):
    cur.execute(sql)
    cols = [d[0].lower() for d in cur.description]
    return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


def read(con):
    cur = con.cursor()
    balance = _rows(cur, "SELECT DATE, FREE_USAGE_BALANCE, CAPACITY_BALANCE, ON_DEMAND_CONSUMPTION_BALANCE "
                         "FROM SNOWFLAKE.ORGANIZATION_USAGE.REMAINING_BALANCE_DAILY ORDER BY DATE DESC LIMIT 1")[0]
    meter = _rows(cur, "SELECT SUM(CREDITS_USED_COMPUTE) AS C, SUM(CREDITS_USED_CLOUD_SERVICES) AS S, MIN(START_TIME) AS T0, "
                       "MAX(END_TIME) AS T1 FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY WHERE WAREHOUSE_NAME = 'AAP_WH'")[0]
    rm = _rows(cur, "SHOW RESOURCE MONITORS LIKE 'AAP_RM'")[0]
    wh = _rows(cur, "SHOW WAREHOUSES LIKE 'AAP_WH'")[0]
    return {
        "read_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "balance_usd": float(balance["free_usage_balance"]), "balance_date": str(balance["date"]),
        "aap_wh_credits_compute": float(meter["c"] or 0), "aap_wh_credits_cloud_services": float(meter["s"] or 0),
        "metering_first": str(meter["t0"]), "metering_last": str(meter["t1"]),
        "monitor": {"credit_quota": float(rm["credit_quota"]), "used_credits": float(rm["used_credits"]),
                    "level": rm["level"]},  # fmt: skip
        "warehouse": {"size": wh["size"], "auto_suspend": wh["auto_suspend"], "state": wh["state"],
                      "resource_monitor": wh["resource_monitor"]},  # fmt: skip
    }  # fmt: skip


def write(root=ROOT, final=False):
    p = root / "results" / MODULE / "credits.json"
    old = json.loads(p.read_text()) if p.exists() else {}
    con = engine.connect("aap-admin", role="ACCOUNTADMIN", database=None, schema=None)
    try:
        after = read(con)
    finally:
        con.close()
    before = old.get("balance_before") or {
        "balance_usd": 384.16, "balance_date": "2026-11-30", "read_at": "2026-11-30",
        "source": "SNOWFLAKE.ORGANIZATION_USAGE.REMAINING_BALANCE_DAILY, read before the first AAP_WH query"}  # fmt: skip
    doc = {"price_usd_per_credit": PRICE_USD_PER_CREDIT, "balance_before": before, "after": after,
           "balance_after": {"balance_usd": after["balance_usd"], "balance_date": after["balance_date"]},
           "read_at": after["read_at"] if final else None,  # set only by a final read (--final), at least 3 h after the last AAP_WH query
           "balance_before_credits_estimate": round(before["balance_usd"] / PRICE_USD_PER_CREDIT, 1),
           "aap_wh_credits": round(after["aap_wh_credits_compute"] + after["aap_wh_credits_cloud_services"], 4),
           "note": "aap_wh_credits = compute + cloud services of AAP_WH from WAREHOUSE_METERING_HISTORY (lags up to 3 h); "
                   "read_at is null until a final read (--final, 3 h after the last query, warehouse suspended); balance_after lags to the next daily row; credit counts of the balance are estimates (USD / price)"}  # fmt: skip
    p.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    return doc
