"""Apply, measure, destroy: the AWS run of the MCP server, end to end in one command (docs/mcp-aws.md).

  python -m mcp_aws.runner check                 gates only; calls AWS only to read who you are (sts)
  CONFIRM=1 python -m mcp_aws.runner run --items FILE --db FILE
                                                  ledger plan -> zip -> terraform init + apply -> signed client runs
                                                  the set and the probes -> destroy in `finally` -> nothing left?

Gates: the caller must be the IAM user `aap-deploy` (exit 3 otherwise); CONFIRM=1 (exit 4); the step ceiling
MAX_USD (default 0.10) goes through aap.budget.Ledger kind `lambda`, which refuses above 0.10 and above the module
limit. Destroy runs on success, error, Ctrl-C, SIGTERM and SIGHUP; the run is green only when a list of functions,
log groups and the execution role shows nothing left (exit 2 when it does not). Credentials are read by terraform
and boto3 from the profile, never written anywhere.
"""

import argparse
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

from aap.budget import BudgetExceeded, Ledger
from aap.mask import Masker
from mcp_aws import cardout, package, suite
from mcp_aws import client as mcp_client

ROOT = Path(__file__).resolve().parents[2]
TF_DIR = ROOT / "infra" / "aws"
REGION = "us-east-1"
PROFILE = "aap-deploy"
PREFIX = "aap-"
MAX_USD = float(os.environ.get("MAX_USD", "0.10"))
STEP = "apply-calls-destroy"
PRICES_PATH = ROOT / "results" / "mcp-aws" / "prices-read.json"
SESSION_CALLS = 4  # initialize, initialized, tools/list, health
MEMORY_MB, TIMEOUT_S = 256, 10  # infra/aws/variables.tf defaults


def ceiling_usd(invocations, prices=None, memory_mb=MEMORY_MB, timeout_s=TIMEOUT_S):
    """Worst case at list price (free tier not subtracted): every invocation runs to the timeout at full memory."""
    p = prices or json.loads(PRICES_PATH.read_text())
    per = max(p["request_usd"], p["web_request_usd"]) + memory_mb / 1024 * timeout_s * p["gb_second_usd"]
    return round(invocations * per, 6)


