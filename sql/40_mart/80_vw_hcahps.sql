-- mart.vw_hcahps: one row per in-scope hospital x HCAHPS measure x period (Phase 7, D60). value is the row's own
-- measure, as measure_type says: stars (1-5), an answer percentage, or a linear mean score. State and national
-- comparison values are precomputed here so no BI tool needs the database: the medians are over hospitals that
-- report the measure; state_rank runs in the measure's favourable direction (1 = most favourable among state
-- peers) and is NULL for a middle answer, which has no favourable direction; national_percentile is the share
-- of national reporting hospitals with a lower value, whatever the direction. State peers are same-state hospitals
-- in the file, not CMS peer groups (M3). Star ratings are CMS's own summary of the linear scores; the survey
-- counts are hospital-level and repeat on every row. Footnote texts are joined as in vw_unplanned_visits (R7).
CREATE OR ALTER VIEW mart.vw_hcahps AS
WITH base AS (
    SELECT
        h.facility_id, h.facility_name, h.state, h.is_critical_access, hs.health_system_name,
        m.measure_id, m.measure_name, m.measure_short_name, m.condition_code AS question_group, m.measure_type, m.unit, m.better_direction,
        p.period_label, p.start_date, p.end_date,
        f.value, f.not_reported_reason, f.completed_surveys, f.completed_surveys_reason, f.response_rate_pct, f.response_rate_reason,
        f.footnote_codes, f.surveys_footnote_codes,
        CASE WHEN f.value IS NOT NULL THEN 1 ELSE 0 END AS reported
    FROM dw.fact_hcahps AS f
    JOIN dw.dim_hospital      AS h  ON h.hospital_key = f.hospital_key
    JOIN dw.dim_health_system AS hs ON hs.health_system_key = h.health_system_key
    JOIN dw.dim_measure       AS m  ON m.measure_key = f.measure_key
    JOIN dw.dim_period        AS p  ON p.period_key = f.period_key
    WHERE m.measure_family = 'HCAHPS'
),
stats AS (
    SELECT
        b.*,
        CASE WHEN reported = 1 AND better_direction = 'higher'
             THEN DENSE_RANK() OVER (PARTITION BY state, measure_id, period_label, reported ORDER BY value DESC)
             WHEN reported = 1 AND better_direction = 'lower'
             THEN DENSE_RANK() OVER (PARTITION BY state, measure_id, period_label, reported ORDER BY value ASC) END AS state_rank,
        SUM(reported)                                    OVER (PARTITION BY state, measure_id, period_label) AS state_peer_n,
        PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY value) OVER (PARTITION BY state, measure_id, period_label) AS state_median,
        SUM(reported)                                    OVER (PARTITION BY measure_id, period_label) AS national_peer_n,
        PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY value) OVER (PARTITION BY measure_id, period_label) AS national_median,
        CASE WHEN reported = 1 THEN PERCENT_RANK() OVER (PARTITION BY measure_id, period_label, reported ORDER BY value) END AS national_pct_rank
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
    st.measure_short_name,
    st.question_group,
    st.measure_type,
    st.unit,
    st.better_direction,
    st.period_label,
    st.start_date                                    AS period_start,
    st.end_date                                      AS period_end,
    st.value,
    CAST(st.reported AS BIT)                         AS reported_flag,
    st.not_reported_reason,
    st.completed_surveys,
    st.completed_surveys_reason,
    st.response_rate_pct,
    st.response_rate_reason,
    st.footnote_codes,
    st.surveys_footnote_codes,
    ft.footnote_texts,
    st.state_rank,                                   -- 1 = most favourable among state peers; NULL for a middle answer or a missing value
    st.state_peer_n,
    CAST(st.state_median    AS DECIMAL(5,1))         AS state_median,
    st.national_peer_n,
    CAST(st.national_median AS DECIMAL(5,1))         AS national_median,
    CAST(st.national_pct_rank * 100 AS DECIMAL(5,1)) AS national_percentile,   -- share of national reporting hospitals with a lower value
    CAST('state peers: same-state hospitals reporting the measure, ranked in its favourable direction, not CMS peer groups (M3)' AS NVARCHAR(130)) AS rank_basis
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
