-- title: Hospitals by number of measures above 1.0
-- template: Of the {hospitals_reporting} {state} hospitals reporting at least one HRRP measure for program FY {program_fy} (period {period_label}), {four_or_more_above_1} have four or more of their reported ratios above 1.0, {none_above_1} have none above 1.0, and {all_six_reported} report all six measures.
-- readme: no
-- note: Counts above 1.0 are out of the measures each hospital reports (a suppressed result is not a zero). See Q04 for the per-hospital pivot.
WITH per_hospital AS (
    SELECT hospital_id, MAX(program_fy) AS program_fy, MAX(period_label) AS period_label,
           SUM(CASE WHEN reported_flag = 1 THEN 1 ELSE 0 END) AS reported,
           SUM(CASE WHEN excess_flag = 1 THEN 1 ELSE 0 END)   AS above_1
    FROM mart.vw_hrrp_scorecard
    WHERE program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
    GROUP BY hospital_id
)
SELECT (SELECT TOP 1 state FROM mart.scope_states ORDER BY state)       AS state,
       CAST(MAX(program_fy) AS VARCHAR(4))                               AS program_fy,
       MAX(period_label)                                                 AS period_label,
       SUM(CASE WHEN reported >= 1 THEN 1 ELSE 0 END)                    AS hospitals_reporting,
       SUM(CASE WHEN above_1 >= 4 THEN 1 ELSE 0 END)                     AS four_or_more_above_1,
       SUM(CASE WHEN reported >= 1 AND above_1 = 0 THEN 1 ELSE 0 END)    AS none_above_1,
       SUM(CASE WHEN reported = 6 THEN 1 ELSE 0 END)                     AS all_six_reported
FROM per_hospital;
