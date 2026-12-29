-- mart.vw_mspb: one row per in-scope hospital x MSPB measure x period (Phase 7, D61). score is the hospital's
-- risk-adjusted Medicare spending per episode around an inpatient stay divided by the national median CMS computes,
-- so 1.0 is that median by construction and a lower score is less spending; score_above_one_flag reads the 1.0 line.
-- State and national comparison values are precomputed here: state_median and national_median are medians of the
-- PUBLISHED scores over reporting hospitals (a different statistic from CMS's 1.0, which they need not equal),
-- state_rank 1 = lowest score among state peers, national_percentile = share of national reporting hospitals with a
-- lower score, national_quartile 1 = lowest quarter. State peers are same-state hospitals in the file, not CMS peer
-- groups (M3). Footnote texts are joined as in vw_unplanned_visits (R7).
CREATE OR ALTER VIEW mart.vw_mspb AS
WITH base AS (
    SELECT
        h.facility_id, h.facility_name, h.state, h.is_critical_access, hs.health_system_name,
        m.measure_id, m.measure_name, m.unit, p.period_label, p.start_date, p.end_date,
        f.score, f.not_reported_reason, f.footnote_codes,
        CASE WHEN f.score IS NOT NULL THEN 1 ELSE 0 END AS reported
    FROM dw.fact_mspb AS f
    JOIN dw.dim_hospital      AS h  ON h.hospital_key = f.hospital_key
    JOIN dw.dim_health_system AS hs ON hs.health_system_key = h.health_system_key
    JOIN dw.dim_measure       AS m  ON m.measure_key = f.measure_key
    JOIN dw.dim_period        AS p  ON p.period_key = f.period_key
    WHERE m.measure_family = 'MSPB'
),
stats AS (
    SELECT
        b.*,
        CASE WHEN reported = 1 THEN DENSE_RANK() OVER (PARTITION BY state, measure_id, period_label, reported ORDER BY score) END AS state_rank,
        SUM(reported)                                    OVER (PARTITION BY state, measure_id, period_label) AS state_peer_n,
        PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY score) OVER (PARTITION BY state, measure_id, period_label) AS state_median,
        SUM(reported)                                    OVER (PARTITION BY measure_id, period_label) AS national_peer_n,
        PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY score) OVER (PARTITION BY measure_id, period_label) AS national_median,
        CASE WHEN reported = 1 THEN PERCENT_RANK() OVER (PARTITION BY measure_id, period_label, reported ORDER BY score) END AS national_pct_rank,
        CASE WHEN reported = 1 THEN NTILE(4)       OVER (PARTITION BY measure_id, period_label, reported ORDER BY score, facility_id) END AS national_quartile   -- ties at a boundary split by CCN
    FROM base AS b
)
SELECT
    st.facility_id                                   AS hospital_id,
    st.facility_name                                 AS hospital_name,
    st.state,
    st.health_system_name                            AS health_system,
    st.is_critical_access,
    st.measure_id,
    st.measure_name,
    st.unit,
    st.period_label,
    st.start_date                                    AS period_start,
    st.end_date                                      AS period_end,
    st.score,
    CAST(st.reported AS BIT)                         AS reported_flag,
    st.not_reported_reason,
    CAST(CASE WHEN st.score IS NULL THEN NULL WHEN st.score > 1.0 THEN 1 ELSE 0 END AS BIT) AS score_above_one_flag,   -- 1.0 = the national median by CMS's construction
    st.footnote_codes,
    ft.footnote_texts,
    st.state_rank,                                   -- 1 = lowest score among state peers
    st.state_peer_n,
    CAST(st.state_median    AS DECIMAL(6,3))         AS state_median,
    st.national_peer_n,
    CAST(st.national_median AS DECIMAL(6,3))         AS national_median,
    CAST(st.national_pct_rank * 100 AS DECIMAL(5,1)) AS national_percentile,   -- share of national reporting hospitals with a lower score
    st.national_quartile,                            -- 1 = lowest quarter of scores nationally, 4 = highest
    CAST('state peers: same-state hospitals reporting the measure, not CMS peer groups (M3)' AS NVARCHAR(100)) AS rank_basis
FROM stats AS st
OUTER APPLY (
    SELECT STRING_AGG(CONCAT(LTRIM(RTRIM(s.value)), ': ', ISNULL(d.footnote_text, '(code not in the footnote crosswalk)')), ' | ')
           WITHIN GROUP (ORDER BY TRY_CONVERT(INT, LTRIM(RTRIM(s.value))), LTRIM(RTRIM(s.value))) AS footnote_texts
    FROM STRING_SPLIT(st.footnote_codes, ',') AS s
    LEFT JOIN dw.dim_footnote AS d ON d.footnote_code = LTRIM(RTRIM(s.value))
    WHERE LTRIM(RTRIM(s.value)) <> ''
) AS ft
WHERE st.state IN (SELECT state FROM mart.scope_states);
GO
