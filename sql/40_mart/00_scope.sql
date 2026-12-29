-- mart: flat semantic views scoped to settings.states (BUILD_SPEC §10.1). dw stays national; the scope and the
-- thresholds are read from stg.settings, which `hqbi transform` writes from config/settings.yml, never typed here.
CREATE OR ALTER VIEW mart.scope_states AS
SELECT LTRIM(RTRIM(s.value)) AS state
FROM stg.settings AS st
CROSS APPLY STRING_SPLIT(st.value, ',') AS s
WHERE st.[key] = 'states';
GO
CREATE OR ALTER VIEW mart.scope_settings AS
SELECT
    CAST((SELECT value FROM stg.settings WHERE [key] = 'low_volume_threshold')     AS INT)          AS low_volume_threshold,
    CAST((SELECT value FROM stg.settings WHERE [key] = 'min_peers_for_z')          AS INT)          AS min_peers_for_z,
    CAST((SELECT value FROM stg.settings WHERE [key] = 'outlier_fence_multiplier') AS DECIMAL(4,2)) AS outlier_fence_multiplier;
GO
