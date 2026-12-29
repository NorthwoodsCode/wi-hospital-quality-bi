-- mart.vw_penalty and mart.vw_penalty_measure, with the two M12 helpers behind them (BUILD_SPEC §10.1, M6, M7;
-- BUILD_SPEC_ADDENDUM A5 and Phase 10, M12).
--
-- M12 is written once. mart.penalty_contribution computes, for every hospital x HRRP condition x program FY in
-- the payment file (national, unscoped, not exported: only vw_* views are), the condition's contribution to the
-- hospital's payment reduction from the file's own per-condition inputs; mart.penalty_recompute sums the six,
-- applies the cap and compares the result with the published penalty_pct. The two exported views read those
-- helpers, and so do finding F22, the profile section and T18, so there is one definition. The published factor
-- remains the reported fact (M6): the recomputation is a check shown beside it, never in its place.

-- Per condition (M12):
--   contribution_pct = neutrality_modifier x drg_payment_ratio x max(ERR - CMS peer-group median ERR, 0) x 100
--                      where CMS's penalty indicator is Y; 0 where it is N or NULL;
--                      NULL only where the indicator is Y, the ERR is above the median (or unknown) and an input is
--                      withheld (D69); a Y row at or below the median contributes 0 even with a withheld ratio
-- The value is left unrounded here: sums are taken first and rounded last (M12 rule 4). ERR and the median are
-- the payment file's own (M7); excess_vs_peer_median is their difference as stored in dw (exact at four
-- decimals). A Y indicator on a tie at four decimals (D52) contributes 0. The unit is percentage points of the
-- hospital's own base operating DRG payments: no dollars (M6), nothing added across hospitals (M12 rule 6).
CREATE OR ALTER VIEW mart.penalty_contribution AS
SELECT
    pm.hospital_key,
    pm.measure_key,
    pm.program_fy,
    f.neutrality_modifier,
    CASE WHEN pm.penalty_indicator IS NULL OR pm.penalty_indicator = 0 THEN 0                -- N or NULL: no contribution
         WHEN pm.excess_vs_peer_median <= 0 THEN 0                                            -- Y on a tie or below the median (D52): 0 whatever the ratio
         WHEN pm.excess_vs_peer_median IS NULL OR pm.drg_payment_ratio IS NULL OR f.neutrality_modifier IS NULL THEN NULL   -- Y with a withheld input (D69)
         ELSE f.neutrality_modifier * pm.drg_payment_ratio * 100 * pm.excess_vs_peer_median END AS contribution_pct,
    CAST(CASE WHEN pm.penalty_indicator = 1
               AND (pm.excess_vs_peer_median IS NULL
                    OR (pm.excess_vs_peer_median > 0 AND (pm.drg_payment_ratio IS NULL OR f.neutrality_modifier IS NULL)))
              THEN 1 ELSE 0 END AS BIT)                                                       AS input_withheld_flag   -- the same condition as the NULL branch above
FROM dw.fact_hrrp_penalty_measure AS pm
JOIN dw.fact_hrrp_penalty         AS f ON f.hospital_key = pm.hospital_key AND f.program_fy = pm.program_fy;
GO

