-- Q14  How does Medicare spending per beneficiary sit beside each hospital's readmission results?
-- Technique: three LEFT JOINs from the in-scope hospital list to vw_mspb (the spending score, its state rank and
--   national percentile), to the current-FY HRRP scorecard aggregated per hospital (measures reported, above 1.0)
--   and to the HCAHPS summary star. Grain: one row per in-scope hospital.
-- Caveats: three statistics over three different periods and populations (the MSPB calendar year, the HRRP
--   performance period, the survey year); the row puts them side by side and infers nothing from one to another.
--   MSPB 1.0 is the national median episode spending by CMS's construction (vw_mspb.national_median is the median of
--   the published scores, a different statistic); a critical access hospital is listed with its score withheld (D61).
DECLARE @state CHAR(2) = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);

SELECT h.hospital_id, h.hospital_name, h.hospital_type, h.is_critical_access, h.health_system,
       b.period_label                               AS mspb_period,
       b.score                                      AS mspb_score,
       b.score_above_one_flag                       AS mspb_score_above_one,
       b.state_rank                                 AS mspb_state_rank,
       b.state_peer_n                               AS mspb_state_peer_n,
       b.national_percentile                        AS mspb_national_percentile,
       b.not_reported_reason                        AS mspb_not_reported_reason,
       r.program_fy                                 AS hrrp_program_fy,
       r.measures_reported                          AS hrrp_measures_reported,
       r.measures_above_1                           AS hrrp_measures_above_1,
       s.value                                      AS hcahps_summary_star,
       s.period_label                               AS hcahps_period
FROM mart.vw_hospital AS h
LEFT JOIN mart.vw_mspb AS b ON b.hospital_id = h.hospital_id
LEFT JOIN (
    SELECT hospital_id, MAX(program_fy) AS program_fy,
           SUM(CASE WHEN reported_flag = 1 THEN 1 ELSE 0 END) AS measures_reported,
           SUM(CASE WHEN excess_flag = 1 THEN 1 ELSE 0 END)   AS measures_above_1
    FROM mart.vw_hrrp_scorecard
    WHERE program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)
    GROUP BY hospital_id
) AS r ON r.hospital_id = h.hospital_id
LEFT JOIN mart.vw_hcahps AS s ON s.hospital_id = h.hospital_id AND s.measure_id = 'H_STAR_RATING'
WHERE h.state = @state
ORDER BY CASE WHEN b.score IS NULL THEN 1 ELSE 0 END, b.score DESC, h.hospital_id;
