-- title: Suppressed and not-reported results, by measure and reason
-- note: Current program FY. A ratio is not reported when CMS marks it 'Not Available'; the row's footnote says why in CMS's words (see the footnotes finding). Readmission counts are withheld when too few to report.
SELECT s.condition_code                                                          AS measure,
       COUNT(*)                                                                  AS hospital_rows,
       SUM(CASE WHEN reported_flag = 1 THEN 1 ELSE 0 END)                        AS ratio_reported,
       SUM(CASE WHEN not_reported_reason = 'not_available' THEN 1 ELSE 0 END)    AS ratio_not_available,
       SUM(CASE WHEN readmissions_reason = 'too_few_to_report' THEN 1 ELSE 0 END) AS readmissions_too_few_to_report,
       SUM(CASE WHEN discharges_reason = 'not_available' THEN 1 ELSE 0 END)      AS discharges_not_available,
       SUM(CASE WHEN footnote_codes IS NOT NULL THEN 1 ELSE 0 END)               AS rows_with_footnote,
       (SELECT STRING_AGG(d.code, ', ') WITHIN GROUP (ORDER BY d.code)
        FROM (SELECT DISTINCT LTRIM(RTRIM(x.value)) AS code
              FROM mart.vw_hrrp_scorecard AS s2
              CROSS APPLY STRING_SPLIT(s2.footnote_codes, ',') AS x
              WHERE s2.condition_code = s.condition_code AND s2.program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)) AS d) AS footnote_codes_seen
FROM mart.vw_hrrp_scorecard AS s
WHERE s.program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
GROUP BY s.condition_code
ORDER BY s.condition_code;
