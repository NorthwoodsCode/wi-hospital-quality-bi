-- Q07  Which hospitals have no HRRP data for the current program FY, and why?
-- Technique: LEFT JOIN ... IS NULL anti-join from the hospital dimension to the fact, grouped by hospital type,
--   with the reason derived from the type. Grain: one row per hospital type x reason.
-- Caveats: critical access hospitals are outside HRRP, so their absence is expected, not missing data (M8).
--   Hospitals present in the HRRP file but absent from the general-information file are counted separately
--   (they are in dw.reject_fact_hrrp, DEVIATIONS D30) and never given a placeholder dimension row. With a prior
--   program year loaded (D58) only the current FY counts here; a hospital present only in an earlier year has no rows.
DECLARE @state      CHAR(2)  = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);
DECLARE @program_fy SMALLINT = (SELECT current_hrrp_fy FROM mart.scope_settings);

SELECT h.hospital_type,
       CASE WHEN h.is_critical_access = 1 THEN 'critical_access_exempt' ELSE 'not_in_file' END AS reason,
       COUNT(*)                                            AS hospitals_without_hrrp_rows,
       (SELECT COUNT(*) FROM dw.dim_hospital AS t WHERE t.state = @state AND t.hospital_type = h.hospital_type) AS hospitals_of_type_in_state,
       STRING_AGG(h.facility_id, ', ') WITHIN GROUP (ORDER BY h.facility_id) AS facility_ids
FROM dw.dim_hospital AS h
LEFT JOIN dw.fact_hrrp AS f ON f.hospital_key = h.hospital_key AND f.program_fy = @program_fy
WHERE h.state = @state
  AND f.hospital_key IS NULL
GROUP BY h.hospital_type, h.is_critical_access
UNION ALL
SELECT '(not in the general-information file)', 'not_in_hospital_file',
       COUNT(*), NULL,
       STRING_AGG(d.facility_id, ', ') WITHIN GROUP (ORDER BY d.facility_id)
FROM (SELECT DISTINCT r.facility_id
      FROM dw.reject_fact_hrrp AS r
      JOIN stg.hrrp AS s ON s._row_num = r._row_num AND s.program_fy = r.program_fy
      WHERE s.state = @state AND r.program_fy = @program_fy AND r.reject_reason = 'hospital_not_in_dim') AS d
HAVING COUNT(*) > 0
ORDER BY hospitals_without_hrrp_rows DESC, hospital_type;
