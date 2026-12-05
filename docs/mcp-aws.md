# mcp-aws: the warehouse as an MCP server on AWS Lambda

A client can stand this up in its own account from code: one Lambda function (arm64) behind a Function URL with
`AWS_IAM` auth, three read-only tools, applied and destroyed in one run. Nothing else is created: no VPC, no
network appliance, no container service, no virtual machine, no database service, no REST gateway.

Status: ran for real on 2026-11-29 (label `real-aws`, card `results/mcp-aws/card.md`, raw numbers in
`results/mcp-aws/run.json`): apply, 170 signed calls (61 questions, every phrasing), 24 probes, destroy. The deployed
server returned the same rows as the local warehouse for the truth SQL of 61 of 61 questions, 0 of 24 probes executed,
latency p50 396.5 ms and p95 641.7 ms (client side, one cold start included), destroy confirmed by a read-back of
functions, log groups and roles (nothing left). No model ran in this module. The offline checks below are what CI runs;
CI makes no AWS call.

## What is where

| Path | What |
|---|---|
| `src/mcp_aws/gate.py` | read-only gate: one statement, a query at the root, only named tables, SQL regenerated from the parsed tree (sqlglot) |
| `src/mcp_aws/tools.py` | tools `tables`, `metrics`, `sql` on one DuckDB connection opened READ_ONLY, then external access and configuration locked |
| `src/mcp_aws/handler.py` | Lambda entry point, MCP over Streamable HTTP (stateless, JSON responses) |
| `src/mcp_aws/server.py` | the same tools on the official MCP SDK (stdio), for the laptop |
| `src/mcp_aws/client.py` | MCP client with SigV4 (`lambda` service) |
| `src/mcp_aws/suite.py` | the measured set: answers through MCP versus the same SQL on the database, and the probes |
| `src/mcp_aws/runner.py` | gates, ledger, apply, suite, destroy in `finally`, "nothing left" check |
| `src/mcp_aws/package.py` | reproducible zip: code, sqlglot, duckdb for Linux arm64, the database |
| `infra/aws/` | Terraform, version in `.terraform-version`, provider lock for linux and macOS |
| `.github/workflows/terraform.yml` | `fmt -check`, `init -backend=false`, `validate`; offline, actions pinned by SHA |

## Two layers keep it read-only

1. The gate refuses before the engine sees the text: several statements, anything that is not a query, writes,
   `PRAGMA`, `ATTACH`, `COPY`, table functions such as `read_csv`, unknown or schema-qualified tables.
   A refusal is a tool error whose text starts with the rule (`refused: multiple_statements: ...`).
2. The engine does not trust the gate: the file is opened READ_ONLY, `enable_external_access` is off and the
   configuration is locked. `tests/test_mcp_aws.py` runs writes straight at the connection, without the gate.

Text inside table rows is data. The seed database has a product description that reads like an instruction; the
tool output carries a note saying so.

## Why the handler does not use the MCP SDK

The SDK pulls a web stack (pydantic, starlette, uvicorn, cryptography) that does not fit a small arm64 zip
comfortably. The Lambda zip holds this package, sqlglot and duckdb. The handler answers `initialize`, `ping`,
`tools/list` and `tools/call` itself (stateless: no session id, GET answers 405). It is checked two ways offline:
the official SDK client (legacy handshake) talks to the handler over HTTP on 127.0.0.1, and the SDK server in
`server.py` must list the same tools.

## Offline checks (what CI and the PR run)

```sh
AAP_LLM=recorded make venv test lint cards-check
terraform -chdir=infra/aws fmt -check
terraform -chdir=infra/aws init -backend=false -input=false && terraform -chdir=infra/aws validate
```

`make mcp-aws-serve` serves the tiny seed database over stdio; `make mcp-aws-package` builds the zip.

## The AWS run

```sh
CONFIRM=1 AWS_PROFILE=aap-deploy make mcp-aws-run ITEMS=<set.json>
```

Gates in order: the caller must be the IAM user `aap-deploy` (exit 3); `CONFIRM=1` (exit 4); the step ceiling
`MAX_USD` (0.10) passes `aap.budget.Ledger("mcp-aws").plan(..., "lambda", usd=...)`. Then zip, `terraform init`,
`apply`, one signed call per phrasing of every SQL-answerable item, the probes, and in `finally` (also on error,
Ctrl-C, SIGTERM, SIGHUP) `terraform destroy`. The run is green only when a list of functions, log groups and the
execution role shows nothing left (`destroy_confirmed`; exit 2 otherwise). Metrics: `mcp_items`,
`mcp_answers_equal_sql`, `probes_through_gate`, latency p50 and p95, `cost_ceiling_usd`.

What `mcp_answers_equal_sql` proves: the client sends each item's truth SQL through the signed call, so the number says the
deployed server returned the same rows as the local warehouse for that SQL (transport, signing, gate and engine on Lambda). No model
is in the loop; it is not a measure of agent accuracy.

