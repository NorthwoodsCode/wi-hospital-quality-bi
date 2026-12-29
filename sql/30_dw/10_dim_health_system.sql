-- dw.dim_health_system: one row per system name from the committed seed map (BUILD_SPEC §6.4), plus the
-- two fixed rows 'Independent' (a human confirmed no system) and 'Unreviewed' (nobody has looked yet).
-- mapping_source on the system row is the earliest-sorting source among its hospitals; the per-hospital
-- source lives on dim_hospital.system_mapping_source.
WITH seed AS (
    SELECT NULLIF(LTRIM(RTRIM(health_system_name)), '') AS health_system_name,
           NULLIF(LTRIM(RTRIM(mapping_source)), '')     AS mapping_source,
           TRY_CONVERT(date, NULLIF(LTRIM(RTRIM(verified_date)), ''), 23) AS verified_date
    FROM raw.seed_health_system_map
)
INSERT INTO dw.dim_health_system (health_system_name, mapping_source, verified_date)
SELECT health_system_name, MIN(ISNULL(mapping_source, 'none')), MAX(verified_date)
FROM seed
WHERE health_system_name IS NOT NULL
GROUP BY health_system_name;

IF NOT EXISTS (SELECT 1 FROM dw.dim_health_system WHERE health_system_name = N'Unreviewed')
    INSERT INTO dw.dim_health_system (health_system_name, mapping_source) VALUES (N'Unreviewed', N'none');
IF NOT EXISTS (SELECT 1 FROM dw.dim_health_system WHERE health_system_name = N'Independent')
    INSERT INTO dw.dim_health_system (health_system_name, mapping_source) VALUES (N'Independent', N'none');
