-- title: The condition behind each hospital's payment reduction (M12)
-- readme: no
-- note: One row per program FY x HRRP condition over in-scope hospitals in the payment adjustment file. 'Top' = the condition ranked first by its M12 contribution for that hospital-year (ties broken by condition code); 'with a contribution' = a contribution above 0, which needs CMS's Y indicator and an ERR above the peer-group median. The median is over the hospitals with a contribution, each a percentage of that hospital's own base operating DRG payments: contributions are never added or averaged across hospitals (M12 rule 6), so there is no column total. The two program years are listed, not trended (M5).
WITH cells AS (
    SELECT DISTINCT v.program_fy, v.condition_code
    FROM mart.vw_penalty_measure AS v
),
contrib AS (
    SELECT v.program_fy, v.condition_code, v.contribution_rank, v.penalty_contribution_pct,
           PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY v.penalty_contribution_pct)
               OVER (PARTITION BY v.program_fy, v.condition_code)                         AS median_contribution
    FROM mart.vw_penalty_measure AS v
    WHERE v.penalty_contribution_pct > 0
),
agg AS (
    SELECT c.program_fy, c.condition_code,
           SUM(CASE WHEN c.contribution_rank = 1 THEN 1 ELSE 0 END)                       AS hospitals_top_condition,
           COUNT(*)                                                                       AS hospitals_with_contribution,
           CAST(MAX(c.median_contribution) AS DECIMAL(8,4))                               AS median_contribution_pct
    FROM contrib AS c
    GROUP BY c.program_fy, c.condition_code
)
SELECT
    (SELECT TOP 1 state FROM mart.scope_states ORDER BY state)   AS state,
    CAST(x.program_fy AS VARCHAR(4))                             AS program_fy,
    x.condition_code,
    ISNULL(a.hospitals_top_condition, 0)                         AS hospitals_top_condition,
    ISNULL(a.hospitals_with_contribution, 0)                     AS hospitals_with_contribution,
    a.median_contribution_pct
FROM cells AS x
LEFT JOIN agg AS a ON a.program_fy = x.program_fy AND a.condition_code = x.condition_code
ORDER BY x.program_fy DESC, hospitals_top_condition DESC, hospitals_with_contribution DESC, x.condition_code;
