-- Q12  Did every row survive the pipeline?
-- Technique: per-source COUNT(*) across layers in one result; raw must equal stg + rejects (R12, T5).
-- Grain: one row per source. Caveat: the dw layer (Phase 3) adds a second identity, stg = dw + dw rejects.
SELECT 'hgi' AS source,
       (SELECT COUNT(*) FROM raw.hgi)        AS raw_rows,
       (SELECT COUNT(*) FROM stg.hgi)        AS stg_rows,
       (SELECT COUNT(*) FROM stg.reject_hgi) AS reject_rows,
       (SELECT COUNT(*) FROM raw.hgi) - (SELECT COUNT(*) FROM stg.hgi) - (SELECT COUNT(*) FROM stg.reject_hgi) AS unexplained_rows
UNION ALL
SELECT 'hrrp',
       (SELECT COUNT(*) FROM raw.hrrp),
       (SELECT COUNT(*) FROM stg.hrrp),
       (SELECT COUNT(*) FROM stg.reject_hrrp),
       (SELECT COUNT(*) FROM raw.hrrp) - (SELECT COUNT(*) FROM stg.hrrp) - (SELECT COUNT(*) FROM stg.reject_hrrp);
