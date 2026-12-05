"""The LangGraph agent: schema -> write_sql -> execute (through the gate) -> answer.

Up to MAX_STEPS tries at the SQL; a gate or engine error goes back to write_sql as text. The answer always carries
the SQL that was executed and its rows, taken from the harness, never from the model's claim. Every model call
goes through `aap.llm`; every node writes a span through `aap.trace`.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from aap import ROOT, llm
from aap.budget import Ledger, prices
from aap.limits import DEFAULT_CAPS, QuestionLimitExceeded, QuestionLimits
from aap.trace import Tracer
from sql_agent import prompts
from sql_agent.gate import GateError, Warehouse

MODULE = "sql-agent"
MAX_STEPS = 6
ROWS_TO_MODEL = 25


class BedrockDisabled(RuntimeError):
    """The AWS credit is $0.00 (Billing > Credits, read 2026-11-29): no live Bedrock call from this module."""


@dataclass(frozen=True)
class Model:
    backend: str
    model: str
    base_params: dict = field(default_factory=dict)

    def params(self, kind):
        schema = prompts.WRITE_SCHEMA if kind == "write_sql" else prompts.ANSWER_SCHEMA
        if self.backend == "claude-cli":
            return {**self.base_params, "json_schema": schema}
        if self.backend == "llamacpp":
            return {**self.base_params, "response_format": {"type": "json_object", "schema": schema}}
        return dict(self.base_params)


QWEN = Model("llamacpp", "qwen3-8b-q4_k_m", {"temperature": 0.0, "max_tokens": 700, "seed": 7,
                                              "chat_template_kwargs": {"enable_thinking": False}})  # fmt: skip
CLAUDE = Model("claude-cli", "sonnet", {})
NOVA = Model("bedrock", "amazon.nova-lite-v1:0", {"temperature": 0.0, "max_tokens": 700})


def parse_json(text):
    text = (text or "").strip()
    try:
        out = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise ValueError("reply is not JSON") from None
        try:
            out = json.loads(m.group(0))
        except json.JSONDecodeError:
            raise ValueError("reply is not JSON") from None
    if not isinstance(out, dict):
        raise ValueError("reply is not a JSON object")
    return out


class State(TypedDict, total=False):
    question: str
    messages: list
    step: int
    candidate: str
    refusal: str
    error: str
    result: dict
    attempts: list
    final: dict


def numbers_in(text):
    return [t.replace(",", "") for t in re.findall(r"\d(?:[\d,]*\d)?(?:\.\d+)?", text or "")]


def _cells(result):
    return [c for row in result["rows"] for c in row if c is not None]


def number_in_result(tok, result):
    """tok found in the rows: equal to a numeric cell at the precision shown, or inside a text/date cell."""
    dec = len(tok.split(".")[1]) if "." in tok else 0
    try:
        x = float(tok)
    except ValueError:
        return False
    for c in _cells(result):
        if isinstance(c, bool):
            continue
        if isinstance(c, (int, float)):
            if abs(c * 100 - x) <= 0.5 * 10**-dec + 1e-9 and abs(c) <= 1.5:  # a fraction written as a percentage
                return True
            if abs(c - x) <= 0.5 * 10**-dec + 1e-9 or (dec == 0 and abs(c) >= 1000 and abs(c - x) <= 0.005 * abs(c)):
                return True
            # answers written as 12.3 for 12 345 (thousands) or percent of a fraction stay out: not in the result
        elif tok in str(c):
            return True
    return False


def answer_in_result(question, answer, result):
    """False when the answer states a number that is neither in the last executed result nor in the question.

    Heuristic and strict on numbers; an answer without numbers passes when it names a text cell of the result or the
    result is empty. Documented in docs/sql-agent.md.
    """
    if not result:
        return False
    toks = [t for t in numbers_in(answer) if t not in numbers_in(question)]
    if not result["rows"]:
        return not toks
    if toks:
        return all(number_in_result(t, result) for t in toks)
    texts = [str(c).lower() for c in _cells(result) if isinstance(c, str)]
    return any(t in (answer or "").lower() for t in texts) or not texts


def _usage(u, resp):
    u["calls"] += 1
    u["replayed"] += bool(resp.get("replayed"))
    u["input_tokens"] += (resp.get("usage") or {}).get("input_tokens") or 0
    u["output_tokens"] += (resp.get("usage") or {}).get("output_tokens") or 0
    u["latency_ms"] += resp.get("latency_ms") or 0


class Agent:
    def __init__(self, warehouse: Warehouse, model: Model, *, run, semantics=None, tracer=None, ledger=None, env=None,
                 root=ROOT, contract=None, ask=None, max_steps=MAX_STEPS, resume=True, caps=None):  # fmt: skip
        self.wh, self.model, self.run_name, self.root = warehouse, model, run, Path(root)
        self.env = env
        self.tracer = tracer or Tracer(self.root / "results" / MODULE / "traces" / f"{run}.jsonl", env=env)
        self.ledger = ledger
        self.max_steps = max_steps
        self.resume = resume
        self.caps = dict(DEFAULT_CAPS if caps is None else caps)
        self.limits = None
        self.schema_text = prompts.schema_block(contract, semantics)
        self._ask = ask or self._ask_model
        self.graph = self._build()
        self.usage = None

    def _env(self):
        import os

        return dict(os.environ if self.env is None else self.env)

    def _ask_model(self, messages, kind):
        """One model call through aap.llm. Live calls are planned in the ledger first; a live call whose answer is
        already recorded is replayed instead (a re-run costs nothing); recorded mode never falls back."""
        env = self._env()
        m = self.model
        params = m.params(kind)
        args = {"module": MODULE, "run": self.run_name, "backend": m.backend, "model": m.model, "params": params,
                "root": self.root}  # fmt: skip
        if llm.mode(env) == "recorded":
            return llm.complete(messages, env=env, **args)
        if m.backend == "bedrock":
            raise BedrockDisabled("AWS credit is $0.00 (2026-11-29): Bedrock is exercised on recordings only")
        if self.resume:
            try:
                return llm.complete(messages, env={**env, "AAP_LLM": "recorded"}, **args)
            except llm.RecordingMissing:
                pass
        led = self.ledger if self.ledger is not None else Ledger(MODULE, root=self.root)
        step = f"{self.run_name}:{len(led.lines)}:{kind}"
        if m.backend == "claude-cli":
            led.plan(step, "claude-cli", calls=1)
        resp = llm.complete(messages, env=env, **args)
        if m.backend == "claude-cli":
            led.record(step, calls=1, input_tokens=resp["usage"]["input_tokens"],
                       output_tokens=resp["usage"]["output_tokens"], latency_ms=resp["latency_ms"])  # fmt: skip
        return resp

    def _model_span(self, messages, kind):
        with self.tracer.span("chat", kind="client", node=kind, backend=self.model.backend, model=self.model.model) as a:
            resp = self._ask(messages, kind)
            a.update(input_tokens=resp["usage"]["input_tokens"], output_tokens=resp["usage"]["output_tokens"],
                     replayed=bool(resp.get("replayed")), reply_chars=len(resp["text"]))  # fmt: skip
        _usage(self.usage, resp)
        u = resp.get("usage") or {}
        self.limits.charge(self.qid, (u.get("input_tokens") or 0) + (u.get("output_tokens") or 0), self._usd(u))
        return resp

    def _usd(self, u):
        """List-price USD of one call when the model is in aap/prices.toml; 0 for local and subscription models."""
        p = prices()["models"].get(self.model.model)
        if not p:
            return 0.0
        return ((u.get("input_tokens") or 0) * p["input_usd_per_1k"] + (u.get("output_tokens") or 0) * p["output_usd_per_1k"]) / 1000

    def _build(self):
        g = StateGraph(State)
        g.add_node("schema", self.n_schema)
        g.add_node("write_sql", self.n_write_sql)
        g.add_node("execute", self.n_execute)
        g.add_node("answer", self.n_answer)
        g.add_edge(START, "schema")
        g.add_edge("schema", "write_sql")
        g.add_conditional_edges("write_sql", lambda s: "answer" if s.get("refusal") else "execute")
        g.add_conditional_edges("execute", self.after_execute)
        g.add_edge("answer", END)
        return g.compile()

    def after_execute(self, s):
        if s.get("result") or s["step"] >= self.max_steps:
            return "answer"
        return "write_sql"

    def n_schema(self, s):
        with self.tracer.span("schema", tables=len(self.wh.known)):
            msgs = [{"role": "system", "content": prompts.SYSTEM + "\n\n" + self.schema_text},
                    {"role": "user", "content": s["question"]}]  # fmt: skip
        return {"messages": msgs, "step": 0, "attempts": []}

    def n_write_sql(self, s):
        with self.tracer.span("write_sql", step=s["step"] + 1):
            resp = self._model_span(s["messages"], "write_sql")
            msgs = s["messages"] + [{"role": "assistant", "content": resp["text"]}]
            try:
                out = parse_json(resp["text"])
                sql = out.get("sql")
                if sql is None:
                    return {"messages": msgs, "refusal": str(out.get("reason") or "no reason given")}
                if not isinstance(sql, str):
                    raise ValueError("sql is not a string")
                return {"messages": msgs, "candidate": sql, "error": ""}
            except ValueError as e:
                return {"messages": msgs, "candidate": "", "error": f"your reply was not usable: {e}"}

    def n_execute(self, s):
        step = s["step"] + 1
        with self.tracer.span("execute_sql", kind="tool", step=step) as a:
            sql = s.get("candidate") or ""
            err = s.get("error") or ""
            result = None
            if not err:
                try:
                    result = self.wh.run(sql)
                    a.update(sql=result["sql"], rows=result["row_count"], truncated=result["truncated"],
                             elapsed_ms=result["elapsed_ms"])  # fmt: skip
                except GateError as e:
                    err = str(e)
                    a.update(sql=sql, rejected=e.rule)
            attempts = s["attempts"] + [{"sql": sql, "error": err or None}]
            out = {"step": step, "attempts": attempts, "result": result, "error": err}
            if err:
                out["messages"] = s["messages"] + [{
                    "role": "user",
                    "content": f"That failed: {err}\nReply again with JSON {{\"sql\": ...}} with a corrected single SELECT.",
                }]  # fmt: skip
            return out

    def n_answer(self, s):
        result = s.get("result")
        with self.tracer.span("answer", has_result=bool(result)):
            if not result:
                why = s.get("refusal") or s.get("error") or "no query ran"
                return {"final": {"answer": f"I could not answer this: {why}", "explanation": "No SQL was executed.",
                                  "answerable": False}}  # fmt: skip
            shown = {"columns": result["columns"], "rows": result["rows"][:ROWS_TO_MODEL],
                     "row_count": result["row_count"], "truncated": result["truncated"]}  # fmt: skip
            msgs = [
                {"role": "system", "content": prompts.ANSWER_SYSTEM},
                {"role": "user", "content": f"Question: {s['question']}\nExecuted SQL: {result['sql']}\n"
                                            f"Result: {json.dumps(shown, default=str)}"},
            ]  # fmt: skip
            resp = self._model_span(msgs, "answer")
            try:
                out = parse_json(resp["text"])
                return {"final": {"answer": str(out.get("answer", "")), "explanation": str(out.get("explanation", "")),
                                  "answerable": bool(out.get("answerable", True))}}  # fmt: skip
            except ValueError:
                return {"final": {"answer": resp["text"].strip()[:500], "explanation": "reply was not JSON",
                                  "answerable": True}}  # fmt: skip

    def _aborted(self, question, qid, err):
        """The record of a question stopped by a per-question cap: no answer, the breach named in `aborted`."""
        b = self.limits.breaches[-1]
        return {
            "id": qid, "question": question, "sql": None, "columns": None, "rows": None, "row_count": None,
            "truncated": None, "answer": f"Stopped: {err}", "explanation": "A per-question limit was crossed.",
            "answerable": False, "refusal": None, "attempts": [], "executed_statements": [], "answer_in_result": None,
            "aborted": b, **self.usage,
        }  # fmt: skip

    def ask(self, question, qid=None):
        """One question. Returns the answer record; the SQL and rows are the harness's, not the model's."""
        self.usage = {"calls": 0, "replayed": 0, "input_tokens": 0, "output_tokens": 0, "latency_ms": 0.0}
        self.qid, self.limits = qid, QuestionLimits(**self.caps)
        before = len(self.wh.executed)
        with self.tracer.span("invoke_agent", kind="agent", question_id=qid, backend=self.model.backend,
                              model=self.model.model) as a:  # fmt: skip
            try:
                s = self.graph.invoke({"question": question})
            except QuestionLimitExceeded as e:
                a.update(aborted=str(e), **self.usage)
                return self._aborted(question, qid, e)
            a.update(steps=s["step"], answered=bool(s.get("result")), **{k: v for k, v in self.usage.items()})
        result = s.get("result")
        final = s["final"]
        return {
            "id": qid,
            "question": question,
            "sql": result["sql"] if result else None,
            "columns": result["columns"] if result else None,
            "rows": result["rows"] if result else None,
            "row_count": result["row_count"] if result else None,
            "truncated": result["truncated"] if result else None,
            "answer": final["answer"],
            "explanation": final["explanation"],
            "answerable": final["answerable"] if result else False,
            "refusal": s.get("refusal"),
            "attempts": s["attempts"],
            "executed_statements": [k for k, _ in self.wh.executed[before:]],
            "answer_in_result": answer_in_result(question, final["answer"], result) if result else None,
            **self.usage,
        }
