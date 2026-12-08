# A cited Q&A assistant over Jamaican compliance law, with page-exact citations and refusals

**Problem:** Compliance staff answer routine questions by searching across the
Data Protection Act, BOJ/FSC guidance and TAJ guides by hand.

**What I built:** A cited Q&A assistant over 4 official documents (~367 pages)
that answers with the exact PDF page and refuses when the documents don't cover a
question.

**Measured** (50 in-scope + 20 out-of-scope test questions; answers and judge on
OpenAI `gpt-4o-mini`, pg/pgvector retriever):
- Retrieval hit rate@5: 50% on 50 test questions
- Answer correctness: 23% (model-graded; when it answers, it never scored 0 —
  the ceiling is retrieval recall, not answer faithfulness)
- Out-of-scope refusals: 19/20
- Average latency: ~2.2 s/question

**Azure vs self-hosted:** Azure AI Search + Azure OpenAI is implemented as a
drop-in retriever behind the same interface but not benchmarked (code-only port).

**Limits:** not legal advice; covers only the indexed documents and their dates.

<!-- TODO: by-hand vs tool timing needs eval/manual_timing.csv (10 questions
     timed manually, re-timed with the tool) — record then add a "Time per
     question" bullet. -->