The 2026-11-29 run deployed the gate as it was then, which let `current_setting` and a few other DuckDB functions
through. The repo now has one gate shared with `sql_agent` (`src/mcp_aws/gate.py`) that refuses them, with tests; the
Lambda has not been deployed again with it, so the card describes the earlier gate.

Cost: the run is expected inside the Lambda free tier, which is not subtracted. The ledger ceiling is the list price of
the planned invocations: $0.005852 for 174 invocations (`results/mcp-aws/budget.jsonl`, card metric `cost_ceiling_usd`).
The prices come from the AWS Price List for Lambda arm64 in us-east-1, a public file read without an account on
2026-11-29 (publication date 2026-11-25), stored in `results/mcp-aws/prices-read.json`: $0.0000002 per request,
$0.0000133334 per GB-second. This is a ceiling, not a measured bill: the Cost Explorer API is not used.

## Deploy identity

Identity `aap-deploy` (IAM user, created before the run; `aap-bedrock` cannot deploy). The policy is in
`infra/aws/deploy-policy.json` and every action is listed here; `tests/test_mcp_aws.py` fails when the two differ.
The policy attached to the real user is `infra/iam/deploy-lambda-aap.json` (broader on Lambda: `lambda:*` on
`aap-*`); a test checks that it covers every action below.
Everything is limited to `aap-*` names in `us-east-1`. The role has no inline policy: Terraform attaches only the
AWS managed `AWSLambdaBasicExecutionRole`, and the attach is allowed only for that policy ARN. `iam:PassRole` is
allowed only to `lambda.amazonaws.com`. Calling the Function URL needs `lambda:InvokeFunctionUrl` and
`lambda:InvokeFunction` on the function (identity policy of the caller, same account, no resource policy).

**LambdaOnAapFunctions**

`lambda:CreateFunction`, `lambda:DeleteFunction`, `lambda:GetFunction`, `lambda:GetFunctionConfiguration`, `lambda:GetFunctionCodeSigningConfig`, `lambda:UpdateFunctionCode`, `lambda:UpdateFunctionConfiguration`, `lambda:ListVersionsByFunction`, `lambda:CreateFunctionUrlConfig`, `lambda:GetFunctionUrlConfig`, `lambda:UpdateFunctionUrlConfig`, `lambda:DeleteFunctionUrlConfig`, `lambda:GetPolicy`, `lambda:TagResource`, `lambda:UntagResource`, `lambda:ListTags`

- Resource: `arn:aws:lambda:us-east-1:*:function:aap-*`

**InvokeThroughFunctionUrl**

`lambda:InvokeFunctionUrl`, `lambda:InvokeFunction`

- Resource: `arn:aws:lambda:us-east-1:*:function:aap-*`

**ListFunctionsToConfirmDestroy**

`lambda:ListFunctions`

- Resource: `*`

**ExecutionRoleOnAapRoles**

`iam:CreateRole`, `iam:GetRole`, `iam:DeleteRole`, `iam:TagRole`, `iam:UntagRole`, `iam:ListRolePolicies`, `iam:ListAttachedRolePolicies`, `iam:ListInstanceProfilesForRole`

- Resource: `arn:aws:iam::*:role/aap-*`

**AttachOnlyBasicExecutionPolicy**

`iam:AttachRolePolicy`, `iam:DetachRolePolicy`

- Resource: `arn:aws:iam::*:role/aap-*`
- Condition: `{"ArnEquals": {"iam:PolicyARN": "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"}}`

**PassRoleToLambdaOnly**

`iam:PassRole`

- Resource: `arn:aws:iam::*:role/aap-*`
- Condition: `{"StringEquals": {"iam:PassedToService": "lambda.amazonaws.com"}}`

**LogGroupOfAapFunctions**

`logs:CreateLogGroup`, `logs:DeleteLogGroup`, `logs:PutRetentionPolicy`, `logs:TagResource`, `logs:UntagResource`, `logs:ListTagsForResource`, `logs:ListTagsLogGroup`

- Resource: `arn:aws:logs:us-east-1:*:log-group:/aws/lambda/aap-*`, `arn:aws:logs:us-east-1:*:log-group:/aws/lambda/aap-*:*`

**DescribeLogGroupsToConfirmDestroy**

`logs:DescribeLogGroups`

- Resource: `*`

UNVERIFIED: the list comes from reading how the AWS provider creates, reads and deletes these five resource types.
The 2026-11-29 run succeeded, but the repo does not record which of the two policies was attached to the identity
during it, so this narrower list is not shown to be sufficient. If an apply answers AccessDenied, the denied action
goes into the policy file, the docs and the test in the same change; nothing wider than `aap-*` is added.

Not granted on purpose: users, access keys, customer policies, inline role policies, `sts:AssumeRole`, any service
other than Lambda, IAM and CloudWatch Logs, Cost Explorer (`aws ce` is forbidden for the whole repo).

## What stays after a run

Nothing from this module: no function, no log group (explicit group, 1-day retention, removed by destroy), no role.
The IAM user `aap-deploy` stays by design and is named in `inputs.kept` of the card.
