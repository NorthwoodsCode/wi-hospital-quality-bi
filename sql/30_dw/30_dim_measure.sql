-- dw.dim_measure: one row per normalised measure. HRRP measures come from the staged data (so a new condition
-- would appear here, and R6 would already have failed on it); with several program FYs staged (D58) the name is
-- taken from the newest FY, so a renamed measure keeps one row. Unplanned-visit measures keep CMS's published ids
-- with the condition and unit derived in staging (D38). HCAHPS measures (D60) carry their question as the name,
-- the answer description as the short name, the question group as the condition code, the type (star | linear |
-- percent) and the direction derived from the id suffix in staging, including 'none' for a middle answer. The
-- MSPB measure (D61) is an index over the national median, better when lower.
DROP TABLE IF EXISTS #measures;
SELECT measure_id, measure_name, measure_short_name, measure_family, condition_code, measure_type, unit, better_direction
INTO #measures
FROM (
    SELECT measure_id, measure_name, measure_name, 'HRRP', condition_code, NULL, 'ratio', 'lower'
    FROM (SELECT measure_id, measure_name, condition_code,
                 ROW_NUMBER() OVER (PARTITION BY measure_id ORDER BY program_fy DESC, measure_name) AS rn
          FROM (SELECT DISTINCT measure_id, measure_name, condition_code, program_fy FROM stg.hrrp) AS d) AS newest
    WHERE rn = 1
    UNION ALL
    SELECT DISTINCT measure_id, measure_name, measure_name, 'UNPLANNED', condition_code, NULL, measure_unit, 'lower'
    FROM stg.unplanned
    UNION ALL
    SELECT DISTINCT measure_id, question, answer_description, 'HCAHPS', question_group, measure_type,
           CASE measure_type WHEN 'star' THEN 'stars' WHEN 'linear' THEN 'linear_mean' ELSE 'rate_pct' END, better_direction
    FROM stg.hcahps
    UNION ALL
    SELECT DISTINCT measure_id, measure_name, measure_name, 'MSPB', 'MSPB', NULL, 'index', 'lower'
    FROM stg.mspb
) AS m(measure_id, measure_name, measure_short_name, measure_family, condition_code, measure_type, unit, better_direction);

-- A measure id must mean one thing: one name, one condition, one unit, one direction. Checked on the source rows,
-- before the INSERT, so the failure is this sentence and not a constraint error.
IF EXISTS (SELECT 1 FROM #measures GROUP BY measure_id HAVING COUNT(*) > 1)
BEGIN
    DECLARE @ids NVARCHAR(400) = (SELECT STRING_AGG(measure_id, ', ') FROM (SELECT TOP 10 measure_id FROM #measures GROUP BY measure_id HAVING COUNT(*) > 1) AS d);
    DECLARE @m NVARCHAR(600) = CONCAT('dw.dim_measure: a measure_id carries more than one name, condition, unit or direction in the staged data: ', @ids);
    THROW 50017, @m, 1;
END;

INSERT INTO dw.dim_measure (measure_id, measure_name, measure_short_name, measure_family, condition_code, measure_type, unit, better_direction)
SELECT measure_id, measure_name, measure_short_name, measure_family, condition_code, measure_type, unit, better_direction
FROM #measures
ORDER BY measure_family, measure_id;

DROP TABLE IF EXISTS #measures;
