-- Q12  Did every row survive the pipeline?
-- Technique: per-source COUNT(*) across layers in one result. Two identities must hold (R12, T5):
--   raw = stg + stg rejects, and stg = dw + dw rejects (dimensions have no reject path: stg = dw).
-- Grain: one row per source. The payment adjustment files are one source per program FY; they share stg.penalty
--   and dw.fact_hrrp_penalty, split by program_fy (staging rejects by _source_file, since their FY may be unparsed).
--   The HRRP ratio files are likewise one source per program FY (raw.hrrp, the current catalog file, and
--   raw.hrrp_fy2025 from the catalog archive, D58): they share stg.hrrp and dw.fact_hrrp, split by _source_file in
--   staging (one file per raw table, asserted in staging, so a scalar lookup) and by the program FY each file carries in dw.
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
       (SELECT COUNT(*) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp)),
       (SELECT COUNT(*) FROM stg.reject_hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp)),
       (SELECT COUNT(*) FROM raw.hrrp) - (SELECT COUNT(*) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp))
                                        - (SELECT COUNT(*) FROM stg.reject_hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp)),
       (SELECT COUNT(*) FROM dw.fact_hrrp WHERE program_fy = (SELECT MAX(program_fy) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp))),
       (SELECT COUNT(*) FROM dw.reject_fact_hrrp WHERE program_fy = (SELECT MAX(program_fy) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp))),
       (SELECT COUNT(*) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp)) - (SELECT COUNT(*) FROM dw.fact_hrrp WHERE program_fy = (SELECT MAX(program_fy) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp)))
                                                                   - (SELECT COUNT(*) FROM dw.reject_fact_hrrp WHERE program_fy = (SELECT MAX(program_fy) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp)))
UNION ALL
SELECT 'hrrp_fy2025',
       (SELECT COUNT(*) FROM raw.hrrp_fy2025),
       (SELECT COUNT(*) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025)),
       (SELECT COUNT(*) FROM stg.reject_hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025)),
       (SELECT COUNT(*) FROM raw.hrrp_fy2025) - (SELECT COUNT(*) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025))
                                        - (SELECT COUNT(*) FROM stg.reject_hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025)),
       (SELECT COUNT(*) FROM dw.fact_hrrp WHERE program_fy = (SELECT MAX(program_fy) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025))),
       (SELECT COUNT(*) FROM dw.reject_fact_hrrp WHERE program_fy = (SELECT MAX(program_fy) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025))),
       (SELECT COUNT(*) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025)) - (SELECT COUNT(*) FROM dw.fact_hrrp WHERE program_fy = (SELECT MAX(program_fy) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025)))
                                                                   - (SELECT COUNT(*) FROM dw.reject_fact_hrrp WHERE program_fy = (SELECT MAX(program_fy) FROM stg.hrrp WHERE _source_file = (SELECT MAX(_source_file) FROM raw.hrrp_fy2025)))
UNION ALL
SELECT 'hcahps',
       (SELECT COUNT(*) FROM raw.hcahps),
       (SELECT COUNT(*) FROM stg.hcahps),
       (SELECT COUNT(*) FROM stg.reject_hcahps),
       (SELECT COUNT(*) FROM raw.hcahps) - (SELECT COUNT(*) FROM stg.hcahps) - (SELECT COUNT(*) FROM stg.reject_hcahps),
       (SELECT COUNT(*) FROM dw.fact_hcahps),
       (SELECT COUNT(*) FROM dw.reject_fact_hcahps),
       (SELECT COUNT(*) FROM stg.hcahps) - (SELECT COUNT(*) FROM dw.fact_hcahps) - (SELECT COUNT(*) FROM dw.reject_fact_hcahps)
UNION ALL
SELECT 'mspb',
       (SELECT COUNT(*) FROM raw.mspb),
       (SELECT COUNT(*) FROM stg.mspb),
       (SELECT COUNT(*) FROM stg.reject_mspb),
       (SELECT COUNT(*) FROM raw.mspb) - (SELECT COUNT(*) FROM stg.mspb) - (SELECT COUNT(*) FROM stg.reject_mspb),
       (SELECT COUNT(*) FROM dw.fact_mspb),
       (SELECT COUNT(*) FROM dw.reject_fact_mspb),
       (SELECT COUNT(*) FROM stg.mspb) - (SELECT COUNT(*) FROM dw.fact_mspb) - (SELECT COUNT(*) FROM dw.reject_fact_mspb)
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
