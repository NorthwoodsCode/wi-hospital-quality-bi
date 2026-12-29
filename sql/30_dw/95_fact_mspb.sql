-- dw.fact_mspb: hospital x MSPB measure x period (Phase 7, D61). A staged row whose hospital is not in
-- dim_hospital goes to dw.reject_fact_mspb (hospital_not_in_dim); no placeholder hospitals. stg.mspb = fact +
-- rejects (T5, Q12). not_reported_reason is NULL whenever the score is present and otherwise the sentinel's reason.
INSERT INTO dw.reject_fact_mspb (_row_num, facility_id, measure_id, reject_reason)
SELECT s._row_num, s.facility_id, s.measure_id, 'hospital_not_in_dim'
FROM stg.mspb AS s
LEFT JOIN dw.dim_hospital AS h ON h.facility_id = s.facility_id
WHERE h.hospital_key IS NULL;

INSERT INTO dw.fact_mspb (hospital_key, measure_key, period_key, score, not_reported_reason, footnote_codes)
SELECT
    h.hospital_key, m.measure_key, p.period_key, s.score,
    CASE WHEN s.score IS NULL THEN s.score_reason END,
    s.footnote_codes
FROM stg.mspb AS s
JOIN dw.dim_hospital AS h ON h.facility_id = s.facility_id
JOIN dw.dim_measure  AS m ON m.measure_id  = s.measure_id AND m.measure_family = 'MSPB'
JOIN dw.dim_period   AS p ON p.start_date  = s.start_date AND p.end_date = s.end_date;

DECLARE @stg INT = (SELECT COUNT(*) FROM stg.mspb),
        @dw  INT = (SELECT COUNT(*) FROM dw.fact_mspb),
        @rej INT = (SELECT COUNT(*) FROM dw.reject_fact_mspb);
IF @stg <> @dw + @rej
BEGIN
    DECLARE @m NVARCHAR(200) = CONCAT('stg.mspb ', @stg, ' <> fact_mspb ', @dw, ' + rejects ', @rej);
    THROW 50019, @m, 1;
END;
