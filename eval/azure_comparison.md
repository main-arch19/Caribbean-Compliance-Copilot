# Postgres vs Azure — retrieval comparison

Both backends serve the SAME chunks (uploaded from Postgres, no re-parsing), so
this compares retrieval + models, not chunking. Run each with the same eval:

```
python -m eval.run_eval baseline          # RETRIEVER=pg
RETRIEVER=azure python -m eval.run_eval azure
```

The Azure similarity is on a different scale than pg cosine (semantic reranker
is 0–4, scaled to 0–1; plain hybrid is @search.score). Re-tune REFUSE_THRESHOLD
for the Azure run from its own `top_sim` column before trusting its refusals.

| Backend | Hit@5 | Correctness | Out-of-scope refused | Avg latency (ms) | Setup effort (hrs) | What was harder |
| --- | --- | --- | --- | --- | --- | --- |
| Postgres + pgvector (self-hosted) | _ | _ | _ | _ | _ | _ |
| Azure AI Search + Azure OpenAI | _ | _ | _ | _ | _ | _ |

<!-- Fill from the two eval runs. Avg latency = mean of the ms column in the
     detail_*.csv. Setup effort = wall-clock hours to stand each up. -->

## Verdict (2 sentences)

For a Jamaican bank or insurer, _<pick one>_ because _<data residency / existing
Microsoft contracts / managed security favour Azure; cost + control favour
self-hosted>_. _<Second sentence: the deciding factor for this specific
institution.>_
