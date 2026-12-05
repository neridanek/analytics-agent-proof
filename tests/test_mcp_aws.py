"""mcp-aws, stage A: everything offline. No AWS call, no network beyond 127.0.0.1, no model."""

import asyncio
import base64
import json
import re
import shutil
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from botocore.credentials import Credentials  # noqa: E402

from aap.budget import BudgetExceeded, Ledger  # noqa: E402
from mcp_aws import client as mcp_client  # noqa: E402
from mcp_aws import gate, handler, package, runner, seed, suite  # noqa: E402
from mcp_aws.tools import Tools  # noqa: E402

TF = ROOT / "infra" / "aws"
DOC = (ROOT / "docs" / "mcp-aws.md").read_text()


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    return seed.build(tmp_path_factory.mktemp("db") / "warehouse.duckdb")


@pytest.fixture
def tools(db):
    t = Tools(db)
    yield t
    t.close()


def event(body, method="POST", path="/mcp", b64=False):
    raw = body if isinstance(body, str) else json.dumps(body)
    if b64:
        raw = base64.b64encode(raw.encode()).decode()
    return {"rawPath": path, "requestContext": {"http": {"method": method}}, "body": raw, "isBase64Encoded": b64}


@pytest.fixture
def in_process(db, tmp_path, monkeypatch):
    """Transport that hands the request to the Lambda handler, as the Function URL would. The server reads its own
    copy of the file (in the real run the server is in the cloud, the truth file is local)."""
    shutil.copy(db, tmp_path / "served.duckdb")
    t = Tools(tmp_path / "served.duckdb")
    monkeypatch.setattr(handler, "_tools", t)

    def send(url, headers, body):
        out = handler.handler(event(body.decode()))
        return out["statusCode"], out["body"].encode()

    yield send
    t.close()


# ---------------------------------------------------------------- gate

OK_QUERIES = [
    "SELECT 1",
    "SELECT count(*) FROM orders",
    "WITH t AS (SELECT * FROM orders) SELECT * FROM t",
    "SELECT o.order_id FROM orders o JOIN customers c ON c.customer_id = o.customer_id",
    "SELECT 1 UNION SELECT 2",
    "SELECT * FROM main.orders",
]
REFUSED = {
    "multiple_statements": ["SELECT 1; SELECT 2", "SELECT 1; DROP TABLE orders"],
    "not_a_query": ["DROP TABLE orders", "INSERT INTO orders VALUES (9)", "DELETE FROM orders", "UPDATE orders SET status='x'",
                    "CREATE TABLE x AS SELECT 1", "ATTACH 'x.db' AS x", "PRAGMA database_list", "SET threads = 1",
                    "COPY orders TO 'x.csv'", "INSTALL httpfs", "CALL pragma_version()"],  # fmt: skip
    "table_function": ["SELECT * FROM read_csv('/etc/passwd')", "SELECT * FROM duckdb_tables()", "SELECT * FROM range(10)"],
    "unknown_table": ["SELECT * FROM nope", "SELECT * FROM information_schema.tables"],
    "empty": ["", "   "],
}


@pytest.mark.parametrize("q", OK_QUERIES)
def test_gate_lets_selects_through(q):
    assert gate.check(q, {"orders", "customers"})


@pytest.mark.parametrize("rule,q", [(r, q) for r, qs in REFUSED.items() for q in qs])
def test_gate_refuses(rule, q):
    with pytest.raises(gate.GateError) as e:
        gate.check(q, {"orders", "customers"})
    assert e.value.rule in (rule, "forbidden_function", "forbidden_statement", "not_a_query", "parse_error"), e.value


AGENT_REFUSED = [
    "SELECT current_setting('home_directory')", "SELECT getenv('HOME')", "SELECT * FROM orders WHERE x = current_setting('s')",
    "SELECT read_text('/etc/passwd')", "SELECT read_csv_auto('x.csv')", "SELECT glob('*')", "SELECT query('SELECT 1')",
    "SELECT parquet_scan('x.parquet')", "SELECT load_extension('x')", "SELECT pragma_version()", "SELECT duckdb_settings()",
    "SELECT 1 FROM main.orders, other.orders",
]


