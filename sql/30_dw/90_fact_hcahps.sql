-- dw.fact_hcahps: hospital x HCAHPS measure x period (Phase 7, D60). A staged row whose hospital is not in
-- dim_hospital goes to dw.reject_fact_hcahps (hospital_not_in_dim); no placeholder hospitals. stg.hcahps = fact +
-- rejects (T5, Q12). not_reported_reason is NULL whenever the value is present and otherwise the sentinel's own
-- reason from staging (the file withholds a value as 'Not Available', with the footnote saying why).
INSERT INTO dw.reject_fact_hcahps (_row_num, facility_id, measure_id, reject_reason)
SELECT s._row_num, s.facility_id, s.measure_id, 'hospital_not_in_dim'
FROM stg.hcahps AS s
LEFT JOIN dw.dim_hospital AS h ON h.facility_id = s.facility_id
WHERE h.hospital_key IS NULL;

INSERT INTO dw.fact_hcahps (
    hospital_key, measure_key, period_key, value, not_reported_reason,
    completed_surveys, completed_surveys_reason, response_rate_pct, response_rate_reason,
    footnote_codes, surveys_footnote_codes)
SELECT
    h.hospital_key, m.measure_key, p.period_key, s.value,
    CASE WHEN s.value IS NULL THEN s.value_reason END,
    s.completed_surveys, s.completed_surveys_reason, s.response_rate_pct, s.response_rate_reason,
    s.footnote_codes, s.surveys_footnote_codes
FROM stg.hcahps AS s
JOIN dw.dim_hospital AS h ON h.facility_id = s.facility_id
JOIN dw.dim_measure  AS m ON m.measure_id  = s.measure_id AND m.measure_family = 'HCAHPS'
JOIN dw.dim_period   AS p ON p.start_date  = s.start_date AND p.end_date = s.end_date;

DECLARE @stg INT = (SELECT COUNT(*) FROM stg.hcahps),
        @dw  INT = (SELECT COUNT(*) FROM dw.fact_hcahps),
        @rej INT = (SELECT COUNT(*) FROM dw.reject_fact_hcahps);
IF @stg <> @dw + @rej
BEGIN
    DECLARE @m NVARCHAR(200) = CONCAT('stg.hcahps ', @stg, ' <> fact_hcahps ', @dw, ' + rejects ', @rej);
    THROW 50018, @m, 1;
END;