-- Per hospital x program FY (M12): the uncapped sum, the capped recomputation and its residual against the
-- published penalty_pct, the match within settings.penalty_recompute_tolerance_pct, and the ranking of the
-- conditions. Every output is NULL when any contribution is unknown (a withheld input on a Y row), so a partial
-- sum is never passed off as a match (D69).
CREATE OR ALTER VIEW mart.penalty_recompute AS
WITH cap AS (
    -- The M6 cap, written once: a factor of 0.97 is a reduction of (1 - 0.97) x 100 = 3 percentage points. The
    -- same program constant is the literal 0.97 behind at_cap_flag in sql/30_dw/80_fact_hrrp_penalty.sql; T18
    -- asserts the two agree. It is a program rule, not a setting (M12 rule 8).
    SELECT CAST(3 AS DECIMAL(5,3)) AS cap_pct
),
ranked AS (
    SELECT c.hospital_key, c.program_fy, c.contribution_pct, m.condition_code,
           ROW_NUMBER() OVER (PARTITION BY c.hospital_key, c.program_fy ORDER BY c.contribution_pct DESC, m.condition_code) AS rn
    FROM mart.penalty_contribution AS c
    JOIN dw.dim_measure AS m ON m.measure_key = c.measure_key
),
sums AS (
    SELECT r.hospital_key, r.program_fy,
           COUNT(*) - COUNT(r.contribution_pct)                                                 AS conditions_with_withheld_input,
           CASE WHEN COUNT(*) = COUNT(r.contribution_pct) THEN SUM(r.contribution_pct) END      AS uncapped_pct,   -- unrounded (M12 rule 4)
           SUM(CASE WHEN r.contribution_pct > 0 THEN 1 ELSE 0 END)                              AS conditions_contributing,
           MAX(CASE WHEN r.rn = 1 AND r.contribution_pct > 0 THEN r.condition_code END)         AS top_contributing_condition,
           MAX(CASE WHEN r.rn = 1 AND r.contribution_pct > 0 THEN r.contribution_pct END)        AS top_contribution_pct
    FROM ranked AS r
    GROUP BY r.hospital_key, r.program_fy
),
capped AS (
    SELECT s.*, cap.cap_pct,
           CASE WHEN s.uncapped_pct > cap.cap_pct THEN cap.cap_pct ELSE s.uncapped_pct END     AS recomputed_pct
    FROM sums AS s
    CROSS JOIN cap
)
SELECT
    f.hospital_key,
    f.program_fy,
    f.penalty_pct,                                                                              -- the published reduction, (1 - factor) x 100 (M6)
    c.uncapped_pct                                                   AS penalty_uncapped_pct,
    c.recomputed_pct                                                 AS penalty_recomputed_pct,
    c.recomputed_pct - f.penalty_pct                                 AS recompute_residual_pct,
    CAST(CASE WHEN c.recomputed_pct IS NULL THEN NULL
              WHEN ABS(c.recomputed_pct - f.penalty_pct) <= cfg.penalty_recompute_tolerance_pct THEN 1 ELSE 0 END AS BIT) AS recompute_matches,
    CAST(CASE WHEN c.uncapped_pct IS NULL THEN NULL
              WHEN c.uncapped_pct > c.cap_pct THEN 1 ELSE 0 END AS BIT)                         AS cap_binds_flag,
    CASE WHEN c.uncapped_pct IS NULL THEN NULL ELSE c.conditions_contributing END               AS conditions_contributing,
    CASE WHEN c.uncapped_pct IS NULL THEN NULL ELSE c.top_contributing_condition END            AS top_contributing_condition,
    CAST(CASE WHEN c.uncapped_pct > 0
              THEN 100.0 * CAST(c.top_contribution_pct AS DECIMAL(18,8)) / CAST(c.uncapped_pct AS DECIMAL(18,8)) END AS DECIMAL(5,1)) AS top_contribution_share_pct,   -- the rank-1 share of the uncapped sum, the same figure as vw_penalty_measure.contribution_share_pct at rank 1 (Phase 12, D71)
    c.conditions_with_withheld_input,
    cfg.penalty_recompute_tolerance_pct                              AS tolerance_pct
FROM dw.fact_hrrp_penalty AS f
JOIN capped AS c ON c.hospital_key = f.hospital_key AND c.program_fy = f.program_fy
CROSS JOIN mart.scope_settings AS cfg;
GO

