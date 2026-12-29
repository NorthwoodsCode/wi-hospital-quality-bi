-- title: Results that stand out among state peers (|z| of 2 or more, or outside the Tukey fences)
-- note: z = (ratio - state peer mean) / state peer sample standard deviation, NULL below the minimum peer count; fences = Q1 - k x IQR and Q3 + k x IQR (M4). State peers are not CMS peer groups (M3). A statistical outlier is not a CMS judgement.
SELECT condition_code AS measure, hospital_id, hospital_name, excess_readmission_ratio AS ratio, discharges,
       state_z, state_peer_n, state_tukey_outlier AS outside_tukey_fences, state_lower_fence, state_upper_fence,
       national_percentile, program_fy
FROM mart.vw_hrrp_scorecard
WHERE ABS(state_z) >= 2 OR state_tukey_outlier = 1
ORDER BY condition_code, excess_readmission_ratio DESC;
