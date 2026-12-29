-- mart.vw_unplanned_visits: one row per in-scope hospital x unplanned-visit measure x period (BUILD_SPEC §10.1).
-- CMS publishes the interval and the comparison category, so those are preferred over any home-made statistic
-- (M10); the footnote texts are joined through STRING_SPLIT on the raw code string (R7).
CREATE OR ALTER VIEW mart.vw_unplanned_visits AS
SELECT
    h.facility_id                 AS hospital_id,
    h.facility_name               AS hospital_name,
    h.state,
    hs.health_system_name         AS health_system,
    h.is_critical_access,
    m.measure_id,
    m.measure_name,
    m.condition_code,
    m.unit,
    p.period_label,
    p.start_date                  AS period_start,
    p.end_date                    AS period_end,
    f.score,
    f.lower_estimate,
    f.higher_estimate,
    f.denominator,
    f.patients,
    f.patients_returned,
    f.comparison_category,
    f.comparison_label,
    CAST(CASE WHEN f.score IS NOT NULL THEN 1 ELSE 0 END AS BIT) AS reported_flag,
    f.not_reported_reason,
    f.footnote_codes,
    ft.footnote_texts
FROM dw.fact_unplanned_visit AS f
JOIN dw.dim_hospital      AS h  ON h.hospital_key = f.hospital_key
JOIN dw.dim_health_system AS hs ON hs.health_system_key = h.health_system_key
JOIN dw.dim_measure       AS m  ON m.measure_key = f.measure_key
JOIN dw.dim_period        AS p  ON p.period_key = f.period_key
JOIN mart.scope_states    AS sc ON sc.state = h.state
OUTER APPLY (
    SELECT STRING_AGG(CONCAT(d.footnote_code, ': ', d.footnote_text), ' | ') WITHIN GROUP (ORDER BY d.footnote_code) AS footnote_texts
    FROM STRING_SPLIT(f.footnote_codes, ',') AS s
    JOIN dw.dim_footnote AS d ON d.footnote_code = LTRIM(RTRIM(s.value))
) AS ft;
GO
