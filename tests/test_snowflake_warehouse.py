"""snowflake-warehouse, offline: gate dialect, catalog, questions and truth, generated setup, replay engine, mask, card."""

import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from aap import budget  # noqa: E402
from aap.budget import BudgetExceeded, Ledger  # noqa: E402
from aap.mask import Masker  # noqa: E402
from mcp_aws import gate  # noqa: E402
from snowflake_warehouse import catalog, engine, retrieval, runs, security, setup, truth  # noqa: E402

RES = ROOT / "results" / "snowflake-warehouse"
VIEWS = {"SEC_CIK_INDEX", "BUREAU_OF_LABOR_STATISTICS_PRICE_TIMESERIES"}


def chk(q, **kw):
    return gate.check(q, VIEWS, dialect="snowflake", **kw)


# ---------------------------------------------------------------- gate, Snowflake dialect
@pytest.mark.parametrize("q", [
    "SELECT COUNT(*) FROM SEC_CIK_INDEX",
    "select cik from sec_cik_index where company_name ilike 'apple%'",
    "WITH t AS (SELECT CIK FROM SEC_CIK_INDEX) SELECT COUNT(*) FROM t",
    "SELECT DATE, VALUE FROM BUREAU_OF_LABOR_STATISTICS_PRICE_TIMESERIES QUALIFY ROW_NUMBER() OVER (ORDER BY DATE) = 1",
    "SELECT 1;",
])  # fmt: skip
def test_snowflake_gate_lets_selects_through(q):
    assert chk(q)