-- mart.vw_penalty: one row per in-scope hospital x program fiscal year from the IPPS supplemental file
-- (BUILD_SPEC §10.1, M6, M7). penalty_pct = (1 - payment_adjustment_factor) x 100, a percentage of base operating
-- DRG payments; no dollars are estimated here (the dashboard's what-if multiplies a user-entered amount, M6).
-- Every row is labelled with whether a hospital-level ratio file for the same program FY is loaded; the newest
-- factor file can be a year ahead of the ratio file, and the two are never placed in one row (M7, T14).
-- The file also carries CMS's own peer grouping (dual proportion, peer group 1-5), which is passed through; the
-- scorecard's state peers remain a different thing (M3, D51). state_rank 1 = largest reduction in the state.
-- Phase 10 adds the M12 recomputation beside the published value (penalty_uncapped_pct, penalty_recomputed_pct,
-- recompute_residual_pct, recompute_matches, cap_binds_flag, conditions_contributing, top_contributing_condition;
-- Phase 12 adds top_contribution_share_pct for the summary line, D71),
-- read from mart.penalty_recompute; penalty_pct stays the reported fact.
CREATE OR ALTER VIEW mart.vw_penalty AS
WITH ratio_fys AS (
    SELECT DISTINCT program_fy FROM dw.fact_hrrp
),
base AS (
    SELECT
        h.facility_id, h.facility_name, h.state, h.is_critical_access, hs.health_system_name,
        f.program_fy, f.payment_adjustment_factor, f.penalty_pct, f.penalty_pct_published, f.reduction_flag, f.at_cap_flag,
        f.dual_proportion, f.cms_peer_group, f.neutrality_modifier, f.measures_eligible, f.measures_with_penalty_indicator,
        CASE WHEN r.program_fy IS NULL THEN 0 ELSE 1 END AS ratio_file_fy_matches,
        rc.penalty_uncapped_pct, rc.penalty_recomputed_pct, rc.recompute_residual_pct, rc.recompute_matches, rc.cap_binds_flag,
        rc.conditions_contributing, rc.top_contributing_condition, rc.top_contribution_share_pct
    FROM dw.fact_hrrp_penalty AS f
    JOIN dw.dim_hospital      AS h  ON h.hospital_key = f.hospital_key
    JOIN dw.dim_health_system AS hs ON hs.health_system_key = h.health_system_key
    LEFT JOIN ratio_fys       AS r  ON r.program_fy = f.program_fy
    LEFT JOIN mart.penalty_recompute AS rc ON rc.hospital_key = f.hospital_key AND rc.program_fy = f.program_fy
),
stats AS (
    SELECT
        b.*,
        DENSE_RANK()   OVER (PARTITION BY state, program_fy ORDER BY penalty_pct DESC) AS state_rank,
        COUNT(*)       OVER (PARTITION BY state, program_fy)                          AS state_peer_n,
        PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY penalty_pct) OVER (PARTITION BY state, program_fy) AS state_median_pct,
        PERCENT_RANK() OVER (PARTITION BY program_fy ORDER BY penalty_pct)             AS national_pct_rank,
        COUNT(*)       OVER (PARTITION BY program_fy)                                 AS national_peer_n,
        PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY penalty_pct) OVER (PARTITION BY program_fy) AS national_median_pct
    FROM base AS b
)
SELECT
    st.facility_id                                   AS hospital_id,
    st.facility_name                                 AS hospital_name,
    st.state,
    st.health_system_name                            AS health_system,
    st.is_critical_access,
    st.program_fy,
    CAST(CONCAT(CASE WHEN st.ratio_file_fy_matches = 1
                     THEN CONCAT('FY ', st.program_fy, ': same program FY as the loaded ratio file')
                     ELSE CONCAT('FY ', st.program_fy, ': no hospital-level ratio file loaded for this FY, shown apart (M7)') END,
                -- M5 break marker (settings.method_break_after_fy, D59): after it the data period and population differ, so years are listed, not trended
                CASE WHEN st.program_fy > (SELECT method_break_after_fy FROM mart.scope_settings) THEN '; data period and population differ from earlier years (M5)' END) AS NVARCHAR(200)) AS fy_label,
    CAST(st.ratio_file_fy_matches AS BIT)            AS ratio_file_fy_matches,
    st.payment_adjustment_factor,
    st.penalty_pct,                                  -- (1 - factor) x 100: the reported fact (M6)
    st.penalty_pct_published,                        -- CMS's 'Payment reduction percentage', as published
    st.reduction_flag,                               -- factor below 1.0
    st.at_cap_flag,                                  -- factor 0.97, the 3% maximum (M6)
    st.dual_proportion,                              -- CMS: share of dual-eligible stays (D51)
    st.cms_peer_group,                               -- CMS: 1 (lowest dual proportion) to 5
    st.neutrality_modifier,
    st.measures_eligible,                            -- conditions with 25 or more eligible discharges
    st.measures_with_penalty_indicator,              -- conditions CMS marks Y (ERR above the peer-group median)
    st.state_rank,                                   -- 1 = largest reduction among the state's hospitals in the file
    st.state_peer_n,
    CAST(st.state_median_pct    AS DECIMAL(5,3))     AS state_median_penalty_pct,
    CAST(st.national_pct_rank * 100 AS DECIMAL(5,1)) AS national_percentile,   -- share of hospitals in the file with a smaller reduction
    st.national_peer_n,
    CAST(st.national_median_pct AS DECIMAL(5,3))     AS national_median_penalty_pct,
    CAST(st.penalty_uncapped_pct   AS DECIMAL(8,4))  AS penalty_uncapped_pct,      -- M12: sum of the six per-condition contributions, before the cap
    CAST(st.penalty_recomputed_pct AS DECIMAL(8,4))  AS penalty_recomputed_pct,    -- M12: the smaller of that sum and the 3-point cap; a check beside penalty_pct, never in its place
    CAST(st.recompute_residual_pct AS DECIMAL(8,4))  AS recompute_residual_pct,    -- penalty_recomputed_pct - penalty_pct
    st.recompute_matches,                            -- 1 when |residual| is within settings.penalty_recompute_tolerance_pct; NULL when not recomputable (D69)
    st.cap_binds_flag,                               -- 1 when the uncapped sum exceeds the cap
    st.conditions_contributing,                      -- conditions with a contribution above 0
    st.top_contributing_condition,                   -- condition_code at contribution rank 1; NULL when nothing contributes
    st.top_contribution_share_pct,                   -- that condition's share of the uncapped sum (Phase 12 summary line, D71); NULL with it
    CAST('percentage of base operating DRG payments; dollars only as a user what-if (M6); joined to ratios only on the same program FY (M7); recomputed beside the published factor, which stays the reported value (M12)' AS NVARCHAR(220)) AS penalty_basis
