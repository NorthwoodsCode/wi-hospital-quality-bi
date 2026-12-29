-- Q01  How do a state's hospitals rank on each HRRP measure?
-- Technique: DENSE_RANK() OVER (PARTITION BY measure ORDER BY ratio) over the state peer set, plus the peer
--   count so a rank is never read without its denominator. Grain: one row per hospital x measure.
-- Caveats: rank 1 = lowest excess readmission ratio. State peers are hospitals in the same state reporting the
--   measure, not CMS peer groups (M3). Low-volume rows are shown flagged but not ranked (M2). A ratio above 1.0
--   means more readmissions than expected for that hospital's patients; it is risk-standardised, not a raw rate (M1).
DECLARE @state      CHAR(2)  = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);
DECLARE @program_fy SMALLINT = (SELECT MAX(program_fy) FROM dw.fact_hrrp);

WITH reported AS (
    SELECT h.facility_id, h.facility_name, m.condition_code, m.measure_id,
           f.excess_readmission_ratio AS err, f.discharges, f.excess_flag, f.low_volume_flag,
           CASE WHEN ISNULL(f.low_volume_flag, 0) = 0 THEN 1 ELSE 0 END AS in_rank
    FROM dw.fact_hrrp AS f
    JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key
    JOIN dw.dim_measure  AS m ON m.measure_key  = f.measure_key
    WHERE h.state = @state
      AND f.program_fy = @program_fy
      AND m.measure_family = 'HRRP'
      AND f.excess_readmission_ratio IS NOT NULL
)
SELECT condition_code, facility_id, facility_name, err AS excess_readmission_ratio, discharges, excess_flag, low_volume_flag,
       CASE WHEN in_rank = 1 THEN DENSE_RANK() OVER (PARTITION BY condition_code, in_rank ORDER BY err) END AS state_rank,
       SUM(in_rank) OVER (PARTITION BY condition_code) AS state_peer_n,
       'state peers, not CMS peer groups (M3)' AS rank_basis
FROM reported
ORDER BY condition_code, state_rank, facility_id;
