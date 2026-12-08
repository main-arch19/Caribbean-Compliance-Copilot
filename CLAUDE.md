# Caribbean Compliance Copilot

A RAG chat assistant that answers questions about Jamaican data-protection, AML and tax rules from official PDFs (Data Protection Act 2020, BOJ AML/CFT Guidance Notes, FSC guidelines, TAJ guides). Every answer cites the exact PDF page. When the documents don't cover a question, it refuses and suggests who to ask. Portfolio project; built in 7 days on macOS.

## Stack

- Python 3.12, FastAPI, Pydantic v2, psycopg 3, pgvector, PyMuPDF (fitz), tiktoken, openai SDK
- Postgres 16 + pgvector in Docker (image pgvector/pgvector:pg16)
- Next.js (App Router, TypeScript) single-page front end
- Docker Compose; later an Azure port (Azure AI Search + Azure OpenAI)

## Layout

- corpus/manifest.csv, corpus/pdfs/ (gitignored)
- db/init.sql
- ingest/ (download.py, check.py, ingest.py, azure_upload.py)
- api/ (main.py, schemas.py, llm.py, clients.py, retrieval/base.py, retrieval/pg.py, retrieval/azure.py)
- eval/ (questions.jsonl, out_of_scope.jsonl, run_eval.py, results.md)
- web/ (Next.js)

## Design rules (do not change without asking)

- Chunks never cross a page boundary. Store the PDF page index (1 = first page of the file), not the printed Gazette page number.
- Chunks: up to 700 tokens, 100 overlap, each prefixed with "[Title — Section]".
- Everything retrieves through the Retriever protocol in api/retrieval/base.py: search(query, k) -> list[Chunk]. Chunk has score (RRF, for ranking) and similarity (cosine, for refusals).
- Hybrid search = Postgres full-text + pgvector cosine, top 20 each, merged with RRF (k=60). Full-text uses to_tsquery with words OR'ed together, never websearch_to_tsquery.
- The LLM cites excerpt NUMBERS (1-5) plus a short exact quote, never document names or page numbers. Code maps numbers to pages and checks each quote appears in its excerpt.
- Two refusal gates: top similarity below REFUSE_THRESHOLD (skip the LLM), or covered=false.
- Config comes from .env via python-dotenv. Never hardcode keys. Never commit .env or PDFs.

## Working style

- Make the smallest change that completes the task. Don't add features I didn't ask for.
- Before writing code, list the files you'll create or change. After, tell me the exact commands to run and what output to expect.
- Explain non-obvious code in 2-3 sentences; I need to explain it in interviews.
- If something in my request conflicts with the design rules, stop and ask.
