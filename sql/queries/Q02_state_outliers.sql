-- Q02  Which hospitals are statistical outliers on a readmission measure among state peers?
-- Technique: window aggregates (AVG, STDEV) over a filtered peer set; NULLIF guards a zero spread; the peer-count
--   guard returns NULL z-scores when fewer than settings.min_peers_for_z hospitals report (M4).
--   Grain: one row per hospital.
-- Caveats: state peers are not CMS peer groups (M3). Low-volume rows are excluded from the peer set (M2).
--   A z-score of 2 means two sample standard deviations above the state peer mean, not a CMS judgement.
DECLARE @state      CHAR(2)      = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);
DECLARE @program_fy SMALLINT     = (SELECT MAX(program_fy) FROM dw.fact_hrrp);
DECLARE @condition  NVARCHAR(20) = 'HF';
DECLARE @min_peers  INT          = (SELECT min_peers_for_z FROM mart.scope_settings);

WITH peers AS (
    SELECT h.facility_id, h.facility_name,
           f.excess_readmission_ratio AS err, f.discharges
    FROM dw.fact_hrrp AS f
    JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key
    JOIN dw.dim_measure  AS m ON m.measure_key  = f.measure_key
    WHERE h.state = @state
      AND f.program_fy = @program_fy
      AND m.measure_family = 'HRRP' AND m.condition_code = @condition
      AND f.excess_readmission_ratio IS NOT NULL
      AND ISNULL(f.low_volume_flag, 0) = 0
)
SELECT facility_id, facility_name, err AS excess_readmission_ratio, discharges,
       COUNT(*) OVER () AS peer_n,
       CAST(AVG(err) OVER () AS DECIMAL(6,4))   AS peer_mean,
       CAST(STDEV(err) OVER () AS DECIMAL(6,4)) AS peer_sd,
       CASE WHEN COUNT(*) OVER () >= @min_peers
            THEN CAST((err - AVG(err) OVER ()) / NULLIF(STDEV(err) OVER (), 0) AS DECIMAL(6,2))
       END AS z_vs_state_peers,
       CASE WHEN COUNT(*) OVER () >= @min_peers
             AND ABS((err - AVG(err) OVER ()) / NULLIF(STDEV(err) OVER (), 0)) >= 2 THEN 1 ELSE 0 END AS outlier_2sd
FROM peers
ORDER BY z_vs_state_peers DESC, facility_id;