FROM stats AS st
WHERE st.state IN (SELECT state FROM mart.scope_states);
GO

-- mart.vw_penalty_measure: one row per in-scope hospital x HRRP condition x program FY from the supplemental file:
-- the per-condition inputs CMS publishes with the factor (eligible discharges, the payment file's own ERR, the
-- CMS peer-group median ERR, the penalty indicator, the DRG payment ratio). The PDC file's excess readmission
-- ratio is joined for the same hospital, measure AND program FY only (M7, T14); for a program FY without a
-- loaded ratio file every pdc_* column is NULL and pdc_ratio_file_loaded is 0.
-- Phase 10 adds the M12 contribution of each condition (penalty_contribution_pct), its share of the hospital-year's
-- uncapped sum and its rank, read from mart.penalty_contribution and mart.penalty_recompute.
CREATE OR ALTER VIEW mart.vw_penalty_measure AS
SELECT
    h.facility_id                 AS hospital_id,
    h.facility_name               AS hospital_name,
    h.state,
    pm.program_fy,
    m.measure_id,
    m.condition_code,
    m.measure_name,
    pm.eligible_discharges,
    pm.eligible_discharges_reason,
    pm.err                        AS supplemental_err,            -- the payment file's ERR for this condition
    pm.err_reason                 AS supplemental_err_reason,
    pm.peer_group_median_err      AS cms_peer_group_median_err,
    pm.excess_vs_peer_median,                                     -- supplemental ERR minus the CMS peer-group median
    pm.penalty_indicator,                                         -- CMS's Y/N as published, not recomputed (D52)
    pm.drg_payment_ratio,
    pm.drg_payment_ratio_reason,
    c.neutrality_modifier,                                        -- the hospital-year's modifier, repeated on each condition row (M12)
    CAST(c.contribution_pct AS DECIMAL(8,4))                      AS penalty_contribution_pct,   -- M12; 0 for an N or NULL indicator or a Y row at or below the median; NULL only when an input is withheld on a Y row above it (D69)
    CAST(CASE WHEN rc.penalty_uncapped_pct > 0
              THEN 100.0 * CAST(c.contribution_pct AS DECIMAL(18,8)) / CAST(rc.penalty_uncapped_pct AS DECIMAL(18,8)) END AS DECIMAL(5,1)) AS contribution_share_pct,   -- share of the uncapped sum; NULL when that sum is 0 or the hospital-year is not recomputable (D69)
    CASE WHEN c.contribution_pct > 0 AND rc.penalty_uncapped_pct IS NOT NULL
         THEN ROW_NUMBER() OVER (PARTITION BY pm.hospital_key, pm.program_fy ORDER BY c.contribution_pct DESC, m.condition_code) END AS contribution_rank,   -- 1 = largest; NULL where the contribution is 0 or the hospital-year is not recomputable (D69: a partial ranking could name the wrong top condition)
    f.excess_readmission_ratio    AS pdc_excess_readmission_ratio, -- same hospital, measure and program FY only (M7)
    CAST(CASE WHEN rf.program_fy IS NULL THEN 0 ELSE 1 END AS BIT) AS pdc_ratio_file_loaded,
    CASE WHEN pm.err IS NOT NULL AND f.excess_readmission_ratio IS NOT NULL
         THEN CAST(CASE WHEN pm.err = f.excess_readmission_ratio THEN 1 ELSE 0 END AS BIT) END AS pdc_ratio_matches
FROM dw.fact_hrrp_penalty_measure AS pm
JOIN dw.dim_hospital AS h ON h.hospital_key = pm.hospital_key
JOIN dw.dim_measure  AS m ON m.measure_key  = pm.measure_key
JOIN mart.penalty_contribution AS c  ON c.hospital_key = pm.hospital_key AND c.measure_key = pm.measure_key AND c.program_fy = pm.program_fy
JOIN mart.penalty_recompute    AS rc ON rc.hospital_key = pm.hospital_key AND rc.program_fy = pm.program_fy
LEFT JOIN dw.fact_hrrp AS f ON f.hospital_key = pm.hospital_key AND f.measure_key = pm.measure_key AND f.program_fy = pm.program_fy
LEFT JOIN (SELECT DISTINCT program_fy FROM dw.fact_hrrp) AS rf ON rf.program_fy = pm.program_fy
WHERE h.state IN (SELECT state FROM mart.scope_states);
GO
