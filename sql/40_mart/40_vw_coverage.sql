-- mart.vw_coverage: one row per in-scope hospital x dataset (BUILD_SPEC §10.1, M8).
-- present_flag says whether the dataset carries the hospital; reason explains absence or partial presence:
--   reported                : rows present and at least one ratio reported
--   present_all_suppressed  : rows present, every ratio suppressed
--   critical_access_exempt  : no rows, hospital is a critical access hospital (outside HRRP by design, M8)
--   not_in_file             : no rows, any other hospital type
--   not_in_hospital_file    : the measure file carries the CCN but the general-information file does not (D30)
-- The unplanned-visit dataset (Phase 5) has no exemption rule: a hospital is 'reported', 'present_all_suppressed'
-- or 'not_in_file'. The payment adjustment file (Phase 6) gives one dataset per program FY, 'penalty_fy<nnnn>':
-- every hospital in it carries a factor, so present means 'reported'; measures_present counts conditions with any
-- eligible discharges and measures_reported those with an ERR. That file has no State column, so a CCN it carries
-- that the general-information file lacks is placed in a state through the HRRP or unplanned-visit file (D50).
-- With a prior HRRP program year loaded from the catalog archive (Phase 7, D58) the HRRP rows are one dataset per
-- program FY: 'hrrp' is the newest FY (mart.scope_settings.current_hrrp_fy, the current catalog file) and
-- 'hrrp_fy<nnnn>' an earlier one, named like its raw table. The HCAHPS survey file (D60) and the MSPB file (D61)
-- have no exemption rule here: both carry critical access hospitals, the MSPB file with every score withheld and a
-- footnote, so such a hospital is 'present_all_suppressed' and its rows say why; absence is 'not_in_file'.
CREATE OR ALTER VIEW mart.vw_coverage AS
SELECT
    h.facility_id        AS hospital_id,
    h.facility_name      AS hospital_name,
    h.hospital_type,
    h.is_critical_access,
    CAST(CASE WHEN fy.program_fy = cur.current_hrrp_fy THEN 'hrrp' ELSE CONCAT('hrrp_fy', fy.program_fy) END AS NVARCHAR(20)) AS dataset,
    CAST(CASE WHEN x.hospital_key IS NULL THEN 0 ELSE 1 END AS BIT) AS present_flag,
    CAST(CASE WHEN x.hospital_key IS NOT NULL AND x.reported > 0 THEN 'reported'
              WHEN x.hospital_key IS NOT NULL                   THEN 'present_all_suppressed'
              WHEN h.is_critical_access = 1                     THEN 'critical_access_exempt'
              ELSE 'not_in_file' END AS NVARCHAR(40))            AS reason,
    x.measures_present,
    x.reported           AS measures_reported
FROM dw.dim_hospital AS h
JOIN mart.scope_states AS sc ON sc.state = h.state
CROSS JOIN (SELECT DISTINCT program_fy FROM dw.fact_hrrp) AS fy
CROSS JOIN (SELECT current_hrrp_fy FROM mart.scope_settings) AS cur
LEFT JOIN (
    SELECT hospital_key, program_fy, COUNT(*) AS measures_present,
           SUM(CASE WHEN excess_readmission_ratio IS NOT NULL THEN 1 ELSE 0 END) AS reported
    FROM dw.fact_hrrp
    GROUP BY hospital_key, program_fy
) AS x ON x.hospital_key = h.hospital_key AND x.program_fy = fy.program_fy
UNION ALL
SELECT
    r.facility_id,
    MIN(s.facility_name),
    NULL,
    NULL,
    CAST(CASE WHEN r.program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings) THEN 'hrrp' ELSE CONCAT('hrrp_fy', r.program_fy) END AS NVARCHAR(20)),
    CAST(1 AS BIT),
    'not_in_hospital_file',
    COUNT(*),
    SUM(CASE WHEN s.excess_readmission_ratio IS NOT NULL THEN 1 ELSE 0 END)
