-- Q13  How do the state's hospitals rate on the HCAHPS star measures?
-- Technique: conditional aggregation pivot of the twelve star ratings (the summary star and eleven domain stars)
--   per hospital, with the hospital-level survey counts and a count of star measures reported. Grain: one row per
--   hospital in the survey file. The twelve ids are listed because a pivot needs its columns named; staging
--   recognises the measures by suffix, so a thirteenth star measure would reach vw_hcahps without appearing here.
-- Caveats: stars are CMS's own 1-5 summary of the linear scores, published only for hospitals with enough
--   completed surveys; a NULL cell is a withheld rating, not a low one (the footnote says why). Survey period
--   is the calendar year in vw_hcahps.period_label. Stars compare patient experience, not clinical outcomes (D60).
DECLARE @state CHAR(2) = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);

SELECT v.hospital_id, v.hospital_name, v.is_critical_access,
       MIN(v.period_label)                                                              AS period,
       MAX(CASE WHEN v.measure_id = 'H_STAR_RATING'            THEN v.value END)        AS summary_star,
       MAX(CASE WHEN v.measure_id = 'H_COMP_1_STAR_RATING'     THEN v.value END)        AS nurse_communication,
       MAX(CASE WHEN v.measure_id = 'H_COMP_2_STAR_RATING'     THEN v.value END)        AS doctor_communication,
       MAX(CASE WHEN v.measure_id = 'H_COMP_3_STAR_RATING'     THEN v.value END)        AS staff_responsiveness,
       MAX(CASE WHEN v.measure_id = 'H_COMP_5_STAR_RATING'     THEN v.value END)        AS communication_about_medicines,
       MAX(CASE WHEN v.measure_id = 'H_COMP_6_STAR_RATING'     THEN v.value END)        AS discharge_information,
       MAX(CASE WHEN v.measure_id = 'H_COMP_8_STAR_RATING'     THEN v.value END)        AS restfulness,
       MAX(CASE WHEN v.measure_id = 'H_COMP_9_STAR_RATING'     THEN v.value END)        AS care_coordination,
       MAX(CASE WHEN v.measure_id = 'H_SYMP_STAR_RATING'       THEN v.value END)        AS symptoms_after_stay,
       MAX(CASE WHEN v.measure_id = 'H_CLEAN_STAR_RATING'      THEN v.value END)        AS cleanliness,
       MAX(CASE WHEN v.measure_id = 'H_HSP_RATING_STAR_RATING' THEN v.value END)        AS overall_rating,
       MAX(CASE WHEN v.measure_id = 'H_RECMND_STAR_RATING'     THEN v.value END)        AS recommend_hospital,
       SUM(CASE WHEN v.measure_type = 'star' AND v.value IS NOT NULL THEN 1 ELSE 0 END) AS star_measures_reported,
       SUM(CASE WHEN v.measure_type = 'star' THEN 1 ELSE 0 END)                         AS star_measures_in_file,
       MAX(v.completed_surveys)                                                         AS completed_surveys,
       MAX(v.response_rate_pct)                                                         AS response_rate_pct,
       MAX(CASE WHEN v.measure_id = 'H_STAR_RATING' THEN v.footnote_texts END)          AS summary_star_footnote
FROM mart.vw_hcahps AS v
WHERE v.state = @state
GROUP BY v.hospital_id, v.hospital_name, v.is_critical_access
ORDER BY summary_star DESC, star_measures_reported DESC, v.hospital_id;
