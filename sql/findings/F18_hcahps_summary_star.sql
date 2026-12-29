-- title: HCAHPS summary star rating: how the state's hospitals are distributed
-- template: {hospitals_rated} of the {hospitals_in_file} {state} hospitals in the HCAHPS survey file have a summary star rating for {period_label}: {five_stars} have five stars, {four_stars} four, {three_stars} three, {two_stars} two and {one_star} one; {not_rated} have no rating published. Nationally {national_pct_four_or_five}% of the {national_rated} rated hospitals have four or five stars, against {state_pct_four_or_five}% in {state}.
-- readme: no
-- note: Source: CMS Patient survey (HCAHPS) - Hospital file (see Data sources). The summary star is CMS's own 1-5 summary of the survey's linear scores, published only for hospitals with enough completed surveys; a hospital without a rating is not a low one (D60). Patient experience, not clinical outcome.
WITH st AS (
    SELECT * FROM mart.vw_hcahps WHERE measure_id = 'H_STAR_RATING'
),
nat AS (
    SELECT COUNT(*) AS rated, SUM(CASE WHEN f.value >= 4 THEN 1 ELSE 0 END) AS four_or_five
    FROM dw.fact_hcahps AS f JOIN dw.dim_measure AS m ON m.measure_key = f.measure_key
    WHERE m.measure_id = 'H_STAR_RATING' AND f.value IS NOT NULL
)
SELECT (SELECT TOP 1 state FROM mart.scope_states ORDER BY state)       AS state,
       MIN(period_label)                                                 AS period_label,
       COUNT(*)                                                          AS hospitals_in_file,
       SUM(CASE WHEN value IS NOT NULL THEN 1 ELSE 0 END)                AS hospitals_rated,
       SUM(CASE WHEN value = 5 THEN 1 ELSE 0 END)                        AS five_stars,
       SUM(CASE WHEN value = 4 THEN 1 ELSE 0 END)                        AS four_stars,
       SUM(CASE WHEN value = 3 THEN 1 ELSE 0 END)                        AS three_stars,
       SUM(CASE WHEN value = 2 THEN 1 ELSE 0 END)                        AS two_stars,
       SUM(CASE WHEN value = 1 THEN 1 ELSE 0 END)                        AS one_star,
       SUM(CASE WHEN value IS NULL THEN 1 ELSE 0 END)                    AS not_rated,
       CAST(100.0 * SUM(CASE WHEN value >= 4 THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN value IS NOT NULL THEN 1 ELSE 0 END), 0) AS DECIMAL(5,1)) AS state_pct_four_or_five,
       (SELECT rated FROM nat)                                           AS national_rated,
       (SELECT CAST(100.0 * four_or_five / NULLIF(rated, 0) AS DECIMAL(5,1)) FROM nat) AS national_pct_four_or_five
FROM st;
