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
    CAST((SELECT value FROM stg.settings WHERE [key] = 'outlier_fence_multiplier') AS DECIMAL(4,2)) AS outlier_fence_multiplier,
    CAST((SELECT value FROM stg.settings WHERE [key] = 'method_break_after_fy')    AS SMALLINT)     AS method_break_after_fy,
    CAST((SELECT value FROM stg.settings WHERE [key] = 'penalty_recompute_tolerance_pct') AS DECIMAL(6,4)) AS penalty_recompute_tolerance_pct,   -- M12: the recomputed reduction 'matches' the published one within this many percentage points
    (SELECT MAX(program_fy) FROM dw.fact_hrrp)                                                       AS current_hrrp_fy;   -- the newest HRRP program FY loaded (D58): single-year findings read this year
GO
-- The settings the mart read, as one exportable row (only vw_* views are exported). The rendered preview and the
-- build sheet show the recompute tolerance beside the M12 check from this file, from the same run as the other
-- exports, never from a typed constant.
CREATE OR ALTER VIEW mart.vw_scope_settings AS
SELECT
    (SELECT STRING_AGG(state, ',') WITHIN GROUP (ORDER BY state) FROM mart.scope_states) AS states,
    s.low_volume_threshold,
    s.min_peers_for_z,
    s.outlier_fence_multiplier,
    s.method_break_after_fy,
    s.penalty_recompute_tolerance_pct,
    s.current_hrrp_fy
FROM mart.scope_settings AS s;
GO
-- The M5 method break (Phase 7, D58): from the first program FY after settings.method_break_after_fy CMS computes
-- the HRRP ratio over a shorter performance period and a different population, so ratios on the two sides are
-- not compared like for like. vw_hrrp_trend flags a year pair that straddles it; the dashboard draws the marker.
CREATE OR ALTER VIEW mart.method_breaks AS
SELECT
    CAST(value AS SMALLINT)     AS last_fy_before_break,
    CAST(value AS SMALLINT) + 1 AS first_fy_after_break,
    CAST(CONCAT('M5: from program FY ', CAST(value AS SMALLINT) + 1, ' the HRRP performance period is shorter and the population differs; ',
                'a change across this break is not compared like for like') AS NVARCHAR(300)) AS note
FROM stg.settings
WHERE [key] = 'method_break_after_fy';
GO
