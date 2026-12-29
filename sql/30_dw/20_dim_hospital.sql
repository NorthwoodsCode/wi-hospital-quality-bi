-- dw.dim_hospital: one row per CCN, national, from stg.hgi. The health system comes from the seed map;
-- any hospital without a row there (out of scope, or not yet reviewed) is 'Unreviewed' (BUILD_SPEC §6.4).
WITH seed AS (
    SELECT RIGHT(REPLICATE('0', 6) + LTRIM(RTRIM(facility_id)), 6)   AS facility_id,
           NULLIF(LTRIM(RTRIM(health_system_name)), '')              AS health_system_name,
           NULLIF(LTRIM(RTRIM(mapping_source)), '')                  AS mapping_source
    FROM raw.seed_health_system_map
    WHERE NULLIF(LTRIM(RTRIM(facility_id)), '') IS NOT NULL
)
INSERT INTO dw.dim_hospital (
    facility_id, facility_name, city, state, zip_code, county, hospital_type, ownership,
    has_emergency_services, overall_rating, is_critical_access, health_system_key, system_mapping_source)
SELECT
    h.facility_id, h.facility_name, h.city, h.state, h.zip_code, h.county, h.hospital_type, h.ownership,
    h.has_emergency_services, h.overall_rating, h.is_critical_access,
    hs.health_system_key,
    ISNULL(s.mapping_source, 'none')
FROM stg.hgi AS h
LEFT JOIN seed AS s ON s.facility_id = h.facility_id
JOIN dw.dim_health_system AS hs ON hs.health_system_name = ISNULL(s.health_system_name, N'Unreviewed')
ORDER BY h.facility_id;

-- Every staged hospital must have become a dimension row (R12 for the dimension path).
DECLARE @stg INT = (SELECT COUNT(*) FROM stg.hgi), @dim INT = (SELECT COUNT(*) FROM dw.dim_hospital);
IF @stg <> @dim
BEGIN
    DECLARE @m NVARCHAR(200) = CONCAT('dw.dim_hospital has ', @dim, ' rows but stg.hgi has ', @stg);
    THROW 50010, @m, 1;
END;
