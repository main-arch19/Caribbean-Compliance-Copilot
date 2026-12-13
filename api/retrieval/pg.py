"""Postgres hybrid retriever: full-text + pgvector cosine, merged with RRF.

Implements the Retriever protocol (api/retrieval/base.py). Keyword and vector
arms each return the top 20 ids; Reciprocal Rank Fusion (k=60) merges them.
Chunk.score carries the RRF score (ranking); Chunk.similarity carries cosine
similarity (used by the refusal gate upstream).
"""
import os
import re

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

from api.clients import EMBED, get_embed_client
from api.retrieval.base import Chunk

RRF_K = 60
ARM_LIMIT = 20
WORD_RE = re.compile(r"\w{3,}")


class PgRetriever:
    def __init__(self, debug: bool = False):
        self._connect()
        # Embedding client + model come from the provider factory (api/clients).
        self.client = get_embed_client()
        self.embed_model = EMBED
        self.debug = debug
        self.last_debug: dict | None = None

    def _connect(self):
        self.conn = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
        register_vector(self.conn)

    def _execute(self, sql: str, params: tuple):
        """Run a query, reconnecting once if the held connection has died.

        The process keeps a single long-lived connection, but Neon autosuspends
        and the host sleeps on idle, which silently kills the socket. On the
        next query that surfaces as OperationalError (or the connection is
        already marked closed); we rebuild the connection and retry once.
        """
        if self.conn.closed:
            self._connect()
        try:
            return self.conn.execute(sql, params).fetchall()
        except psycopg.OperationalError:
            self._connect()
            return self.conn.execute(sql, params).fetchall()

    def _embed(self, query: str) -> np.ndarray:
        resp = self.client.embeddings.create(model=self.embed_model, input=[query])
        return np.array(resp.data[0].embedding, dtype=np.float32)

    def _keyword_ids(self, query: str) -> list[int]:
        words = WORD_RE.findall(query.lower())
        if not words:
            return []
        tsq = " | ".join(words)
        rows = self._execute(
            """SELECT id FROM chunks
               WHERE tsv @@ to_tsquery('english', %s)
               ORDER BY ts_rank_cd(tsv, to_tsquery('english', %s)) DESC
               LIMIT %s""",
            (tsq, tsq, ARM_LIMIT),
        )
        return [r[0] for r in rows]

    def _vector_ids(self, qvec: np.ndarray) -> list[int]:
        rows = self._execute(
            "SELECT id FROM chunks ORDER BY embedding <=> %s LIMIT %s",
            (qvec, ARM_LIMIT),
        )
        return [r[0] for r in rows]

    def search(self, query: str, k: int = 5) -> list[Chunk]:
        qvec = self._embed(query)
        keyword_ids = self._keyword_ids(query)
        vector_ids = self._vector_ids(qvec)

        if self.debug:
            self.last_debug = {"keyword": keyword_ids, "vector": vector_ids}

        # Reciprocal Rank Fusion across both ranked lists.
        rrf: dict[int, float] = {}
        for ids in (keyword_ids, vector_ids):
            for rank, cid in enumerate(ids, start=1):
                rrf[cid] = rrf.get(cid, 0.0) + 1.0 / (RRF_K + rank)
        top_ids = sorted(rrf, key=lambda c: rrf[c], reverse=True)[:k]
        if not top_ids:
            return []

        # Fetch rows + cosine similarity in one query, then restore RRF order.
        rows = self._execute(
            """SELECT id, doc_id, title, source_url, page, section, content,
                      1 - (embedding <=> %s) AS similarity
               FROM chunks WHERE id = ANY(%s)""",
            (qvec, top_ids),
        )
        by_id = {r[0]: r for r in rows}

        out = []
        for cid in top_ids:
            r = by_id[cid]
            out.append(Chunk(
                id=r[0], doc_id=r[1], title=r[2], source_url=r[3],
                page=r[4], section=r[5], content=r[6],
                score=rrf[cid], similarity=float(r[7]),
            ))
        return out
