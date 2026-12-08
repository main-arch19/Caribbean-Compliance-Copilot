"""Download corpus PDFs listed in corpus/manifest.csv.

Reads the manifest, skips files already present, downloads the rest, and
verifies each response is a real PDF (body starts with %PDF) before saving.
One row failing (timeout, HTTP error, non-PDF) never stops the others.
"""
import csv
from pathlib import Path

import requests

MANIFEST = Path("corpus/manifest.csv")
# Browser-like UA: some government sites return 403 to bare python-requests.
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    )
}
TIMEOUT = 60


def main() -> None:
    with MANIFEST.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    for row in rows:
        doc_id = row["doc_id"]
        url = row["source_url"]
        dest = Path(row["local_path"])

        if dest.exists():
            print(f"skip {doc_id} (exists)")
            continue

        try:
            resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
            resp.raise_for_status()
            body = resp.content
            if not body.startswith(b"%PDF"):
                print(f"NOT A PDF: {doc_id} -> download by hand")
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
            print(f"ok {doc_id} {len(body) // 1024}KB")
        except Exception as e:  # one failure must not stop the others
            print(f"ERROR {doc_id}: {e}")


if __name__ == "__main__":
    main()
