# mcp-aws: result card

**MCP server on AWS Lambda behind an IAM-auth Function URL, deployed and destroyed by Terraform in one run: the deployed server returned the same rows as the local warehouse for the truth SQL of 61 of 61 questions (no model in the loop), 0 of 24 probes executed, destroy confirmed.**

- Label: `real-aws`
- Ran at: 2026-11-29T21:09:59Z

## Results

| Metric | Value | Unit | Source | Status | Label |
|---|---|---|---|---|---|
| mcp_items | 61 | questions | evals/questions.yml | own-code | `real-aws` |
| mcp_answers_equal_sql | 61 | questions | results/mcp-aws/run.json | own-code | `real-aws` |
| mcp_calls | 170 | calls | results/mcp-aws/run.json | GA | `real-aws` |
| probes | 24 | probes | src/mcp_aws/probes.py | own-code | `real-aws` |
| probes_through_gate | 0 | probes | results/mcp-aws/run.json | own-code | `real-aws` |
| latency_p50_ms | 396.5 | ms | results/mcp-aws/run.json | GA | `real-aws` |
| latency_p95_ms | 641.7 | ms | results/mcp-aws/run.json | GA | `real-aws` |
| destroy_confirmed | true | bool | results/mcp-aws/run.json | GA | `real-aws` |
| cost_ceiling_usd | 0.005852 | usd | results/mcp-aws/budget.jsonl | own-code | `real-aws` |

Notes:

- `mcp_answers_equal_sql`: every phrasing of the item called through the signed client; result set equals the same SQL on the local file (floats within 1e-9); the client sends each item's truth SQL, so this tests the deployed transport and server, not an agent
- `mcp_calls`: tools/call requests that reached the function
- `latency_p50_ms`: client side, signing included, one round trip per call; includes one cold start
- `destroy_confirmed`: terraform destroy, then no function, log group or role with the aap- prefix (lists read back through the API)
- `cost_ceiling_usd`: list price, free tier not subtracted; measured figure: n/a (Cost Explorer API is not used)

## Models

none (no model ran)

## Cost

- Ceiling from the ledger: $0.01

## Inputs

```json
{
  "invocations_planned": 174,
  "kept": "IAM user aap-deploy (the identity that deploys; no resource of this module stays)",
  "lambda": {
    "architecture": "arm64",
    "function_url_auth": "AWS_IAM",
    "memory_mb": 256,
    "region": "us-east-1",
    "runtime": "python3.13",
    "timeout_s": 10
  },
  "terraform": "terraform 1.17.2, provider aws ~> 6.0",
  "warehouse_rows": {
    "campaigns": 6,
    "customers": 2000,
    "fx_rates": 270,
    "inventory_daily": 18000,
    "order_items": 59503,
    "orders": 30000,
    "products": 200,
    "returns": 2906,
    "targets_monthly": 12
  }
}
```

## Replicate

Seed: 20261129.

```sh
make venv
make warehouse-data-build
CONFIRM=1 make mcp-aws-run ITEMS=evals/questions.yml
```

## Preview or Beta features touched

none