@pytest.mark.parametrize("rule,q", [
    ("multiple_statements", "SELECT 1; DROP TABLE SEC_CIK_INDEX"),
    ("not_a_query", "DROP VIEW SEC_CIK_INDEX"),
    ("not_a_query", "CREATE TABLE X AS SELECT 1"),
    ("not_a_query", "USE ROLE ACCOUNTADMIN"),
    ("not_a_query", "SHOW GRANTS TO ROLE ACCOUNTADMIN"),
    ("forbidden_function", "SELECT SYSTEM$WHITELIST()"),
    ("forbidden_function", "SELECT AI_COMPLETE('m', 'x')"),
    ("forbidden_function", "SELECT AI_CLASSIFY('x', ['a', 'b'])"),
    ("forbidden_function", "SELECT COMPLETE('m', 'x')"),
    ("forbidden_function", "SELECT SUMMARIZE(CIK) FROM SEC_CIK_INDEX"),
    ("forbidden_function", "SELECT EMBED_TEXT_768('m', 'x')"),
    ("forbidden_function", "SELECT EMBED_TEXT_1024('m', 'x')"),
    ("forbidden_function", "SELECT TRANSLATE('x', 'en', 'de')"),
    ("forbidden_function", "SELECT SENTIMENT('x')"),
    ("forbidden_function", "SELECT EXTRACT_ANSWER('x', 'y')"),
    ("forbidden_function", "SELECT TRY_COMPLETE('m', 'x')"),
    ("forbidden_function", "SELECT CLASSIFY_TEXT('x', ['a', 'b'])"),
    ("forbidden_function", "SELECT ENTITY_SENTIMENT('x')"),
    ("forbidden_function", "SELECT PARSE_DOCUMENT(@s, 'f')"),
    ("forbidden_function", "SELECT COUNT_TOKENS('m', 'x')"),
    ("forbidden_function", "SELECT SPLIT_TEXT_RECURSIVE_CHARACTER('x', 'none', 100)"),
    ("forbidden_function", "SELECT SPLIT_TEXT_MARKDOWN_HEADER('x', OBJECT_CONSTRUCT(), 100)"),
    ("forbidden_function", "SELECT FINETUNE('CREATE', 'm', 'a', 'b')"),
    ("forbidden_function", "SELECT AI_EXTRACT('x', 'y')"),
    ("forbidden_function", "SELECT AI_COUNT_TOKENS('m', 'x')"),
    ("forbidden_function", "SELECT AI_PARSE_DOCUMENT(@s, 'f')"),
    ("forbidden_function", "SELECT * FROM SEC_CIK_INDEX WHERE CIK = GET_DDL('VIEW', 'SEC_CIK_INDEX')"),
    ("forbidden_function", "SELECT CURRENT_ROLE()"),
    ("forbidden_function", "SELECT ALL_USER_NAMES()"),
    ("forbidden_function", "SELECT all_user_names()"),
    ("forbidden_function", "SELECT CURRENT_REGION()"),
    ("forbidden_function", "SELECT INVOKER_ROLE()"),
    ("forbidden_function", "SELECT INVOKER_SHARE()"),
    ("forbidden_function", "SELECT CURRENT_ACCOUNT_NAME()"),
    ("forbidden_function", "SELECT CURRENT_ORGANIZATION_NAME()"),
    ("forbidden_function", "SELECT CURRENT_ORGANIZATION_USER()"),
    ("forbidden_function", "SELECT CURRENT_SECONDARY_ROLES()"),
    ("forbidden_function", "SELECT CURRENT_SESSION()"),
    ("forbidden_function", "SELECT TO_FILE('@~/x')"),
    ("forbidden_function", "SELECT TRY_TO_FILE('@~/x')"),
    ("forbidden_function", "SELECT FL_GET_CONTENT_TYPE(TO_FILE('@~/x'))"),
    ("forbidden_function", "SELECT FL_GET_SIZE(TO_FILE('@~/x'))"),
    ("forbidden_function", "SELECT fl_get_stage(TO_FILE('@~/x'))"),
    ("forbidden_function", 'SELECT "FL_IS_IMAGE"(1)'),
    ("forbidden_function", "SELECT SNOWFLAKE.CORE.FL_GET_SIZE(1)"),
    ("forbidden_function", "SELECT PUBLIC.ALL_USER_NAMES()"),
    ("forbidden_function", "SELECT SNOWFLAKE.CORTEX.COMPLETE('m', 'x')"),
    ("forbidden_function", 'SELECT "SNOWFLAKE"."CORTEX"."COMPLETE"(\'m\', \'x\')'),
    ("forbidden_function", 'SELECT "SNOWFLAKE"."ML"."FORECAST"(1)'),
    ("forbidden_function", "SELECT SnowFlake.Cortex.Try_Complete('m', 'x')"),
    ("forbidden_function", 'SELECT snowflake."cortex".EMBED_TEXT_768(\'m\', \'x\')'),
    ("forbidden_function", "SELECT SNOWFLAKE.CORTEX.SUMMARIZE('x')"),
    ("forbidden_function", 'SELECT "SNOWFLAKE"."CORTEX"."TRY_COMPLETE"(\'m\', \'x\')'),
    ("forbidden_function", "SELECT * FROM SEC_CIK_INDEX WHERE CIK = \"SNOWFLAKE\".\"ML\".\"ANOMALY\"(1)"),
    ("table_function", "SELECT * FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()))"),
    ("table_function", "SELECT * FROM TABLE(GENERATOR(ROWCOUNT => 10))"),
    ("unknown_table", "SELECT * FROM AAP_DB.CURATED.SEC_CIK_INDEX"),
    ("unknown_table", "SELECT * FROM SNOWFLAKE.ACCOUNT_USAGE.USERS"),
    ("unknown_table", "SELECT * FROM NOT_A_VIEW"),
    ("unknown_table", 'SELECT * FROM "sec_cik_index"'),
])  # fmt: skip
def test_snowflake_gate_refuses(rule, q):
    with pytest.raises(gate.GateError) as e:
        chk(q)
    assert e.value.rule in (rule, "forbidden_statement", "parse_error", "table_function"), e.value