FROM dw.reject_fact_hrrp AS r
JOIN stg.hrrp AS s ON s._row_num = r._row_num AND s.program_fy = r.program_fy
JOIN mart.scope_states AS sc ON sc.state = s.state
WHERE r.reject_reason = 'hospital_not_in_dim'
GROUP BY r.facility_id, r.program_fy
UNION ALL
SELECT
    h.facility_id, h.facility_name, h.hospital_type, h.is_critical_access,
    'hcahps',
    CAST(CASE WHEN x.hospital_key IS NULL THEN 0 ELSE 1 END AS BIT),
    CAST(CASE WHEN x.hospital_key IS NOT NULL AND x.reported > 0 THEN 'reported'
              WHEN x.hospital_key IS NOT NULL                   THEN 'present_all_suppressed'
              ELSE 'not_in_file' END AS NVARCHAR(40)),
    x.measures_present, x.reported
FROM dw.dim_hospital AS h
JOIN mart.scope_states AS sc ON sc.state = h.state
LEFT JOIN (
    SELECT hospital_key, COUNT(*) AS measures_present, SUM(CASE WHEN value IS NOT NULL THEN 1 ELSE 0 END) AS reported
    FROM dw.fact_hcahps
    GROUP BY hospital_key
) AS x ON x.hospital_key = h.hospital_key
UNION ALL
SELECT r.facility_id, MIN(s.facility_name), NULL, NULL, 'hcahps', CAST(1 AS BIT), 'not_in_hospital_file',
       COUNT(*), SUM(CASE WHEN s.value IS NOT NULL THEN 1 ELSE 0 END)
FROM dw.reject_fact_hcahps AS r
JOIN stg.hcahps AS s ON s._row_num = r._row_num
JOIN mart.scope_states AS sc ON sc.state = s.state
WHERE r.reject_reason = 'hospital_not_in_dim'
GROUP BY r.facility_id
UNION ALL
SELECT
    h.facility_id, h.facility_name, h.hospital_type, h.is_critical_access,
    'mspb',
    CAST(CASE WHEN x.hospital_key IS NULL THEN 0 ELSE 1 END AS BIT),
    CAST(CASE WHEN x.hospital_key IS NOT NULL AND x.reported > 0 THEN 'reported'
              WHEN x.hospital_key IS NOT NULL                   THEN 'present_all_suppressed'
              ELSE 'not_in_file' END AS NVARCHAR(40)),
    x.measures_present, x.reported
FROM dw.dim_hospital AS h
JOIN mart.scope_states AS sc ON sc.state = h.state
LEFT JOIN (
    SELECT hospital_key, COUNT(*) AS measures_present, SUM(CASE WHEN score IS NOT NULL THEN 1 ELSE 0 END) AS reported
    FROM dw.fact_mspb
    GROUP BY hospital_key
) AS x ON x.hospital_key = h.hospital_key
UNION ALL
SELECT r.facility_id, MIN(s.facility_name), NULL, NULL, 'mspb', CAST(1 AS BIT), 'not_in_hospital_file',
       COUNT(*), SUM(CASE WHEN s.score IS NOT NULL THEN 1 ELSE 0 END)
FROM dw.reject_fact_mspb AS r
JOIN stg.mspb AS s ON s._row_num = r._row_num
JOIN mart.scope_states AS sc ON sc.state = s.state
WHERE r.reject_reason = 'hospital_not_in_dim'
GROUP BY r.facility_id
UNION ALL
SELECT
    h.facility_id, h.facility_name, h.hospital_type, h.is_critical_access,
    'unplanned',
    CAST(CASE WHEN x.hospital_key IS NULL THEN 0 ELSE 1 END AS BIT),
    CAST(CASE WHEN x.hospital_key IS NOT NULL AND x.reported > 0 THEN 'reported'
              WHEN x.hospital_key IS NOT NULL                   THEN 'present_all_suppressed'
              ELSE 'not_in_file' END AS NVARCHAR(40)),
    x.measures_present, x.reported
