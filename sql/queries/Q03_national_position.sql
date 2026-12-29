-- Q03  Where does each hospital sit nationally?
-- Technique: PERCENT_RANK() and NTILE(4) over every reporting hospital in the country for the same measure and
--   program FY, then filtered to the state of interest. Grain: one row per hospital x measure.
-- Caveats: the percentile is the share of national reporting hospitals with a lower ratio; quartile 1 holds the
--   lowest ratios and quartile 4 the highest. Low-volume rows are excluded from the peer set (M2). National peers
--   are all reporting hospitals, which is not how CMS groups hospitals for payment (M3). Hospitals tied on the
--   ratio share a percentile; a tie that straddles a quartile boundary is split by CCN order (deterministic).
DECLARE @state      CHAR(2)  = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);
DECLARE @program_fy SMALLINT = (SELECT MAX(program_fy) FROM dw.fact_hrrp);

WITH nat AS (
    SELECT h.facility_id, h.facility_name, h.state, m.condition_code,
           f.excess_readmission_ratio AS err, f.discharges,
           PERCENT_RANK() OVER (PARTITION BY m.measure_key ORDER BY f.excess_readmission_ratio) AS pct_rank,
           NTILE(4)       OVER (PARTITION BY m.measure_key ORDER BY f.excess_readmission_ratio, h.facility_id) AS quartile,   -- ties at a boundary split by CCN
           COUNT(*)       OVER (PARTITION BY m.measure_key)                                     AS national_peer_n
    FROM dw.fact_hrrp AS f
    JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key
    JOIN dw.dim_measure  AS m ON m.measure_key  = f.measure_key
    WHERE f.program_fy = @program_fy
      AND m.measure_family = 'HRRP'
      AND f.excess_readmission_ratio IS NOT NULL
      AND ISNULL(f.low_volume_flag, 0) = 0
)
SELECT condition_code, facility_id, facility_name, err AS excess_readmission_ratio, discharges,
       CAST(pct_rank * 100 AS DECIMAL(5,1)) AS national_percentile,
       quartile AS national_quartile,
       national_peer_n
FROM nat
WHERE state = @state
ORDER BY condition_code, national_percentile DESC, facility_id;
