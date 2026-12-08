-- Chunks per doc with page span.
SELECT doc_id, count(*) AS chunks, min(page) AS min_page, max(page) AS max_page
FROM chunks
GROUP BY doc_id
ORDER BY doc_id;

-- 3 random chunks: page, section, first 300 chars.
SELECT page, section, left(content, 300) AS preview
FROM chunks
ORDER BY random()
LIMIT 3;
