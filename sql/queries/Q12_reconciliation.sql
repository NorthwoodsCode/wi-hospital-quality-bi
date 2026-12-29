-- Q12  Did every row survive the pipeline?
-- Technique: per-source COUNT(*) across layers in one result. Two identities must hold (R12, T5):
--   raw = stg + stg rejects, and stg = dw + dw rejects (dimensions have no reject path: stg = dw).
-- Grain: one row per source. The payment adjustment files are one source per program FY; they share stg.penalty
--   and dw.fact_hrrp_penalty, split by program_fy (staging rejects by _source_file, since their FY may be unparsed).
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
       (SELECT COUNT(*) FROM stg.hrrp) - (SELECT COUNT(*) FROM dw.fact_hrrp) - (SELECT COUNT(*) FROM dw.reject_fact_hrrp)
UNION ALL
SELECT 'unplanned',
       (SELECT COUNT(*) FROM raw.unplanned),
       (SELECT COUNT(*) FROM stg.unplanned),
       (SELECT COUNT(*) FROM stg.reject_unplanned),
       (SELECT COUNT(*) FROM raw.unplanned) - (SELECT COUNT(*) FROM stg.unplanned) - (SELECT COUNT(*) FROM stg.reject_unplanned),
       (SELECT COUNT(*) FROM dw.fact_unplanned_visit),
       (SELECT COUNT(*) FROM dw.reject_fact_unplanned_visit),
       (SELECT COUNT(*) FROM stg.unplanned) - (SELECT COUNT(*) FROM dw.fact_unplanned_visit) - (SELECT COUNT(*) FROM dw.reject_fact_unplanned_visit)
UNION ALL
SELECT 'footnotes',
       (SELECT COUNT(*) FROM raw.footnotes),
       (SELECT COUNT(*) FROM stg.footnotes),
       (SELECT COUNT(*) FROM stg.reject_footnotes),
       (SELECT COUNT(*) FROM raw.footnotes) - (SELECT COUNT(*) FROM stg.footnotes) - (SELECT COUNT(*) FROM stg.reject_footnotes),
       (SELECT COUNT(*) FROM dw.dim_footnote),
       0,
       (SELECT COUNT(*) FROM stg.footnotes) - (SELECT COUNT(*) FROM dw.dim_footnote)
UNION ALL
SELECT 'penalty_fy2027',
       (SELECT COUNT(*) FROM raw.penalty_fy2027),
       (SELECT COUNT(*) FROM stg.penalty WHERE program_fy = 2027),
       (SELECT COUNT(*) FROM stg.reject_penalty WHERE _source_file IN (SELECT _source_file FROM raw.penalty_fy2027)),
       (SELECT COUNT(*) FROM raw.penalty_fy2027) - (SELECT COUNT(*) FROM stg.penalty WHERE program_fy = 2027)
                                                 - (SELECT COUNT(*) FROM stg.reject_penalty WHERE _source_file IN (SELECT _source_file FROM raw.penalty_fy2027)),
       (SELECT COUNT(*) FROM dw.fact_hrrp_penalty WHERE program_fy = 2027),
       (SELECT COUNT(*) FROM dw.reject_fact_hrrp_penalty WHERE program_fy = 2027),
       (SELECT COUNT(*) FROM stg.penalty WHERE program_fy = 2027) - (SELECT COUNT(*) FROM dw.fact_hrrp_penalty WHERE program_fy = 2027)
                                                                  - (SELECT COUNT(*) FROM dw.reject_fact_hrrp_penalty WHERE program_fy = 2027)
UNION ALL
SELECT 'penalty_fy2026',
       (SELECT COUNT(*) FROM raw.penalty_fy2026),
       (SELECT COUNT(*) FROM stg.penalty WHERE program_fy = 2026),
       (SELECT COUNT(*) FROM stg.reject_penalty WHERE _source_file IN (SELECT _source_file FROM raw.penalty_fy2026)),
       (SELECT COUNT(*) FROM raw.penalty_fy2026) - (SELECT COUNT(*) FROM stg.penalty WHERE program_fy = 2026)
                                                 - (SELECT COUNT(*) FROM stg.reject_penalty WHERE _source_file IN (SELECT _source_file FROM raw.penalty_fy2026)),
       (SELECT COUNT(*) FROM dw.fact_hrrp_penalty WHERE program_fy = 2026),
       (SELECT COUNT(*) FROM dw.reject_fact_hrrp_penalty WHERE program_fy = 2026),
       (SELECT COUNT(*) FROM stg.penalty WHERE program_fy = 2026) - (SELECT COUNT(*) FROM dw.fact_hrrp_penalty WHERE program_fy = 2026)
                                                                  - (SELECT COUNT(*) FROM dw.reject_fact_hrrp_penalty WHERE program_fy = 2026);
