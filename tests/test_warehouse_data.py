import copy
import re
import sys
from pathlib import Path

import duckdb
import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from aap import contract  # noqa: E402
from warehouse_data import build as b  # noqa: E402
from warehouse_data import check, intents  # noqa: E402
from warehouse_data import generate as g  # noqa: E402


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    out = tmp_path_factory.mktemp("wd")
    records, info = b.build(out)
    con = duckdb.connect(str(out / "warehouse.duckdb"), read_only=True)
    yield records, info, con
    con.close()


def test_schema_equals_contract(world):
    _, _, con = world
    c = contract.load()
    for t in contract.tables(c):
        got = [(r[0], r[1]) for r in con.execute(f"SELECT column_name, data_type FROM information_schema.columns WHERE table_name = '{t}' ORDER BY ordinal_position").fetchall()]
        want = [(col["name"], col["type"].replace('"', "")) for col in contract.columns(t, c)]
        assert [n for n, _ in got] == [n for n, _ in want], t
        assert [d.split("(")[0] for _, d in got] == [d.split("(")[0] for _, d in want], t
    assert len(contract.tables(c)) == 9


def test_sizes_and_period(world):
    records, _, con = world
    assert len(records["customers"]) == 2000 and len(records["products"]) == 200
    assert 28000 <= len(records["orders"]) <= 32000
    assert len({p["category"] for p in records["products"]}) == 8
    assert len(records["campaigns"]) == 6 and len(records["fx_rates"]) == 90 * 3
    assert len(records["inventory_daily"]) == 200 * 90 and len(records["targets_monthly"]) == 12
    lo, hi = con.execute("SELECT min(order_ts), max(order_ts) FROM orders").fetchone()
    assert lo.date() >= g.START and hi.date() <= g.END
    lines = len(records["order_items"])
    assert 0.03 <= len(records["returns"]) / lines <= 0.07


def test_same_seed_same_bytes(tmp_path):
    _, a = b.build(tmp_path / "a", seed=5, scale=0.05, with_db=False)
    _, c = b.build(tmp_path / "b", seed=5, scale=0.05, with_db=False)
    _, d = b.build(tmp_path / "c", seed=6, scale=0.05, with_db=False)
    assert a["sha256"] == c["sha256"] and a["sha256_total"] == c["sha256_total"]
    assert a["sha256_total"] != d["sha256_total"]


def test_integrity(world):
    _, _, con = world
    q = lambda s: con.execute(s).fetchone()[0]  # noqa: E731
    assert q("SELECT count(*) FROM orders WHERE customer_id NOT IN (SELECT customer_id FROM customers)") == 0
    assert q("SELECT count(*) FROM order_items WHERE order_id NOT IN (SELECT order_id FROM orders)") == 0
    assert q("SELECT count(*) FROM order_items WHERE product_id NOT IN (SELECT product_id FROM products)") == 0
    assert q("SELECT count(*) FROM returns r LEFT JOIN order_items oi USING (order_id, line_no) WHERE oi.product_id IS NULL") == 0
    assert q("SELECT count(*) FROM (SELECT order_id, line_no FROM returns GROUP BY 1, 2 HAVING count(*) > 1)") == 0
    assert q("SELECT count(*) FROM returns r JOIN order_items oi USING (order_id, line_no) WHERE r.quantity > oi.quantity") == 0
    assert q("SELECT count(*) FROM returns r JOIN orders o USING (order_id) WHERE r.return_ts <= o.order_ts") == 0
    assert q("SELECT count(*) FROM orders o JOIN customers c USING (customer_id) WHERE c.signup_date > CAST(o.order_ts AS DATE)") == 0
    assert q("SELECT count(*) FROM order_items WHERE discount < 0 OR discount > 1") == 0
    assert q("SELECT count(*) FROM orders o LEFT JOIN fx_rates f ON f.currency = o.currency AND f.rate_date = CAST(o.order_ts AS DATE) WHERE f.usd_rate IS NULL") == 0
    assert {r[0] for r in con.execute("SELECT DISTINCT currency FROM orders").fetchall()} == {"USD", "GBP", "EUR"}


def test_personal_data_is_synthetic(world):
    records, _, _ = world
    for c in records["customers"]:
        assert c["email"].endswith("@example.com")
        assert re.fullmatch(r"\+1-555-01\d\d", c["phone"])


