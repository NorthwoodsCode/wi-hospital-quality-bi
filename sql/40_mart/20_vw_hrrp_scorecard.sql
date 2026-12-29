-- mart.vw_hrrp_scorecard: one row per in-scope hospital x HRRP measure x program FY (BUILD_SPEC §10.1).
-- State and national comparison values are precomputed here so no BI tool needs the database.
-- Peer statistics (rank, z, percentile, quartile, Tukey fences) are computed over hospitals that report the
-- measure and are not flagged low-volume (M2); a low-volume row keeps its ratio, flagged, with NULL statistics.
-- State peers are hospitals in the same state reporting the measure; they are not CMS peer groups (M3).
CREATE OR ALTER VIEW mart.vw_hrrp_scorecard AS
WITH base AS (
    SELECT
        h.facility_id, h.facility_name, h.state, h.is_critical_access, hs.health_system_name,
        m.measure_id, m.condition_code, m.measure_name,
        p.period_label, p.start_date, p.end_date, f.program_fy,
        f.excess_readmission_ratio AS ratio, f.predicted_rate, f.expected_rate, f.discharges, f.readmissions,
        f.excess_flag, f.low_volume_flag, f.not_reported_reason, f.discharges_reason, f.readmissions_reason, f.footnote_codes,
        CASE WHEN f.excess_readmission_ratio IS NOT NULL AND ISNULL(f.low_volume_flag, 0) = 0 THEN 1 ELSE 0 END AS in_peer_stats
    FROM dw.fact_hrrp AS f
    JOIN dw.dim_hospital      AS h  ON h.hospital_key = f.hospital_key
    JOIN dw.dim_health_system AS hs ON hs.health_system_key = h.health_system_key
    JOIN dw.dim_measure       AS m  ON m.measure_key = f.measure_key
    JOIN dw.dim_period        AS p  ON p.period_key = f.period_key
    WHERE m.measure_family = 'HRRP'
),
peer_ratio AS (
    SELECT b.*, CASE WHEN in_peer_stats = 1 THEN ratio END AS pr FROM base AS b
),
stats AS (
    SELECT
        s.*,
        CASE WHEN in_peer_stats = 1 THEN DENSE_RANK() OVER (PARTITION BY state, measure_id, program_fy, in_peer_stats ORDER BY ratio) END AS state_rank,
        SUM(in_peer_stats)           OVER (PARTITION BY state, measure_id, program_fy) AS state_peer_n,
        AVG(pr)                      OVER (PARTITION BY state, measure_id, program_fy) AS state_mean,
        STDEV(pr)                    OVER (PARTITION BY state, measure_id, program_fy) AS state_sd,
        PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY pr) OVER (PARTITION BY state, measure_id, program_fy) AS state_q1,
        PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY pr) OVER (PARTITION BY state, measure_id, program_fy) AS state_median,
        PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY pr) OVER (PARTITION BY state, measure_id, program_fy) AS state_q3,
        SUM(in_peer_stats)           OVER (PARTITION BY measure_id, program_fy) AS national_peer_n,
        PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY pr) OVER (PARTITION BY measure_id, program_fy) AS national_median,
        CASE WHEN in_peer_stats = 1 THEN PERCENT_RANK() OVER (PARTITION BY measure_id, program_fy, in_peer_stats ORDER BY ratio) END AS national_pct_rank,
        CASE WHEN in_peer_stats = 1 THEN NTILE(4)       OVER (PARTITION BY measure_id, program_fy, in_peer_stats ORDER BY ratio, facility_id) END AS national_quartile   -- ties at a boundary split by CCN, deterministically
    FROM peer_ratio AS s
)
SELECT
    st.facility_id                                   AS hospital_id,
    st.facility_name                                 AS hospital_name,
    st.state,
    st.health_system_name                            AS health_system,
    st.is_critical_access,
    st.measure_id,
    st.condition_code,
    st.measure_name,
    st.program_fy,
    st.period_label,
    st.start_date                                    AS period_start,
    st.end_date                                      AS period_end,
    st.ratio                                         AS excess_readmission_ratio,
    st.predicted_rate,
    st.expected_rate,
    st.discharges,
    st.readmissions,
    CAST(CASE WHEN st.ratio IS NOT NULL THEN 1 ELSE 0 END AS BIT) AS reported_flag,
    st.not_reported_reason,
    st.discharges_reason,
    st.readmissions_reason,
    st.footnote_codes,
    st.excess_flag,
    st.low_volume_flag,
    st.state_rank,                                   -- 1 = lowest ratio among state peers
    st.state_peer_n,
    CASE WHEN st.in_peer_stats = 1 AND st.state_peer_n >= cfg.min_peers_for_z
         THEN CAST((st.ratio - st.state_mean) / NULLIF(st.state_sd, 0) AS DECIMAL(6,2)) END AS state_z,
    CAST(st.state_mean   AS DECIMAL(6,4))            AS state_peer_mean,
    CAST(st.state_median AS DECIMAL(6,4))            AS state_peer_median,
    CASE WHEN st.state_peer_n >= cfg.min_peers_for_z
         THEN CAST(st.state_q1 - cfg.outlier_fence_multiplier * (st.state_q3 - st.state_q1) AS DECIMAL(6,4)) END AS state_lower_fence,
    CASE WHEN st.state_peer_n >= cfg.min_peers_for_z
         THEN CAST(st.state_q3 + cfg.outlier_fence_multiplier * (st.state_q3 - st.state_q1) AS DECIMAL(6,4)) END AS state_upper_fence,
    CAST(CASE WHEN st.in_peer_stats = 1 AND st.state_peer_n >= cfg.min_peers_for_z
                   AND (st.ratio < st.state_q1 - cfg.outlier_fence_multiplier * (st.state_q3 - st.state_q1)
                     OR st.ratio > st.state_q3 + cfg.outlier_fence_multiplier * (st.state_q3 - st.state_q1))
              THEN 1 WHEN st.in_peer_stats = 1 AND st.state_peer_n >= cfg.min_peers_for_z THEN 0 END AS BIT) AS state_tukey_outlier,
    CAST(st.national_pct_rank * 100 AS DECIMAL(5,1)) AS national_percentile,   -- share of national peers with a lower ratio
    st.national_quartile,                            -- 1 = lowest quarter of ratios nationally, 4 = highest
    st.national_peer_n,
    CAST(st.national_median AS DECIMAL(6,4))         AS national_median,
    CAST('state peers: same-state hospitals reporting the measure, not CMS peer groups (M3)' AS NVARCHAR(100)) AS rank_basis
FROM stats AS st
CROSS JOIN mart.scope_settings AS cfg
WHERE st.state IN (SELECT state FROM mart.scope_states);
GO