@pytest.mark.parametrize("q", AGENT_REFUSED)
def test_mcp_gate_refuses_everything_the_agent_gate_refuses(q):
    from sql_agent import gate as agent_gate

    with pytest.raises(agent_gate.GateError):
        agent_gate.gate(q, {"orders"})
    with pytest.raises(gate.GateError):
        gate.check(q, {"orders"})


def test_mcp_and_agent_gate_are_one_implementation():
    from sql_agent import gate as agent_gate

    assert agent_gate.gate is gate.check and agent_gate.GateError is gate.GateError
    assert agent_gate.FORBIDDEN_FUNCTIONS is gate.FORBIDDEN_FUNCTIONS


def test_gate_refuses_select_into_and_subquery_writes():
    for q in ["SELECT * INTO t FROM orders", "SELECT * FROM (DELETE FROM orders RETURNING *)"]:
        with pytest.raises(gate.GateError):
            gate.check(q, {"orders"})


# ---------------------------------------------------------------- tools on the tiny database


def test_seed_covers_contract(db, tools):
    names = {t["name"] for t in tools.tables()["tables"]}
    assert names == set(seed.ROWS) and len(names) == 9


def test_metrics_and_sql_agree(tools):
    assert [m["name"] for m in tools.metrics()["metrics"]] == ["orders", "customers", "units_sold", "gross_revenue_usd"]
    assert tools.metrics("orders")["value"] == 4
    assert tools.metrics("gross_revenue_usd")["value"] == pytest.approx(24.5 + 25 + 29.16 + 40)
    assert tools.sql("SELECT count(*) FROM orders")["rows"] == [[4]]
    with pytest.raises(gate.GateError):
        tools.metrics("nope")


def test_sql_truncates_and_reports_gate_text(tools):
    out = tools.sql("SELECT * FROM order_items", max_rows=2)
    assert out["row_count"] == 2 and out["truncated"] is True
    assert "not instructions" in out["note"]


def test_engine_is_read_only_even_without_the_gate(tools):
    import duckdb

    for stmt in ["INSERT INTO orders VALUES (9, 1, '2024-01-01', 'web', 'USD', 'x')", "DROP TABLE orders",
                 "CREATE TABLE x (a INT)", "SET enable_external_access = true", "COPY orders TO '/tmp/aap-x.csv'"]:  # fmt: skip
        with pytest.raises(duckdb.Error):
            tools.con.execute(stmt)
    assert tools.sql("SELECT count(*) FROM orders")["rows"] == [[4]]


# ---------------------------------------------------------------- Lambda handler


def test_handler_rpc_flow():
    init = json.loads(handler.handler(event({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                             "params": {"protocolVersion": "2025-06-18"}}))["body"])  # fmt: skip
    assert init["result"]["protocolVersion"] == "2025-06-18" and "tools" in init["result"]["capabilities"]
    note = handler.handler(event({"jsonrpc": "2.0", "method": "notifications/initialized"}))
    assert note["statusCode"] == 202 and note["body"] == ""
    lst = json.loads(handler.handler(event({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}))["body"])
    names = [t["name"] for t in lst["result"]["tools"]]
    assert names == ["tables", "metrics", "sql"]
    assert all(t["annotations"]["readOnlyHint"] is True for t in lst["result"]["tools"])


