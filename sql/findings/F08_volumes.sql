-- title: Volumes behind the ratios: published, withheld and low-volume discharge counts
-- note: Current program FY. CMS withholds the discharge count when the readmission count is too few to report, so a NULL count is unknown volume, not low volume. Rows below the low-volume threshold are flagged and left out of peer statistics (M2); see Q06.
SELECT condition_code                                                                   AS measure,
       COUNT(*)                                                                         AS hospital_rows,
       SUM(CASE WHEN reported_flag = 1 THEN 1 ELSE 0 END)                               AS rows_with_ratio,
       SUM(CASE WHEN discharges IS NOT NULL THEN 1 ELSE 0 END)                          AS rows_with_discharges,
       SUM(CASE WHEN reported_flag = 1 AND discharges IS NULL THEN 1 ELSE 0 END)        AS ratio_with_unknown_volume,
       SUM(CASE WHEN low_volume_flag = 1 THEN 1 ELSE 0 END)                             AS rows_low_volume,
       SUM(CASE WHEN low_volume_flag = 1 AND reported_flag = 1 THEN 1 ELSE 0 END)       AS low_volume_with_ratio,
       MIN(discharges)                                                                  AS min_discharges,
       MAX(discharges)                                                                  AS max_discharges,
       SUM(discharges)                                                                  AS discharges_published
FROM mart.vw_hrrp_scorecard
WHERE program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
GROUP BY condition_code
ORDER BY condition_code;
