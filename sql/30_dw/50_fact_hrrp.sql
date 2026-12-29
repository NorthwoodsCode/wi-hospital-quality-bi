-- dw.fact_hrrp: hospital x HRRP measure x program fiscal year (BUILD_SPEC §7). A staged row whose hospital
-- is not in dim_hospital goes to dw.reject_fact_hrrp with reason hospital_not_in_dim; no placeholder
-- hospitals are created. stg.hrrp = fact_hrrp + reject_fact_hrrp (T5, second half). A reject is keyed by program
-- FY and row because every raw file (one per FY, D58) numbers its rows from 1.
INSERT INTO dw.reject_fact_hrrp (program_fy, _row_num, facility_id, measure_id, reject_reason)
SELECT s.program_fy, s._row_num, s.facility_id, s.measure_id, 'hospital_not_in_dim'
FROM stg.hrrp AS s
LEFT JOIN dw.dim_hospital AS h ON h.facility_id = s.facility_id
WHERE h.hospital_key IS NULL;

INSERT INTO dw.fact_hrrp (
    hospital_key, measure_key, period_key, program_fy, discharges, readmissions, excess_readmission_ratio,
    predicted_rate, expected_rate, footnote_codes, not_reported_reason, discharges_reason, readmissions_reason,
    low_volume_flag, excess_flag)
SELECT
    h.hospital_key, m.measure_key, p.period_key, s.program_fy, s.discharges, s.readmissions, s.excess_readmission_ratio,
    s.predicted_rate, s.expected_rate, s.footnote_codes,
    CASE WHEN s.excess_readmission_ratio IS NULL THEN s.err_reason END AS not_reported_reason,
    s.discharges_reason, s.readmissions_reason,
    s.low_volume_flag, s.excess_flag
FROM stg.hrrp AS s
JOIN dw.dim_hospital AS h ON h.facility_id = s.facility_id
JOIN dw.dim_measure  AS m ON m.measure_id  = s.measure_id
JOIN dw.dim_period   AS p ON p.start_date  = s.start_date AND p.end_date = s.end_date;

DECLARE @stg INT = (SELECT COUNT(*) FROM stg.hrrp),
        @dw  INT = (SELECT COUNT(*) FROM dw.fact_hrrp),
        @rej INT = (SELECT COUNT(*) FROM dw.reject_fact_hrrp);
IF @stg <> @dw + @rej
BEGIN
    DECLARE @m NVARCHAR(200) = CONCAT('stg.hrrp ', @stg, ' <> fact_hrrp ', @dw, ' + rejects ', @rej);
    THROW 50011, @m, 1;
END;
