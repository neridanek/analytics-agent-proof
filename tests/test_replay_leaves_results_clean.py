"""A replay (AAP_LLM=recorded) must not append to the committed spans of the live runs in results/*/traces."""

import os
import subprocess
import sys

from aap import ROOT, trace

REPLAY_SUITES = ["tests/test_catalog_retrieval.py", "tests/test_eval_gate.py"]


def porcelain(path):
    return subprocess.run(["git", "status", "--porcelain", path], cwd=ROOT, capture_output=True, text=True).stdout


def test_tracer_does_not_write_in_replay_mode_under_results(monkeypatch):
    monkeypatch.setenv("AAP_LLM", "recorded")
    t = trace.Tracer(ROOT / "results" / "some-module" / "traces" / "never-written.jsonl")
    with t.span("invoke_agent"):
        pass
    assert t.replay and not t.path.exists()


def test_tracer_writes_outside_results_and_in_live_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("AAP_LLM", "recorded")
    t = trace.Tracer(tmp_path / "t.jsonl")
    with t.span("invoke_agent"):
        pass
    assert len(trace.read(t.path)) == 1
    monkeypatch.setenv("AAP_LLM", "claude-cli")
    live = trace.Tracer(ROOT / "results" / "some-module" / "traces" / "live.jsonl")
    assert not live.replay


def test_replay_suites_leave_git_status_of_results_empty():
    before = porcelain("results/")
    env = {**os.environ, "AAP_LLM": "recorded", "PYTEST_ADDOPTS": ""}
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *REPLAY_SUITES],
                          cwd=ROOT, env=env, capture_output=True, text=True)  # fmt: skip
    assert done.returncode == 0, done.stdout[-1500:]
    assert porcelain("results/") == before
