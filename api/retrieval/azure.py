"""Azure AI Search retriever (hybrid: keyword + vector, optional semantic rank).

Implements the Retriever protocol. Mirrors PgRetriever's contract: score for
ranking, similarity for the refusal gate. The semantic reranker returns a 0-4
score, scaled to 0-1 for similarity; without semantic, the raw @search.score is
used (a DIFFERENT scale than pg cosine, so REFUSE_THRESHOLD must be re-tuned for
Azure runs). If the tier has no semantic ranker, falls back to plain hybrid.
"""
import os

from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import HttpResponseError
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery

from api.clients import EMBED, get_embed_client
from .base import Chunk

SELECT = ["id", "doc_id", "title", "source_url", "page", "section", "content"]


class AzureRetriever:
    def __init__(self, semantic: bool = True):
        self.sc = SearchClient(
            os.environ["AZURE_SEARCH_ENDPOINT"],
            os.environ["AZURE_SEARCH_INDEX"],
            AzureKeyCredential(os.environ["AZURE_SEARCH_KEY"]),
        )
        # Allow disabling semantic via env (AZURE_SEMANTIC=0) or constructor.
        self.semantic = semantic and os.getenv("AZURE_SEMANTIC", "1") != "0"

    def _run(self, query, vec, k, semantic):
        extra = (
            {"query_type": "semantic", "semantic_configuration_name": "default"}
            if semantic else {}
        )
        return self.sc.search(
            search_text=query, top=k,
            vector_queries=[VectorizedQuery(vector=vec, k_nearest_neighbors=20, fields="embedding")],
            select=SELECT, **extra,
        )

    def search(self, query: str, k: int = 5) -> list[Chunk]:
        vec = get_embed_client().embeddings.create(model=EMBED, input=query).data[0].embedding
        try:
            results = self._run(query, vec, k, self.semantic)
            rows = list(results)
        except HttpResponseError:
            # Semantic ranker unavailable on this tier: fall back to hybrid.
            if not self.semantic:
                raise
            self.semantic = False
            rows = list(self._run(query, vec, k, False))

        out = []
        for r in rows:
            rerank = r.get("@search.reranker_score")  # 0-4 when semantic is on
            sim = rerank / 4 if rerank is not None else r["@search.score"]
            out.append(Chunk(
                id=r["id"], doc_id=r["doc_id"], title=r["title"],
                source_url=r["source_url"], page=r["page"], section=r["section"],
                content=r["content"], score=r["@search.score"], similarity=sim,
            ))
        return out
