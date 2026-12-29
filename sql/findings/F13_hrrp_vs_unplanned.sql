-- title: HRRP ratios against the published 30-day readmission rates, by condition
-- template: For {condition_code}, {both_reported} {state} hospitals have both an HRRP excess readmission ratio (program FY {program_fy}, period {hrrp_period}) and a published 30-day readmission rate (period {unplanned_period}); {correlation_statement}, and the mean rate is {mean_rate_ratio_above_1}% where the ratio is above 1.0 against {mean_rate_ratio_at_or_below_1}% where it is at or below 1.0. {ratio_only} hospitals have a ratio but no rate, {rate_only} a rate but no ratio.
-- readme: first
-- note: One sentence per HRRP condition, most hospitals with both statistics first. CMS publishes a 'Compared to National' category for the four outpatient measures only in this release, so the comparison the spec asked for (ratio against category) is not possible for readmissions (D39); the correlation describes how alike the two statistics rank hospitals and labels no hospital (M10). Different statistics over different windows, see Q09.
DECLARE @min_pairs INT = (SELECT min_peers_for_z FROM mart.scope_settings);
WITH hrrp AS (
    SELECT h.facility_id, m.condition_code, f.excess_readmission_ratio AS err, f.excess_flag, f.program_fy, p.period_label AS hrrp_period
    FROM dw.fact_hrrp AS f
    JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key
    JOIN dw.dim_measure  AS m ON m.measure_key  = f.measure_key
    JOIN dw.dim_period   AS p ON p.period_key   = f.period_key
    JOIN mart.scope_states AS sc ON sc.state = h.state
    WHERE m.measure_family = 'HRRP' AND f.program_fy = (SELECT MAX(program_fy) FROM dw.fact_hrrp)
),
uv AS (
    SELECT h.facility_id, m.condition_code, u.score AS rate, p.period_label AS unplanned_period
    FROM dw.fact_unplanned_visit AS u
    JOIN dw.dim_hospital AS h ON h.hospital_key = u.hospital_key
    JOIN dw.dim_measure  AS m ON m.measure_key  = u.measure_key
    JOIN dw.dim_period   AS p ON p.period_key   = u.period_key
    JOIN mart.scope_states AS sc ON sc.state = h.state
    WHERE m.measure_family = 'UNPLANNED' AND m.measure_id LIKE 'READM[_]30[_]%'
),
pairs AS (
    SELECT COALESCE(hr.condition_code, uv.condition_code) AS condition_code, hr.program_fy, hr.hrrp_period, uv.unplanned_period,
           hr.err, hr.excess_flag, uv.rate,
           CASE WHEN hr.err IS NOT NULL AND uv.rate IS NOT NULL THEN CAST(hr.err  AS FLOAT) END AS x,
           CASE WHEN hr.err IS NOT NULL AND uv.rate IS NOT NULL THEN CAST(uv.rate AS FLOAT) END AS y
    FROM hrrp AS hr
    FULL OUTER JOIN uv ON uv.facility_id = hr.facility_id AND uv.condition_code = hr.condition_code
),
agg AS (
    SELECT condition_code,
           CAST(MAX(program_fy) AS VARCHAR(4)) AS program_fy, MAX(hrrp_period) AS hrrp_period, MAX(unplanned_period) AS unplanned_period,
           COUNT(x) AS both_reported,
           SUM(CASE WHEN err IS NOT NULL AND rate IS NULL THEN 1 ELSE 0 END) AS ratio_only,
           SUM(CASE WHEN err IS NULL AND rate IS NOT NULL THEN 1 ELSE 0 END) AS rate_only,
           CAST(AVG(CASE WHEN excess_flag = 1 THEN rate END) AS DECIMAL(6,2)) AS mean_rate_ratio_above_1,
           CAST(AVG(CASE WHEN excess_flag = 0 THEN rate END) AS DECIMAL(6,2)) AS mean_rate_ratio_at_or_below_1,
           SUM(x) AS sx, SUM(y) AS sy, SUM(x * y) AS sxy, SUM(x * x) AS sxx, SUM(y * y) AS syy
    FROM pairs
    GROUP BY condition_code
),
corr AS (
    SELECT *, CASE WHEN both_reported >= @min_pairs
                   THEN CAST((both_reported * sxy - sx * sy)
                             / NULLIF(SQRT((both_reported * sxx - sx * sx) * (both_reported * syy - sy * sy)), 0) AS DECIMAL(5,3)) END AS r
    FROM agg
)
SELECT (SELECT TOP 1 state FROM mart.scope_states ORDER BY state) AS state,
       condition_code, program_fy, hrrp_period, unplanned_period, both_reported, ratio_only, rate_only,
       CASE WHEN r IS NULL THEN CONCAT('fewer than ', @min_pairs, ' hospitals have both, so no correlation is computed')
            ELSE CONCAT('the correlation between the two is ', FORMAT(r, '0.000')) END AS correlation_statement,
       mean_rate_ratio_above_1, mean_rate_ratio_at_or_below_1
FROM corr
ORDER BY both_reported DESC, condition_code;
