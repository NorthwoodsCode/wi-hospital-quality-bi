-- title: Reported ratios by measure: hospitals reporting, share above 1.0, state and national medians
-- note: Current program FY. Medians are over reporting hospitals not flagged low-volume (M2). State peers are not CMS peer groups (M3).
WITH nat AS (
    SELECT m.condition_code,
           COUNT(*) AS national_reporting,
           CAST(100.0 * SUM(CASE WHEN f.excess_flag = 1 THEN 1 ELSE 0 END) / COUNT(*) AS DECIMAL(5,1)) AS national_pct_above_1
    FROM dw.fact_hrrp AS f JOIN dw.dim_measure AS m ON m.measure_key = f.measure_key
    WHERE f.excess_readmission_ratio IS NOT NULL AND f.program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
    GROUP BY m.condition_code
)
SELECT s.condition_code                                                      AS measure,
       CAST(MAX(s.program_fy) AS VARCHAR(4))                                 AS program_fy,
       COUNT(*)                                                              AS hospitals_with_rows,
       SUM(CASE WHEN s.reported_flag = 1 THEN 1 ELSE 0 END)                  AS hospitals_reporting,
       SUM(CASE WHEN s.excess_flag = 1 THEN 1 ELSE 0 END)                    AS above_1,
       CAST(100.0 * SUM(CASE WHEN s.excess_flag = 1 THEN 1 ELSE 0 END)
            / NULLIF(SUM(CASE WHEN s.reported_flag = 1 THEN 1 ELSE 0 END), 0) AS DECIMAL(5,1)) AS pct_above_1,
       MAX(s.state_peer_median)                                              AS state_median,
       MAX(s.national_median)                                                AS national_median,
       MAX(n.national_reporting)                                             AS national_reporting,
       MAX(n.national_pct_above_1)                                           AS national_pct_above_1
FROM mart.vw_hrrp_scorecard AS s
JOIN nat AS n ON n.condition_code = s.condition_code
WHERE s.program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
GROUP BY s.condition_code
ORDER BY s.condition_code;
