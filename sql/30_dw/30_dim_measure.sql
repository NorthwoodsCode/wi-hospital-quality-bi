-- dw.dim_measure: one row per normalised measure. HRRP measures come from the staged data (so a new
-- condition would appear here, and R6 would already have failed on it); unplanned-visit measures keep CMS's
-- published ids with the condition and unit derived in staging (D38). Every measure here is better when lower.
INSERT INTO dw.dim_measure (measure_id, measure_name, measure_family, condition_code, unit, better_direction)
SELECT measure_id, measure_name, measure_family, condition_code, unit, 'lower'
FROM (
    SELECT measure_id, MIN(measure_name) AS measure_name, 'HRRP' AS measure_family, condition_code, 'ratio' AS unit
    FROM stg.hrrp
    GROUP BY measure_id, condition_code
    UNION ALL
    SELECT measure_id, MIN(measure_name), 'UNPLANNED', condition_code, measure_unit
    FROM stg.unplanned
    GROUP BY measure_id, condition_code, measure_unit
) AS m
ORDER BY measure_family, measure_id;

-- A measure id must mean one thing: no id may appear twice (with two conditions or units).
IF EXISTS (SELECT 1 FROM dw.dim_measure GROUP BY measure_id HAVING COUNT(*) > 1)
    THROW 50017, 'dw.dim_measure: a measure_id maps to more than one condition or unit', 1;
