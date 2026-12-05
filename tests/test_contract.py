import duckdb
import pytest

from aap import contract

EXPECTED = {
    "customers": ["customer_id", "name", "email", "phone", "country", "region", "segment", "signup_date"],
    "products": ["product_id", "sku", "name", "category", "subcategory", "unit_price", "unit_cost", "description"],
    "orders": ["order_id", "customer_id", "order_ts", "channel", "currency", "status"],
    "order_items": ["order_id", "line_no", "product_id", "quantity", "unit_price", "discount"],
    "returns": ["return_id", "order_id", "line_no", "return_ts", "quantity", "reason", "refund_amount"],
    "fx_rates": ["rate_date", "currency", "usd_rate"],
    "campaigns": ["campaign_id", "channel", "start_date", "end_date", "spend_usd"],
    "inventory_daily": ["snapshot_date", "product_id", "on_hand"],
    "targets_monthly": ["month", "region", "revenue_target_usd"],
}


def test_nine_tables_with_the_agreed_columns():
    c = contract.load()
    assert {t: [x["name"] for x in contract.columns(t, c)] for t in contract.tables(c)} == EXPECTED


def test_tags():
    assert sorted(contract.tagged("pii")) == [("customers", "email"), ("customers", "name"), ("customers", "phone")]
    assert sorted(contract.tagged("free_text")) == [("products", "description"), ("returns", "reason")]


def test_empty_database_builds_from_the_contract():
    con = duckdb.connect(":memory:")
    contract.create_empty(con)
    names = {r[0] for r in con.execute("select table_name from information_schema.tables").fetchall()}
    assert names == set(EXPECTED)


def test_check_rejects_bad_contract(tmp_path):
    bad = tmp_path / "bad.yml"
    bad.write_text("tables: {}\n")
    with pytest.raises(contract.ContractError):
        contract.load(bad)
    assert contract.check({"tables": {}})
    assert contract.check({"tables": {"t": {"columns": [{"name": "a", "type": "INTEGER", "tags": ["x"]}]}}})
