"""MCP client for a Function URL with AWS_IAM auth: every POST is signed with SigV4 (service `lambda`).

`send` is the transport: a callable (url, headers, body_bytes) -> (status, body_bytes). The default signs with
botocore credentials and posts with urllib; tests pass an in-process fake that calls the Lambda handler, so the
offline suite never touches the network or AWS.
"""

import json
import os
import ssl
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

SERVICE = "lambda"
PROTOCOL = "2025-11-25"


def sign(url, body, region, credentials, extra_headers=None):
    """Headers (including Authorization and X-Amz-Date) of a SigV4-signed POST of `body` to `url`."""
    headers = {"content-type": "application/json", "accept": "application/json, text/event-stream",
               **(extra_headers or {})}  # fmt: skip
    req = AWSRequest(method="POST", url=url, data=body, headers=headers)
    SigV4Auth(credentials, SERVICE, region).add_auth(req)
    return dict(req.headers.items())


MACOS_CA_BUNDLE = "/etc/ssl/cert.pem"


def ssl_context(env=None, bundle=MACOS_CA_BUNDLE):
    """TLS context that trusts a CA bundle without SSL_CERT_FILE: the variable when set, else `bundle` when it exists
    (a python.org build on macOS has no CA of its own), else the interpreter default. certifi is not in requirements.txt."""
    env = os.environ if env is None else env
    if env.get("SSL_CERT_FILE") or not os.path.isfile(bundle):
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=bundle)


def signed_urllib_send(region, credentials, timeout=30, context=None):
    context = context or ssl_context()

    def send(url, headers, body):
        req = urllib.request.Request(url, data=body, headers=sign(url, body, region, credentials, headers), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=context) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    return send


class McpError(RuntimeError):
    pass


class Client:
    def __init__(self, url, send, clock=time.perf_counter):
        if urlparse(url).scheme != "https" and urlparse(url).hostname not in ("127.0.0.1", "localhost", "test"):
            raise ValueError("Function URL must be https")
        self.url, self.send, self.clock = url, send, clock
        self.next_id = 0
        self.latencies_ms = []  # one entry per tools/call

    def _post(self, msg):
        status, raw = self.send(self.url, {"content-type": "application/json"}, json.dumps(msg).encode())
        if status == 202:
            return None
        if status != 200:
            raise McpError(f"HTTP {status}: {raw[:200].decode(errors='replace')}")
        out = json.loads(raw)
        if "error" in out:
            raise McpError(f"{out['error'].get('code')}: {out['error'].get('message')}")
        return out["result"]

    def request(self, method, params=None):
        self.next_id += 1
        return self._post({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params or {}})

    def initialize(self):
        res = self.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                           "clientInfo": {"name": "aap-mcp-client", "version": "0.1.0"}})  # fmt: skip
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return res

    def list_tools(self):
        return self.request("tools/list")["tools"]

    def call(self, name, **arguments):
        """(result dict, is_error). Latency of the whole round trip, signing included, goes to latencies_ms."""
        t0 = self.clock()
        res = self.request("tools/call", {"name": name, "arguments": arguments})
        self.latencies_ms.append((self.clock() - t0) * 1000)
        if res.get("isError"):
            return res["content"][0]["text"], True
        return res["structuredContent"], False
