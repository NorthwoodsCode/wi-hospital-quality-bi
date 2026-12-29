-- mart.vw_hrrp_trend: one row per in-scope hospital x HRRP measure x program FY, with the hospital's prior
-- program year beside it (Phase 7, D58). prior_* come from LAG over program_fy within the hospital and measure;
-- ratio_change = ratio - prior_ratio when both years report. State and national medians per measure and FY are
-- over reporting hospitals not flagged low-volume (M2), so the year's shift can be read beside the hospital's.
-- method_break_flag marks a pair of years that straddles the M5 method break (settings.method_break_after_fy,
-- exposed by mart.method_breaks): from the first FY after the break CMS computes the ratio over a shorter
-- performance period and a different population, so the two sides are not compared like for like; break_note
-- carries that sentence. change_status says why a change is or is not computed.
CREATE OR ALTER VIEW mart.vw_hrrp_trend AS
WITH base AS (
    SELECT
        h.facility_id, h.facility_name, h.state, hs.health_system_name, h.is_critical_access,
        m.measure_id, m.condition_code, f.program_fy, p.period_label,
        f.excess_readmission_ratio AS ratio, f.discharges, f.excess_flag, f.low_volume_flag, f.not_reported_reason,
        CASE WHEN f.excess_readmission_ratio IS NOT NULL AND ISNULL(f.low_volume_flag, 0) = 0 THEN f.excess_readmission_ratio END AS pr
    FROM dw.fact_hrrp AS f
    JOIN dw.dim_hospital      AS h  ON h.hospital_key = f.hospital_key
    JOIN dw.dim_health_system AS hs ON hs.health_system_key = h.health_system_key
    JOIN dw.dim_measure       AS m  ON m.measure_key = f.measure_key
    JOIN dw.dim_period        AS p  ON p.period_key = f.period_key
    WHERE m.measure_family = 'HRRP'
),
medians AS (
    SELECT b.*,
           PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY pr) OVER (PARTITION BY state, measure_id, program_fy) AS state_median,
           PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY pr) OVER (PARTITION BY measure_id, program_fy)        AS national_median
    FROM base AS b
),
lagged AS (
    SELECT m.*,
           LAG(program_fy)      OVER (PARTITION BY facility_id, measure_id ORDER BY program_fy) AS prior_fy,
           LAG(period_label)    OVER (PARTITION BY facility_id, measure_id ORDER BY program_fy) AS prior_period_label,
           LAG(ratio)           OVER (PARTITION BY facility_id, measure_id ORDER BY program_fy) AS prior_ratio,
           LAG(discharges)      OVER (PARTITION BY facility_id, measure_id ORDER BY program_fy) AS prior_discharges,
           LAG(excess_flag)     OVER (PARTITION BY facility_id, measure_id ORDER BY program_fy) AS prior_excess_flag,
           LAG(state_median)    OVER (PARTITION BY facility_id, measure_id ORDER BY program_fy) AS prior_state_median,
           LAG(national_median) OVER (PARTITION BY facility_id, measure_id ORDER BY program_fy) AS prior_national_median
    FROM medians AS m
)
SELECT
    l.facility_id                                  AS hospital_id,
    l.facility_name                                AS hospital_name,
    l.state,
    l.health_system_name                           AS health_system,
    l.is_critical_access,
    l.measure_id,
    l.condition_code,
    l.program_fy,
    l.period_label,
    l.ratio                                        AS excess_readmission_ratio,
    l.discharges,
    l.excess_flag,
    l.low_volume_flag,
    l.not_reported_reason,
    l.prior_fy,
    l.prior_period_label,
    l.prior_ratio,
    l.prior_discharges,
    l.prior_excess_flag,
    CASE WHEN l.ratio IS NOT NULL AND l.prior_ratio IS NOT NULL THEN CAST(l.ratio - l.prior_ratio AS DECIMAL(7,4)) END AS ratio_change,
    CAST(CASE WHEN l.prior_fy IS NULL                          THEN 'first_year_held'
              WHEN l.ratio IS NULL AND l.prior_ratio IS NULL   THEN 'neither_year_reported'
              WHEN l.ratio IS NULL                             THEN 'current_year_not_reported'
              WHEN l.prior_ratio IS NULL                       THEN 'prior_year_not_reported'
              WHEN l.ratio > l.prior_ratio                     THEN 'rose'
              WHEN l.ratio < l.prior_ratio                     THEN 'fell'
              ELSE 'unchanged' END AS NVARCHAR(30))            AS change_status,
    CASE WHEN l.prior_fy IS NOT NULL THEN l.program_fy - l.prior_fy END AS years_between,
    CAST(l.state_median          AS DECIMAL(6,4))  AS state_median,
    CAST(l.prior_state_median    AS DECIMAL(6,4))  AS prior_state_median,
    CAST(l.national_median       AS DECIMAL(6,4))  AS national_median,
    CAST(l.prior_national_median AS DECIMAL(6,4))  AS prior_national_median,
    CAST(CASE WHEN l.prior_fy IS NULL THEN NULL
              WHEN brk.last_fy_before_break IS NOT NULL AND l.prior_fy <= brk.last_fy_before_break AND l.program_fy > brk.last_fy_before_break THEN 1
              ELSE 0 END AS BIT)                   AS method_break_flag,
    CASE WHEN l.prior_fy IS NOT NULL AND brk.last_fy_before_break IS NOT NULL
              AND l.prior_fy <= brk.last_fy_before_break AND l.program_fy > brk.last_fy_before_break THEN brk.note END AS break_note
FROM lagged AS l
LEFT JOIN mart.method_breaks AS brk ON 1 = 1
WHERE l.state IN (SELECT state FROM mart.scope_states);
GO