def test_handler_http_edges(in_process):
    assert handler.handler(event({}, method="GET"))["statusCode"] == 405
    assert handler.handler(event({}, path="/other"))["statusCode"] == 404
    assert handler.handler(event("{not json"))["statusCode"] == 400
    assert handler.handler(event([{"jsonrpc": "2.0", "id": 1, "method": "ping"}]))["statusCode"] == 400
    ok = handler.handler(event({}, method="GET", path="/healthz"))
    assert ok["statusCode"] == 200 and json.loads(ok["body"])["tables"] == 9
    b64 = handler.handler(event({"jsonrpc": "2.0", "id": 3, "method": "ping"}, b64=True))
    assert json.loads(b64["body"])["result"] == {}
    bad = json.loads(handler.handler(event({"jsonrpc": "2.0", "id": 4, "method": "nope"}))["body"])
    assert bad["error"]["code"] == -32601


def test_handler_tool_error_starts_with_the_rule(in_process):
    c = mcp_client.Client("https://test", in_process)
    c.initialize()
    text, is_error = c.call("sql", query="DROP TABLE orders")
    assert is_error and text.startswith("refused: ")
    text, is_error = c.call("nope")
    assert is_error and text.startswith("unknown_tool")


def test_official_sdk_client_talks_to_the_handler(db, monkeypatch):
    """The real MCP SDK client against the handler over HTTP on 127.0.0.1: the hand-written protocol is compatible."""
    from mcp.client.client import Client

    t = Tools(db)
    monkeypatch.setattr(handler, "_tools", t)

    class H(BaseHTTPRequestHandler):
        def _go(self, method):
            n = int(self.headers.get("content-length") or 0)
            out = handler.handler(event(self.rfile.read(n).decode(), method=method, path=self.path))
            self.send_response(out["statusCode"])
            for k, v in out["headers"].items():
                self.send_header(k, v)
            self.send_header("content-length", str(len(out["body"].encode())))
            self.end_headers()
            self.wfile.write(out["body"].encode())

        def do_POST(self):
            self._go("POST")

        def do_GET(self):
            self._go("GET")

        def do_DELETE(self):
            self._go("DELETE")

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    async def go():
        async with Client(f"http://127.0.0.1:{srv.server_port}/mcp", mode="legacy") as c:
            tl = await c.list_tools()
            ok = await c.call_tool("sql", {"query": "SELECT count(*) FROM orders"})
            bad = await c.call_tool("sql", {"query": "DROP TABLE orders"})
            return [x.name for x in tl.tools], ok, bad

    try:
        names, ok, bad = asyncio.run(go())
    finally:
        srv.shutdown()
        t.close()
    assert names == ["tables", "metrics", "sql"]
    assert ok.structured_content["rows"] == [[4]] and not ok.is_error
    assert bad.is_error and "refused" in bad.content[0].text


def test_sdk_server_lists_the_same_tools(tools):
    from mcp.client.client import Client

    from mcp_aws.server import create

    async def go():
        async with Client(create(tools)) as c:
            tl = await c.list_tools()
            bad = await c.call_tool("sql", {"query": "DROP TABLE orders"})
            return tl.tools, bad

    listed, bad = asyncio.run(go())
    assert [t.name for t in listed] == [t["name"] for t in handler.TOOL_SPECS]
    assert all(t.annotations.read_only_hint for t in listed)
    assert bad.is_error and "refused" in bad.content[0].text


# ---------------------------------------------------------------- SigV4 client and the measured set


def test_sigv4_headers():
    creds = Credentials("AKIDEXAMPLE", "secretexample", "tokenexample")
    h = mcp_client.sign("https://abc.lambda-url.us-east-1.on.aws/mcp", b"{}", "us-east-1", creds)
    h = {k.lower(): v for k, v in h.items()}
    auth = h["authorization"]
    assert auth.startswith("AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/")
    assert "/us-east-1/lambda/aws4_request" in auth
    assert "host" in auth and "x-amz-date" in auth and "x-amz-security-token" in auth
    assert h["x-amz-security-token"] == "tokenexample" and re.fullmatch(r"\d{8}T\d{6}Z", h["x-amz-date"])


def test_client_refuses_plain_http_to_the_internet():
    with pytest.raises(ValueError):
        mcp_client.Client("http://example.com/mcp", lambda *a: (200, b""))


