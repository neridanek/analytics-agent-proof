"""Spans as JSONL: one line per span, names after the GenAI conventions (invoke_agent, chat, execute_tool).

tracing-cost exports these files to Langfuse later; the JSONL stays the source of truth.
"""

import json
import secrets
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from aap import ROOT, llm
from aap.mask import Masker


def _iso(t):
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class Tracer:
    def __init__(self, path, trace_id=None, masker=None, env=None):
        self.path = Path(path)
        self.trace_id = trace_id or secrets.token_hex(16)
        self.masker = masker or Masker()
        self._stack = []
        # a replay (AAP_LLM=recorded) must leave the committed spans of the live runs as they are; `env` is the
        # environment the caller hands to aap.llm (a live run may set AAP_LLM only there, not in os.environ)
        self.replay = llm.mode(env) == "recorded" and (ROOT / "results") in self.path.resolve().parents

    @contextmanager
    def span(self, name, kind="internal", **attrs):
        """Context manager; yields the attribute dict so the body can add tokens, SQL, result sizes."""
        span_id = secrets.token_hex(8)
        parent = self._stack[-1] if self._stack else None
        self._stack.append(span_id)
        t0, p0 = time.time(), time.perf_counter()
        status = "ok"
        try:
            yield attrs
        except BaseException as e:
            status = f"error: {type(e).__name__}"
            raise
        finally:
            self._stack.pop()
            line = {
                "trace_id": self.trace_id,
                "span_id": span_id,
                "parent_id": parent,
                "name": name,
                "kind": kind,
                "start": _iso(t0),
                "duration_ms": round((time.perf_counter() - p0) * 1000, 3),
                "status": status,
                "attrs": attrs,
            }
            if not self.replay:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.path, "a") as fh:
                    fh.write(json.dumps(self.masker.mask_obj(line), sort_keys=True, default=str) + "\n")


def read(path):
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]
