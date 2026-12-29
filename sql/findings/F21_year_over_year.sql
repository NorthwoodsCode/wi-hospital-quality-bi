-- title: Excess readmission ratios against the prior program year
-- template: {both_reported} {state} hospital-measure results carry a ratio in both program FY {prior_fy} and FY {program_fy}: the ratio rose in {rose}, fell in {fell} and was unchanged in {unchanged}; the mean change is {mean_change} and {crossed_up} results moved from at or below 1.0 to above it while {crossed_down} moved the other way. {prior_only} results reported in FY {prior_fy} only and {current_only} in FY {program_fy} only. {break_sentence}
-- readme: no
-- note: The prior year's file comes from the Provider Data Catalog archive (D58); both years are the PDC ratio files, not the payment file. A change in reporting is not a change in readmissions. The M5 method break (a shorter performance period and a different population from the first program FY after settings.method_break_after_fy) is flagged on any pair of years that straddles it; see Q15 and vw_hrrp_trend.
WITH cur AS (
    SELECT * FROM mart.vw_hrrp_trend WHERE program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
)
SELECT (SELECT TOP 1 state FROM mart.scope_states ORDER BY state)                   AS state,
       CAST(MAX(prior_fy) AS VARCHAR(4))                                             AS prior_fy,
       CAST(MAX(program_fy) AS VARCHAR(4))                                           AS program_fy,
       SUM(CASE WHEN ratio_change IS NOT NULL THEN 1 ELSE 0 END)                     AS both_reported,
       SUM(CASE WHEN change_status = 'rose' THEN 1 ELSE 0 END)                       AS rose,
       SUM(CASE WHEN change_status = 'fell' THEN 1 ELSE 0 END)                       AS fell,
       SUM(CASE WHEN change_status = 'unchanged' THEN 1 ELSE 0 END)                  AS unchanged,
       CAST(AVG(ratio_change) AS DECIMAL(7,4))                                       AS mean_change,
       SUM(CASE WHEN prior_excess_flag = 0 AND excess_flag = 1 THEN 1 ELSE 0 END)    AS crossed_up,
       SUM(CASE WHEN prior_excess_flag = 1 AND excess_flag = 0 THEN 1 ELSE 0 END)    AS crossed_down,
       SUM(CASE WHEN change_status = 'current_year_not_reported' THEN 1 ELSE 0 END)  AS prior_only,
       SUM(CASE WHEN change_status = 'prior_year_not_reported' THEN 1 ELSE 0 END)    AS current_only,
       SUM(CASE WHEN change_status = 'first_year_held' THEN 1 ELSE 0 END)            AS no_prior_year,
       CASE WHEN MAX(CAST(method_break_flag AS INT)) = 1
            THEN CONCAT('These two years straddle the M5 method break (first program FY after it: ', (SELECT first_fy_after_break FROM mart.method_breaks), '), so the change is not like for like.')
            ELSE CONCAT('No M5 method break falls between these two years (the first program FY after it is ', (SELECT first_fy_after_break FROM mart.method_breaks), ').') END AS break_sentence,
       (SELECT CAST(first_fy_after_break AS VARCHAR(4)) FROM mart.method_breaks)     AS first_fy_after_break
FROM cur
WHERE prior_fy IS NOT NULL OR change_status = 'first_year_held';
