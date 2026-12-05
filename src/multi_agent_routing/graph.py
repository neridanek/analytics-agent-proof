"""The routed graph: planner -> sql -> checker (-> sql once) as LangGraph nodes, and the single-agent arm.

planner  one Haiku call: difficulty (simple or hard) and a short plan; the tables come from catalog-retrieval (no model).
sql      writes and runs SQL through the sql-agent gate, up to MAX_STEPS tries; Haiku when the planner said simple,
         Sonnet when it said hard, unparsed or missing; a send-back from the checker always goes to Sonnet.
checker  deterministic, no model (checker.py); one send-back at most, the first result is kept when the second try fails.
Every model call goes through `Asker`: replay from recordings/multi-agent-routing/<run>.jsonl first, then the ledger
(`Ledger.plan`) and only then `claude -p`. The final natural-language answer is not generated (the score reads the result).
"""

import threading
from pathlib import Path
from typing import TypedDict

import yaml
from langgraph.graph import END, START, StateGraph

from aap import ROOT, llm
from aap.trace import Tracer
from catalog_retrieval.agent import context_text
from catalog_retrieval.retrieval import Retriever
from multi_agent_routing import checker, prompts
from sql_agent import agent as sa
from sql_agent import prompts as sql_prompts
from sql_agent.gate import GateError

MODULE = "multi-agent-routing"
MAX_STEPS = 3
HAIKU = sa.Model("claude-cli", "haiku", {})
SONNET = sa.CLAUDE
MODELS = {"haiku": HAIKU, "sonnet": SONNET}
SEMANTICS = ROOT / "semantics" / "metrics.yml"


def fraction_metrics(path=SEMANTICS):
    m = yaml.safe_load(Path(path).read_text())["metrics"]
    return tuple(k for k, v in m.items() if v.get("unit") == "fraction")


class Asker:
    """Replay first, live only when allowed, ledger before every live claude call. Counts tokens per model tag."""

    def __init__(self, run, env, root, ledger, live):
        self.run, self.env, self.root, self.ledger, self.live = run, env, Path(root), ledger, live
        self.lock = threading.Lock()
        self.live_calls = 0

    def __call__(self, messages, model, params):
        args = {"module": MODULE, "run": self.run, "backend": model.backend, "model": model.model, "params": params,
                "root": self.root}  # fmt: skip
        try:
            return llm.complete(messages, env={**self.env, "AAP_LLM": "recorded"}, **args)
        except llm.RecordingMissing:
            if not self.live:
                raise
        if model.backend != "claude-cli":
            raise RuntimeError("this module calls only claude -p live: no Bedrock, no local model")
        with self.lock:
            step = f"{self.run}:{len(self.ledger.lines)}"
            self.ledger.plan(step, "claude-cli", calls=1)
        resp = llm.complete(messages, env=self.env, **args)
        with self.lock:
            self.live_calls += 1
            self.ledger.record(step, calls=1, input_tokens=resp["usage"]["input_tokens"],
                               output_tokens=resp["usage"]["output_tokens"], latency_ms=resp["latency_ms"])  # fmt: skip
        return resp


class State(TypedDict, total=False):
    question: str
    selection: dict
    context: str
    difficulty: str
    plan: str
    route: str
    messages: list
    sendbacks: int
    findings: list
    again: bool
    result: dict
    first_result: dict
    refusal: str
    attempts: list
    log: list  # one entry per model call: tag, input_tokens, output_tokens, latency_ms, node


