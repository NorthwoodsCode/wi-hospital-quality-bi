-- dw.dim_period: one row per distinct (start_date, end_date) reporting window across all facts (no date
-- dimension: windows span years, BUILD_SPEC §7 / ADR 0002).
INSERT INTO dw.dim_period (start_date, end_date, period_label)
SELECT start_date, end_date,
       CONCAT(CONVERT(char(10), start_date, 23), ' to ', CONVERT(char(10), end_date, 23))
FROM (
    SELECT DISTINCT start_date, end_date FROM stg.hrrp
    UNION
    SELECT DISTINCT start_date, end_date FROM stg.unplanned
    UNION
    SELECT DISTINCT start_date, end_date FROM stg.hcahps
    UNION
    SELECT DISTINCT start_date, end_date FROM stg.mspb
) AS p
ORDER BY start_date, end_date;
