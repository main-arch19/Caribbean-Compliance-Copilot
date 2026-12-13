"""FastAPI read API for the compliance copilot.

Loads .env first, then builds a module-level PgRetriever. GET /search returns
the top-k hybrid-retrieved chunks with content trimmed to 300 chars. Set
DEBUG=1 to also return the raw keyword / vector id lists for diagnosing why a
known page is or isn't in the top k.
"""
import os
import time

from dotenv import load_dotenv

load_dotenv()  # must run before reading env / building the retriever

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from api import llm  # noqa: E402
from api.schemas import AskRequest, AskResponse, Citation  # noqa: E402

DEBUG = os.environ.get("DEBUG", "").lower() in ("1", "true", "yes")
REFUSE_THRESHOLD = float(os.environ.get("REFUSE_THRESHOLD", "0.30"))
PREVIEW_CHARS = 300

# Refusal suggestions, picked by the first keyword found in the question.
SUGGESTIONS = [
    (("tax", "gct", "paye", "trn"), "Tax Administration Jamaica (TAJ)"),
    (("data", "privacy", "personal", "breach", "consent"),
     "the Office of the Information Commissioner"),
    (("securities", "insurance", "pension"),
     "the Financial Services Commission (FSC)"),
    (("bank", "deposit", "aml", "kyc"), "the Bank of Jamaica (BOJ)"),
]
DEFAULT_SUGGESTION = "a qualified compliance officer or attorney"


def pick_suggestion(question: str) -> str:
    q = question.lower()
    for keywords, who in SUGGESTIONS:
        if any(kw in q for kw in keywords):
            return who
    return DEFAULT_SUGGESTION

app = FastAPI(title="Caribbean Compliance Copilot")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],      # permissive: local dev only
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pick the retriever by provider. Azure has no debug id-list feature.
if os.getenv("RETRIEVER") == "azure":
    from api.retrieval.azure import AzureRetriever
    retriever = AzureRetriever()
else:
    from api.retrieval.pg import PgRetriever
    retriever = PgRetriever(debug=DEBUG)

# Serve local PDF copies so citation links open in-browser at the cited page;
# remote gov PDFs often force a download, which ignores the #page= fragment.
# Only mounted when the directory is present (local dev). In a cloud deploy the
# PDFs aren't shipped, so skip the mount and let the front end use the official
# source_url instead — mounting a missing dir would crash StaticFiles at startup.
if os.path.isdir("corpus/pdfs"):
    app.mount("/pdfs", StaticFiles(directory="corpus/pdfs"), name="pdfs")


@app.get("/health")
def health():
    # Cheap liveness check for the keep-alive ping: no DB, no OpenAI call, so
    # pinging it to keep the host awake costs nothing.
    return {"ok": True}


@app.get("/search")
def search(q: str, k: int = 5):
    chunks = retriever.search(q, k)
    results = [
        {
            "doc_id": c.doc_id,
            "title": c.title,
            "source_url": c.source_url,
            "page": c.page,
            "section": c.section,
            "score": c.score,
            "similarity": c.similarity,
            "content": c.content[:PREVIEW_CHARS],
        }
        for c in chunks
    ]
    if DEBUG:
        return {"results": results, "debug": retriever.last_debug}
    return results


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest) -> AskResponse:
    t0 = time.perf_counter()
    chunks = retriever.search(req.question, req.k)
    top_similarity = max((c.similarity for c in chunks), default=0.0)

    def elapsed_ms() -> int:
        return int((time.perf_counter() - t0) * 1000)

    def refuse() -> AskResponse:
        return AskResponse(
            answer="The available documents don't cover this question.",
            citations=[],
            confidence="low",
            refused=True,
            suggestion=pick_suggestion(req.question),
            top_similarity=top_similarity,
            latency_ms=elapsed_ms(),
        )

    # Gate 1: too dissimilar to anything in the corpus -> refuse, skip the LLM.
    if top_similarity < REFUSE_THRESHOLD:
        return refuse()

    # Gate 2: the LLM couldn't ground an answer in the excerpts.
    res = llm.answer(req.question, chunks)
    if res is None or not res.covered:
        return refuse()

    # Map excerpt numbers back to real chunks (code owns doc/page/url).
    citations = []
    for cit in res.citations:
        c = chunks[cit.chunk - 1]
        citations.append(Citation(
            doc_id=c.doc_id,
            title=c.title,
            page=c.page,
            url=f"{c.source_url}#page={c.page}",
            local_url=f"/pdfs/{c.doc_id}.pdf#page={c.page}",
            quote=cit.quote,
        ))

    return AskResponse(
        answer=res.answer,
        citations=citations,
        confidence=res.confidence,
        refused=False,
        suggestion=None,
        top_similarity=top_similarity,
        latency_ms=elapsed_ms(),
    )
