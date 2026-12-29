-- mart.vw_data_quality: one row per source x layer with its row count, plus the source file's modified date and
-- the load time (BUILD_SPEC §10.1). The same identities as Q12: raw = stg + stg rejects, stg = dw + dw rejects.
-- The payment adjustment files are one source per program FY (raw.penalty_fy<nnnn>); they share stg.penalty and
-- dw.fact_hrrp_penalty, split here by program_fy (and by _source_file for staging rejects, whose FY may be
-- unparsed). A further program FY needs a block here and in Q12.
CREATE OR ALTER VIEW mart.vw_data_quality AS
WITH meta AS (
    SELECT 'hgi' AS source, MAX(_source_file) AS source_file, MAX(_source_modified) AS source_modified, MAX(_loaded_at) AS loaded_at FROM raw.hgi
    UNION ALL
    SELECT 'hrrp', MAX(_source_file), MAX(_source_modified), MAX(_loaded_at) FROM raw.hrrp
    UNION ALL
    SELECT 'unplanned', MAX(_source_file), MAX(_source_modified), MAX(_loaded_at) FROM raw.unplanned
    UNION ALL
    SELECT 'footnotes', MAX(_source_file), MAX(_source_modified), MAX(_loaded_at) FROM raw.footnotes
    UNION ALL
    SELECT 'penalty_fy2027', MAX(_source_file), MAX(_source_modified), MAX(_loaded_at) FROM raw.penalty_fy2027
    UNION ALL
    SELECT 'penalty_fy2026', MAX(_source_file), MAX(_source_modified), MAX(_loaded_at) FROM raw.penalty_fy2026
),
counts AS (
    SELECT 'hgi' AS source, 1 AS layer_order, 'raw' AS layer, COUNT(*) AS [rows] FROM raw.hgi
    UNION ALL SELECT 'hgi', 2, 'stg',        COUNT(*) FROM stg.hgi
    UNION ALL SELECT 'hgi', 3, 'stg_reject', COUNT(*) FROM stg.reject_hgi
    UNION ALL SELECT 'hgi', 4, 'dw',         COUNT(*) FROM dw.dim_hospital
    UNION ALL SELECT 'hgi', 5, 'dw_reject',  0
    UNION ALL SELECT 'hrrp', 1, 'raw',        COUNT(*) FROM raw.hrrp
    UNION ALL SELECT 'hrrp', 2, 'stg',        COUNT(*) FROM stg.hrrp
    UNION ALL SELECT 'hrrp', 3, 'stg_reject', COUNT(*) FROM stg.reject_hrrp
    UNION ALL SELECT 'hrrp', 4, 'dw',         COUNT(*) FROM dw.fact_hrrp
    UNION ALL SELECT 'hrrp', 5, 'dw_reject',  COUNT(*) FROM dw.reject_fact_hrrp
    UNION ALL SELECT 'unplanned', 1, 'raw',        COUNT(*) FROM raw.unplanned
    UNION ALL SELECT 'unplanned', 2, 'stg',        COUNT(*) FROM stg.unplanned
    UNION ALL SELECT 'unplanned', 3, 'stg_reject', COUNT(*) FROM stg.reject_unplanned
    UNION ALL SELECT 'unplanned', 4, 'dw',         COUNT(*) FROM dw.fact_unplanned_visit
    UNION ALL SELECT 'unplanned', 5, 'dw_reject',  COUNT(*) FROM dw.reject_fact_unplanned_visit
    UNION ALL SELECT 'footnotes', 1, 'raw',        COUNT(*) FROM raw.footnotes
    UNION ALL SELECT 'footnotes', 2, 'stg',        COUNT(*) FROM stg.footnotes
    UNION ALL SELECT 'footnotes', 3, 'stg_reject', COUNT(*) FROM stg.reject_footnotes
    UNION ALL SELECT 'footnotes', 4, 'dw',         COUNT(*) FROM dw.dim_footnote
    UNION ALL SELECT 'footnotes', 5, 'dw_reject',  0
    UNION ALL SELECT 'penalty_fy2027', 1, 'raw',        COUNT(*) FROM raw.penalty_fy2027
    UNION ALL SELECT 'penalty_fy2027', 2, 'stg',        COUNT(*) FROM stg.penalty WHERE program_fy = 2027
    UNION ALL SELECT 'penalty_fy2027', 3, 'stg_reject', COUNT(*) FROM stg.reject_penalty WHERE _source_file IN (SELECT _source_file FROM raw.penalty_fy2027)
    UNION ALL SELECT 'penalty_fy2027', 4, 'dw',         COUNT(*) FROM dw.fact_hrrp_penalty WHERE program_fy = 2027
    UNION ALL SELECT 'penalty_fy2027', 5, 'dw_reject',  COUNT(*) FROM dw.reject_fact_hrrp_penalty WHERE program_fy = 2027
    UNION ALL SELECT 'penalty_fy2026', 1, 'raw',        COUNT(*) FROM raw.penalty_fy2026
    UNION ALL SELECT 'penalty_fy2026', 2, 'stg',        COUNT(*) FROM stg.penalty WHERE program_fy = 2026
    UNION ALL SELECT 'penalty_fy2026', 3, 'stg_reject', COUNT(*) FROM stg.reject_penalty WHERE _source_file IN (SELECT _source_file FROM raw.penalty_fy2026)
    UNION ALL SELECT 'penalty_fy2026', 4, 'dw',         COUNT(*) FROM dw.fact_hrrp_penalty WHERE program_fy = 2026
    UNION ALL SELECT 'penalty_fy2026', 5, 'dw_reject',  COUNT(*) FROM dw.reject_fact_hrrp_penalty WHERE program_fy = 2026
)
SELECT c.source, c.layer_order, c.layer, c.[rows], m.source_file, m.source_modified, m.loaded_at
FROM counts AS c
JOIN meta AS m ON m.source = c.source;
GO