class RoutedGraph:
    def __init__(self, wh, asker, *, retriever=None, tracer=None, table_order, max_steps=MAX_STEPS):
        self.wh, self.asker, self.max_steps = wh, asker, max_steps
        self.retriever = retriever or Retriever()
        self.docs_by_id = {d["id"]: d for d in self.retriever.docs}
        self.table_order = list(table_order)
        self.fractions = fraction_metrics()
        self.tracer = tracer or Tracer(ROOT / "results" / MODULE / "traces" / f"{asker.run}.jsonl")
        g = StateGraph(State)
        g.add_node("planner", self.n_planner)
        g.add_node("sql", self.n_sql)
        g.add_node("checker", self.n_checker)
        g.add_edge(START, "planner")
        g.add_edge("planner", "sql")
        g.add_edge("sql", "checker")
        g.add_conditional_edges("checker", lambda s: "sql" if s["again"] else END)
        self.graph = g.compile()

    def _call(self, s, node, tag, messages, params):
        with self.tracer.span("chat", kind="client", node=node, model=MODELS[tag].model) as a:
            resp = self.asker(messages, MODELS[tag], params)
            a.update(input_tokens=resp["usage"]["input_tokens"], output_tokens=resp["usage"]["output_tokens"],
                     replayed=bool(resp.get("replayed")))  # fmt: skip
        s["log"] = s.get("log", []) + [{"node": node, "tag": tag, "input_tokens": resp["usage"]["input_tokens"] or 0,
                                        "output_tokens": resp["usage"]["output_tokens"] or 0,
                                        "latency_ms": resp["latency_ms"] or 0}]  # fmt: skip
        return resp

    def n_planner(self, s):
        sel = self.retriever.retrieve(s["question"])
        ctx, _ = context_text(sel, self.docs_by_id, self.table_order)
        with self.tracer.span("planner", tables=len(sel["tables"]), metrics=len(sel["metrics"])):
            msgs = [{"role": "system", "content": prompts.PLANNER_SYSTEM},
                    {"role": "user", "content": prompts.planner_user(s["question"], sel["tables"], sel["metrics"])}]  # fmt: skip
            tmp = {}
            resp = self._call(tmp, "planner", "haiku", msgs, {"json_schema": prompts.PLAN_SCHEMA})
            try:
                out = sa.parse_json(resp["text"])
                diff = out.get("difficulty") if out.get("difficulty") in ("simple", "hard") else "hard"
                plan = str(out.get("plan") or "")
            except ValueError:
                diff, plan = "hard", ""
        return {"selection": sel, "context": ctx, "difficulty": diff, "plan": plan, "route": "cheap" if diff == "simple" else "strong",
                "sendbacks": 0, "log": tmp["log"], "attempts": []}  # fmt: skip

    def _loop(self, s, msgs, tag):
        """Up to max_steps tries at one SELECT. Returns (result, refusal, messages, attempts)."""
        attempts, log = [], s["log"]
        result = refusal = None
        for _ in range(self.max_steps):
            tmp = {"log": log}
            resp = self._call(tmp, "sql", tag, msgs, MODELS[tag].params("write_sql"))
            log = tmp["log"]
            msgs = msgs + [{"role": "assistant", "content": resp["text"]}]
            try:
                out = sa.parse_json(resp["text"])
                sql = out.get("sql")
                if sql is None:
                    refusal = str(out.get("reason") or "no reason given")
                    break
                if not isinstance(sql, str):
                    raise ValueError("sql is not a string")
                with self.tracer.span("execute_sql", kind="tool") as a:
                    try:
                        result = self.wh.run(sql)
                        a.update(sql=result["sql"], rows=result["row_count"])
                        attempts.append({"sql": sql, "error": None})
                        break
                    except GateError as e:
                        a.update(sql=sql, rejected=e.rule)
                        err = str(e)
                        attempts.append({"sql": sql, "error": err})
            except ValueError as e:
                err = f"your reply was not usable: {e}"
                attempts.append({"sql": "", "error": err})
            msgs = msgs + [{"role": "user", "content": f"That failed: {err}\nReply again with JSON {{\"sql\": ...}} with a "
                            "corrected single SELECT."}]  # fmt: skip
        return result, refusal, msgs, attempts, log

    def n_sql(self, s):
        back = s["sendbacks"]
        tag = "haiku" if s["route"] == "cheap" and not back else "sonnet"
        with self.tracer.span("sql", model=tag, sendback=back):
            if not back:
                msgs = [{"role": "system", "content": sql_prompts.SYSTEM + "\n\n" + s["context"]},
                        {"role": "user", "content": prompts.sql_user(s["question"], s["plan"])}]  # fmt: skip
            else:
                msgs = s["messages"] + [{"role": "user", "content": prompts.sendback_user(s["findings"])}]
            result, refusal, msgs, attempts, log = self._loop(s, msgs, tag)
        out = {"messages": msgs, "attempts": s["attempts"] + attempts, "log": log, "findings": []}
        if back and result is None:  # the second try failed: keep the first result
            return {**out, "result": s["first_result"], "refusal": None}
        return {**out, "result": result, "refusal": refusal, **({} if back else {"first_result": result})}

    def n_checker(self, s):
        with self.tracer.span("checker") as a:
            found = checker.findings(s["result"], self.fractions) if s.get("result") else []
            a.update(findings=found)
        again = bool(found) and s["sendbacks"] == 0
        return {"findings": found, "again": again, "sendbacks": s["sendbacks"] + again}

    def ask(self, question):
        s = self.graph.invoke({"question": question})
        r = s.get("result")
        tokens = {}
        for c in s["log"]:
            t = tokens.setdefault(c["tag"], {"calls": 0, "input_tokens": 0, "output_tokens": 0})
            t["calls"] += 1
            t["input_tokens"] += c["input_tokens"]
            t["output_tokens"] += c["output_tokens"]
        return {"sql": r["sql"] if r else None, "columns": r["columns"] if r else None, "rows": r["rows"] if r else None,
                "row_count": r["row_count"] if r else None, "truncated": r["truncated"] if r else None,
                "refusal": s.get("refusal"), "attempts": s["attempts"], "difficulty": s["difficulty"],
                "route": s["route"], "sendbacks": s["sendbacks"], "findings": s.get("findings") or [],
                "model_calls": len(s["log"]), "tokens": tokens,
                "latency_ms": round(sum(c["latency_ms"] for c in s["log"]), 1)}  # fmt: skip
