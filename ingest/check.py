"""Audit the downloaded PDF corpus against corpus/manifest.csv.

For every manifest row: page count, and a SCANNED? flag when the average
extracted characters per page is under 200 (a sign the PDF is images, not
text). Also flags manifest rows whose file is missing and PDFs on disk that
are not in the manifest. Prints TOTAL PAGES at the end.
"""
import csv
from pathlib import Path

import fitz  # PyMuPDF

MANIFEST = Path("corpus/manifest.csv")
PDF_DIR = Path("corpus/pdfs")
SCANNED_CHARS_PER_PAGE = 200


def main() -> None:
    with MANIFEST.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    manifest_ids = {row["doc_id"] for row in rows}
    total_pages = 0

    for row in rows:
        doc_id = row["doc_id"]
        path = Path(row["local_path"])

        if not path.exists():
            print(f"MISSING FILE: {doc_id} ({path})")
            continue

        try:
            with fitz.open(path) as doc:
                page_count = doc.page_count
                chars = sum(len(page.get_text()) for page in doc)
        except Exception as e:
            print(f"ERROR opening {doc_id}: {e}")
            continue

        total_pages += page_count
        avg = chars / page_count if page_count else 0
        flag = "  SCANNED?" if avg < SCANNED_CHARS_PER_PAGE else ""
        print(f"{doc_id}  {page_count} pages{flag}")

    # PDFs on disk not tracked in the manifest.
    for pdf in sorted(PDF_DIR.glob("*.pdf")):
        if pdf.stem not in manifest_ids:
            print(f"NOT IN MANIFEST: {pdf.name}")

    print(f"TOTAL PAGES {total_pages}")


if __name__ == "__main__":
    main()
