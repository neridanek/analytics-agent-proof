"""One door to every model: `complete(...)` with backends recorded, llamacpp, bedrock and claude-cli.

Mode comes from AAP_LLM: `recorded` (default when unset) replays saved answers and never leaves the machine;
any backend name makes that backend the live default. A live call made with AAP_RECORD=1 appends the answer to
recordings/<module>/<run>.jsonl under key = sha256(backend, model, canonical messages, tool schema, params).
A replay without a matching key raises RecordingMissing: there is no silent fallback to another model, and a
changed prompt or graph changes the keys, so the run has to be recorded again with a real model.

Provider SDKs are imported only inside the live backend that needs them; no test or CI path reaches them.
"""

import hashlib
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

from aap import ROOT
from aap import lock as locks
from aap.mask import Masker

BACKENDS = ("llamacpp", "bedrock", "claude-cli")
BEDROCK_PROFILE = "aap-bedrock"
BEDROCK_REGION = "us-east-1"
LLAMA_URL = "http://127.0.0.1:8080"
CLAUDE_TIMEOUT_S = 300


class RecordingMissing(LookupError):
    """No saved answer for this request; record it with a real model (AAP_RECORD=1)."""


class LiveCallRefused(RuntimeError):
    pass


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def recording_key(backend, model, messages, tools=None, params=None):
    body = {"backend": backend, "model": model, "messages": messages, "tools": tools or [], "params": params or {}}
    return hashlib.sha256(canonical(body).encode()).hexdigest()


def mode(env=None):
    env = os.environ if env is None else env
    return env.get("AAP_LLM") or "recorded"


def recordings_dir(module, root=ROOT):
    return Path(root) / "recordings" / module


def load_recordings(module, run=None, root=ROOT):
    """{key: entry} from recordings/<module>/<run>.jsonl (every run file when run is None)."""
    base = recordings_dir(module, root)
    files = [base / f"{run}.jsonl"] if run else sorted(base.glob("*.jsonl"))
    out = {}
    for f in files:
        if f.is_file():
            for line in f.read_text().splitlines():
                if line.strip():
                    entry = json.loads(line)
                    out[entry["key"]] = entry
    return out


def _result(text, tool_calls, input_tokens, output_tokens, latency_ms, raw_stop=None):
    return {
        "text": text,
        "tool_calls": tool_calls or [],
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
        "latency_ms": latency_ms,
        "stop": raw_stop,
    }


def _llamacpp(model, messages, tools, params, env):
    body = {"model": model, "messages": messages, **params}
    if tools:
        body["tools"] = tools
    req = urllib.request.Request(
        (env.get("AAP_LLAMA_URL") or LLAMA_URL) + "/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with locks.model(), urllib.request.urlopen(req, timeout=params.get("timeout_s", 600)) as resp:
        data = json.load(resp)
    ms = round((time.perf_counter() - t0) * 1000, 1)
    msg = data["choices"][0]["message"]
    calls = [
        {"name": c["function"]["name"], "arguments": c["function"]["arguments"]}
        for c in msg.get("tool_calls") or []
    ]
    u = data.get("usage", {})
    return _result(msg.get("content") or "", calls, u.get("prompt_tokens"), u.get("completion_tokens"), ms,
                   data["choices"][0].get("finish_reason"))  # fmt: skip


def _bedrock(model, messages, tools, params, env):
    import boto3  # noqa: PLC0415  (only the live backend needs it)

    session = boto3.Session(profile_name=BEDROCK_PROFILE, region_name=BEDROCK_REGION)
    client = session.client("bedrock-runtime")
    system = [{"text": m["content"]} for m in messages if m["role"] == "system"]
    convo = [{"role": m["role"], "content": [{"text": m["content"]}]} for m in messages if m["role"] != "system"]
    kw = {
        "modelId": model,
        "messages": convo,
        "inferenceConfig": {
            "maxTokens": params.get("max_tokens", 1024),
            "temperature": params.get("temperature", 0.0),
        },
    }
    if system:
        kw["system"] = system
    if tools:
        kw["toolConfig"] = {
            "tools": [
                {"toolSpec": {"name": t["name"], "description": t.get("description", ""),
                              "inputSchema": {"json": t["parameters"]}}}
                for t in tools
            ]
        }  # fmt: skip
    t0 = time.perf_counter()
    resp = client.converse(**kw)
    ms = round((time.perf_counter() - t0) * 1000, 1)
    parts = resp["output"]["message"]["content"]
    text = "".join(p["text"] for p in parts if "text" in p)
    calls = [{"name": p["toolUse"]["name"], "arguments": json.dumps(p["toolUse"]["input"])} for p in parts if "toolUse" in p]
    u = resp.get("usage", {})
    return _result(text, calls, u.get("inputTokens"), u.get("outputTokens"), ms, resp.get("stopReason"))


def _claude_cli(model, messages, tools, params, env):
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    prompt = "\n\n".join(f"{m['role']}: {m['content']}" for m in messages if m["role"] != "system")
    cmd = ["claude", "-p", "--output-format", "json", "--tools", "", "--strict-mcp-config",
           "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence",
           "--model", model]  # fmt: skip
    if system:
        cmd += ["--system-prompt", system]
    if params.get("json_schema"):
        cmd += ["--json-schema", canonical(params["json_schema"])]
    t0 = time.perf_counter()
    with locks.claude_slot(env):
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=CLAUDE_TIMEOUT_S,
                           env={**os.environ, "ENABLE_TOOL_SEARCH": "false"})  # fmt: skip
    ms = round((time.perf_counter() - t0) * 1000, 1)
    if p.returncode != 0:
        raise RuntimeError(f"claude -p exited {p.returncode}: {p.stderr[-300:]}")
    data = json.loads(p.stdout)
    u = data.get("usage", {})
    inp = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
    return _result(data.get("result", ""), [], inp, u.get("output_tokens"), ms, data.get("subtype"))


LIVE = {"llamacpp": _llamacpp, "bedrock": _bedrock, "claude-cli": _claude_cli}


def complete(messages, *, module, run, backend=None, model, tools=None, params=None, env=None, root=ROOT):
    """Answer for one request. `backend` is the backend that produced (or will produce) the answer."""
    env = os.environ if env is None else env
    params = params or {}
    m = mode(env)
    backend = backend or (m if m in BACKENDS else None)
    if backend not in BACKENDS:
        raise ValueError(f"backend must be one of {BACKENDS}")
    key = recording_key(backend, model, messages, tools, params)
    if m == "recorded":
        entry = load_recordings(module, run, root).get(key)
        if entry is None:
            raise RecordingMissing(
                f"no recording for {backend}/{model} in recordings/{module}/{run}.jsonl (key {key[:12]}); "
                f"record it with a real model: AAP_LLM={backend} AAP_RECORD=1"
            )
        return {**entry["response"], "replayed": True}
    if m not in BACKENDS:
        raise LiveCallRefused(f"AAP_LLM={m!r} is not recorded or one of {BACKENDS}")
    response = LIVE[backend](model, messages, tools, params, env)
    if env.get("AAP_RECORD") == "1":
        path = recordings_dir(module, root) / f"{run}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"key": key, "backend": backend, "model": model, "response": response}
        with open(path, "a") as fh:
            fh.write(canonical(Masker().mask_obj(entry)) + "\n")
    return {**response, "replayed": False}
