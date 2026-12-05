"""The catalog in Postgres with pgvector: load the documents with their vectors, rank by cosine distance.

Connection: AAP_PG_DSN, default the local container from deploy/pgvector/compose.yml. Nothing here runs in CI; the
live test is skipped when Postgres is not reachable.
"""

import os

import psycopg
from pgvector.psycopg import register_vector

from catalog_retrieval import embed

DSN = "postgresql://aap@127.0.0.1:54329/catalog"


def dsn(env=None):
    return (os.environ if env is None else env).get("AAP_PG_DSN") or DSN


def reachable(env=None, timeout=2):
    try:
        with psycopg.connect(dsn(env), connect_timeout=timeout):
            return True
    except psycopg.Error:
        return False


class PgStore:
    def __init__(self, env=None):
        self.con = psycopg.connect(dsn(env), autocommit=True)
        self.con.execute("CREATE EXTENSION IF NOT EXISTS vector")
        register_vector(self.con)
        self.con.execute("SET enable_indexscan = off")  # exact scan: the ranking is not approximate

    def close(self):
        self.con.close()

    def load(self, docs, vecs):
        """Recreate the table and insert every document with its vector; builds an HNSW index (cosine)."""
        self.con.execute("DROP TABLE IF EXISTS catalog_docs")
        self.con.execute(
            f"CREATE TABLE catalog_docs (id text PRIMARY KEY, kind text, tbl text, tables text[], body text, "
            f"embedding vector({embed.DIM}))"
        )
        with self.con.cursor() as cur:
            for d in docs:
                cur.execute("INSERT INTO catalog_docs VALUES (%s, %s, %s, %s, %s, %s)",
                            (d["id"], d["kind"], d["table"], d["tables"], d["text"], vecs[d["id"]]))  # fmt: skip
        self.con.execute("CREATE INDEX ON catalog_docs USING hnsw (embedding vector_cosine_ops)")

    def version(self):
        return self.con.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()[0]

    def rank(self, qvec, by_id):
        """[(doc, cosine similarity)] best first over every document (exact scan: the table has 44 rows)."""
        rows = self.con.execute(
            "SELECT id, 1 - (embedding <=> %s::vector) AS sim FROM catalog_docs ORDER BY embedding <=> %s::vector, id",
            (qvec, qvec),
        ).fetchall()
        return [(by_id[i], float(s)) for i, s in rows]
