-- Q15  How did each hospital's excess readmission ratios move from the prior program year?
-- Technique: LAG() over program FY within hospital and measure (precomputed in mart.vw_hrrp_trend, D58), filtered
--   to the current FY so each row is one hospital x measure with its prior-year ratio beside it; the state and
--   national medians for both years give the backdrop. Grain: one row per hospital x measure, current FY.
-- Caveats: a change is computed only when both years report; a ratio that appears or disappears is a change in
--   reporting, not in readmissions (change_status says which). The prior-year file comes from the Provider Data
--   Catalog archive. method_break_flag marks a pair of years across the M5 method break (shorter period, different
--   population from the first FY after settings.method_break_after_fy); such a change is not like for like and the
--   dashboard draws the marker there. No pair in the current data crosses it; the flag is in place for when one does.
DECLARE @state      CHAR(2)  = (SELECT TOP 1 state FROM mart.scope_states ORDER BY state);
DECLARE @program_fy SMALLINT = (SELECT current_hrrp_fy FROM mart.scope_settings);

SELECT t.condition_code, t.hospital_id, t.hospital_name,
       t.prior_fy, t.prior_period_label, t.prior_ratio, t.prior_discharges,
       t.program_fy, t.period_label, t.excess_readmission_ratio AS ratio, t.discharges,
       t.ratio_change, t.change_status,
       t.prior_state_median, t.state_median, t.prior_national_median, t.national_median,
       t.method_break_flag, t.break_note
FROM mart.vw_hrrp_trend AS t
WHERE t.state = @state AND t.program_fy = @program_fy
ORDER BY CASE WHEN t.ratio_change IS NULL THEN 1 ELSE 0 END, t.ratio_change DESC, t.condition_code, t.hospital_id;
