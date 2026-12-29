-- dw.dim_measure: one row per normalised measure. HRRP measures come from the staged data (so a new
-- condition would appear here, and R6 would already have failed on it). Later phases add other families.
INSERT INTO dw.dim_measure (measure_id, measure_name, measure_family, condition_code, unit, better_direction)
SELECT measure_id,
       MIN(measure_name)      AS measure_name,     -- the source string as published
       'HRRP'                 AS measure_family,
       condition_code,
       'ratio'                AS unit,             -- excess readmission ratio (M1)
       'lower'                AS better_direction
FROM stg.hrrp
GROUP BY measure_id, condition_code
ORDER BY measure_id;
