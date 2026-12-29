-- title: Payment reductions under HRRP, by program fiscal year
-- template: For program FY {program_fy}, {hospitals_in_file} {state} hospitals in the CMS payment adjustment file are matched to the hospital list; {with_reduction} of them carry a payment reduction (factor below 1.0), {at_cap} at the 3% maximum, and the median reduction is {median_penalty_pct}% of base operating DRG payments (mean {mean_penalty_pct}%). Nationally {national_pct_with_reduction}% of the {national_hospitals} matched hospitals carry a reduction. {fy_note}
-- readme: first
-- note: Penalty percentage = (1 - payment adjustment factor) x 100 (M6); the files carry no payments, so no dollar figure is computed. Hospitals are counted once matched to the hospital list; unmatched rows are in Q12 and vw_data_quality. One sentence per program FY, newest first; the newer year's factors are shown apart from the ratio file's year, never joined to it (M7), and the two years differ in data period and population (M5), so they are listed, not trended. Source: CMS IPPS final rule, HRRP supplemental data files (see Data sources).
WITH nat AS (
    SELECT program_fy, COUNT(*) AS n, SUM(CAST(reduction_flag AS INT)) AS with_reduction
    FROM dw.fact_hrrp_penalty
    GROUP BY program_fy
),
st AS (
    SELECT program_fy, MAX(fy_label) AS fy_label, MAX(CAST(ratio_file_fy_matches AS INT)) AS ratio_fy,
           COUNT(*) AS hospitals_in_file,
           SUM(CAST(reduction_flag AS INT)) AS with_reduction,
           SUM(CAST(at_cap_flag AS INT))    AS at_cap,
           CAST(AVG(penalty_pct) AS DECIMAL(5,3))  AS mean_penalty_pct,
           MAX(state_median_penalty_pct)           AS median_penalty_pct
    FROM mart.vw_penalty
    GROUP BY program_fy
)
SELECT
    (SELECT TOP 1 state FROM mart.scope_states ORDER BY state)       AS state,
    CAST(st.program_fy AS VARCHAR(4))                                 AS program_fy,
    st.hospitals_in_file,
    st.with_reduction,
    st.at_cap,
    FORMAT(st.median_penalty_pct, '0.00')                             AS median_penalty_pct,
    FORMAT(st.mean_penalty_pct, '0.00')                               AS mean_penalty_pct,
    nat.n                                                             AS national_hospitals,
    CAST(100.0 * nat.with_reduction / nat.n AS DECIMAL(5,1))          AS national_pct_with_reduction,
    CASE WHEN st.ratio_fy = 1 THEN 'This is the program FY of the loaded hospital-level ratio file.'
         ELSE CONCAT('No hospital-level ratio file for FY ', st.program_fy, ' is loaded, so these factors are shown apart from the FY ',
                     (SELECT MAX(program_fy) FROM dw.fact_hrrp), ' ratios and never joined to them (M7); the two years differ in data period and population (M5) and are listed, not trended.') END AS fy_note
FROM st
JOIN nat ON nat.program_fy = st.program_fy
ORDER BY st.program_fy DESC;
