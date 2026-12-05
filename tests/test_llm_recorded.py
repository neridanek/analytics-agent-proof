import json

import pytest

from aap import llm

MSGS = [{"role": "system", "content": "Answer with SQL."}, {"role": "user", "content": "How many orders?"}]
PARAMS = {"temperature": 0.0, "max_tokens": 256}


def seed(tmp_path, backend="bedrock", model="amazon.nova-lite-v1:0", messages=MSGS, params=PARAMS):
    key = llm.recording_key(backend, model, messages, None, params)
    path = tmp_path / "recordings" / "sql-agent" / "smoke.jsonl"
    path.parent.mkdir(parents=True)
    entry = {"key": key, "backend": backend, "model": model,
             "response": {"text": "SELECT 1", "tool_calls": [], "usage": {"input_tokens": 9, "output_tokens": 3},
                          "latency_ms": 12.0, "stop": "end_turn"}}  # fmt: skip
    path.write_text(json.dumps(entry) + "\n")
    return key


def call(tmp_path, env, **kw):
    args = {"module": "sql-agent", "run": "smoke", "backend": "bedrock", "model": "amazon.nova-lite-v1:0",
            "params": PARAMS, "env": env, "root": tmp_path}  # fmt: skip
    args.update(kw)
    return llm.complete(kw.pop("messages", MSGS), **{k: v for k, v in args.items() if k != "messages"})


def test_key_is_stable_and_order_independent():
    a = llm.recording_key("bedrock", "m", MSGS, None, {"a": 1, "b": 2})
    b = llm.recording_key("bedrock", "m", MSGS, None, {"b": 2, "a": 1})
    assert a == b and len(a) == 64


def test_key_changes_with_every_part():
    base = llm.recording_key("bedrock", "m", MSGS, [], {})
    assert llm.recording_key("claude-cli", "m", MSGS, [], {}) != base
    assert llm.recording_key("bedrock", "m2", MSGS, [], {}) != base
    assert llm.recording_key("bedrock", "m", MSGS[:1], [], {}) != base
    assert llm.recording_key("bedrock", "m", MSGS, [{"name": "t"}], {}) != base
    assert llm.recording_key("bedrock", "m", MSGS, [], {"temperature": 1}) != base


def test_replay_returns_saved_answer(tmp_path):
    seed(tmp_path)
    out = call(tmp_path, {"AAP_LLM": "recorded"})
    assert out["text"] == "SELECT 1" and out["replayed"] is True


def test_unset_mode_is_recorded(tmp_path):
    seed(tmp_path)
    assert call(tmp_path, {})["replayed"] is True


def test_missing_recording_is_an_error_not_a_fallback(tmp_path):
    seed(tmp_path)
    with pytest.raises(llm.RecordingMissing):
        call(tmp_path, {"AAP_LLM": "recorded"}, messages=[{"role": "user", "content": "changed prompt"}])


def test_missing_recording_file_is_an_error(tmp_path):
    with pytest.raises(llm.RecordingMissing):
        call(tmp_path, {"AAP_LLM": "recorded"})


def test_recording_missing_for_other_model_does_not_fall_back(tmp_path):
    seed(tmp_path)
    with pytest.raises(llm.RecordingMissing):
        call(tmp_path, {"AAP_LLM": "recorded"}, model="amazon.nova-micro-v1:0")


def test_unknown_mode_is_refused(tmp_path):
    with pytest.raises(llm.LiveCallRefused):
        call(tmp_path, {"AAP_LLM": "something-else"})


def test_live_call_is_recorded_with_masked_answer(tmp_path, monkeypatch):
    def fake(model, messages, tools, params, env):
        return llm._result("see /Users/somebody/x", [], 5, 2, 1.0, "end_turn")

    monkeypatch.setitem(llm.LIVE, "bedrock", fake)
    out = call(tmp_path, {"AAP_LLM": "bedrock", "AAP_RECORD": "1"})
    assert out["replayed"] is False
    saved = (tmp_path / "recordings" / "sql-agent" / "smoke.jsonl").read_text()
    assert "somebody" not in saved
    again = call(tmp_path, {"AAP_LLM": "recorded"})
    assert again["text"] == "see /Users/<user>/x"


def test_live_call_without_record_flag_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setitem(llm.LIVE, "bedrock", lambda *a: llm._result("x", [], 1, 1, 1.0))
    call(tmp_path, {"AAP_LLM": "bedrock"})
    assert not (tmp_path / "recordings").exists()


def test_every_backend_is_registered():
    assert set(llm.LIVE) == set(llm.BACKENDS) == {"llamacpp", "bedrock", "claude-cli"}
