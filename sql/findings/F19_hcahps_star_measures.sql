-- title: HCAHPS star measures: hospitals rated and the spread of stars, by measure
-- note: One row per star measure over the in-scope hospitals in the survey file; stars are CMS's 1-5 summary of each domain's linear score (D60). State and national medians are over rated hospitals. See Q13 for the per-hospital pivot.
SELECT measure_short_name                                            AS measure,
       measure_id,
       MIN(period_label)                                             AS period,
       COUNT(*)                                                      AS hospitals_in_file,
       SUM(CASE WHEN reported_flag = 1 THEN 1 ELSE 0 END)            AS hospitals_rated,
       SUM(CASE WHEN value = 5 THEN 1 ELSE 0 END)                    AS five_stars,
       SUM(CASE WHEN value = 4 THEN 1 ELSE 0 END)                    AS four_stars,
       SUM(CASE WHEN value = 3 THEN 1 ELSE 0 END)                    AS three_stars,
       SUM(CASE WHEN value = 2 THEN 1 ELSE 0 END)                    AS two_stars,
       SUM(CASE WHEN value = 1 THEN 1 ELSE 0 END)                    AS one_star,
       MAX(state_median)                                             AS state_median,
       MAX(national_median)                                          AS national_median,
       MAX(national_peer_n)                                          AS national_rated
FROM mart.vw_hcahps
WHERE measure_type = 'star'
GROUP BY measure_short_name, measure_id
ORDER BY CASE WHEN measure_id = 'H_STAR_RATING' THEN 0 ELSE 1 END, measure_short_name;
