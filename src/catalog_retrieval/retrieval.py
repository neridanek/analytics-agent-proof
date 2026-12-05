"""Retrieval over the catalog: rank documents by cosine to the question, pick tables and metrics for the agent.

`Retriever` works on committed vectors (pure Python, no database); `pgstore.PgStore.rank` returns the same ranking
from Postgres with pgvector, and tests/results compare the two.

Rule (fixed before any agent run, see docs/catalog-retrieval.md):
- tables: the first K_TABLES distinct tables among the table and column-group documents, best first;
- metrics: the K_METRICS best metric documents whose score is at least METRIC_MIN_SCORE; the tables a retrieved
  metric is computed over are added, because its definition cannot run without them.
"""

from catalog_retrieval import embed
from catalog_retrieval.catalog import build_docs

K_TABLES = 5
K_METRICS = 2
METRIC_MIN_SCORE = 0.60


class Retriever:
    def __init__(self, docs=None, committed=None, embedder=None, extra_docs=()):
        self.docs = list(docs or build_docs()) + list(extra_docs)
        self.committed = committed or embed.Committed()
        self.embedder = embedder
        self.vecs = {d["id"]: self.committed.doc(d["text"]) for d in self.docs}

    def query_vec(self, text):
        try:
            return self.committed.query(text)
        except LookupError:
            if self.embedder is None:
                raise
            return self.embedder.queries([text])[0]

    def rank(self, question, docs=None):
        """[(doc, score)] best first; ties broken by id so the order is stable."""
        q = self.query_vec(question)
        pool = self.docs if docs is None else docs
        scored = [(d, embed.cosine(q, self.vecs[d["id"]])) for d in pool]
        return sorted(scored, key=lambda x: (-x[1], x[0]["id"]))

    def select(self, ranked):
        """{tables_ranked, tables, metrics} from a ranking (from here or from pgvector)."""
        order = []
        for d, _ in ranked:
            if d["kind"] != "metric" and d["table"] not in order:
                order.append(d["table"])
        top = order[:K_TABLES]
        metrics = [d for d, s in ranked if d["kind"] == "metric" and s >= METRIC_MIN_SCORE][:K_METRICS]
        tables = list(top)
        for m in metrics:
            tables += [t for t in m["tables"] if t not in tables]
        return {"tables_ranked": order, "top_tables": top, "tables": tables, "metrics": [m["id"] for m in metrics]}

    def retrieve(self, question, extra=None):
        return self.select(self.rank(question))
