-- title: Footnotes behind the results, in CMS's words
-- note: One row per dataset x footnote code over the in-scope hospitals' fact rows; a row with several codes counts once per code (R7, Q10). 'Not reported' means the ratio (HRRP, current program FY), score (unplanned visits, MSPB) or value (HCAHPS) is NULL. The HCAHPS survey-count footnote is not counted here.
WITH rows_ AS (
    SELECT 'hrrp' AS dataset, f.footnote_codes, CASE WHEN f.excess_readmission_ratio IS NULL THEN 1 ELSE 0 END AS not_reported
    FROM dw.fact_hrrp AS f JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key JOIN mart.scope_states AS sc ON sc.state = h.state
    WHERE f.program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
    UNION ALL
    SELECT 'unplanned', u.footnote_codes, CASE WHEN u.score IS NULL THEN 1 ELSE 0 END
    FROM dw.fact_unplanned_visit AS u JOIN dw.dim_hospital AS h ON h.hospital_key = u.hospital_key JOIN mart.scope_states AS sc ON sc.state = h.state
    UNION ALL
    SELECT 'hcahps', c.footnote_codes, CASE WHEN c.value IS NULL THEN 1 ELSE 0 END
    FROM dw.fact_hcahps AS c JOIN dw.dim_hospital AS h ON h.hospital_key = c.hospital_key JOIN mart.scope_states AS sc ON sc.state = h.state
    UNION ALL
    SELECT 'mspb', b.footnote_codes, CASE WHEN b.score IS NULL THEN 1 ELSE 0 END
    FROM dw.fact_mspb AS b JOIN dw.dim_hospital AS h ON h.hospital_key = b.hospital_key JOIN mart.scope_states AS sc ON sc.state = h.state
),
codes AS (
    SELECT r.dataset, LTRIM(RTRIM(s.value)) AS footnote_code, r.not_reported
    FROM rows_ AS r CROSS APPLY STRING_SPLIT(r.footnote_codes, ',') AS s WHERE r.footnote_codes IS NOT NULL
    UNION ALL
    SELECT r.dataset, '(none)', r.not_reported FROM rows_ AS r WHERE r.footnote_codes IS NULL
)
SELECT c.dataset, c.footnote_code,
       ISNULL(fn.footnote_text, CASE WHEN c.footnote_code = '(none)' THEN 'no footnote on the row' ELSE '(code not in the footnote crosswalk)' END) AS footnote_text,
       COUNT(*) AS rows_with_footnote, SUM(c.not_reported) AS rows_not_reported, SUM(1 - c.not_reported) AS rows_reported
FROM codes AS c
LEFT JOIN dw.dim_footnote AS fn ON fn.footnote_code = c.footnote_code
GROUP BY c.dataset, c.footnote_code, fn.footnote_text
ORDER BY c.dataset, rows_with_footnote DESC, c.footnote_code;
