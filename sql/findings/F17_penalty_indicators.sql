-- title: Conditions behind the payment reductions: eligible discharges and CMS's penalty indicator
-- note: One row per program FY x HRRP condition over in-scope hospitals in the payment adjustment file. 'Eligible' = 25 or more eligible discharges, CMS's minimum for a condition to count; the penalty indicator is CMS's own Y/N for an ERR above the peer-group median ERR, reproduced as published, not recomputed (D52: a few indicators sit on a tie at four decimals). The ERRs are the payment file's own values (M7); mean_excess_vs_cms_peer_median averages ERR minus the CMS peer-group median ERR over hospitals with an ERR. The two program years differ in data period and population (M5): rows are listed per FY, not trended.
SELECT
    (SELECT TOP 1 state FROM mart.scope_states ORDER BY state)                               AS state,
    CAST(v.program_fy AS VARCHAR(4))                                                         AS program_fy,
    v.condition_code,
    COUNT(*)                                                                                 AS hospitals_in_file,
    SUM(CASE WHEN v.eligible_discharges IS NOT NULL THEN 1 ELSE 0 END)                       AS hospitals_with_discharges,
    SUM(CASE WHEN v.eligible_discharges >= 25 THEN 1 ELSE 0 END)                             AS hospitals_eligible,
    SUM(CASE WHEN v.penalty_indicator = 1 THEN 1 ELSE 0 END)                                 AS hospitals_with_penalty_indicator,
    CAST(100.0 * SUM(CASE WHEN v.penalty_indicator = 1 THEN 1 ELSE 0 END)
         / NULLIF(SUM(CASE WHEN v.eligible_discharges >= 25 THEN 1 ELSE 0 END), 0) AS DECIMAL(5,1)) AS pct_of_eligible_with_indicator,
    CAST(AVG(v.excess_vs_peer_median) AS DECIMAL(6,4))                                       AS mean_excess_vs_cms_peer_median,
    MAX(v.cms_peer_group_median_err) - MIN(v.cms_peer_group_median_err)                      AS cms_peer_group_median_spread
FROM mart.vw_penalty_measure AS v
GROUP BY v.program_fy, v.condition_code
ORDER BY v.program_fy DESC, hospitals_with_penalty_indicator DESC, v.condition_code;
