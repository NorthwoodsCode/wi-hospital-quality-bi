-- title: Medicare spending per beneficiary: where the state's hospitals sit against the national median of 1.0
-- template: {hospitals_with_score} of the {hospitals_in_file} {state} hospitals in the Medicare Spending Per Beneficiary file have a score for {period_label}. CMS divides each hospital's episode spending by the national median, so 1.0 is that median by construction: {below_1} {state} hospitals score below 1.0, {above_1} above it and {at_1} at it, and the scores run from {min_score} to {max_score}. The median of the published scores is {state_median} in {state} and {national_median} over the {national_with_score} hospitals nationally with a score.
-- readme: no
-- note: Source: CMS Medicare Spending Per Beneficiary - Hospital file (see Data sources). The score is risk-adjusted, price-standardised Medicare spending for an episode around an inpatient stay divided by the national median CMS computes, so 1.0 is that median (D61); the median of the published scores is a different statistic, taken over the hospitals whose score the file reports, and need not equal 1.0. Spending is not quality. The file lists critical access hospitals with the score withheld and a footnote, so they count among the hospitals in the file but not among those with a score. See Q14 for the hospital rows.
WITH nat AS (
    SELECT COUNT(*) AS with_score FROM dw.fact_mspb WHERE score IS NOT NULL
)
SELECT (SELECT TOP 1 state FROM mart.scope_states ORDER BY state)       AS state,
       MIN(period_label)                                                 AS period_label,
       COUNT(*)                                                          AS hospitals_in_file,
       SUM(CASE WHEN reported_flag = 1 THEN 1 ELSE 0 END)                AS hospitals_with_score,
       SUM(CASE WHEN score < 1.0 THEN 1 ELSE 0 END)                      AS below_1,
       SUM(CASE WHEN score > 1.0 THEN 1 ELSE 0 END)                      AS above_1,
       SUM(CASE WHEN score = 1.0 THEN 1 ELSE 0 END)                      AS at_1,
       MIN(score)                                                        AS min_score,
       MAX(score)                                                        AS max_score,
       MAX(state_median)                                                 AS state_median,
       MAX(national_median)                                              AS national_median,
       (SELECT with_score FROM nat)                                      AS national_with_score
FROM mart.vw_mspb;
