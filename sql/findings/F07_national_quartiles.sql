-- title: Where the state's hospitals sit nationally, by measure
-- note: Current program FY. Quartiles of all national reporting hospitals for the measure (quartile 1 = lowest ratios, 4 = highest); low-volume rows excluded (M2). National peers are all reporting hospitals, not CMS peer groups (M3). See Q03.
SELECT condition_code AS measure,
       CAST(MAX(program_fy) AS VARCHAR(4))                              AS program_fy,
       SUM(CASE WHEN national_quartile IS NOT NULL THEN 1 ELSE 0 END)   AS hospitals_in_peer_stats,
       SUM(CASE WHEN national_quartile = 1 THEN 1 ELSE 0 END)           AS in_quartile_1_lowest,
       SUM(CASE WHEN national_quartile = 2 THEN 1 ELSE 0 END)           AS in_quartile_2,
       SUM(CASE WHEN national_quartile = 3 THEN 1 ELSE 0 END)           AS in_quartile_3,
       SUM(CASE WHEN national_quartile = 4 THEN 1 ELSE 0 END)           AS in_quartile_4_highest,
       SUM(CASE WHEN national_percentile >= 90 THEN 1 ELSE 0 END)       AS at_or_above_90th_percentile,
       SUM(CASE WHEN national_percentile <= 10 THEN 1 ELSE 0 END)       AS at_or_below_10th_percentile,
       MAX(national_peer_n)                                             AS national_peer_n
FROM mart.vw_hrrp_scorecard
WHERE program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
GROUP BY condition_code
ORDER BY condition_code;
