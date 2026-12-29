-- Q10  What is suppressed, and under which footnote?
-- Technique: CROSS APPLY STRING_SPLIT over the raw footnote string of every fact row (R7), joined to
--   dim_footnote for the text; rows without a footnote are counted as '(none)'. Grain: one row per dataset x
--   footnote code.
-- Caveats: a row can carry several codes and then counts once per code. 'Not reported' means the ratio (HRRP,
--   current program FY only), the score (unplanned visits, MSPB) or the value (HCAHPS: stars, answer percentage or
--   linear score) is NULL; the footnote says why in CMS's words. The HCAHPS survey-count footnote is not counted here.
DECLARE @state CHAR(2) = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);

WITH rows_ AS (
    SELECT 'hrrp' AS dataset, f.footnote_codes, CASE WHEN f.excess_readmission_ratio IS NULL THEN 1 ELSE 0 END AS not_reported
    FROM dw.fact_hrrp AS f JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key
    WHERE h.state = @state AND f.program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
    UNION ALL
    SELECT 'unplanned', u.footnote_codes, CASE WHEN u.score IS NULL THEN 1 ELSE 0 END
    FROM dw.fact_unplanned_visit AS u JOIN dw.dim_hospital AS h ON h.hospital_key = u.hospital_key
    WHERE h.state = @state
    UNION ALL
    SELECT 'hcahps', c.footnote_codes, CASE WHEN c.value IS NULL THEN 1 ELSE 0 END
    FROM dw.fact_hcahps AS c JOIN dw.dim_hospital AS h ON h.hospital_key = c.hospital_key
    WHERE h.state = @state
    UNION ALL
    SELECT 'mspb', b.footnote_codes, CASE WHEN b.score IS NULL THEN 1 ELSE 0 END
    FROM dw.fact_mspb AS b JOIN dw.dim_hospital AS h ON h.hospital_key = b.hospital_key
    WHERE h.state = @state
),
codes AS (
    SELECT r.dataset, LTRIM(RTRIM(s.value)) AS footnote_code, r.not_reported
    FROM rows_ AS r
    CROSS APPLY STRING_SPLIT(r.footnote_codes, ',') AS s
    WHERE r.footnote_codes IS NOT NULL
    UNION ALL
    SELECT r.dataset, '(none)', r.not_reported FROM rows_ AS r WHERE r.footnote_codes IS NULL
)
SELECT c.dataset,
       c.footnote_code,
       ISNULL(fn.footnote_text, CASE WHEN c.footnote_code = '(none)' THEN 'no footnote on the row' ELSE '(code not in the footnote crosswalk)' END) AS footnote_text,
       COUNT(*)                 AS rows_with_footnote,
       SUM(c.not_reported)      AS rows_not_reported,
       SUM(1 - c.not_reported)  AS rows_reported
FROM codes AS c
LEFT JOIN dw.dim_footnote AS fn ON fn.footnote_code = c.footnote_code
GROUP BY c.dataset, c.footnote_code, fn.footnote_text
ORDER BY c.dataset, rows_with_footnote DESC, c.footnote_code;
