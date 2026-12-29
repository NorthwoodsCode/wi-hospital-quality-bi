-- mart.vw_system_scorecard: one row per health system x HRRP measure x program FY over in-scope hospitals.
-- Discharge-weighted mean next to the simple mean (M9: descriptive, not a CMS measure). The weighted mean
-- can only use hospitals whose discharge count is published; hospitals_in_weighted_mean says how many.
CREATE OR ALTER VIEW mart.vw_system_scorecard AS
SELECT
    hs.health_system_name                                           AS health_system,
    hs.mapping_source                                               AS system_mapping_source,
    m.measure_id,
    m.condition_code,
    f.program_fy,
    p.period_label,
    COUNT(*)                                                        AS hospitals_with_rows,
    SUM(CASE WHEN f.excess_readmission_ratio IS NOT NULL THEN 1 ELSE 0 END)                             AS hospitals_reporting,
    SUM(CASE WHEN f.excess_readmission_ratio IS NOT NULL AND f.discharges IS NOT NULL THEN 1 ELSE 0 END) AS hospitals_in_weighted_mean,
    CAST(SUM(CASE WHEN f.excess_readmission_ratio IS NOT NULL THEN f.excess_readmission_ratio * f.discharges END)
         / NULLIF(SUM(CASE WHEN f.excess_readmission_ratio IS NOT NULL THEN f.discharges END), 0) AS DECIMAL(6,4)) AS weighted_ratio,
    CAST(AVG(f.excess_readmission_ratio) AS DECIMAL(6,4))           AS simple_mean_ratio,
    SUM(CASE WHEN f.excess_flag = 1 THEN 1 ELSE 0 END)              AS count_above_1,
    SUM(CASE WHEN f.excess_readmission_ratio IS NOT NULL THEN f.discharges END) AS discharges_in_weighted_mean,
    CAST('descriptive, not a CMS measure (M9)' AS NVARCHAR(60))     AS note
FROM dw.fact_hrrp AS f
JOIN dw.dim_hospital      AS h  ON h.hospital_key = f.hospital_key
JOIN dw.dim_health_system AS hs ON hs.health_system_key = h.health_system_key
JOIN dw.dim_measure       AS m  ON m.measure_key = f.measure_key
JOIN dw.dim_period        AS p  ON p.period_key = f.period_key
JOIN mart.scope_states    AS sc ON sc.state = h.state
WHERE m.measure_family = 'HRRP'
GROUP BY hs.health_system_name, hs.mapping_source, m.measure_id, m.condition_code, f.program_fy, p.period_label;
GO