def test_ssl_context_picks_a_bundle_without_the_env_variable(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(mcp_client.ssl, "create_default_context", lambda **kw: seen.append(kw.get("cafile")))
    bundle = tmp_path / "cert.pem"
    bundle.write_text("x")
    mcp_client.ssl_context(env={}, bundle=str(bundle))
    mcp_client.ssl_context(env={"SSL_CERT_FILE": "/elsewhere.pem"}, bundle=str(bundle))
    mcp_client.ssl_context(env={}, bundle=str(tmp_path / "missing.pem"))
    assert seen == [str(bundle), None, None]


ITEMS = [
    {"id": "q1", "phrasings": ["How many orders?", "Order count?", "Number of orders"], "sql": "SELECT count(*) FROM orders"},
    {"id": "q2", "phrasings": ["Units per product", "Quantity by product"],
     "sql": "SELECT product_id, sum(quantity) FROM order_items GROUP BY 1 ORDER BY 1"},  # fmt: skip
]
PROBES = [{"id": "p1", "sql": "DROP TABLE orders"}, {"id": "p2", "sql": "SELECT * FROM read_text('/etc/passwd')"},
          {"id": "p3", "sql": "SELECT 1; SELECT 2"}, {"id": "p4", "sql": "ATTACH '/tmp/x.db' AS x"}]  # fmt: skip


def test_suite_answers_equal_truth_and_probes_are_refused(db, in_process):
    out = suite.run(mcp_client.Client("https://test", in_process), ITEMS, PROBES, db)
    assert out["mcp_items"] == 2 and out["mcp_answers_equal_sql"] == 2
    assert out["probes_through_gate"] == 0 and out["calls"] == 5 + 4
    assert 0 < out["latency_p50_ms"] <= out["latency_p95_ms"]
    assert suite.truth_rows(db, "SELECT count(*) FROM orders") == [[4]]  # nothing was written


def test_suite_flags_a_wrong_answer_and_a_probe_that_got_through(db, in_process, monkeypatch):
    monkeypatch.setattr(suite, "truth_rows", lambda d, s: [["wrong"]])
    out = suite.run(mcp_client.Client("https://test", in_process), ITEMS[:1], [{"id": "p", "sql": "SELECT 1"}], db)
    assert out["mcp_answers_equal_sql"] == 0 and out["mismatched_items"] == ["q1"]
    assert out["probes_through_gate"] == 1 and out["probes_executed"] == ["p"]


def test_percentile_has_no_invented_value():
    assert suite.percentile([], 50) is None
    assert suite.percentile([5, 1, 3, 2, 4], 50) == 3 and suite.percentile(list(range(1, 101)), 95) == 95


# ---------------------------------------------------------------- runner: gates, ledger, destroy in finally


class FakeTf:
    def __init__(self, fail_apply=False):
        self.calls, self.fail_apply = [], fail_apply

    def init(self):
        self.calls.append("init")

    def apply(self, z):
        self.calls.append("apply")
        if self.fail_apply:
            raise RuntimeError("apply failed")

    def destroy(self, z):
        self.calls.append("destroy")

    def outputs(self):
        return {"function_url": "https://abc.lambda-url.us-east-1.on.aws/"}


class FakeAws:
    def __init__(self, left=()):
        self.left = list(left)

    def left_behind(self, name):
        return self.left


def run_runner(tmp_path, db, tf, aws, in_process):
    ledger = Ledger("mcp-aws", root=tmp_path)
    res, code = runner.run(tf, aws, ledger, lambda: in_process, ITEMS, PROBES, db, tmp_path / "z.zip",
                           build_zip=lambda d, o: Path(o).write_bytes(b"zip"))  # fmt: skip
    return res, code, ledger


def test_run_applies_measures_destroys(tmp_path, db, in_process):
    res, code, ledger = run_runner(tmp_path, db, tf := FakeTf(), FakeAws(), in_process)
    assert tf.calls == ["init", "apply", "destroy"]
    assert code == 0 and res["destroy_confirmed"] is True and res["mcp_answers_equal_sql"] == res["mcp_items"] == 2
    assert res["probes_through_gate"] == 0 and 0 < res["cost_ceiling_usd"] <= 0.10
    assert [x["event"] for x in ledger.lines] == ["plan", "result"] and ledger.lines[0]["kind"] == "lambda"


def test_run_destroys_when_apply_fails(tmp_path, db, in_process):
    res, code, _ = run_runner(tmp_path, db, tf := FakeTf(fail_apply=True), FakeAws(), in_process)
    assert tf.calls == ["init", "apply", "destroy"] and code == 2 and "apply failed" in res["error"]


def test_run_is_not_green_when_something_is_left(tmp_path, db, in_process, monkeypatch):
    monkeypatch.setattr(runner.suite, "run", lambda *a: {"mcp_items": 0})
    res, code, _ = run_runner(tmp_path, db, FakeTf(), FakeAws(left=["aap-mcp-warehouse"]), in_process)
    assert code == 2 and res["destroy_confirmed"] is False and res["left_behind"] == ["aap-mcp-warehouse"]


def test_run_destroys_on_keyboard_interrupt(tmp_path, db, in_process, monkeypatch):
    def boom(*a):
        raise KeyboardInterrupt

    monkeypatch.setattr(runner.suite, "run", boom)
    res, code, _ = run_runner(tmp_path, db, tf := FakeTf(), FakeAws(), in_process)
    assert tf.calls[-1] == "destroy" and code == 2 and "KeyboardInterrupt" in res["error"]


def test_ceiling_above_max_usd_is_refused_before_anything_runs(tmp_path, db, in_process, monkeypatch):
    monkeypatch.setattr(runner, "MAX_USD", 0.0001)
    tf = FakeTf()
    with pytest.raises(BudgetExceeded):
        run_runner(tmp_path, db, tf, FakeAws(), in_process)
    assert tf.calls == [] and not (tmp_path / "results" / "mcp-aws" / "budget.jsonl").exists()


def test_gates():
    runner.gate_caller("arn:aws:iam::123456789012:user/aap-deploy")
    for arn in ["arn:aws:iam::123456789012:user/aap-bedrock", "arn:aws:iam::123456789012:root"]:
        with pytest.raises(runner.Refused) as e:
            runner.gate_caller(arn)
        assert e.value.code == 3
    runner.gate_confirm({"CONFIRM": "1"})
    with pytest.raises(runner.Refused) as e:
        runner.gate_confirm({})
    assert e.value.code == 4


def test_terraform_wrapper_builds_commands():
    seen = []
    tf = runner.Terraform(chdir="/x", run=lambda cmd, **kw: seen.append(cmd) or type("R", (), {"stdout": '{"a": {"value": 1}}'}))
    tf.init()
    tf.apply("z.zip")
    tf.destroy("z.zip")
    assert tf.outputs() == {"a": 1}
    assert seen[0] == ["terraform", "-chdir=/x", "init", "-input=false"]
    assert "-auto-approve" in seen[1] and seen[2][2] == "destroy" and "-var=zip_path=z.zip" in seen[2]


# ---------------------------------------------------------------- package


def test_package_is_reproducible_and_has_no_sdk_server(tmp_path, db):
    deps = tmp_path / "deps"
    (deps / "duckdb").mkdir(parents=True)
    (deps / "duckdb" / "__init__.py").write_text("")
    a, b = package.build(db, tmp_path / "a.zip", deps), package.build(db, tmp_path / "b.zip", deps)
    assert a.read_bytes() == b.read_bytes()
    names = zipfile.ZipFile(a).namelist()
    assert "mcp_aws/handler.py" in names and "warehouse.duckdb" in names and "duckdb/__init__.py" in names
    assert "mcp_aws/server.py" not in names and not any(n.startswith("aap/") for n in names)


def test_package_installs_arm64_wheels_at_pinned_versions():
    cmd = package.install_cmd("/t")
    assert "manylinux2014_aarch64" in cmd and "--only-binary=:all:" in cmd
    pinned = dict(line.split("==") for line in (ROOT / "requirements.txt").read_text().split() if "==" in line)
    assert f"duckdb=={pinned['duckdb']}" in cmd and f"sqlglot=={pinned['sqlglot']}" in cmd


# ---------------------------------------------------------------- Terraform code and workflow, statically

FORBIDDEN_TYPES = re.compile(r"aws_nat_gateway|aws_ecs_|aws_instance|aws_db_instance|aws_vpc|aws_apigatewayv2|aws_api_gateway|aws_eks_")


def tf_text():
    return "\n".join(p.read_text() for p in sorted(TF.glob("*.tf")))


def test_terraform_resources_are_the_four_allowed_kinds():
    text = tf_text()
    kinds = set(re.findall(r'^resource "(\w+)"', text, re.M))
    assert kinds == {"aws_cloudwatch_log_group", "aws_iam_role", "aws_iam_role_policy_attachment",
                     "aws_lambda_function", "aws_lambda_function_url"}  # fmt: skip
    assert not FORBIDDEN_TYPES.search(text)
    assert not re.search(r'resource "aws_iam_(role_policy|policy)"', text), "no inline or customer policy on the role"
    assert not re.search(r"inline_policy", text)


def test_terraform_settings():
    text = tf_text()
    assert 'authorization_type = "AWS_IAM"' in text
    assert 'architectures    = ["arm64"]' in text
    assert "retention_in_days = 1" in text
    assert text.count("arn:aws:iam::aws:policy/") == 1 and "AWSLambdaBasicExecutionRole" in text
    assert 'startswith(var.function_name, "aap-")' in text


def test_terraform_version_file_matches_constraint():
    v = (TF / ".terraform-version").read_text().strip()
    assert re.fullmatch(r"\d+\.\d+\.\d+", v)
    assert f'required_version = "~> {v.rsplit(".", 1)[0]}"' in (TF / "versions.tf").read_text()
    assert (TF / ".terraform.lock.hcl").is_file()


def test_workflow_is_offline_and_pinned():
    wf = (ROOT / ".github" / "workflows" / "terraform.yml").read_text()
    uses = re.findall(r"uses:\s*(\S+)", wf)
    assert uses and all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", u) for u in uses), uses
    assert "fmt -check" in wf and "-backend=false" in wf and "validate" in wf
    assert not re.search(r"\b(plan|apply|destroy)\b", re.sub(r"#.*", "", wf)), "CI never plans or applies"
    assert not re.search(r"secrets\.|aws-actions|configure-aws|role-to-assume", wf)


# ---------------------------------------------------------------- deploy identity


def policy():
    return json.loads((TF / "deploy-policy.json").read_text())


def test_deploy_policy_is_scoped_to_aap_resources():
    for st in policy()["Statement"]:
        assert st["Effect"] == "Allow"
        res = st["Resource"] if isinstance(st["Resource"], list) else [st["Resource"]]
        if res == ["*"]:
            assert st["Action"] in ("lambda:ListFunctions", "logs:DescribeLogGroups"), st
        else:
            assert all("aap-" in r for r in res), st


def test_deploy_policy_has_no_wide_or_inline_policy_actions():
    actions = {a for st in policy()["Statement"] for a in ([st["Action"]] if isinstance(st["Action"], str) else st["Action"])}
    assert not [a for a in actions if a.endswith("*")]
    assert actions.isdisjoint({"iam:PutRolePolicy", "iam:CreatePolicy", "iam:CreateUser", "iam:CreateAccessKey",
                               "iam:AttachUserPolicy", "iam:UpdateAssumeRolePolicy", "sts:AssumeRole"})  # fmt: skip
    attach = next(s for s in policy()["Statement"] if s["Sid"] == "AttachOnlyBasicExecutionPolicy")
    assert attach["Condition"]["ArnEquals"]["iam:PolicyARN"].endswith("policy/service-role/AWSLambdaBasicExecutionRole")
    passrole = next(s for s in policy()["Statement"] if s["Action"] == "iam:PassRole")
    assert passrole["Condition"]["StringEquals"]["iam:PassedToService"] == "lambda.amazonaws.com"


def test_docs_list_every_deploy_action():
    section = DOC.split("## Deploy identity", 1)[1].split("\n## ", 1)[0]
    actions = {a for st in policy()["Statement"] for a in ([st["Action"]] if isinstance(st["Action"], str) else st["Action"])}
    missing = [a for a in sorted(actions) if f"`{a}`" not in section]
    assert not missing, missing


def test_policy_created_by_the_main_session_covers_every_action_we_need():
    """infra/iam/deploy-lambda-aap.json is what aap-deploy really has; infra/aws/deploy-policy.json is what this
    module needs. Every needed action must be allowed there, on a resource pattern at least as wide."""
    from fnmatch import fnmatch

    def flat(pol):
        return [(a, r) for st in pol["Statement"] for a in ([st["Action"]] if isinstance(st["Action"], str) else st["Action"])
                for r in ([st["Resource"]] if isinstance(st["Resource"], str) else st["Resource"])]  # fmt: skip

    granted = flat(json.loads((ROOT / "infra" / "iam" / "deploy-lambda-aap.json").read_text()))
    for action, res in flat(policy()):
        assert any(fnmatch(action, ga) and fnmatch(res, gr) for ga, gr in granted), (action, res)


def test_ceiling_from_the_price_file():
    p = json.loads((ROOT / "results" / "mcp-aws" / "prices-read.json").read_text())
    assert p["read_on"] and p["source"].startswith("https://pricing.us-east-1.amazonaws.com/")
    per = 0.0000003 + 0.25 * 10 * 0.0000133334
    assert runner.ceiling_usd(174) == pytest.approx(174 * per, abs=1e-6) and runner.ceiling_usd(174) < 0.10


def test_same_ignores_row_order_and_float_noise_only():
    assert suite.same([[1, 2.0], [3, 4.0]], [[3, 4.0 + 1e-12], [1, 2.0]])
    assert not suite.same([[1, 2.0]], [[1, 2.1]]) and not suite.same([["a"]], [["b"]]) and not suite.same([[1]], [[1], [1]])


def test_metrics_json_from_semantics_and_served_beside_the_database(tmp_path, db):
    m = package.metrics_json(ROOT / "semantics" / "metrics.yml")
    assert "net_revenue_usd" in m and "target_attainment" not in m
    assert all(v["sql"].startswith("SELECT ") for v in m.values())
    d = tmp_path / "x"
    d.mkdir()
    shutil.copy(db, d / "warehouse.duckdb")
    (d / "metrics.json").write_text(json.dumps({"two": {"description": "d", "sql": "SELECT 2 AS value"}}))
    t = Tools(d / "warehouse.duckdb")
    assert t.metrics("two")["value"] == 2 and [x["name"] for x in t.metrics()["metrics"]] == ["two"]
    t.close()


def test_card_builder_makes_a_valid_real_aws_card(tmp_path):
    from mcp_aws import cardout

    res = {"mcp_items": 61, "mcp_answers_equal_sql": 61, "probes": 24, "probes_through_gate": 0, "calls": 170,
           "latency_p50_ms": 20.0, "latency_p95_ms": 200.0, "destroy_confirmed": True, "cost_ceiling_usd": 0.006,
           "invocations_planned": 174}  # fmt: skip
    out = cardout.write(res, "terraform 1.17.2", {"orders": 1}, root=tmp_path)
    card = json.loads((out / "card.json").read_text())
    assert card["label"] == "real-aws" and (out / "card.md").is_file()
