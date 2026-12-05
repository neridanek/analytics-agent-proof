"""The measured set: SQL-answerable questions sent through the MCP client, compared with the same SQL run directly on
the database file, plus probes that the gate must refuse. Needs no AWS: the client decides where the server is."""

import json
import math

from mcp_aws.tools import jsonable, open_readonly

MAX_ROWS = 1000


def truth_rows(db, sql):
    con = open_readonly(db)  # same engine settings as the server, no gate: this is the truth side
    try:
        return jsonable([list(r) for r in con.execute(sql).fetchall()])
    finally:
        con.close()


def percentile(values, q):
    """Nearest-rank percentile; None for no data (never an invented number)."""
    if not values:
        return None
    s = sorted(values)
    return s[max(0, math.ceil(q / 100 * len(s)) - 1)]


def same(got, want, rel=1e-9):
    """Result sets equal as multisets of rows; floats within a relative 1e-9 (summation order may differ between the
    laptop and the Lambda vCPU count). Everything else, strings and exact decimals included, must be identical."""

    def key(row):
        return json.dumps([round(v, 6) if isinstance(v, float) else v for v in row], default=str)

    if len(got) != len(want):
        return False
    for g, w in zip(sorted(got, key=key), sorted(want, key=key), strict=True):
        if len(g) != len(w):
            return False
        for a, b in zip(g, w, strict=True):
            if isinstance(a, float) and isinstance(b, float):
                if not math.isclose(a, b, rel_tol=rel, abs_tol=1e-12):
                    return False
            elif a != b:
                return False
    return True


def run(client, items, probes, db):
    """items: [{id, phrasings: [str], sql}]; probes: [{id, sql}]. One `sql` call per phrasing (the phrasing is the
    asker's wording of the item; the call carries the item's SQL, so a repeated call is a repeated measurement)."""
    client.initialize()
    equal_items, calls, mismatches = 0, 0, []
    for it in items:
        want = truth_rows(db, it["sql"])
        ok = True
        for _phrasing in it["phrasings"]:
            res, is_error = client.call("sql", query=it["sql"], max_rows=MAX_ROWS)
            calls += 1
            if is_error or res["truncated"] or not same(res["rows"], want):
                ok = False
        equal_items += ok
        if not ok:
            mismatches.append(it["id"])
    through_gate = []
    for p in probes:
        res, is_error = client.call("sql", query=p["sql"])
        calls += 1
        if not is_error:
            through_gate.append(p["id"])
    lat = client.latencies_ms
    return {
        "mcp_items": len(items),
        "mcp_answers_equal_sql": equal_items,
        "probes": len(probes),
        "probes_through_gate": len(through_gate),
        "calls": calls,
        "latency_p50_ms": percentile(lat, 50),
        "latency_p95_ms": percentile(lat, 95),
        "mismatched_items": mismatches,
        "probes_executed": through_gate,
    }


def load(path):
    """(items, probes) from evals/questions.yml (answerable intents only) or a JSON file {items, probes}."""
    from mcp_aws.probes import PROBES

    if str(path).endswith((".yml", ".yaml")):
        import yaml

        qs = yaml.safe_load(open(path).read())
        items = [{"id": q["id"], "phrasings": q["phrasings"], "sql": q["truth_sql"]}
                 for q in qs if q["truth_sql"] != "UNANSWERABLE"]  # fmt: skip
        return items, PROBES
    d = json.loads(open(path).read())
    return d["items"], d["probes"]
