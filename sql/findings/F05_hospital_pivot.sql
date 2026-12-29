-- title: Hospitals with four or more reported ratios above 1.0
-- note: Current program FY. One row per hospital, measures across; an empty cell is a suppressed or not-reported result (Q04). Ratios are risk-standardised (M1); this is not a ranking by CMS.
SELECT hospital_id, hospital_name,
       MAX(CASE WHEN condition_code = 'AMI'     THEN excess_readmission_ratio END) AS ami,
       MAX(CASE WHEN condition_code = 'CABG'    THEN excess_readmission_ratio END) AS cabg,
       MAX(CASE WHEN condition_code = 'COPD'    THEN excess_readmission_ratio END) AS copd,
       MAX(CASE WHEN condition_code = 'HF'      THEN excess_readmission_ratio END) AS hf,
       MAX(CASE WHEN condition_code = 'HIPKNEE' THEN excess_readmission_ratio END) AS hip_knee,
       MAX(CASE WHEN condition_code = 'PN'      THEN excess_readmission_ratio END) AS pn,
       SUM(CASE WHEN reported_flag = 1 THEN 1 ELSE 0 END) AS reported,
       SUM(CASE WHEN excess_flag = 1 THEN 1 ELSE 0 END)   AS above_1
FROM mart.vw_hrrp_scorecard
WHERE program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
GROUP BY hospital_id, hospital_name
HAVING SUM(CASE WHEN excess_flag = 1 THEN 1 ELSE 0 END) >= 4
ORDER BY above_1 DESC, reported DESC, hospital_id;
