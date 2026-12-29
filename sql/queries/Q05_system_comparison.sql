-- Q05  How do health systems compare?
-- Technique: GROUP BY system with a discharge-weighted mean (SUM(ratio x discharges) / SUM(discharges)) next to the
--   simple mean of hospital ratios, for one condition. Grain: one row per health system.
-- Caveats: system figures are descriptive, not a CMS measure (M9). The weighted mean uses only hospitals whose
--   discharge count is published; hospitals_in_weighted_mean says how many. Until the H2 review is done every
--   hospital may sit under 'Unreviewed', which is then one row here (DEVIATIONS D28).
DECLARE @state      CHAR(2)      = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);
DECLARE @program_fy SMALLINT     = (SELECT MAX(program_fy) FROM dw.fact_hrrp);
DECLARE @condition  NVARCHAR(20) = 'HF';

SELECT hs.health_system_name AS health_system,
       hs.mapping_source     AS system_mapping_source,
       COUNT(*)                                                                 AS hospitals_with_rows,
       SUM(CASE WHEN f.excess_readmission_ratio IS NOT NULL THEN 1 ELSE 0 END)  AS hospitals_reporting,
       SUM(CASE WHEN f.excess_readmission_ratio IS NOT NULL AND f.discharges IS NOT NULL THEN 1 ELSE 0 END) AS hospitals_in_weighted_mean,
       CAST(SUM(CASE WHEN f.excess_readmission_ratio IS NOT NULL THEN f.excess_readmission_ratio * f.discharges END)
            / NULLIF(SUM(CASE WHEN f.excess_readmission_ratio IS NOT NULL THEN f.discharges END), 0) AS DECIMAL(6,4)) AS weighted_ratio,
       CAST(AVG(f.excess_readmission_ratio) AS DECIMAL(6,4))                    AS simple_mean_ratio,
       SUM(CASE WHEN f.excess_flag = 1 THEN 1 ELSE 0 END)                       AS count_above_1,
       'descriptive, not a CMS measure (M9)'                                    AS note
FROM dw.fact_hrrp AS f
JOIN dw.dim_hospital      AS h  ON h.hospital_key = f.hospital_key
JOIN dw.dim_health_system AS hs ON hs.health_system_key = h.health_system_key
JOIN dw.dim_measure       AS m  ON m.measure_key = f.measure_key
WHERE h.state = @state
  AND f.program_fy = @program_fy
  AND m.measure_family = 'HRRP' AND m.condition_code = @condition
GROUP BY hs.health_system_name, hs.mapping_source
ORDER BY weighted_ratio DESC, health_system;
