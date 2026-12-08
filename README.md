# Caribbean Compliance Copilot

A cited Q&A assistant over Jamaican data-protection, AML and tax documents. Every
answer quotes the exact PDF page; when the documents don't cover a question, it
refuses and says who to ask.

<!-- TODO: screenshot of an answer with citation cards → docs/screenshot.png -->
![Answer with citations](docs/screenshot.png)

## Architecture

```mermaid
flowchart LR
   PDFs[Official PDFs] --> Ingest[Parse + chunk + embed]
   Ingest --> PG[(Postgres + pgvector)]
   UI[Next.js] --> API[FastAPI /ask]
   API --> R{Retriever}
   R --> PG
   R -.-> AZ[(Azure AI Search)]
   API --> G1{Similarity >= threshold?}
   G1 -- no --> Refuse[Refuse + who to ask]
   G1 -- yes --> LLM[LLM: JSON answer]
   LLM --> V[Pydantic + quote check]
   V --> UI
```

## Results

_Measured on 50 in-scope + 20 out-of-scope test questions
(`python -m eval.run_eval baseline`; see `eval/results.md`). Answers and the
grading judge ran on OpenAI `gpt-4o-mini` with 1536-dim `text-embedding-3-small`
embeddings and the Postgres/pgvector retriever._

| Date | Run | Hit@5 | Correctness | Out-of-scope refused | In-scope wrongly refused |
| --- | --- | --- | --- | --- | --- |
| 2026-12-05 | baseline | 50% | 23% | 19/20 | 33/50 |

Reading these honestly: retrieval finds the expected page in the top 5 half the
time, which caps everything downstream — about 19 of the 33 in-scope refusals are
the model correctly declining because the right page was not retrieved. When it
does answer it never scored 0 (citation + quote checks hold), so the headroom is
in retrieval recall, not answer faithfulness.

### Postgres vs Azure

| Backend | Hit@5 | Correctness | Out-of-scope refused | Avg latency (ms) | Setup (hrs) |
| --- | --- | --- | --- | --- | --- |
| Postgres + pgvector | 50% | 23% | 19/20 | ~2200 | ~0.5 |
| Azure AI Search | not benchmarked — code-only port (`api/retrieval/azure.py`, `ingest/azure_upload.py`) | | | | |

## Quickstart

```bash
cp .env.example .env            # add OPENAI_API_KEY and LLM_MODEL
docker compose up -d --build
docker compose run --rm api sh -c "python ingest/download.py && python ingest/ingest.py"
# open http://localhost:3000
```

The PDFs download from the official URLs in `corpus/manifest.csv`, so the repo
never redistributes them.

## How it works

- **Chunking** — text is split per page (a chunk never crosses a page boundary),
  up to 700 tokens with 100 overlap, each prefixed `[Title — Section]`. The
  stored page is the PDF page index (1 = first page), not the printed Gazette
  number, so citations line up with what a reader opens.
- **Hybrid retrieval** — Postgres full-text and pgvector cosine each return their
  top 20; the two ranked lists merge by Reciprocal Rank Fusion (k=60). Ranking
  uses the RRF score; the refusal gate uses cosine similarity.
- **Citations** — the LLM cites excerpt NUMBERS plus a short exact quote, never
  document names or pages. Code maps numbers → real pages and verifies every
  quote appears verbatim in its excerpt before the answer is returned.
- **Two refusal gates** — (1) if the top similarity is below `REFUSE_THRESHOLD`
  the LLM is never called; (2) if the LLM returns `covered=false` (or fails the
  quote check), the answer is refused with a suggestion of who to ask.

## Corpus

| Document | Issuer | Source |
| --- | --- | --- |
| The Data Protection Act, 2020 | Parliament of Jamaica | [PDF](https://japarliament.gov.jm/attachments/article/339/The%20Data%20Protection%20Act,%202020.pdf) |
| AML/CFT Guidance Notes | Bank of Jamaica | [PDF](https://boj.org.jm/wp-content/uploads/2026/06/Guidance-Notes-on-The-Prevention-of-Money-Laundering-and-Countering-The-Financing-of-Terrorism-Proliferation-and-Managing-Related-Risks-2026-265-175-AML.pdf) |
| Gazetted AML/CFT/CPF Guidelines | Financial Services Commission | [PDF](https://www.fscjamaica.org/wp-content/uploads/2023/05/Gazetted-AML-Guidelines-updated.pdf) |
| Tax Administration Jamaica Guide | Tax Administration Jamaica | [PDF](https://bjdc.mfaft.gov.jm/pdf/TAJ.pdf) |

## Limitations

- Text-based PDFs only; scanned documents need OCR first.
- Chunks are page-bounded, so an answer spanning a page break may miss context.
- Correctness is model-graded (an LLM judge), spot-checked by hand.
- Not legal advice; covers only the indexed documents and their published dates.
- The chat/judge model is any OpenAI-compatible endpoint, set via `LLM_MODEL` /
  `LLM_BASE_URL` / `LLM_API_KEY`: a free Groq tier (`openai/gpt-oss-120b`) or
  OpenAI (`gpt-4o-mini`). The committed numbers were measured on `gpt-4o-mini`;
  Groq's free tier (8000 tokens/min) rate-limits a full 70-question batch eval,
  so OpenAI was used for the benchmark run.

## What I'd do next

- A cross-encoder reranker on the fused candidates.
- Newer-version detection (flag when a cited guidance note has been superseded).
- OCR for scanned Gazette notices, to widen the corpus.
