-- Q11  Who carries a payment reduction, and how large?
-- Technique: DENSE_RANK() OVER (PARTITION BY program FY ORDER BY penalty_pct DESC) within the state, a cap check
--   (factor 0.97 <=> the 3% maximum) and a check that CMS's published 'Payment reduction percentage' equals
--   (1 - factor) x 100 (M6), with PERCENT_RANK() for the national position. Grain: one row per hospital x program FY.
-- Caveats: the penalty is a percentage of base operating DRG payments, which these files do not contain; no dollar
--   figure is computed (M6). Two program years are listed, each labelled; the newer year's factors are shown apart
--   because no hospital-level ratio file for that FY is loaded, and nothing here joins a factor to a ratio of
--   another year (M7, T14). The two years also differ in data period and population (M5), so they are listed,
--   not trended. Rank 1 = largest reduction among the state's hospitals in the file for that year.
DECLARE @state CHAR(2) = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);

SELECT
    v.program_fy,
    v.fy_label,
    v.hospital_id,
    v.hospital_name,
    v.health_system,
    v.payment_adjustment_factor,
    v.penalty_pct,
    v.penalty_pct_published,
    CASE WHEN v.penalty_pct_published IS NULL THEN 'not published'
         WHEN ABS(v.penalty_pct - v.penalty_pct_published) <= 0.005 THEN 'agrees' ELSE 'differs' END AS published_pct_check,
    v.reduction_flag,
    v.at_cap_flag,
    CASE WHEN v.at_cap_flag = 1 THEN 'at the 3% maximum' WHEN v.reduction_flag = 1 THEN 'reduction below the maximum' ELSE 'no reduction' END AS cap_check,
    v.state_rank,
    v.state_peer_n,
    v.state_median_penalty_pct,
    v.national_percentile,
    v.national_peer_n,
    v.national_median_penalty_pct,
    v.measures_eligible,
    v.measures_with_penalty_indicator,
    v.cms_peer_group,
    v.dual_proportion,
    v.penalty_basis
FROM mart.vw_penalty AS v
WHERE v.state = @state
ORDER BY v.program_fy DESC, v.state_rank, v.hospital_id;