FROM dw.dim_hospital AS h
JOIN mart.scope_states AS sc ON sc.state = h.state
LEFT JOIN (
    SELECT hospital_key, COUNT(*) AS measures_present, SUM(CASE WHEN score IS NOT NULL THEN 1 ELSE 0 END) AS reported
    FROM dw.fact_unplanned_visit
    GROUP BY hospital_key
) AS x ON x.hospital_key = h.hospital_key
UNION ALL
SELECT r.facility_id, MIN(s.facility_name), NULL, NULL, 'unplanned', CAST(1 AS BIT), 'not_in_hospital_file',
       COUNT(*), SUM(CASE WHEN s.score IS NOT NULL THEN 1 ELSE 0 END)
FROM dw.reject_fact_unplanned_visit AS r
JOIN stg.unplanned AS s ON s._row_num = r._row_num
JOIN mart.scope_states AS sc ON sc.state = s.state
WHERE r.reject_reason = 'hospital_not_in_dim'
GROUP BY r.facility_id
UNION ALL
SELECT
    h.facility_id, h.facility_name, h.hospital_type, h.is_critical_access,
    CAST(CONCAT('penalty_fy', fy.program_fy) AS NVARCHAR(20)),
    CAST(CASE WHEN p.hospital_key IS NULL THEN 0 ELSE 1 END AS BIT),
    CAST(CASE WHEN p.hospital_key IS NOT NULL THEN 'reported'
              WHEN h.is_critical_access = 1   THEN 'critical_access_exempt'
              ELSE 'not_in_file' END AS NVARCHAR(40)),
    x.measures_present, x.reported
FROM dw.dim_hospital AS h
JOIN mart.scope_states AS sc ON sc.state = h.state
CROSS JOIN (SELECT DISTINCT program_fy FROM dw.fact_hrrp_penalty) AS fy
LEFT JOIN dw.fact_hrrp_penalty AS p ON p.hospital_key = h.hospital_key AND p.program_fy = fy.program_fy
LEFT JOIN (
    SELECT hospital_key, program_fy,
           SUM(CASE WHEN eligible_discharges IS NOT NULL THEN 1 ELSE 0 END) AS measures_present,
           SUM(CASE WHEN err IS NOT NULL THEN 1 ELSE 0 END)                 AS reported
    FROM dw.fact_hrrp_penalty_measure
    GROUP BY hospital_key, program_fy
) AS x ON x.hospital_key = h.hospital_key AND x.program_fy = fy.program_fy
UNION ALL
SELECT r.facility_id, NULL, NULL, NULL, CAST(CONCAT('penalty_fy', r.program_fy) AS NVARCHAR(20)), CAST(1 AS BIT), 'not_in_hospital_file',
       (SELECT SUM(CASE WHEN eligible_discharges IS NOT NULL THEN 1 ELSE 0 END) FROM stg.penalty_measure pm WHERE pm.facility_id = r.facility_id AND pm.program_fy = r.program_fy),
       (SELECT SUM(CASE WHEN err IS NOT NULL THEN 1 ELSE 0 END)                 FROM stg.penalty_measure pm WHERE pm.facility_id = r.facility_id AND pm.program_fy = r.program_fy)
FROM dw.reject_fact_hrrp_penalty AS r
WHERE r.reject_reason = 'hospital_not_in_dim'
  AND EXISTS (SELECT 1 FROM stg.hrrp      AS s JOIN mart.scope_states AS sc ON sc.state = s.state WHERE s.facility_id = r.facility_id
              UNION ALL
              SELECT 1 FROM stg.unplanned AS u JOIN mart.scope_states AS sc ON sc.state = u.state WHERE u.facility_id = r.facility_id);
GO
