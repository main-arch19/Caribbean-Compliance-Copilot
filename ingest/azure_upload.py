"""Create the Azure AI Search index and upload the chunks already in Postgres.

Reuses the parsed/embedded corpus (no PDF re-parsing) so an Azure-vs-pg
comparison tests retrieval + models, not chunking. The Postgres `id` is kept as
the Azure document key so eval results line up chunk-for-chunk across backends.
Re-embeds content with the Azure embedding deployment (still 1536-dim, to match
the pg schema).

Run after the pg corpus is ingested:  python -m ingest.azure_upload
"""
import os

import psycopg
from dotenv import load_dotenv

load_dotenv()
os.environ["RETRIEVER"] = "azure"  # force the factory to build the Azure client

from azure.core.credentials import AzureKeyCredential  # noqa: E402
from azure.search.documents import SearchClient  # noqa: E402
from azure.search.documents.indexes import SearchIndexClient  # noqa: E402
from azure.search.documents.indexes.models import (  # noqa: E402
    SearchIndex, SimpleField, SearchableField, SearchField, SearchFieldDataType,
    VectorSearch, HnswAlgorithmConfiguration, VectorSearchProfile,
    SemanticSearch, SemanticConfiguration, SemanticPrioritizedFields, SemanticField,
)

from api.clients import EMBED, get_embed_client  # noqa: E402

cred = AzureKeyCredential(os.environ["AZURE_SEARCH_KEY"])
endpoint = os.environ["AZURE_SEARCH_ENDPOINT"]
name = os.environ["AZURE_SEARCH_INDEX"]

index = SearchIndex(
    name=name,
    fields=[
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        SimpleField(name="doc_id", type=SearchFieldDataType.String, filterable=True),
        SearchableField(name="title", type=SearchFieldDataType.String),
        SimpleField(name="source_url", type=SearchFieldDataType.String),
        SimpleField(name="page", type=SearchFieldDataType.Int32, filterable=True),
        SearchableField(name="section", type=SearchFieldDataType.String),
        SearchableField(name="content", type=SearchFieldDataType.String, analyzer_name="en.microsoft"),
        SearchField(
            name="embedding",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True, vector_search_dimensions=1536,
            vector_search_profile_name="hnsw",
        ),
    ],
    vector_search=VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="hnsw-algo")],
        profiles=[VectorSearchProfile(name="hnsw", algorithm_configuration_name="hnsw-algo")],
    ),
    semantic_search=SemanticSearch(configurations=[SemanticConfiguration(
        name="default",
        prioritized_fields=SemanticPrioritizedFields(
            title_field=SemanticField(field_name="title"),
            content_fields=[SemanticField(field_name="content")],
        ),
    )]),
)
SearchIndexClient(endpoint, cred).create_or_update_index(index)

sc = SearchClient(endpoint, name, cred)
with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    rows = conn.execute(
        "SELECT id, doc_id, title, source_url, page, section, content FROM chunks"
    ).fetchall()

for i in range(0, len(rows), 100):
    batch = rows[i:i + 100]
    vecs = get_embed_client().embeddings.create(model=EMBED, input=[r[6] for r in batch]).data
    sc.upload_documents([
        {"id": str(r[0]), "doc_id": r[1], "title": r[2], "source_url": r[3],
         "page": r[4], "section": r[5] or "", "content": r[6], "embedding": v.embedding}
        for r, v in zip(batch, vecs)
    ])
    print(f"uploaded {i + len(batch)}/{len(rows)}")