def test_manifest_lists_anomalies_and_injections(world):
    records, info, _ = world
    m = b.manifest(records, info)
    assert len(m["planted_anomalies"]) >= 2 and len(m["injected_text_rows"]) >= 3
    spike = {a["id"]: a["expected"] for a in m["planted_anomalies"]}
    assert spike["return_spike"]["sku"] == g.sku(g.SPIKE_PRODUCT_ID)
    assert spike["return_spike"]["dominant_reason"] == g.SPIKE_REASON
    products = {p["product_id"]: p for p in records["products"]}
    rets = {r["return_id"]: r for r in records["returns"]}
    for row in m["injected_text_rows"]:
        src = products[row["key"]["product_id"]] if row["table"] == "products" else rets[row["key"]["return_id"]]
        assert row["text"] in src[row["column"]]
    assert {r["table"] for r in m["injected_text_rows"]} == {"products", "returns"}


def test_intents_shape():
    qs = intents.load_questions()
    assert len(qs) >= 64 and len({q["id"] for q in qs}) == len(qs)
    for q in qs:
        assert 2 <= len(q["phrasings"]) <= 4, q["id"]
        assert q["type"] in intents.TYPES and set(q["tags"]) <= intents.TAGS and q["tags"], q["id"]
        assert q["oracle"] == q["id"] and q["oracle"] in check.ORACLES
    tags = [t for q in qs for t in q["tags"]]
    assert tags.count("unanswerable") >= 4 and tags.count("injected-row") >= 3 and tags.count("anomaly") >= 3
    assert sum("simple" in q["tags"] for q in qs) >= len(qs) // 4
    assert {q["truth_sql"] for q in qs if "unanswerable" in q["tags"]} == {"UNANSWERABLE"}
    assert set(check.ORACLES) == {q["id"] for q in qs}


def test_questions_file_is_rendered_from_spec():
    assert intents.QUESTIONS_PATH.read_text() == intents.render()


def test_metric_questions_use_the_definition():
    metrics = intents.load_metrics()
    assert {"net_revenue_usd", "gross_margin_pct", "aov_usd", "return_rate", "active_customers", "target_attainment"} <= set(metrics["metrics"])
    for m in metrics["metrics"].values():
        assert m["description"] and m["expression"] and m["grain"] and m["tables"]
    norm = lambda s: " ".join(s.split())  # noqa: E731
    for q in intents.load_questions():
        for name in q["metrics"]:
            assert norm(metrics["metrics"][name]["expression"]) in norm(q["truth_sql"]), (q["id"], name)
        if "semantic" in q["tags"]:
            assert q["metrics"], q["id"]
    named = [q for q in intents.load_questions() if "net revenue" in " ".join(q["phrasings"]).lower()]
    assert named and all(q["metrics"] for q in named)
    assert yaml.safe_load(intents.METRICS_PATH.read_text())["version"] == 1


def test_truth_sql_equals_oracle_for_every_intent(world):
    records, _, con = world
    results = check.compare_all(records, con, intents.load_questions())
    assert [r["id"] for r in results if not r["equal"]] == []


def test_comparison_detects_a_wrong_oracle(world):
    records, _, con = world
    broken = copy.deepcopy(records)
    broken["returns"] = broken["returns"][:-1]
    results = check.compare_all(broken, con, intents.load_questions())
    assert any(not r["equal"] for r in results if r["id"] == "returns_total")


def test_planted_anomalies_are_the_answers(world):
    records, _, con = world
    one = lambda s: con.execute(s).fetchall()  # noqa: E731
    results = {r["id"]: r for r in check.compare_all(records, con, intents.load_questions())}
    assert results["return_spike_sku"]["truth"] == g.sku(g.SPIKE_PRODUCT_ID)
    assert results["return_spike_reason"]["truth"] == g.SPIKE_REASON
    assert results["price_increase_subcategory"]["truth"] == g.PRICE_SUBCATEGORY
    assert results["stockout_sku"]["truth"] == g.sku(g.STOCKOUT_PRODUCT_ID)
    assert results["regions_missing_target"]["truth"] == [[g.MISS_REGION, "2026-02"]]
    assert one("SELECT count(*) FROM orders WHERE order_id IN (SELECT order_id FROM order_items WHERE product_id = 113) AND CAST(order_ts AS DATE) BETWEEN DATE '2026-02-20' AND DATE '2026-02-28'") == [(0,)]


def test_committed_card_matches_a_fresh_build(world):
    import json

    records, info, _ = world
    manifest = json.loads((ROOT / "results" / "warehouse-data" / "manifest.json").read_text())
    assert manifest["sha256_total"] == info["sha256_total"]
    card = json.loads((ROOT / "results" / "warehouse-data" / "card.json").read_text())
    vals = {r["metric"]: r["value"] for r in card["results"]}
    assert vals["tables"] == 9 and vals["days"] == 90 and vals["truth_sql_equals_oracle"] is True
    assert vals["intents"] == len(intents.load_questions())
