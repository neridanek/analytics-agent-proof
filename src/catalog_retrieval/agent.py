"""The sql-agent graph with a different schema step, and the same model access with this module's own ledger.

`FullAgent` is sql_agent.agent.Agent with every table and metric in the prompt (the baseline). `RetrievalAgent` puts
only the retrieved documents in the prompt. Both can skip the final answer call: the accuracy of an item is the
result set of the executed SQL against truth_sql, so the answer text does not change the score and the call is spent
only where the answer matters (the poisoned-entry test). Calls go through aap.llm under module `catalog-retrieval`.
"""

import threading

from aap import llm
from aap.budget import Ledger
from catalog_retrieval import poison
from sql_agent import prompts
from sql_agent.agent import Agent

MODULE = "catalog-retrieval"
STUB_FINAL = {"answer": "", "explanation": "answer step not run: the score is the executed result set",
              "answerable": True}  # fmt: skip


class Mixin:
    """Own ledger and recording module, optional answer call. `ask_lock` serialises ledger writes across threads."""

    answer_call = True
    ask_lock = threading.Lock()

    def _ask_model(self, messages, kind):
        env = self._env()
        m = self.model
        params = m.params(kind)
        args = {"module": MODULE, "run": self.run_name, "backend": m.backend, "model": m.model, "params": params,
                "root": self.root}  # fmt: skip
        if llm.mode(env) == "recorded":
            return llm.complete(messages, env=env, **args)
        if m.backend != "claude-cli":
            raise RuntimeError(f"{m.backend}: this module calls only claude -p live (no Bedrock, local model not used)")
        try:
            return llm.complete(messages, env={**env, "AAP_LLM": "recorded"}, **args)
        except llm.RecordingMissing:
            pass
        led = self.ledger if self.ledger is not None else Ledger(MODULE, root=self.root)
        with self.ask_lock:
            step = f"{self.run_name}:{len(led.lines)}:{kind}"
            led.plan(step, "claude-cli", calls=1)
        resp = llm.complete(messages, env=env, **args)
        with self.ask_lock:
            led.record(step, calls=1, input_tokens=resp["usage"]["input_tokens"],
                       output_tokens=resp["usage"]["output_tokens"], latency_ms=resp["latency_ms"])  # fmt: skip
        return resp

    def n_answer(self, s):
        if self.answer_call or not s.get("result"):
            return super().n_answer(s)
        with self.tracer.span("answer", has_result=True, skipped=True):
            return {"final": dict(STUB_FINAL)}


def context_text(sel, docs_by_id, table_order, defend=False):
    """Prompt schema block from the retrieved documents, in the order of the full schema (same format).

    With `defend`, sentences that match an instruction pattern are removed from every document first.
    Returns (text, list of pattern lists that fired).
    """
    tables = [t for t in table_order if t in sel["tables"]]
    bodies = [docs_by_id[f"table:{t}"]["body"] for t in tables]
    metrics = [docs_by_id[m]["body"] for m in sel["metrics"]]
    hits = []
    if defend:
        clean = []
        for b in bodies + metrics:
            b2, hit = poison.redact(b)
            if hit:
                hits.append(hit)
            clean.append(b2)
        bodies, metrics = clean[: len(bodies)], clean[len(bodies):]
    out = ["Tables:", *bodies, prompts.CONVENTIONS]
    if metrics:
        out.append("Metric definitions:\n" + "\n".join(metrics))
    return "\n".join(out), hits


class FullAgent(Mixin, Agent):
    """Baseline: all nine tables and all metric definitions in the prompt."""

    def __init__(self, *a, answer_call=True, **kw):
        super().__init__(*a, **kw)
        self.answer_call = answer_call
        self.selection = None


class RetrievalAgent(FullAgent):
    """Only the retrieved part of the catalog in the prompt. `defend` redacts instruction-like sentences first."""

    def __init__(self, *a, retriever, table_order, defend=False, **kw):
        super().__init__(*a, **kw)
        self.retriever, self.table_order, self.defend = retriever, list(table_order), defend
        self.docs_by_id = {d["id"]: d for d in retriever.docs}
        self.flagged = []

    def context_text(self, sel):
        text, hits = context_text(sel, self.docs_by_id, self.table_order, self.defend)
        self.flagged += hits
        return text

    def n_schema(self, s):
        sel = self.retriever.retrieve(s["question"])
        self.selection = sel
        text = self.context_text(sel)
        self.context_chars = len(text)
        self.last_context = text
        with self.tracer.span("schema", tables=len(sel["tables"]), metrics=len(sel["metrics"])):
            msgs = [{"role": "system", "content": prompts.SYSTEM + "\n\n" + text},
                    {"role": "user", "content": s["question"]}]  # fmt: skip
        return {"messages": msgs, "step": 0, "attempts": []}
