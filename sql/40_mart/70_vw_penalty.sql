-- mart.vw_penalty: one row per in-scope hospital x program fiscal year from the IPPS supplemental file
-- (BUILD_SPEC §10.1, M6, M7). penalty_pct = (1 - payment_adjustment_factor) x 100, a percentage of base operating
-- DRG payments; no dollars are estimated here (the dashboard's what-if multiplies a user-entered amount, M6).
-- Every row is labelled with whether a hospital-level ratio file for the same program FY is loaded; the newest
-- factor file can be a year ahead of the ratio file, and the two are never placed in one row (M7, T14).
-- The file also carries CMS's own peer grouping (dual proportion, peer group 1-5), which is passed through; the
-- scorecard's state peers remain a different thing (M3, D51). state_rank 1 = largest reduction in the state.
CREATE OR ALTER VIEW mart.vw_penalty AS
WITH ratio_fys AS (
    SELECT DISTINCT program_fy FROM dw.fact_hrrp
),
base AS (
    SELECT
        h.facility_id, h.facility_name, h.state, h.is_critical_access, hs.health_system_name,
        f.program_fy, f.payment_adjustment_factor, f.penalty_pct, f.penalty_pct_published, f.reduction_flag, f.at_cap_flag,
        f.dual_proportion, f.cms_peer_group, f.neutrality_modifier, f.measures_eligible, f.measures_with_penalty_indicator,
        CASE WHEN r.program_fy IS NULL THEN 0 ELSE 1 END AS ratio_file_fy_matches
    FROM dw.fact_hrrp_penalty AS f
    JOIN dw.dim_hospital      AS h  ON h.hospital_key = f.hospital_key
    JOIN dw.dim_health_system AS hs ON hs.health_system_key = h.health_system_key
    LEFT JOIN ratio_fys       AS r  ON r.program_fy = f.program_fy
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
    st.penalty_pct,                                  -- (1 - factor) x 100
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
    CAST('percentage of base operating DRG payments; dollars only as a user what-if (M6); joined to ratios only on the same program FY (M7)' AS NVARCHAR(150)) AS penalty_basis
FROM stats AS st
WHERE st.state IN (SELECT state FROM mart.scope_states);
GO

-- mart.vw_penalty_measure: one row per in-scope hospital x HRRP condition x program FY from the supplemental file:
-- the per-condition inputs CMS publishes with the factor (eligible discharges, the payment file's own ERR, the
-- CMS peer-group median ERR, the penalty indicator, the DRG payment ratio). The PDC file's excess readmission
-- ratio is joined for the same hospital, measure AND program FY only (M7, T14); for a program FY without a
-- loaded ratio file every pdc_* column is NULL and pdc_ratio_file_loaded is 0.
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
    f.excess_readmission_ratio    AS pdc_excess_readmission_ratio, -- same hospital, measure and program FY only (M7)
    CAST(CASE WHEN rf.program_fy IS NULL THEN 0 ELSE 1 END AS BIT) AS pdc_ratio_file_loaded,
    CASE WHEN pm.err IS NOT NULL AND f.excess_readmission_ratio IS NOT NULL
         THEN CAST(CASE WHEN pm.err = f.excess_readmission_ratio THEN 1 ELSE 0 END AS BIT) END AS pdc_ratio_matches
FROM dw.fact_hrrp_penalty_measure AS pm
JOIN dw.dim_hospital AS h ON h.hospital_key = pm.hospital_key
JOIN dw.dim_measure  AS m ON m.measure_key  = pm.measure_key
LEFT JOIN dw.fact_hrrp AS f ON f.hospital_key = pm.hospital_key AND f.measure_key = pm.measure_key AND f.program_fy = pm.program_fy
LEFT JOIN (SELECT DISTINCT program_fy FROM dw.fact_hrrp) AS rf ON rf.program_fy = pm.program_fy
WHERE h.state IN (SELECT state FROM mart.scope_states);
GO
