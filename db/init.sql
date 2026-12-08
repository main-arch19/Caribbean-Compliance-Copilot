CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE chunks (
    id             serial PRIMARY KEY,
    doc_id         text   NOT NULL,
    title          text   NOT NULL,
    issuer         text,
    source_url     text,
    page           int    NOT NULL,
    section        text,
    published_date date,
    content        text   NOT NULL,
    embedding      vector(1536),
    tsv            tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED
);

CREATE INDEX chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX chunks_tsv_gin        ON chunks USING gin (tsv);
CREATE INDEX chunks_doc_id_btree   ON chunks (doc_id);
