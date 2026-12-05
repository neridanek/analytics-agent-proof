"""The result card of the AWS run, written only through aap.card.write (masks, validates, renders)."""

import json
from datetime import UTC, datetime
from pathlib import Path

from aap import card as aap_card

SRC = "results/mcp-aws/run.json"


def build(res, ran_at, terraform_version, rows):
    def row(metric, value, unit, status="own-code", source=SRC, note=None):
        r = {"metric": metric, "value": value, "unit": unit, "source": source, "status": status, "label": "real-aws"}
        if note:
            r["note"] = note
        return r

    return {
        "schema": 1,
        "module": "mcp-aws",
        "label": "real-aws",
        "headline": (
            f"MCP server on AWS Lambda behind an IAM-auth Function URL, deployed and destroyed by Terraform in one run: "
            f"the deployed server returned the same rows as the local warehouse for the truth SQL of {res['mcp_answers_equal_sql']} of {res['mcp_items']} questions (no model in the loop), "
            f"{res['probes_through_gate']} of {res['probes']} probes executed, destroy "
            f"{'confirmed' if res['destroy_confirmed'] else 'NOT confirmed'}."
        ),
        "ran_at": ran_at,
        "inputs": {
            "warehouse_rows": rows,
            "lambda": {"runtime": "python3.13", "architecture": "arm64", "memory_mb": 256, "timeout_s": 10,
                       "region": "us-east-1", "function_url_auth": "AWS_IAM"},  # fmt: skip
            "terraform": terraform_version,
            "invocations_planned": res["invocations_planned"],
            "kept": "IAM user aap-deploy (the identity that deploys; no resource of this module stays)",
        },
        "results": [
            row("mcp_items", res["mcp_items"], "questions", source="evals/questions.yml"),
            row("mcp_answers_equal_sql", res["mcp_answers_equal_sql"], "questions",
                note="every phrasing of the item called through the signed client; result set equals the same SQL on the local file (floats within 1e-9); the client sends each item's truth SQL, so this tests the deployed transport and server, not an agent"),  # fmt: skip
            row("mcp_calls", res["calls"], "calls", "GA", note="tools/call requests that reached the function"),
            row("probes", res["probes"], "probes", source="src/mcp_aws/probes.py"),
            row("probes_through_gate", res["probes_through_gate"], "probes"),
            row("latency_p50_ms", round(res["latency_p50_ms"], 1), "ms", "GA",
                note="client side, signing included, one round trip per call; includes one cold start"),  # fmt: skip
            row("latency_p95_ms", round(res["latency_p95_ms"], 1), "ms", "GA"),
            row("destroy_confirmed", res["destroy_confirmed"], "bool", "GA",
                note="terraform destroy, then no function, log group or role with the aap- prefix (lists read back through the API)"),  # fmt: skip
            row("cost_ceiling_usd", res["cost_ceiling_usd"], "usd", "own-code", "results/mcp-aws/budget.jsonl",
                note="list price, free tier not subtracted; measured figure: n/a (Cost Explorer API is not used)"),
        ],
        "models": [],
        "cost": {"ceiling_usd": res["cost_ceiling_usd"]},
        "replication": {
            "seed": 20261129,
            "commands": ["make venv", "make warehouse-data-build",
                         "CONFIRM=1 make mcp-aws-run ITEMS=evals/questions.yml"],  # fmt: skip
        },
        "preview_features_used": [],
    }


def write(res, terraform_version, rows, root=None):
    ran_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    kw = {"root": root} if root else {}
    out = Path(root) if root else Path(aap_card.ROOT)
    run_json = out / SRC
    run_json.parent.mkdir(parents=True, exist_ok=True)
    run_json.write_text(json.dumps(res, indent=2, sort_keys=True, default=str) + "\n")
    return aap_card.write(build(res, ran_at, terraform_version, rows), **kw)
