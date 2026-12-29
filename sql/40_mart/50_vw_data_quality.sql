-- mart.vw_data_quality: one row per source x layer with its row count, plus the source file's modified date and
-- the load time (BUILD_SPEC §10.1). The same identities as Q12: raw = stg + stg rejects, stg = dw + dw rejects.
-- The payment adjustment files are one source per program FY (raw.penalty_fy<nnnn>); they share stg.penalty and
-- dw.fact_hrrp_penalty, split here by program_fy (and by _source_file for staging rejects, whose FY may be
-- unparsed). The HRRP ratio files are likewise one source per program FY (raw.hrrp, the current catalog file, and
-- raw.hrrp_fy<nnnn> from the catalog archive, D58) sharing stg.hrrp and dw.fact_hrrp: staging rows are split by
-- _source_file (one file per raw table, asserted in staging, so a scalar) and dw rows by the program FY that file carries. A further program FY needs a block here and in Q12.
CREATE OR ALTER VIEW mart.vw_data_quality AS
WITH meta AS (
    SELECT 'hgi' AS source, MAX(_source_file) AS source_file, MAX(_source_modified) AS source_modified, MAX(_loaded_at) AS loaded_at FROM raw.hgi
    UNION ALL
    SELECT 'hrrp', MAX(_source_file), MAX(_source_modified), MAX(_loaded_at) FROM raw.hrrp
    UNION ALL
    SELECT 'hrrp_fy2025', MAX(_source_file), MAX(_source_modified), MAX(_loaded_at) FROM raw.hrrp_fy2025
    UNION ALL
    SELECT 'hcahps', MAX(_source_file), MAX(_source_modified), MAX(_loaded_at) FROM raw.hcahps
    UNION ALL
    SELECT 'mspb', MAX(_source_file), MAX(_source_modified), MAX(_loaded_at) FROM raw.mspb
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
    UNION ALL SELECT 'hrrp', 2, 'stg',        COUNT(*) FROM stg.hrrp        WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp)
    UNION ALL SELECT 'hrrp', 3, 'stg_reject', COUNT(*) FROM stg.reject_hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp)
    UNION ALL SELECT 'hrrp', 4, 'dw',         COUNT(*) FROM dw.fact_hrrp        WHERE program_fy = (SELECT MAX(program_fy) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp))
    UNION ALL SELECT 'hrrp', 5, 'dw_reject',  COUNT(*) FROM dw.reject_fact_hrrp WHERE program_fy = (SELECT MAX(program_fy) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp))
    UNION ALL SELECT 'hrrp_fy2025', 1, 'raw',        COUNT(*) FROM raw.hrrp_fy2025
    UNION ALL SELECT 'hrrp_fy2025', 2, 'stg',        COUNT(*) FROM stg.hrrp        WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025)
    UNION ALL SELECT 'hrrp_fy2025', 3, 'stg_reject', COUNT(*) FROM stg.reject_hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025)
    UNION ALL SELECT 'hrrp_fy2025', 4, 'dw',         COUNT(*) FROM dw.fact_hrrp        WHERE program_fy = (SELECT MAX(program_fy) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025))
    UNION ALL SELECT 'hrrp_fy2025', 5, 'dw_reject',  COUNT(*) FROM dw.reject_fact_hrrp WHERE program_fy = (SELECT MAX(program_fy) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025))
    UNION ALL SELECT 'hcahps', 1, 'raw',        COUNT(*) FROM raw.hcahps
    UNION ALL SELECT 'hcahps', 2, 'stg',        COUNT(*) FROM stg.hcahps
    UNION ALL SELECT 'hcahps', 3, 'stg_reject', COUNT(*) FROM stg.reject_hcahps
    UNION ALL SELECT 'hcahps', 4, 'dw',         COUNT(*) FROM dw.fact_hcahps
    UNION ALL SELECT 'hcahps', 5, 'dw_reject',  COUNT(*) FROM dw.reject_fact_hcahps
    UNION ALL SELECT 'mspb', 1, 'raw',        COUNT(*) FROM raw.mspb
    UNION ALL SELECT 'mspb', 2, 'stg',        COUNT(*) FROM stg.mspb
    UNION ALL SELECT 'mspb', 3, 'stg_reject', COUNT(*) FROM stg.reject_mspb
    UNION ALL SELECT 'mspb', 4, 'dw',         COUNT(*) FROM dw.fact_mspb
    UNION ALL SELECT 'mspb', 5, 'dw_reject',  COUNT(*) FROM dw.reject_fact_mspb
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
