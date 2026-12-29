-- Q04  One row per hospital, six measures across.
-- Technique: conditional aggregation pivot (MAX(CASE WHEN condition = ... THEN ratio END)) with a count of
--   measures above 1.0 and a count of measures reported. Grain: one row per hospital.
-- Caveats: a NULL cell is a suppressed or not-reported result, not a zero. Counts above 1.0 are out of the
--   measures the hospital reports, so compare hospitals with similar measures_reported (M1, M2).
DECLARE @state      CHAR(2)  = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);
DECLARE @program_fy SMALLINT = (SELECT MAX(program_fy) FROM dw.fact_hrrp);

SELECT h.facility_id, h.facility_name,
       MAX(CASE WHEN m.condition_code = 'AMI'     THEN f.excess_readmission_ratio END) AS ami,
       MAX(CASE WHEN m.condition_code = 'CABG'    THEN f.excess_readmission_ratio END) AS cabg,
       MAX(CASE WHEN m.condition_code = 'COPD'    THEN f.excess_readmission_ratio END) AS copd,
       MAX(CASE WHEN m.condition_code = 'HF'      THEN f.excess_readmission_ratio END) AS hf,
       MAX(CASE WHEN m.condition_code = 'HIPKNEE' THEN f.excess_readmission_ratio END) AS hip_knee,
       MAX(CASE WHEN m.condition_code = 'PN'      THEN f.excess_readmission_ratio END) AS pn,
       SUM(CASE WHEN f.excess_readmission_ratio IS NOT NULL THEN 1 ELSE 0 END) AS measures_reported,
       SUM(CASE WHEN f.excess_flag = 1 THEN 1 ELSE 0 END)                      AS measures_above_1,
       SUM(CASE WHEN f.low_volume_flag = 1 THEN 1 ELSE 0 END)                  AS measures_low_volume
FROM dw.fact_hrrp AS f
JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key
JOIN dw.dim_measure  AS m ON m.measure_key  = f.measure_key
WHERE h.state = @state
  AND f.program_fy = @program_fy
  AND m.measure_family = 'HRRP'
GROUP BY h.facility_id, h.facility_name
ORDER BY measures_above_1 DESC, measures_reported DESC, h.facility_id;
