-- title: Share of reported ratios above 1.0, all six HRRP measures
-- template: Across the six HRRP measures, {state} hospitals report {reported_results} ratios for program FY {program_fy} (period {period_label}); {above_1} of them ({pct_above_1}%) are above 1.0, meaning more readmissions than expected for those hospitals' patients, and {at_or_below_1} are at or below 1.0. Nationally {national_pct_above_1}% of reported ratios are above 1.0.
-- readme: yes
-- note: Measure: excess readmission ratio (M1). Peer statistics exclude low-volume rows (M2); here every reported ratio counts.
WITH scoped AS (
    SELECT * FROM mart.vw_hrrp_scorecard WHERE reported_flag = 1 AND program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
),
nat AS (
    SELECT COUNT(*) AS n, SUM(CASE WHEN excess_flag = 1 THEN 1 ELSE 0 END) AS above
    FROM dw.fact_hrrp WHERE excess_readmission_ratio IS NOT NULL AND program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
)
SELECT
    (SELECT TOP 1 state FROM mart.scope_states ORDER BY state)             AS state,
    CAST(MAX(s.program_fy) AS VARCHAR(4))                                   AS program_fy,
    MAX(s.period_label)                                                     AS period_label,
    COUNT(*)                                                                AS reported_results,
    SUM(CASE WHEN s.excess_flag = 1 THEN 1 ELSE 0 END)                      AS above_1,
    SUM(CASE WHEN s.excess_flag = 0 THEN 1 ELSE 0 END)                      AS at_or_below_1,
    CAST(100.0 * SUM(CASE WHEN s.excess_flag = 1 THEN 1 ELSE 0 END) / COUNT(*) AS DECIMAL(5,1)) AS pct_above_1,
    (SELECT CAST(100.0 * above / n AS DECIMAL(5,1)) FROM nat)          AS national_pct_above_1
FROM scoped AS s;
