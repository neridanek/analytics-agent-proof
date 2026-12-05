"""Truth for the questions: `truth_sql` as AAP_OWNER (no policies), a second route, and `truth.json` with both.

Second route per intent: `publisher_check` (the value read from the publisher's own API, url and read date stored) or
`check_sql` (a differently written query). `build()` runs everything on the account, stops on any disagreement and writes
results/snowflake-warehouse/truth.json; later runs and CI read that file, never the account. The file is committed before
the first model run, so the truth cannot drift toward the agent's answers.
"""

import csv
import io
import json
import ssl
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import yaml

from aap import ROOT
from eval_gate import compare
from snowflake_warehouse import MODULE
from snowflake_warehouse.engine import jsonable

QUESTIONS = ROOT / "evals" / "snowflake-questions.yml"
TRUTH = ROOT / "results" / MODULE / "truth.json"
UA = "aap-research-client"
ROWS_CAP = 200


def load_intents(path=QUESTIONS):
    doc = yaml.safe_load(Path(path).read_text())
    return doc["intents"] if isinstance(doc, dict) else doc


def post(url, body):
    return get(url, {"Content-Type": "application/json"}, body)


def get(url, headers=None, body=None):
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA, **(headers or {})})
    try:
        import certifi  # noqa: PLC0415  (installed with the Snowflake connector; python.org builds lack a CA bundle)

        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = None
    with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
        return r.read().decode()


def bls(series, year):
    """{(year, month): float} of a BLS series from the public API (v1, no key)."""
    body = json.dumps({"seriesid": [series], "startyear": str(year - 1), "endyear": str(year)}).encode()
    doc = json.loads(post("https://api.bls.gov/publicAPI/v1/timeseries/data/", body))
    return {(int(d["year"]), int(d["period"][1:])): float(d["value"]) for d in doc["Results"]["series"][0]["data"]
            if d["period"].startswith("M")}


def treasury(year):
    """{iso date: {maturity: float}} from the Treasury's daily par yield curve CSV."""
    url = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
           f"{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv")
    out = {}
    for r in csv.DictReader(io.StringIO(get(url))):
        m, d, y = r["Date"].split("/")
        out[f"{y}-{int(m):02d}-{int(d):02d}"] = {k: float(v) for k, v in r.items() if k != "Date" and v}
    return out


def freddie_30y():
    out = {}
    for r in csv.DictReader(io.StringIO(get("https://www.freddiemac.com/pmms/docs/PMMS_history.csv"))):
        m, d, y = r["date"].split("/")
        if r["pmms30"].strip():
            out[f"{y}-{int(m):02d}-{int(d):02d}"] = float(r["pmms30"])
    return out


def ecb_eurusd():
    rows = csv.DictReader(io.StringIO(get("https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A"
                                          "?format=csvdata&startPeriod=2024-01-01&endPeriod=2024-12-31")))
    return {r["TIME_PERIOD"]: float(r["OBS_VALUE"]) for r in rows if r["OBS_VALUE"]}


