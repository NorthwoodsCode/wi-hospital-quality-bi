-- Q16  Which condition accounts for a hospital's payment reduction?
-- Technique: attribution. Each condition's contribution (M12: neutrality modifier x DRG payment ratio x
--   max(ERR - CMS peer-group median ERR, 0) x 100, where CMS's penalty indicator is Y) is read from
--   vw_penalty_measure; its share is a windowed SUM() OVER (PARTITION BY hospital, program FY) of the uncapped
--   sum, the order is ROW_NUMBER() with condition_code as the tie-break, and a second result set reconciles the
--   recomputed reduction with the published one (residual, tolerance from settings, cap). Grain: one row per
--   HRRP condition for one hospital and one program FY; then one row per program FY for the state.
-- Caveats: the published factor is the reported fact (M6); the recomputation is a check beside it. Contributions
--   are percentage points of the hospital's own base operating DRG payments: no dollars (M6), and never added or
--   averaged across hospitals (M12 rule 6). When the cap binds the contributions are shown uncapped and the shares
--   are shares of the uncapped sum. ERR and the median are the payment file's own (M7). A Y indicator on a tie at
--   four decimals contributes 0 (D52); a withheld input on a Y row leaves the contribution and the whole recompute
--   NULL (D69). The two program years differ in data period and population (M5): pick one, do not trend.
DECLARE @program_fy SMALLINT = (SELECT MAX(program_fy) FROM mart.vw_penalty);
-- the default hospital is the in-scope one with the most contributing conditions in that year (then the largest
-- uncapped sum, then CCN), so the standalone run has several rows to attribute; pass any CCN instead
DECLARE @hospital_id CHAR(6) = (SELECT TOP 1 hospital_id FROM mart.vw_penalty WHERE program_fy = @program_fy
                                ORDER BY conditions_contributing DESC, penalty_uncapped_pct DESC, hospital_id);

SELECT
    v.hospital_id,
    v.hospital_name,
    v.program_fy,
    v.condition_code,
    v.measure_name,
    v.eligible_discharges,
    v.supplemental_err,
    v.cms_peer_group_median_err,
    v.excess_vs_peer_median,
    v.penalty_indicator,
    v.drg_payment_ratio,
    v.neutrality_modifier,
    v.penalty_contribution_pct,
    CAST(CASE WHEN SUM(v.penalty_contribution_pct) OVER (PARTITION BY v.hospital_id, v.program_fy) > 0
              THEN 100.0 * v.penalty_contribution_pct / SUM(v.penalty_contribution_pct) OVER (PARTITION BY v.hospital_id, v.program_fy) END
         AS DECIMAL(5,1))                                                                     AS share_of_uncapped_sum_pct,   -- windowed share, from the rounded contributions
    v.contribution_share_pct,                                                                 -- the view's share, taken before rounding; equal to the above at one decimal
    CASE WHEN v.penalty_contribution_pct > 0
         THEN ROW_NUMBER() OVER (PARTITION BY v.hospital_id, v.program_fy ORDER BY v.penalty_contribution_pct DESC, v.condition_code) END AS contribution_rank,
    p.penalty_pct,                                                                            -- published: (1 - factor) x 100 (M6)
    p.penalty_uncapped_pct,
    p.penalty_recomputed_pct,
    p.recompute_residual_pct,
    p.recompute_matches,
    p.cap_binds_flag,
    CASE WHEN p.penalty_recomputed_pct IS NULL THEN 'not recomputable: an input is withheld on an indicator row (D69)'
         WHEN p.cap_binds_flag = 1 AND p.recompute_matches = 1 THEN 'uncapped sum above the 3% cap; capped value matches the published reduction'
         WHEN p.cap_binds_flag = 1 THEN 'uncapped sum above the 3% cap; capped value differs from the published reduction'
         WHEN p.recompute_matches = 1 THEN 'recomputed from the per-condition inputs; matches the published reduction'
         ELSE 'differs from the published reduction by more than the tolerance' END               AS recompute_check
FROM mart.vw_penalty_measure AS v
JOIN mart.vw_penalty         AS p ON p.hospital_id = v.hospital_id AND p.program_fy = v.program_fy
WHERE v.hospital_id = @hospital_id AND v.program_fy = @program_fy
ORDER BY CASE WHEN v.penalty_contribution_pct > 0 THEN 0 ELSE 1 END, v.penalty_contribution_pct DESC, v.condition_code;

-- Reconciliation summary for the state, one row per program FY (the second result set)
SELECT
    p.program_fy,
    COUNT(*)                                                           AS hospitals_in_file,
    SUM(CASE WHEN p.recompute_matches = 1 THEN 1 ELSE 0 END)           AS hospitals_matching,
    SUM(CASE WHEN p.recompute_matches = 0 THEN 1 ELSE 0 END)           AS hospitals_outside_tolerance,
    SUM(CASE WHEN p.recompute_matches IS NULL THEN 1 ELSE 0 END)       AS hospitals_not_recomputable,
    MAX(ABS(p.recompute_residual_pct))                                 AS largest_abs_residual_pct,
    SUM(CASE WHEN p.cap_binds_flag = 1 THEN 1 ELSE 0 END)              AS hospitals_cap_binds,
    SUM(CASE WHEN p.at_cap_flag = 1 THEN 1 ELSE 0 END)                 AS hospitals_at_cap,
    SUM(CASE WHEN p.conditions_contributing = 0 THEN 1 ELSE 0 END)     AS hospitals_with_no_contribution,
    (SELECT penalty_recompute_tolerance_pct FROM mart.scope_settings)  AS tolerance_pct
FROM mart.vw_penalty AS p
GROUP BY p.program_fy
ORDER BY p.program_fy DESC;
