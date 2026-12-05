"""Catalog retrieval over the 229 curated views: one document per view, local bge-small vectors committed in
src/snowflake_warehouse/embeddings.json (CI has no fastembed). The agent never sees the whole catalog (about 125k tokens):
it gets the top-K views of the retriever, K = 5 (the rule of catalog-retrieval). recall@K is measured against the views
named in each intent's truth_sql, with a random baseline.
"""

import json
from math import comb
from pathlib import Path

import sqlglot
from sqlglot import exp

from aap import ROOT
from catalog_retrieval import embed
from catalog_retrieval.retrieval import K_TABLES, Retriever
from snowflake_warehouse import MODULE, catalog

EMBEDDINGS = Path(__file__).with_name("embeddings.json")
COL_DESC_CHARS = 200
DOC_CHARS = 1800


def view_text(name, spec, descriptions=True):
    """The block the agent is shown for one view (same layout as sql_agent.prompts.schema_block)."""
    lines = [f"{name}: {spec.get('description', '')}"]
    for c in spec["columns"]:
        d = (c.get("description") or "")[:COL_DESC_CHARS] if descriptions else ""
        lines.append(f"  - {c['name']} {c['type']}" + (f": {d}" if d else ""))
    return "\n".join(lines)


def build_docs(contract):
    docs = []
    for t, spec in contract["tables"].items():
        cols = ", ".join(c["name"] for c in spec["columns"])
        text = f"{t}: {spec.get('description', '')} Columns: {cols}"[:DOC_CHARS]
        docs.append({"id": f"table:{t}", "kind": "table", "table": t, "tables": [t], "text": text,
                     "body": view_text(t, spec)})  # fmt: skip
    return docs


def build_embeddings(contract, questions, path=EMBEDDINGS):
    """Embed every view document and every question wording with fastembed (pip install fastembed) and write the file."""
    e = embed.Embedder()
    docs = build_docs(contract)
    out = {"meta": {"model": embed.MODEL, "dim": embed.DIM, "model_sha256": e.model_sha256, "n_docs": len(docs)},
           "docs": dict(zip((embed.sha(d["text"]) for d in docs), e.passages([d["text"] for d in docs]), strict=True)),
           "queries": dict(zip((embed.sha(q) for q in questions), e.queries(list(questions)), strict=True))}  # fmt: skip
    Path(path).write_text(json.dumps(out, separators=(",", ":")) + "\n")
    return out["meta"]


def retriever(contract, path=EMBEDDINGS):
    return Retriever(docs=build_docs(contract), committed=embed.Committed(path))


def gold_views(truth_sql):
    """Views a truth_sql reads (upper case, CTE names removed); None when the intent is unanswerable."""
    if truth_sql == "UNANSWERABLE":
        return None
    tree = sqlglot.parse_one(truth_sql, read="snowflake")
    ctes = {x.alias_or_name.upper() for x in tree.find_all(exp.CTE)}
    return sorted({t.name.upper() for t in tree.find_all(exp.Table)} - ctes)


def random_recall(n, k, g):
    """P(all g gold views are among k views drawn at random from n)."""
    return comb(n - g, k - g) / comb(n, k) if 0 < g <= k else 0.0


def recall(rtv, intents, k=K_TABLES):
    """{n, recall_all_at_k, recall_tables_at_k, random baseline, misses} over the answerable intents (first wording)."""
    rows, miss = [], []
    n_views = len(rtv.docs)
    for it in intents:
        gold = gold_views(it["truth_sql"])
        if not gold:
            continue
        got = set(rtv.retrieve(it["phrasings"][0])["tables_ranked"][:k])
        hit = [g for g in gold if g in got]
        rows.append((len(hit) == len(gold), len(hit), len(gold), random_recall(n_views, k, len(gold)),
                     sum(random_recall(n_views, k, 1) for _ in gold)))  # fmt: skip
        if len(hit) < len(gold):
            miss.append({"id": it["id"], "gold": gold, "missed": [g for g in gold if g not in got]})
    n = len(rows)
    return {"k": k, "intents": n, "views": n_views, "recall_all_at_k": sum(r[0] for r in rows) / n,
            "recall_views_at_k": sum(r[1] for r in rows) / sum(r[2] for r in rows),
            "random_recall_all_at_k": sum(r[3] for r in rows) / n, "misses": miss}  # fmt: skip


def write_catalog_json(rec, contract, root=ROOT):
    p = Path(root) / "results" / MODULE / "catalog.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = {"views": catalog.view_count(contract), "columns": sum(len(s["columns"]) for s in contract["tables"].values()),
           "pit_views_excluded": contract["pit_views_excluded"], "recall": rec}
    p.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    return p