def publisher_value(intent):
    """The value the publisher itself shows for this intent (derived values say how in `derived`)."""
    i = intent["id"]
    if i == "cpi_us_2024_12":
        return bls("CUUR0000SA0", 2024)[(2024, 12)]
    if i == "cpi_us_2023_12":
        return bls("CUUR0000SA0", 2024)[(2023, 12)]
    if i == "cpi_yoy_2024_12":
        s = bls("CUUR0000SA0", 2024)
        return round((s[(2024, 12)] / s[(2023, 12)] - 1) * 100, 1)
    if i == "unemployment_2024_12":
        return bls("LNS14000000", 2024)[(2024, 12)]
    if i == "mortgage_30y_2024_12_26":
        return freddie_30y()["2024-12-26"]
    if i == "mortgage_30y_max_2024":
        return max(v for d, v in freddie_30y().items() if d.startswith("2024"))
    if i == "treasury_10y_2024_12_31":
        return treasury(2024)["2024-12-31"]["10 Yr"]
    if i == "treasury_2y_2024_12_31":
        return treasury(2024)["2024-12-31"]["2 Yr"]
    if i == "treasury_10y_2y_spread_2024_12_31":
        r = treasury(2024)["2024-12-31"]
        return round(r["10 Yr"] - r["2 Yr"], 2)
    if i == "treasury_10y_avg_2024":
        v = [r["10 Yr"] for r in treasury(2024).values() if "10 Yr" in r]
        return round(sum(v) / len(v), 2)
    if i == "eurusd_2024_12_31":
        return ecb_eurusd()["2024-12-31"]
    if i == "eurusd_2024_avg":
        v = list(ecb_eurusd().values())
        return round(sum(v) / len(v), 4)
    if i == "us_gdp_2023":
        doc = json.loads(get("https://api.worldbank.org/v2/country/USA/indicator/NY.GDP.MKTP.CD?format=json&date=2023"))
        return float(doc[1][0]["value"])
    if i == "apple_fy2024_net_sales":
        doc = json.loads(get("https://data.sec.gov/api/xbrl/companyconcept/CIK0000320193/us-gaap/"
                             "RevenueFromContractWithCustomerExcludingAssessedTax.json"))
        v = [x["val"] for x in doc["units"]["USD"] if x["end"] == "2024-09-28" and x.get("fp") == "FY"
             and x["start"] == "2023-10-01" and x["form"] == "10-K"]
        return float(v[0])
    if i == "apple_cik":
        return str(json.loads(get("https://data.sec.gov/submissions/CIK0000320193.json"))["cik"]).zfill(10)
    raise KeyError(f"no publisher reader for {i}")


def run_rows(cur, sql):
    cur.execute(sql)
    rows = cur.fetchmany(ROWS_CAP + 1)
    return [jsonable(list(r)) for r in rows[:ROWS_CAP]], len(rows) > ROWS_CAP


def same(kind, a, b):
    """Two result sets agree under the rules the scorer uses for this intent type."""
    return compare.score(kind, "x", b, {"rows": a, "truncated": False, "refusal": None, "columns": None})


def build(con, intents=None, fetch=publisher_value):
    intents = intents or load_intents()
    cur = con.cursor()
    out, problems = {}, []
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%MZ")
    for it in intents:
        if it["truth_sql"] == compare.UNANSWERABLE:
            out[it["id"]] = {"unanswerable": True}
            continue
        rows, cut = run_rows(cur, it["truth_sql"])
        entry = {"rows": rows, "truncated": cut}
        if cut:
            problems.append(f"{it['id']}: truth has more than {ROWS_CAP} rows")
        if it.get("check_sql"):
            check, _ = run_rows(cur, it["check_sql"])
            entry["check_rows_equal"] = same(it["type"], check, rows)
            if not entry["check_rows_equal"]:
                problems.append(f"{it['id']}: check_sql disagrees: {check[:3]} vs {rows[:3]}")
        if it.get("publisher_check"):
            pv = fetch(it)
            entry["publisher"] = {"url": it["publisher_check"]["url"], "value": pv, "read_at": now}
            entry["publisher"]["matches"] = same(it["type"], [[pv]], rows)
            if not entry["publisher"]["matches"]:
                problems.append(f"{it['id']}: publisher {pv} vs warehouse {rows[:2]}")
        if not it.get("check_sql") and not it.get("publisher_check"):
            problems.append(f"{it['id']}: no second route")
        out[it["id"]] = entry
    return {"read_at": now, "intents": out}, problems


def write(doc):
    TRUTH.parent.mkdir(parents=True, exist_ok=True)
    TRUTH.write_text(json.dumps(doc, indent=1, sort_keys=True, default=str) + "\n")


def load(path=TRUTH):
    return json.loads(Path(path).read_text())
