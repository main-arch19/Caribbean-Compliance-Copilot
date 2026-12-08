from dataclasses import dataclass
from typing import Protocol


@dataclass
class Chunk:
    id: int
    doc_id: str
    title: str
    source_url: str
    page: int
    section: str
    content: str
    score: float          # RRF rank score, for ranking
    similarity: float = 0  # cosine similarity, for refusal gate


class Retriever(Protocol):
    def search(self, query: str, k: int = 5) -> list[Chunk]:
        ...
