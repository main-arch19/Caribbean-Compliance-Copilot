"""Ingest corpus PDFs into the `chunks` table.

Pipeline per document (see CLAUDE.md design rules):
  parse lines -> drop noise -> track section headings -> join per page ->
  window into <=700-token / 100-overlap chunks prefixed "[Title - Section]" ->
  embed in batches -> replace the doc's rows in one transaction.

Chunks never cross a page boundary. `page` is the PDF page index (1 = first
page of the file), not the printed Gazette page number.

Usage:
    python ingest/ingest.py            # every manifest row
    python ingest/ingest.py dpa-2020   # one doc_id only
"""
import csv
import os
import re
import sys
import statistics
from pathlib import Path

import fitz  # PyMuPDF
import psycopg
from dotenv import load_dotenv
from pgvector.psycopg import register_vector

from ingest.offline_tokenizer import get_offline_encoding

load_dotenv()  # before importing the client factory, which reads env at import

from api.clients import EMBED as EMBED_MODEL, get_embed_client  # noqa: E402

MANIFEST = Path("corpus/manifest.csv")
DATABASE_URL = os.environ["DATABASE_URL"]

MAX_TOKENS = 700
OVERLAP = 100
EMBED_BATCH = 32  # smaller batches ride out this host's flaky TLS resets
MIN_PAGE_CHARS = 50

# cl100k_base (CLAUDE.md) can't be downloaded on this host; offline stand-in
# sizes the 700-token windows. Reversible, so encode->slice->decode is exact.
enc = get_offline_encoding()

# Noise lines: lone page numbers incl. Gazette forms (352, 352J3), the Gazette
# masthead, and "Page X of Y" footers.
NOISE = re.compile(
    r"^\s*(\d+[A-Z]?\d*|THE JAMAICA GAZETTE.*|Page \d+ of \d+)\s*$",
    re.IGNORECASE,
)
NUMBERED_TITLE = re.compile(r"^\d+(\.\d+)*\s+\S")
HEADING_PREFIX = re.compile(r"^(PART|SECTION|SCHEDULE)\b")

BOLD_FLAG = 16  # fitz span flag bit for bold


def read_lines(page):
    """Return [(text, max_font_size, is_bold)] for a page, noise dropped."""
    out = []
    data = page.get_text("dict")
    for block in data.get("blocks", []):
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = "".join(s["text"] for s in spans).strip()
            if not text or NOISE.match(text):
                continue
            max_size = max((s["size"] for s in spans), default=0.0)
            is_bold = any(s.get("flags", 0) & BOLD_FLAG for s in spans)
            out.append((text, max_size, is_bold))
    return out


def is_heading(text, size, bold, median_size):
    if len(text) >= 120:
        return False
    if size >= median_size + 1.5:
        return True
    if bold and len(text) < 80:
        return True
    if HEADING_PREFIX.match(text):
        return True
    if NUMBERED_TITLE.match(text):
        return True
    return False


def window_tokens(text):
    """Yield <=MAX_TOKENS token windows with OVERLAP, decoded back to text."""
    tokens = enc.encode(text)
    step = MAX_TOKENS - OVERLAP
    for start in range(0, len(tokens), step):
        chunk = tokens[start:start + MAX_TOKENS]
        if not chunk:
            break
        yield enc.decode(chunk)
        if start + MAX_TOKENS >= len(tokens):
            break


def chunk_pdf(path, title):
    """Return [(page_index_1based, section, content)] for one PDF."""
    doc = fitz.open(path)

    # First pass: median font size over all surviving lines in the document.
    all_sizes = []
    pages_lines = []
    for page in doc:
        lines = read_lines(page)
        pages_lines.append(lines)
        all_sizes.extend(size for _, size, _ in lines)
    median_size = statistics.median(all_sizes) if all_sizes else 0.0

    chunks = []
    section = None  # persists across pages until a new heading appears
    for page_idx, lines in enumerate(pages_lines, start=1):
        body = []
        for text, size, bold in lines:
            if is_heading(text, size, bold, median_size):
                section = text
            body.append(text)
        page_text = "\n".join(body)
        if len(page_text) < MIN_PAGE_CHARS:
            continue
        prefix = f"[{title} — {section}]\n" if section else f"[{title}]\n"
        for window in window_tokens(page_text):
            chunks.append((page_idx, section, prefix + window))

    page_count = doc.page_count
    doc.close()
    return chunks, page_count


def _embed_batch(batch, retries=5):
    """Embed one batch, retrying on transient connection resets (flaky TLS)."""
    import time
    from openai import APIConnectionError
    for attempt in range(retries):
        try:
            return get_embed_client().embeddings.create(model=EMBED_MODEL, input=batch).data
        except APIConnectionError:
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt)  # 1, 2, 4, 8s backoff


def embed(texts):
    """Embed texts in batches of EMBED_BATCH; return list of vectors."""
    vectors = []
    for i in range(0, len(texts), EMBED_BATCH):
        batch = texts[i:i + EMBED_BATCH]
        vectors.extend(d.embedding for d in _embed_batch(batch))
    return vectors


def ingest_row(conn, row):
    doc_id = row["doc_id"]
    path = Path(row["local_path"])
    chunks, page_count = chunk_pdf(path, row["title"])

    vectors = embed([c[2] for c in chunks]) if chunks else []
    published = row.get("published_date") or None

    with conn.transaction():
        conn.execute("DELETE FROM chunks WHERE doc_id = %s", (doc_id,))
        for (page_idx, section, content), vec in zip(chunks, vectors):
            conn.execute(
                """INSERT INTO chunks
                   (doc_id, title, issuer, source_url, page, section,
                    published_date, content, embedding)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (doc_id, row["title"], row["issuer"], row["source_url"],
                 page_idx, section, published, content, vec),
            )
    print(f"{doc_id}: {page_count} pages -> {len(chunks)} chunks")


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    with MANIFEST.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if only:
        rows = [r for r in rows if r["doc_id"] == only]
        if not rows:
            sys.exit(f"doc_id not in manifest: {only}")

    with psycopg.connect(DATABASE_URL) as conn:
        register_vector(conn)
        for row in rows:
            ingest_row(conn, row)


if __name__ == "__main__":
    main()
