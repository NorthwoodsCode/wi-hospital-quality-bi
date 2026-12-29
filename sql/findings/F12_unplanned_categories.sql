-- title: Unplanned hospital visits: CMS comparison categories by measure
-- note: Categories are CMS's own 'Compared to National' labels normalised (R11); where CMS publishes a category it is preferred over a home-made statistic (M10). The `interval_reported` column counts rows with a published lower and higher estimate: in this release the interval and the category are published for the outpatient measures (OP_*) only, and the inpatient rows carry the score and the counts with 'Not Available' as the category (D39). 'too_few' and 'not_available' are not results.
SELECT measure_id,
       MIN(condition_code)                                                 AS condition_code,
       MIN(unit)                                                           AS unit,
       MIN(period_label)                                                   AS period,
       COUNT(*)                                                            AS hospital_rows,
       SUM(CASE WHEN reported_flag = 1 THEN 1 ELSE 0 END)                  AS score_reported,
       SUM(CASE WHEN lower_estimate IS NOT NULL AND higher_estimate IS NOT NULL THEN 1 ELSE 0 END) AS interval_reported,
       SUM(CASE WHEN comparison_category = 'better' THEN 1 ELSE 0 END)     AS better,
       SUM(CASE WHEN comparison_category = 'no_different' THEN 1 ELSE 0 END) AS no_different,
       SUM(CASE WHEN comparison_category = 'worse' THEN 1 ELSE 0 END)      AS worse,
       SUM(CASE WHEN comparison_category = 'too_few' THEN 1 ELSE 0 END)    AS too_few,
       SUM(CASE WHEN comparison_category = 'not_available' THEN 1 ELSE 0 END) AS not_available
FROM mart.vw_unplanned_visits
GROUP BY measure_id
ORDER BY measure_id;
