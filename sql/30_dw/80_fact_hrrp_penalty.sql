-- dw.fact_hrrp_penalty and dw.fact_hrrp_penalty_measure: hospital x program FY (and x HRRP condition) from the
-- IPPS supplemental files (BUILD_SPEC §7, M6, D47). A staged row whose hospital is not in dim_hospital goes to
-- dw.reject_fact_hrrp_penalty (hospital_not_in_dim); no placeholder hospitals. stg.penalty = fact + rejects
-- (T5, Q12); the measure fact holds six rows per fact row.
INSERT INTO dw.reject_fact_hrrp_penalty (program_fy, _row_num, facility_id, reject_reason)
SELECT s.program_fy, s._row_num, s.facility_id, 'hospital_not_in_dim'
FROM stg.penalty AS s
LEFT JOIN dw.dim_hospital AS h ON h.facility_id = s.facility_id
WHERE h.hospital_key IS NULL;

INSERT INTO dw.fact_hrrp_penalty (
    hospital_key, program_fy, payment_adjustment_factor, penalty_pct, penalty_pct_published, at_cap_flag, reduction_flag,
    dual_proportion, cms_peer_group, neutrality_modifier, measures_eligible, measures_with_penalty_indicator)
SELECT
    h.hospital_key, s.program_fy, s.payment_adjustment_factor,
    CAST((1 - s.payment_adjustment_factor) * 100 AS DECIMAL(5,3))                 AS penalty_pct,       -- M6
    s.penalty_pct_published,
    CAST(CASE WHEN s.payment_adjustment_factor <= 0.97 THEN 1 ELSE 0 END AS BIT)   AS at_cap_flag,
    CAST(CASE WHEN s.payment_adjustment_factor < 1.0 THEN 1 ELSE 0 END AS BIT)     AS reduction_flag,
    s.dual_proportion, s.cms_peer_group, s.neutrality_modifier,
    ISNULL(x.eligible, 0), ISNULL(x.flagged, 0)
FROM stg.penalty AS s
JOIN dw.dim_hospital AS h ON h.facility_id = s.facility_id
LEFT JOIN (
    SELECT facility_id, program_fy,
           SUM(CASE WHEN eligible_discharges >= 25 THEN 1 ELSE 0 END) AS eligible,   -- CMS's minimum (variable description)
           SUM(CASE WHEN penalty_indicator = 1 THEN 1 ELSE 0 END)     AS flagged
    FROM stg.penalty_measure
    GROUP BY facility_id, program_fy
) AS x ON x.facility_id = s.facility_id AND x.program_fy = s.program_fy;

INSERT INTO dw.fact_hrrp_penalty_measure (
    hospital_key, measure_key, program_fy, eligible_discharges, eligible_discharges_reason, err, err_reason,
    peer_group_median_err, excess_vs_peer_median, penalty_indicator, drg_payment_ratio, drg_payment_ratio_reason)
SELECT
    h.hospital_key, m.measure_key, s.program_fy, s.eligible_discharges, s.eligible_discharges_reason, s.err, s.err_reason,
    s.peer_group_median_err,
    CAST(s.err - s.peer_group_median_err AS DECIMAL(6,4)),
    s.penalty_indicator, s.drg_payment_ratio, s.drg_payment_ratio_reason
FROM stg.penalty_measure AS s
JOIN dw.dim_hospital AS h ON h.facility_id = s.facility_id
JOIN dw.dim_measure  AS m ON m.condition_code = s.condition_code AND m.measure_family = 'HRRP';

DECLARE @stg INT = (SELECT COUNT(*) FROM stg.penalty),
        @dw  INT = (SELECT COUNT(*) FROM dw.fact_hrrp_penalty),
        @rej INT = (SELECT COUNT(*) FROM dw.reject_fact_hrrp_penalty),
        @dwm INT = (SELECT COUNT(*) FROM dw.fact_hrrp_penalty_measure);
IF @stg <> @dw + @rej
BEGIN
    DECLARE @m NVARCHAR(200) = CONCAT('stg.penalty ', @stg, ' <> fact_hrrp_penalty ', @dw, ' + rejects ', @rej);
    THROW 50018, @m, 1;
END;
IF @dwm <> 6 * @dw
BEGIN
    DECLARE @m2 NVARCHAR(200) = CONCAT('fact_hrrp_penalty_measure ', @dwm, ' <> 6 x fact_hrrp_penalty ', @dw, ' (a condition code has no HRRP measure in dim_measure?)');
    THROW 50018, @m2, 1;
END;
