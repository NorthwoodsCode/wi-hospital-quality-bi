-- dw.dim_measure: one row per normalised measure. HRRP measures come from the staged data (so a new
-- condition would appear here, and R6 would already have failed on it); unplanned-visit measures keep CMS's
-- published ids with the condition and unit derived in staging (D38). Every measure here is better when lower.
DROP TABLE IF EXISTS #measures;
SELECT measure_id, measure_name, measure_family, condition_code, unit
INTO #measures
FROM (
    SELECT DISTINCT measure_id, measure_name, 'HRRP' AS measure_family, condition_code, 'ratio' AS unit
    FROM stg.hrrp
    UNION ALL
    SELECT DISTINCT measure_id, measure_name, 'UNPLANNED', condition_code, measure_unit
    FROM stg.unplanned
) AS m;

-- A measure id must mean one thing: one name, one condition, one unit. Checked on the source rows, before the
-- INSERT, so the failure is this sentence and not a constraint error.
IF EXISTS (SELECT 1 FROM #measures GROUP BY measure_id HAVING COUNT(*) > 1)
BEGIN
    DECLARE @ids NVARCHAR(400) = (SELECT STRING_AGG(measure_id, ', ') FROM (SELECT TOP 10 measure_id FROM #measures GROUP BY measure_id HAVING COUNT(*) > 1) AS d);
    DECLARE @m NVARCHAR(600) = CONCAT('dw.dim_measure: a measure_id carries more than one name, condition or unit in the staged data: ', @ids);
    THROW 50017, @m, 1;
END;

INSERT INTO dw.dim_measure (measure_id, measure_name, measure_family, condition_code, unit, better_direction)
SELECT measure_id, measure_name, measure_family, condition_code, unit, 'lower'
FROM #measures
ORDER BY measure_family, measure_id;

DROP TABLE IF EXISTS #measures;
