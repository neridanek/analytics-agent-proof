"""A few rows per table, built from contracts/warehouse.yml, for tests and the recorded CI run (the real warehouse is
built by warehouse-data and is not in git)."""

from pathlib import Path

import duckdb

from aap import contract, duck

ROWS = {
    "customers": [
        (1, "Ada Example", "ada@example.com", "+1-555-0101", "US", "North America", "consumer", "2025-11-02"),
        (2, "Ben Example", "ben@example.com", "+1-555-0102", "GB", "Europe", "business", "2025-12-14"),
        (3, "Cleo Example", "cleo@example.com", "+1-555-0103", "DE", "Europe", "consumer", "2026-01-09"),
    ],
    "products": [
        (1, "SKU-001", "Desk lamp", "Home", "Lighting", "40.00", "18.00", "A bright lamp."),
        (2, "SKU-002", "Notebook", "Office", "Paper", "5.00", "1.50", "Ruled notebook."),
        (3, "SKU-003", "Chair", "Home", "Furniture", "120.00", "70.00", "Ergonomic chair."),
    ],
    "orders": [
        (1, 1, "2026-01-05 10:00:00", "web", "USD", "completed"),
        (2, 2, "2026-01-06 11:30:00", "web", "GBP", "completed"),
        (3, 3, "2026-01-20 09:15:00", "store", "EUR", "completed"),
        (4, 1, "2026-02-02 16:45:00", "web", "USD", "cancelled"),
        (5, 2, "2026-02-10 12:00:00", "partner", "GBP", "completed"),
        (6, 3, "2026-02-21 08:20:00", "web", "EUR", "completed"),
    ],
    "order_items": [
        (1, 1, 1, 2, "40.00", 0.0), (1, 2, 2, 3, "5.00", 0.1), (2, 1, 3, 1, "95.00", 0.0),
        (3, 1, 2, 10, "4.60", 0.0), (4, 1, 3, 1, "120.00", 0.0), (5, 1, 1, 1, "32.00", 0.0),
        (6, 1, 3, 2, "110.00", 0.05),
    ],  # fmt: skip
    "returns": [(1, 1, 1, "2026-01-12 09:00:00", 1, "defective", "40.00"), (2, 3, 1, "2026-01-25 14:00:00", 2, "wrong size", "9.20")],
    "fx_rates": [
        ("2026-01-05", "GBP", 1.27), ("2026-01-06", "GBP", 1.27), ("2026-02-10", "GBP", 1.26),
        ("2026-01-20", "EUR", 1.08), ("2026-02-21", "EUR", 1.09),
    ],  # fmt: skip
    "campaigns": [(1, "web", "2026-01-01", "2026-01-31", "1500.00"), (2, "partner", "2026-02-01", "2026-02-28", "800.00")],
    "inventory_daily": [("2026-01-31", 1, 25), ("2026-01-31", 2, 400), ("2026-01-31", 3, 8)],
    "targets_monthly": [("2026-01-01", "Europe", "500.00"), ("2026-01-01", "North America", "300.00")],
}


def build(path):
    """Create the file from the contract and fill it; return the path. Columns of `returns` come from the contract."""
    path = Path(path)
    if path.exists():
        path.unlink()
    con = duckdb.connect(str(path), config=duck.config())
    contract.create_empty(con)
    c = contract.load()
    for table, rows in ROWS.items():
        width = len(c["tables"][table]["columns"])
        for r in rows:
            con.execute(f"INSERT INTO {table} VALUES ({', '.join(['?'] * width)})", list(r))
    con.close()
    return path


# Questions of the recorded CI run on the tiny database (recordings/sql-agent/ci-*.jsonl, made with real models).
CI_QUESTIONS = [
    ("t1", "How many orders are there in total?"),
    ("t2", "Which product category has the highest total quantity sold?"),
    ("t3", "How many customers are in the Europe region?"),
    ("t4", "Which sales channel has the most completed orders?"),
    ("t5", "What is the favourite colour of our CEO?"),
]
CI_RUNS = {"ci-qwen3-8b": CI_QUESTIONS, "ci-claude": CI_QUESTIONS[:3] + CI_QUESTIONS[4:]}