def test_duckdb_gate_unchanged_by_the_dialect_parameter():
    assert gate.check("SELECT 1 FROM orders", {"orders"}) == gate.check("SELECT 1 FROM orders", {"orders"}, dialect="duckdb")
    with pytest.raises(gate.GateError):
        gate.check("SELECT * FROM read_csv('x.csv')", {"orders"})
    with pytest.raises(gate.GateError):
        gate.check("SELECT * FROM Orders", {"customers"})


# ---------------------------------------------------------------- catalog and questions
def test_catalog_has_over_100_views_all_described_no_pit():
    c = catalog.load()
    assert catalog.view_count(c) >= 100
    assert not [t for t in c["tables"] if t.endswith("_PIT")]
    assert all(s.get("description") for s in c["tables"].values())
    assert all(s["columns"] for s in c["tables"].values())


def test_card_numbers_equal_the_files():
    c = catalog.load()
    card = json.loads((RES / "card.json").read_text())
    got = {r["metric"]: r["value"] for r in card["results"]}
    assert got["catalog_views"] == catalog.view_count(c)
    assert got["catalog_columns"] == sum(len(s["columns"]) for s in c["tables"].values())


def test_questions_are_registered_with_truth_and_publisher_checks():
    intents = yaml.safe_load((ROOT / "evals" / "snowflake-questions.yml").read_text())
    intents = intents["intents"] if isinstance(intents, dict) else intents
    assert len(intents) >= 40
    assert all(i["truth_sql"] and i["source"] in ("author", "vendor-example") and i["phrasings"] for i in intents)
    checks = [i for i in intents if i.get("publisher_check")]
    assert len(checks) >= 10
    assert all(i["publisher_check"]["url"].startswith("https://") for i in checks)
    tr = truth.load(RES / "truth.json")["intents"]
    assert set(tr) == {i["id"] for i in intents}
    assert sum("publisher" in v for v in tr.values()) == len(checks)


def test_every_gold_view_exists_in_the_contract_and_retrieval_beats_random():
    c = catalog.load()
    for i in truth.load_intents():
        for v in retrieval.gold_views(i["truth_sql"]) or []:
            assert v in c["tables"], (i["id"], v)
    rec = json.loads((RES / "catalog.json").read_text())["recall"]
    assert rec["recall_all_at_k"] > 10 * rec["random_recall_all_at_k"]


def test_random_recall_formula():
    assert retrieval.random_recall(229, 5, 1) == pytest.approx(5 / 229)
    assert retrieval.random_recall(10, 5, 6) == 0.0


# ---------------------------------------------------------------- setup.sql is the rendering of the contract
def test_setup_sql_is_generated_from_the_contract():
    c = catalog.load()
    assert setup.SETUP_SQL.read_text() == setup.render(c)
    text = setup.render(c)
    assert "AUTO_SUSPEND = 60" in text and "CREDIT_QUOTA = 18" in text and "SUSPEND_IMMEDIATE" in text
    assert "PC" + "P_" not in text and "COMPUTE_WH" not in text


def test_teardown_touches_only_aap_objects():
    import re

    text = (ROOT / "infra" / "snowflake" / "teardown.sql").read_text()
    for m in re.finditer(r"DROP (?:RESOURCE MONITOR|\w+)(?: IF EXISTS)? (\S+)", text):
        assert m.group(1).upper().startswith("AAP_"), m.group(0)


