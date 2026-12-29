-- Q06  Which results rest on small volumes?
-- Technique: threshold filter against settings.low_volume_threshold with the share of rows flagged, per measure.
--   Grain: one row per measure.
-- Caveats: a NULL discharge count is unknown volume, not low volume; CMS withholds the count when the readmission
--   count is too few to report, and those rows still carry a ratio. Low-volume rows are flagged, shown, and left
--   out of peer statistics (M2).
DECLARE @state      CHAR(2)  = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);
DECLARE @program_fy SMALLINT = (SELECT MAX(program_fy) FROM dw.fact_hrrp);
DECLARE @threshold  INT      = (SELECT low_volume_threshold FROM mart.scope_settings);

SELECT m.condition_code,
       @threshold                                                                       AS low_volume_threshold,
       COUNT(*)                                                                         AS hospital_rows,
       SUM(CASE WHEN f.excess_readmission_ratio IS NOT NULL THEN 1 ELSE 0 END)          AS rows_with_ratio,
       SUM(CASE WHEN f.discharges IS NOT NULL THEN 1 ELSE 0 END)                        AS rows_with_discharges,
       SUM(CASE WHEN f.discharges IS NULL AND f.excess_readmission_ratio IS NOT NULL THEN 1 ELSE 0 END) AS ratio_with_unknown_volume,
       SUM(CASE WHEN f.low_volume_flag = 1 THEN 1 ELSE 0 END)                           AS rows_low_volume,
       SUM(CASE WHEN f.low_volume_flag = 1 AND f.excess_readmission_ratio IS NOT NULL THEN 1 ELSE 0 END) AS low_volume_with_ratio,
       CAST(100.0 * SUM(CASE WHEN f.low_volume_flag = 1 THEN 1 ELSE 0 END)
            / NULLIF(SUM(CASE WHEN f.discharges IS NOT NULL THEN 1 ELSE 0 END), 0) AS DECIMAL(5,1)) AS pct_low_volume_of_known,
       MIN(f.discharges)                                                                AS min_discharges,
       MAX(f.discharges)                                                                AS max_discharges
FROM dw.fact_hrrp AS f
JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key
JOIN dw.dim_measure  AS m ON m.measure_key  = f.measure_key
WHERE h.state = @state
  AND f.program_fy = @program_fy
  AND m.measure_family = 'HRRP'
GROUP BY m.condition_code
ORDER BY m.condition_code;
