-- Q12  Did every row survive the pipeline?
-- Technique: per-source COUNT(*) across layers in one result. Two identities must hold (R12, T5):
--   raw = stg + stg rejects, and stg = dw + dw rejects (dimensions have no reject path: stg = dw).
-- Grain: one row per source. Caveat: unplanned visits and penalties join this list in Phases 5 and 6.
SELECT 'hgi' AS source,
       (SELECT COUNT(*) FROM raw.hgi)         AS raw_rows,
       (SELECT COUNT(*) FROM stg.hgi)         AS stg_rows,
       (SELECT COUNT(*) FROM stg.reject_hgi)  AS reject_rows,
       (SELECT COUNT(*) FROM raw.hgi) - (SELECT COUNT(*) FROM stg.hgi) - (SELECT COUNT(*) FROM stg.reject_hgi) AS unexplained_rows,
       (SELECT COUNT(*) FROM dw.dim_hospital) AS dw_rows,
       0                                      AS dw_reject_rows,
       (SELECT COUNT(*) FROM stg.hgi) - (SELECT COUNT(*) FROM dw.dim_hospital) AS unexplained_dw_rows
UNION ALL
SELECT 'hrrp',
       (SELECT COUNT(*) FROM raw.hrrp),
       (SELECT COUNT(*) FROM stg.hrrp),
       (SELECT COUNT(*) FROM stg.reject_hrrp),
       (SELECT COUNT(*) FROM raw.hrrp) - (SELECT COUNT(*) FROM stg.hrrp) - (SELECT COUNT(*) FROM stg.reject_hrrp),
       (SELECT COUNT(*) FROM dw.fact_hrrp),
       (SELECT COUNT(*) FROM dw.reject_fact_hrrp),
       (SELECT COUNT(*) FROM stg.hrrp) - (SELECT COUNT(*) FROM dw.fact_hrrp) - (SELECT COUNT(*) FROM dw.reject_fact_hrrp);