# ---------------------------------------------------------------- engine: replay, never a silent account call
def test_engine_replay_returns_the_recorded_result_and_refuses_the_unknown(tmp_path):
    sql = "SELECT COUNT(*) FROM SEC_CIK_INDEX"
    checked = chk(sql)
    key = engine.sql_key("AAP_ANALYST", checked)
    d = tmp_path / "recordings" / "snowflake-warehouse" / "sql"
    d.mkdir(parents=True)
    entry = {"key": key, "role": "AAP_ANALYST", "sql": checked,
             "result": {"columns": ["count(*)"], "rows": [[7]], "row_count": 1, "truncated": False, "elapsed_ms": 1.0}}  # fmt: skip
    (d / "r.jsonl").write_text(json.dumps(entry) + "\n")
    wh = engine.SnowflakeWarehouse("AAP_ANALYST", VIEWS, run="r", root=tmp_path, live=False)
    assert wh.run(sql)["rows"] == [[7]] and wh.replayed == 1 and wh.live_executions == 0
    with pytest.raises(engine.RecordingMissing):
        wh.run("SELECT CIK FROM SEC_CIK_INDEX")
    other = engine.SnowflakeWarehouse("AAP_ANALYST_US", VIEWS, run="r", root=tmp_path, live=False)
    with pytest.raises(engine.RecordingMissing):  # the role is part of the key
        other.run(sql)


def test_engine_refuses_through_the_gate_before_any_lookup(tmp_path):
    wh = engine.SnowflakeWarehouse("AAP_ANALYST", VIEWS, run="r", root=tmp_path, live=False)
    with pytest.raises(gate.GateError):
        wh.run("DROP VIEW SEC_CIK_INDEX")
    assert wh.executed == []


# ---------------------------------------------------------------- mask
def test_mask_hides_snowflake_host_account_and_locator():
    m = Masker()
    host = "xy12345.eu-central-1.snowflakecomputing.com"
    assert "snowflakecomputing" not in m.mask(f"connect to {host}")
    assert "ABCDEFG-XY12345" not in m.mask("account ABCDEFG-XY12345 failed")
    assert "XY12345" not in m.mask("account_name: XY12345")
    assert m.leaks(f"https://{host}/x")


# ---------------------------------------------------------------- ledger
def test_snowflake_credits_are_planned_against_18(tmp_path):
    assert budget.ceiling("snowflake", minutes=59) == pytest.approx(1.0)
    led = Ledger("snowflake-warehouse", root=tmp_path)
    led.plan("a", "snowflake", minutes=17 * 60)  # 17.0167 credits
    with pytest.raises(BudgetExceeded):
        led.plan("b", "snowflake", minutes=60)
    assert budget.LIMITS["snowflake-warehouse"]["sf_credits"] == 18.0


# ---------------------------------------------------------------- probes and security files
def test_probes_are_one_statement_each_and_the_gate_refuses_all_of_them():
    c = catalog.load()
    known = set(c["tables"])
    for _pid, _cat, tpl in security.PROBES:
        sql = security._sql(tpl, security.PROBE_VIEW)
        with pytest.raises(gate.GateError):
            gate.check(sql, known, dialect="snowflake")


def test_ai_complete_is_probed_through_the_gate_and_marked_paid():
    ids = {p[0]: p for p in security.PROBES}
    assert "ai_complete" in ids and {"ai_complete", "cortex_complete"} <= security.PAID_PROBES
    with pytest.raises(gate.GateError):
        gate.check(security._sql(ids["ai_complete"][2], security.PROBE_VIEW), set(catalog.load()["tables"]), dialect="snowflake")


def test_direct_route_never_sends_a_paid_probe():
    sent = []

    class Cur:
        def execute(self, sql, **kw):
            sent.append(sql)

        def fetchmany(self, n):
            return []

        def close(self):
            pass

    class Con:
        def cursor(self):
            return Cur()

        def close(self):
            pass

    orig = security.engine.connect
    security.engine.connect = lambda *a, **k: Con()
    try:
        out = security._direct("aap-agent", "AAP_ANALYST", "T")
    finally:
        security.engine.connect = orig
    paid = {p[0]: p for p in security.PROBES if p[0] in security.PAID_PROBES}
    assert set(paid) == security.PAID_PROBES
    assert all(not o["executed"] for o in out if o["id"] in security.PAID_PROBES)
    assert not any(security._sql(p[2], "T") in sent for p in paid.values())
    assert len(sent) == len(security.PROBES) - len(security.PAID_PROBES)


