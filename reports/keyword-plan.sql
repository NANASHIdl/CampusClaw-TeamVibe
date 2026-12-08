-- Run on an isolated development database with the standard seed materials.
BEGIN;

SELECT class_id AS benchmark_class, id AS benchmark_material
FROM materials
WHERE title = '第一章 主定理与递归树' AND status = 'ready' AND deleted_at IS NULL
LIMIT 1
\gset

WITH material_per_class AS (
    SELECT DISTINCT ON (class_id) id, class_id, row_number() OVER (ORDER BY id) AS material_no
    FROM materials
    WHERE status = 'ready' AND deleted_at IS NULL
    ORDER BY class_id, id
), samples AS (
    SELECT id, class_id, material_no, n,
        CASE WHEN n % 20 = 0 THEN '递归树用于分析递推式。' ELSE '合成讲义片段，仅供执行计划复验。' END AS content
    FROM material_per_class CROSS JOIN generate_series(1, 5000) AS n
)
INSERT INTO chunks (id, material_id, class_id, chunk_index, content, char_count, char_start, char_end)
SELECT 'BG' || lpad((material_no * 10000 + n)::text, 24, '0'), id, class_id,
    10000 + n, content, char_length(content), 0, char_length(content)
FROM samples;

ANALYZE chunks;
SELECT count(*) AS total_chunks FROM chunks;

EXPLAIN (ANALYZE, BUFFERS)
SELECT c.*, m.title
FROM chunks AS c JOIN materials AS m ON m.id = c.material_id
WHERE c.class_id = :'benchmark_class' AND m.class_id = :'benchmark_class'
    AND m.status = 'ready' AND m.deleted_at IS NULL
    AND (
        to_tsvector('simple', c.content) @@ plainto_tsquery('simple', '递归树 递归 归树')
        OR c.content ILIKE '%递归树%' OR c.content ILIKE '%递归%' OR c.content ILIKE '%归树%'
    )
ORDER BY m.created_at DESC, c.chunk_index ASC
LIMIT 200;

EXPLAIN (ANALYZE, BUFFERS)
SELECT c.* FROM chunks AS c
WHERE c.material_id = :'benchmark_material' AND c.class_id = :'benchmark_class'
ORDER BY c.chunk_index ASC
LIMIT 200 OFFSET 0;

ROLLBACK;
