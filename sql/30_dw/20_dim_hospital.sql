-- dw.dim_hospital: one row per CCN, national, from stg.hgi. The health system comes from the seed map;
-- any hospital without a row there (out of scope, or not yet reviewed) is 'Unreviewed' (BUILD_SPEC §6.4).

-- The seed map is a committed file; refuse an id that cannot be a CCN or that appears twice after padding,
-- rather than truncating or failing later with a bare UNIQUE violation.
IF EXISTS (SELECT 1 FROM raw.seed_health_system_map WHERE LEN(LTRIM(RTRIM(facility_id))) > 6)
BEGIN
    DECLARE @bad NVARCHAR(200) = (SELECT TOP 1 facility_id FROM raw.seed_health_system_map WHERE LEN(LTRIM(RTRIM(facility_id))) > 6);
    DECLARE @m0 NVARCHAR(300) = CONCAT('data/seed/health_system_map.csv: facility_id longer than six characters: ', @bad);
    THROW 50012, @m0, 1;
END;
IF EXISTS (SELECT 1 FROM raw.seed_health_system_map
           GROUP BY RIGHT(REPLICATE('0', 6) + UPPER(LTRIM(RTRIM(facility_id))), 6) HAVING COUNT(*) > 1)
BEGIN
    DECLARE @dup NVARCHAR(200) = (SELECT TOP 1 RIGHT(REPLICATE('0', 6) + UPPER(LTRIM(RTRIM(facility_id))), 6) FROM raw.seed_health_system_map
                                  GROUP BY RIGHT(REPLICATE('0', 6) + UPPER(LTRIM(RTRIM(facility_id))), 6) HAVING COUNT(*) > 1);
    DECLARE @m1 NVARCHAR(300) = CONCAT('data/seed/health_system_map.csv: facility_id appears twice: ', @dup);
    THROW 50013, @m1, 1;
END;

-- Overrides win (§6.4 step 3), and they win through `make seedmap`: every override row must already be in the
-- map with the same system and source, or the map is stale and the H2 decision would be silently lost.
IF EXISTS (
    SELECT 1
    FROM raw.seed_health_system_overrides AS o
    LEFT JOIN raw.seed_health_system_map AS m
      ON RIGHT(REPLICATE('0', 6) + UPPER(LTRIM(RTRIM(m.facility_id))), 6) = RIGHT(REPLICATE('0', 6) + UPPER(LTRIM(RTRIM(o.facility_id))), 6)
    WHERE m.facility_id IS NULL
       OR LTRIM(RTRIM(m.health_system_name)) <> LTRIM(RTRIM(o.health_system_name))
       OR LTRIM(RTRIM(m.mapping_source)) <> LTRIM(RTRIM(o.mapping_source)))
BEGIN
    THROW 50014, 'data/seed/health_system_overrides.csv has a row the map does not reflect; run `make seedmap`, then `make load` and `make transform`', 1;
END;

WITH seed AS (
    SELECT RIGHT(REPLICATE('0', 6) + UPPER(LTRIM(RTRIM(facility_id))), 6)   AS facility_id,
           NULLIF(LTRIM(RTRIM(health_system_name)), '')                     AS health_system_name,
           NULLIF(LTRIM(RTRIM(mapping_source)), '')                         AS mapping_source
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
    CASE WHEN s.health_system_name IS NULL THEN 'none' ELSE ISNULL(s.mapping_source, 'none') END   -- 'Unreviewed' always has source none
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