class Refused(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


class Stop(Exception):
    """A signal arrived; destroy still runs."""


class Terraform:
    """`terraform -chdir=infra/aws ...`; `run` is injectable so tests never start a process."""

    def __init__(self, chdir=TF_DIR, run=subprocess.run, env=None):
        self.chdir, self._run, self.env = str(chdir), run, env

    def _tf(self, *args, capture=False):
        return self._run(["terraform", f"-chdir={self.chdir}", *args], check=True, text=True, env=self.env,
                         capture_output=capture)  # fmt: skip

    def init(self):
        self._tf("init", "-input=false")

    def apply(self, zip_path):
        self._tf("apply", "-auto-approve", "-input=false", f"-var=zip_path={zip_path}")

    def destroy(self, zip_path):
        self._tf("destroy", "-auto-approve", "-input=false", f"-var=zip_path={zip_path}")

    def outputs(self):
        out = self._tf("output", "-json", capture=True).stdout
        return {k: v["value"] for k, v in json.loads(out).items()}


class Aws:
    """The few read calls the gates need (all in the deploy identity list, docs/mcp-aws.md)."""

    def __init__(self, session):
        self.session = session

    def caller_arn(self):
        return self.session.client("sts", region_name=REGION).get_caller_identity()["Arn"]

    def left_behind(self, function_name):
        """Names of anything the module created that still exists; empty list = destroy confirmed."""
        found = []
        lam, logs, iam = (self.session.client(n, region_name=REGION) for n in ("lambda", "logs", "iam"))
        for page in lam.get_paginator("list_functions").paginate():
            found += [f["FunctionName"] for f in page["Functions"] if f["FunctionName"].startswith(PREFIX)]
        for page in logs.get_paginator("describe_log_groups").paginate(logGroupNamePrefix=f"/aws/lambda/{PREFIX}"):
            found += [g["logGroupName"] for g in page["logGroups"]]
        try:
            iam.get_role(RoleName=f"{function_name}-exec")
            found.append(f"role/{function_name}-exec")
        except iam.exceptions.NoSuchEntityException:
            pass
        return found


def gate_caller(arn):
    if not arn.endswith(f":user/{PROFILE}"):
        raise Refused(3, f"caller is not the IAM user {PROFILE}: refused")


def gate_confirm(env):
    if env.get("CONFIRM") != "1":
        raise Refused(4, "CONFIRM=1 not set: stopping before anything is planned or created")


def run(tf, aws, ledger, make_send, items, probes, db, zip_path, function_name="aap-mcp-warehouse",
        build_zip=package.build):  # fmt: skip
    """Returns (results dict, exit code). Destroy runs in `finally`; code 2 = destroy not confirmed."""
    invocations = sum(len(i["phrasings"]) for i in items) + len(probes) + SESSION_CALLS
    planned = ceiling_usd(invocations)
    if planned > MAX_USD:
        raise BudgetExceeded(f"ceiling {planned} USD for {invocations} invocations is above MAX_USD {MAX_USD}")
    ledger.plan(STEP, "lambda", usd=planned, invocations=invocations)
    build_zip(db, zip_path)
    results, error = {}, None
    try:
        tf.init()
        tf.apply(zip_path)
        url = tf.outputs()["function_url"].rstrip("/") + "/mcp"
        results = suite.run(mcp_client.Client(url, make_send()), items, probes, db)
    except BaseException as e:  # the run reports and still destroys, also on Ctrl-C and signals
        error = f"{type(e).__name__}: {e}"
    finally:
        destroy_error = None
        try:
            tf.destroy(zip_path)
        except BaseException as e:
            destroy_error = f"{type(e).__name__}: {e}"
        left = aws.left_behind(function_name)
    results.update({"destroy_confirmed": not left and destroy_error is None, "left_behind": left,
                    "cost_ceiling_usd": planned, "invocations_planned": invocations, "error": error, "destroy_error": destroy_error})  # fmt: skip
    ledger.record(STEP, destroy_confirmed=results["destroy_confirmed"], error=error)
    ok = results["destroy_confirmed"] and error is None
    return results, (0 if ok else 2)


def _signals():
    def stop(signum, _frame):
        raise Stop(f"signal {signum}")

    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, stop)


def main(argv=None, env=None):
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["check", "run"])
    ap.add_argument("--items", help="JSON file {items: [{id, phrasings, sql}], probes: [{id, sql}]}")
    ap.add_argument("--db", help="DuckDB file packaged into the function and used for the SQL truth")
    a = ap.parse_args(argv)
    import boto3

    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    aws = Aws(session)
    try:
        gate_caller(aws.caller_arn())
        if a.cmd == "run":
            gate_confirm(env)
    except Refused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return e.code
    if a.cmd == "check":
        print(f"ok: caller {PROFILE}, step ceiling {MAX_USD} USD, region {REGION}; run with CONFIRM=1 to apply")
        return 0
    if not (a.items and a.db):
        print("run needs --items and --db", file=sys.stderr)
        return 2
    _signals()
    items, probes = suite.load(a.items)
    creds = session.get_credentials().get_frozen_credentials()
    results, code = run(Terraform(), aws, Ledger("mcp-aws"), lambda: mcp_client.signed_urllib_send(REGION, creds),
                        items, probes, a.db, TF_DIR / "build" / "mcp-aws.zip",
                        build_zip=lambda d, o: package.build(d, o, metrics=ROOT / "semantics" / "metrics.yml"))  # fmt: skip
    print(json.dumps(Masker().mask_obj(results), indent=2, default=str))
    if results.get("mcp_items") is not None:  # the suite ran; a card says what happened, destroy status included
        rows = json.loads((Path(a.db).parent / "sha256.json").read_text())["rows"]
        tfv = json.loads(subprocess.run(["terraform", "version", "-json"], capture_output=True, text=True).stdout)
        cardout.write(Masker().mask_obj(results), f"terraform {tfv['terraform_version']}, provider aws ~> 6.0", rows)
    return code


if __name__ == "__main__":
    sys.exit(main())
