-- Q08  Robust outliers: which state results fall outside Tukey fences?
-- Technique: PERCENTILE_CONT(0.25 / 0.75) WITHIN GROUP ... OVER (PARTITION BY measure) gives the quartiles of the
--   state peer set; fences are Q1 - k x IQR and Q3 + k x IQR with k = settings.outlier_fence_multiplier (M4).
--   Grain: one row per measure, with the hospitals outside the fences listed.
-- Caveats: fences need a reasonable peer count (settings.min_peers_for_z); below it the row says so and flags no
--   outlier. State peers are not CMS peer groups (M3); low-volume rows are excluded (M2). A hospital above the
--   upper fence has a ratio unusually high for its state peers, which is a statistical statement, not a rating.
DECLARE @state      CHAR(2)      = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);
DECLARE @program_fy SMALLINT     = (SELECT MAX(program_fy) FROM dw.fact_hrrp);
DECLARE @k          DECIMAL(4,2) = (SELECT outlier_fence_multiplier FROM mart.scope_settings);
DECLARE @min_peers  INT          = (SELECT min_peers_for_z FROM mart.scope_settings);

WITH peers AS (
    SELECT m.condition_code, h.facility_id, h.facility_name, f.excess_readmission_ratio AS err,
           PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY f.excess_readmission_ratio) OVER (PARTITION BY m.condition_code) AS q1,
           PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY f.excess_readmission_ratio) OVER (PARTITION BY m.condition_code) AS q3,
           COUNT(*) OVER (PARTITION BY m.condition_code) AS peer_n
    FROM dw.fact_hrrp AS f
    JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key
    JOIN dw.dim_measure  AS m ON m.measure_key  = f.measure_key
    WHERE h.state = @state
      AND f.program_fy = @program_fy
      AND m.measure_family = 'HRRP'
      AND f.excess_readmission_ratio IS NOT NULL
      AND ISNULL(f.low_volume_flag, 0) = 0
),
fenced AS (
    SELECT *, q1 - @k * (q3 - q1) AS lower_fence, q3 + @k * (q3 - q1) AS upper_fence,
           CASE WHEN peer_n >= @min_peers AND err > q3 + @k * (q3 - q1) THEN 1 ELSE 0 END AS above_upper,
           CASE WHEN peer_n >= @min_peers AND err < q1 - @k * (q3 - q1) THEN 1 ELSE 0 END AS below_lower
    FROM peers
)
SELECT condition_code,
       MAX(peer_n)                      AS peer_n,
       CASE WHEN MAX(peer_n) >= @min_peers THEN 'fences applied' ELSE 'too few peers for fences' END AS status,
       CAST(MAX(q1) AS DECIMAL(6,4))    AS q1,
       CAST(MAX(q3) AS DECIMAL(6,4))    AS q3,
       CAST(MAX(q3) - MAX(q1) AS DECIMAL(6,4)) AS iqr,
       CAST(MAX(lower_fence) AS DECIMAL(6,4))  AS lower_fence,
       CAST(MAX(upper_fence) AS DECIMAL(6,4))  AS upper_fence,
       SUM(above_upper)                 AS hospitals_above_upper_fence,
       SUM(below_lower)                 AS hospitals_below_lower_fence,
       STRING_AGG(CASE WHEN above_upper = 1 THEN CONCAT(facility_id, ' (', FORMAT(err, '0.0000'), ')') END, '; ')
           WITHIN GROUP (ORDER BY err DESC) AS above_upper_fence,
       STRING_AGG(CASE WHEN below_lower = 1 THEN CONCAT(facility_id, ' (', FORMAT(err, '0.0000'), ')') END, '; ')
           WITHIN GROUP (ORDER BY err DESC) AS below_lower_fence        -- same ordering as above: SQL Server allows one per scope
FROM fenced
GROUP BY condition_code
ORDER BY condition_code;
