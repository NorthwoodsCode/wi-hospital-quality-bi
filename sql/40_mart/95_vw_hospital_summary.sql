-- mart.vw_hospital_summary: one row per in-scope hospital in vw_hospital, for the current HRRP program FY
-- (mart.scope_settings.current_hrrp_fy), BUILD_SPEC_ADDENDUM Phase 12 (12.1). The presentation layer fills fixed
-- sentence templates from this row (12.2): counts and values only, no adjective (C3).
--   hrrp_status                  the 'hrrp' reason from vw_coverage for the current FY: reported |
--                                present_all_suppressed | critical_access_exempt | not_in_file
--   measures_with_rows           scorecard rows of the hospital for the current FY (one per HRRP measure in the file)
--   measures_reported            rows with a ratio; above_one / at_or_below_one split them at 1.0
--   measures_low_volume          rows flagged low-volume (M2); measures_unknown_volume: reported rows whose discharge
--                                count CMS withheld (the build sheet's Unknown-Volume Results)
--   measures_state_tukey_outlier rows outside the state Tukey fences (M4)
--   lowest / highest             the reported ratio extremes and their condition; ties break on condition_code
--   low_volume_threshold         settings.low_volume_threshold, carried so the M2 sentence can name it without a
--                                database or a typed number (DEVIATIONS D70)
-- The view carries no penalty column (M7, T14): the summary's payment lines are formatted from vw_penalty rows,
-- one per program FY, each naming its year.
CREATE OR ALTER VIEW mart.vw_hospital_summary AS
WITH cur AS (
    SELECT current_hrrp_fy, low_volume_threshold FROM mart.scope_settings
),
rows_fy AS (
    SELECT s.hospital_id, s.condition_code, s.period_label, s.excess_readmission_ratio AS ratio,
           s.discharges, s.low_volume_flag, s.state_tukey_outlier
    FROM mart.vw_hrrp_scorecard AS s
    CROSS JOIN cur
    WHERE s.program_fy = cur.current_hrrp_fy
),
agg AS (
    SELECT hospital_id,
           COUNT(*)                                                                   AS measures_with_rows,
           SUM(CASE WHEN ratio IS NOT NULL THEN 1 ELSE 0 END)                         AS measures_reported,
           SUM(CASE WHEN ratio > 1 THEN 1 ELSE 0 END)                                 AS measures_above_one,
           SUM(CASE WHEN ratio <= 1 THEN 1 ELSE 0 END)                                AS measures_at_or_below_one,
           SUM(CASE WHEN low_volume_flag = 1 THEN 1 ELSE 0 END)                       AS measures_low_volume,
           SUM(CASE WHEN ratio IS NOT NULL AND discharges IS NULL THEN 1 ELSE 0 END)  AS measures_unknown_volume,
           SUM(CASE WHEN state_tukey_outlier = 1 THEN 1 ELSE 0 END)                   AS measures_state_tukey_outlier,
           MAX(period_label)                                                          AS period_label
    FROM rows_fy
    GROUP BY hospital_id
),
extremes AS (
    -- over the reported rows only (ratio ASC would put NULLs first in T-SQL); ties break on condition_code
    SELECT hospital_id,
           MAX(CASE WHEN rn_low  = 1 THEN condition_code END) AS lowest_ratio_condition,
           MAX(CASE WHEN rn_low  = 1 THEN ratio END)          AS lowest_ratio,
           MAX(CASE WHEN rn_high = 1 THEN condition_code END) AS highest_ratio_condition,
           MAX(CASE WHEN rn_high = 1 THEN ratio END)          AS highest_ratio
    FROM (SELECT hospital_id, condition_code, ratio,
                 ROW_NUMBER() OVER (PARTITION BY hospital_id ORDER BY ratio ASC,  condition_code) AS rn_low,
                 ROW_NUMBER() OVER (PARTITION BY hospital_id ORDER BY ratio DESC, condition_code) AS rn_high
          FROM rows_fy WHERE ratio IS NOT NULL) AS r
    GROUP BY hospital_id
)
SELECT
    h.hospital_id,
    h.hospital_name,
    cur.current_hrrp_fy                                   AS program_fy,
    COALESCE(a.period_label, p.period_label)              AS period_label,
    CAST(COALESCE(c.reason, CASE WHEN h.is_critical_access = 1 THEN 'critical_access_exempt' ELSE 'not_in_file' END) AS NVARCHAR(40)) AS hrrp_status,
    ISNULL(a.measures_with_rows, 0)                       AS measures_with_rows,
    ISNULL(a.measures_reported, 0)                        AS measures_reported,
    ISNULL(a.measures_above_one, 0)                       AS measures_above_one,
    ISNULL(a.measures_at_or_below_one, 0)                 AS measures_at_or_below_one,
    ISNULL(a.measures_low_volume, 0)                      AS measures_low_volume,
    ISNULL(a.measures_unknown_volume, 0)                  AS measures_unknown_volume,
    ISNULL(a.measures_state_tukey_outlier, 0)             AS measures_state_tukey_outlier,
    e.lowest_ratio_condition,
    e.lowest_ratio,
    e.highest_ratio_condition,
    e.highest_ratio,
    cur.low_volume_threshold
FROM mart.vw_hospital AS h
CROSS JOIN cur
LEFT JOIN agg      AS a ON a.hospital_id = h.hospital_id
LEFT JOIN extremes AS e ON e.hospital_id = h.hospital_id
LEFT JOIN mart.vw_coverage AS c ON c.hospital_id = h.hospital_id AND c.dataset = 'hrrp' AND c.reason <> 'not_in_hospital_file'
OUTER APPLY (SELECT MAX(s.period_label) AS period_label FROM mart.vw_hrrp_scorecard AS s WHERE s.program_fy = cur.current_hrrp_fy) AS p;
GO
