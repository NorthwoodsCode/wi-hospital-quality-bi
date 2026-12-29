-- Q09  Do HRRP excess readmission ratios and the published 30-day readmission rates rank hospitals alike?
-- Technique: cross-fact join on hospital x condition between fact_hrrp (excess readmission ratio, latest
--   program FY) and fact_unplanned_visit (READM_30_* risk-standardised readmission rate), FULL OUTER JOIN so a
--   hospital present on one side only stays visible; per condition, a Pearson correlation computed from plain
--   aggregates (no statistical extension), the mean rate on either side of ratio 1.0, and the count of pairs
--   with both, one or neither statistic. Grain: one row per condition.
-- Caveats: BUILD_SPEC §9 asks whether the ratio agrees with CMS's 'Compared to National' category. In the
--   current release of the unplanned-visits file the category, like the interval, is published for the outpatient
--   measures only (finding F12 counts both by measure); every inpatient row (READM_30_*, EDAC_30_*, Hybrid_HWR)
--   carries 'Not Available' as its category even where the rate is published, and carries no interval
--   (DEVIATIONS D39). The two statistics cover different windows (both shown) and are built differently (the
--   ratio is predicted over expected readmissions; the rate is a risk-standardised percentage). The correlation
--   describes how alike they rank hospitals; it is not a CMS category and no hospital is labelled by it (M10).
--   It is NULL below min_peers_for_z pairs, like the z-score (D36).
DECLARE @state      CHAR(2)  = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);
DECLARE @program_fy SMALLINT = (SELECT MAX(program_fy) FROM dw.fact_hrrp);
DECLARE @min_pairs  INT      = (SELECT min_peers_for_z FROM mart.scope_settings);

WITH hrrp AS (
    SELECT h.facility_id, m.condition_code, f.excess_readmission_ratio AS err, f.excess_flag, p.period_label AS hrrp_period
    FROM dw.fact_hrrp AS f
    JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key
    JOIN dw.dim_measure  AS m ON m.measure_key  = f.measure_key
    JOIN dw.dim_period   AS p ON p.period_key   = f.period_key
    WHERE h.state = @state AND f.program_fy = @program_fy AND m.measure_family = 'HRRP'
),
uv AS (
    SELECT h.facility_id, m.condition_code, u.score AS rate, p.period_label AS unplanned_period
    FROM dw.fact_unplanned_visit AS u
    JOIN dw.dim_hospital AS h ON h.hospital_key = u.hospital_key
    JOIN dw.dim_measure  AS m ON m.measure_key  = u.measure_key
    JOIN dw.dim_period   AS p ON p.period_key   = u.period_key
    WHERE h.state = @state AND m.measure_family = 'UNPLANNED' AND m.measure_id LIKE 'READM[_]30[_]%'
),
pairs AS (
    SELECT COALESCE(hr.condition_code, uv.condition_code) AS condition_code,
           hr.facility_id AS hrrp_facility_id, uv.facility_id AS unplanned_facility_id,
           hr.err, hr.excess_flag, uv.rate, hr.hrrp_period, uv.unplanned_period,
           CASE WHEN hr.err IS NOT NULL AND uv.rate IS NOT NULL THEN CAST(hr.err  AS FLOAT) END AS x,
           CASE WHEN hr.err IS NOT NULL AND uv.rate IS NOT NULL THEN CAST(uv.rate AS FLOAT) END AS y
    FROM hrrp AS hr
    FULL OUTER JOIN uv ON uv.facility_id = hr.facility_id AND uv.condition_code = hr.condition_code
),
agg AS (
    SELECT condition_code,
           MAX(hrrp_period)      AS hrrp_period,
           MAX(unplanned_period) AS unplanned_period,
           COUNT(*)                                                               AS hospital_condition_pairs,
           COUNT(x)                                                               AS both_reported,
           SUM(CASE WHEN err IS NOT NULL AND rate IS NULL THEN 1 ELSE 0 END)      AS ratio_only,
           SUM(CASE WHEN err IS NULL AND rate IS NOT NULL THEN 1 ELSE 0 END)      AS rate_only,
           SUM(CASE WHEN err IS NULL AND rate IS NULL THEN 1 ELSE 0 END)          AS neither_reported,
           SUM(CASE WHEN hrrp_facility_id IS NULL THEN 1 ELSE 0 END)              AS hrrp_row_missing,
           SUM(CASE WHEN unplanned_facility_id IS NULL THEN 1 ELSE 0 END)         AS unplanned_row_missing,
           AVG(CASE WHEN excess_flag = 1 THEN rate END)                           AS mean_rate_ratio_above_1,
           AVG(CASE WHEN excess_flag = 0 THEN rate END)                           AS mean_rate_ratio_at_or_below_1,
           SUM(x) AS sx, SUM(y) AS sy, SUM(x * y) AS sxy, SUM(x * x) AS sxx, SUM(y * y) AS syy
    FROM pairs
    GROUP BY condition_code
)
SELECT condition_code, hrrp_period, unplanned_period,
       hospital_condition_pairs, both_reported, ratio_only, rate_only, neither_reported,
       hrrp_row_missing, unplanned_row_missing,
       CASE WHEN both_reported >= @min_pairs
            THEN CAST((both_reported * sxy - sx * sy)
                      / NULLIF(SQRT((both_reported * sxx - sx * sx) * (both_reported * syy - sy * sy)), 0) AS DECIMAL(5,3))
       END                                                   AS correlation_ratio_vs_rate,
       CAST(mean_rate_ratio_above_1       AS DECIMAL(6,2))   AS mean_rate_ratio_above_1,
       CAST(mean_rate_ratio_at_or_below_1 AS DECIMAL(6,2))   AS mean_rate_ratio_at_or_below_1,
       @min_pairs                                            AS min_pairs_for_correlation
FROM agg
ORDER BY both_reported DESC, condition_code;
