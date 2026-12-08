"""Pydantic v2 models for the /ask endpoint.

Two citation shapes: LLMCitation is what the model returns (excerpt NUMBER +
quote, per CLAUDE.md the model never names docs or pages). Citation is the
resolved form the API returns, with the real doc_id/title/page/url mapped in
by code.
"""
from typing import Literal

from pydantic import BaseModel, Field


class LLMCitation(BaseModel):
    chunk: int = Field(ge=1, le=5)
    quote: str = Field(max_length=400)


class LLMAnswer(BaseModel):
    covered: bool
    answer: str
    citations: list[LLMCitation]
    confidence: Literal["high", "medium", "low"]


class Citation(BaseModel):
    doc_id: str
    title: str
    page: int
    url: str        # canonical remote source (gov site) + #page=
    local_url: str  # FastAPI-served copy, reliable in-browser page jump
    quote: str


class AskRequest(BaseModel):
    question: str
    k: int = 5


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    confidence: str
    refused: bool
    suggestion: str | None
    top_similarity: float
    latency_ms: int
