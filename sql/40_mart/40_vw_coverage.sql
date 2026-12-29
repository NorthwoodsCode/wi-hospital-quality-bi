-- mart.vw_coverage: one row per in-scope hospital x dataset (BUILD_SPEC §10.1, M8).
-- present_flag says whether the dataset carries the hospital; reason explains absence or partial presence:
--   reported                : rows present and at least one ratio reported
--   present_all_suppressed  : rows present, every ratio suppressed
--   critical_access_exempt  : no rows, hospital is a critical access hospital (outside HRRP by design, M8)
--   not_in_file             : no rows, any other hospital type
--   not_in_hospital_file    : the measure file carries the CCN but the general-information file does not (D30)
-- The unplanned-visit dataset (Phase 5) has no exemption rule: a hospital is 'reported', 'present_all_suppressed'
-- or 'not_in_file'. Phase 6 adds the penalty dataset.
CREATE OR ALTER VIEW mart.vw_coverage AS
SELECT
    h.facility_id        AS hospital_id,
    h.facility_name      AS hospital_name,
    h.hospital_type,
    h.is_critical_access,
    CAST('hrrp' AS NVARCHAR(20)) AS dataset,
    CAST(CASE WHEN x.hospital_key IS NULL THEN 0 ELSE 1 END AS BIT) AS present_flag,
    CAST(CASE WHEN x.hospital_key IS NOT NULL AND x.reported > 0 THEN 'reported'
              WHEN x.hospital_key IS NOT NULL                   THEN 'present_all_suppressed'
              WHEN h.is_critical_access = 1                     THEN 'critical_access_exempt'
              ELSE 'not_in_file' END AS NVARCHAR(40))            AS reason,
    x.measures_present,
    x.reported           AS measures_reported
FROM dw.dim_hospital AS h
JOIN mart.scope_states AS sc ON sc.state = h.state
LEFT JOIN (
    SELECT hospital_key, COUNT(*) AS measures_present,
           SUM(CASE WHEN excess_readmission_ratio IS NOT NULL THEN 1 ELSE 0 END) AS reported
    FROM dw.fact_hrrp
    GROUP BY hospital_key
) AS x ON x.hospital_key = h.hospital_key
UNION ALL
SELECT
    r.facility_id,
    MIN(s.facility_name),
    NULL,
    NULL,
    'hrrp',
    CAST(1 AS BIT),
    'not_in_hospital_file',
    COUNT(*),
    SUM(CASE WHEN s.excess_readmission_ratio IS NOT NULL THEN 1 ELSE 0 END)
FROM dw.reject_fact_hrrp AS r
JOIN stg.hrrp AS s ON s._row_num = r._row_num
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
GROUP BY r.facility_id;
GO
