-- mart.vw_hospital: one row per in-scope hospital (BUILD_SPEC §10.1).
CREATE OR ALTER VIEW mart.vw_hospital AS
SELECT
    h.facility_id            AS hospital_id,
    h.facility_name          AS hospital_name,
    h.city,
    h.county,
    h.state,
    h.zip_code,
    h.hospital_type,
    h.is_critical_access,
    h.ownership,
    h.has_emergency_services,
    h.overall_rating,
    hs.health_system_name    AS health_system,
    h.system_mapping_source,
    CAST(CASE WHEN x.hospital_key IS NULL THEN 0 ELSE 1 END AS BIT) AS has_hrrp_rows,
    CAST(CASE WHEN u.hospital_key IS NULL THEN 0 ELSE 1 END AS BIT) AS has_unplanned_rows,
    CAST(CASE WHEN pn.hospital_key IS NULL THEN 0 ELSE 1 END AS BIT) AS has_penalty_rows,
    CAST(CASE WHEN hc.hospital_key IS NULL THEN 0 ELSE 1 END AS BIT) AS has_hcahps_rows,
    CAST(CASE WHEN ms.hospital_key IS NULL THEN 0 ELSE 1 END AS BIT) AS has_mspb_rows
FROM dw.dim_hospital AS h
JOIN dw.dim_health_system AS hs ON hs.health_system_key = h.health_system_key
JOIN mart.scope_states    AS sc ON sc.state = h.state
LEFT JOIN (SELECT DISTINCT hospital_key FROM dw.fact_hrrp)            AS x ON x.hospital_key = h.hospital_key
LEFT JOIN (SELECT DISTINCT hospital_key FROM dw.fact_unplanned_visit) AS u ON u.hospital_key = h.hospital_key
LEFT JOIN (SELECT DISTINCT hospital_key FROM dw.fact_hrrp_penalty)     AS pn ON pn.hospital_key = h.hospital_key
LEFT JOIN (SELECT DISTINCT hospital_key FROM dw.fact_hcahps)           AS hc ON hc.hospital_key = h.hospital_key
LEFT JOIN (SELECT DISTINCT hospital_key FROM dw.fact_mspb)             AS ms ON ms.hospital_key = h.hospital_key;
GO