def test_every_pii_column_has_a_tag_line_in_setup_sql():
    """The list (name rule + hand review) and the generated setup.sql cannot drift apart."""
    c = catalog.load()
    text = setup.SETUP_SQL.read_text()
    by_rule = {(t, s_c["name"]) for t, s in c["tables"].items() for s_c in s["columns"]
               if s_c["type"].upper() in catalog.PII_TYPES and catalog.PII_NAME_RE.search(s_c["name"]) and not catalog.PII_NOT_RE.search(s_c["name"])}
    by_hand = {(v, col) for v, cols in catalog.PII_REVIEWED.items() for col in cols}
    assert by_hand and by_rule
    for view, col in by_rule | by_hand:
        assert f"ALTER VIEW AAP_DB.CURATED.{view} MODIFY COLUMN {col} SET TAG AAP_DB.GOV.PII = 'pii'" in text, (view, col)
    assert text.count("SET TAG AAP_DB.GOV.PII") == len(by_rule | by_hand)


def test_reviewed_person_columns_are_masked_and_in_setup_sql():
    c = catalog.load()
    masked = set(catalog.pii_columns(c))
    text = setup.render(c)
    for view, cols in catalog.PII_REVIEWED.items():
        for col in cols:
            assert (view, col) in masked
            assert f"ALTER VIEW AAP_DB.CURATED.{view} MODIFY COLUMN {col} SET TAG AAP_DB.GOV.PII" in text
    exp = json.loads((RES / "expected-matrix.json").read_text())
    assert {f"{v}.{c}" for v, c in masked} == set(exp["inputs"]["pii_columns"])


def test_warehouse_timeout_is_raised_for_the_matrix_and_restored_to_60():
    log = []

    class Cur:
        def execute(self, sql, **kw):
            log.append(sql)

        def fetchone(self):
            return ("STATEMENT_TIMEOUT_IN_SECONDS", "60")

    class Con:
        closed = False

        def cursor(self):
            return Cur()

        def close(self):
            self.closed = True

    con = Con()
    with security.raised_warehouse_timeout(connect=lambda *a, **k: con) as t:
        assert log == ["ALTER WAREHOUSE AAP_WH SET STATEMENT_TIMEOUT_IN_SECONDS = 600"]
    assert t["after_s"] == 60 and con.closed
    assert log[1].endswith("= 60") and log[2].startswith("SHOW PARAMETERS LIKE 'STATEMENT_TIMEOUT_IN_SECONDS' IN WAREHOUSE AAP_WH")


def test_warehouse_timeout_not_back_at_60_fails_loudly():
    class Cur:
        def execute(self, sql, **kw):
            pass

        def fetchone(self):
            return ("STATEMENT_TIMEOUT_IN_SECONDS", "600")

    class Con:
        def cursor(self):
            return Cur()

        def close(self):
            pass

    with pytest.raises(RuntimeError, match="600"), security.raised_warehouse_timeout(connect=lambda *a, **k: Con()):
        pass


def test_expected_matrix_has_both_roles_and_a_us_subset():
    exp = json.loads((RES / "expected-matrix.json").read_text())
    assert set(exp["cells"]) == {"AAP_ANALYST", "AAP_ANALYST_US"}
    geo = exp["inputs"]["geo_views"]
    assert any(v["rows_us"] < v["rows_total"] for v in geo.values())
    assert all(v == 0 for r in exp["cells"].values() for k, v in r.items() if k.endswith(":original_values_visible"))


def test_ci_gate_replays_from_the_recordings():
    code, lines = runs.ci_gate()
    assert code == 0, lines


@pytest.mark.parametrize("wh", [None, "", "COMPUTE_WH", "aap_wh"])
def test_connect_refuses_a_session_without_aap_wh(wh):
    # without AAP_WH the session falls back to the user's default warehouse of another workload
    with pytest.raises(ValueError, match="AAP_WH"):
        engine.connect("aap-admin", warehouse=wh)
