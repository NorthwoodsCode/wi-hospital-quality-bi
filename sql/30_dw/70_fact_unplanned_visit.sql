-- dw.fact_unplanned_visit: hospital x unplanned-visit measure x period (BUILD_SPEC §7). A staged row whose
-- hospital is not in dim_hospital goes to dw.reject_fact_unplanned_visit (hospital_not_in_dim); no placeholder
-- hospitals. stg.unplanned = fact + rejects (T5, Q12). not_reported_reason is NULL whenever the score is present;
-- otherwise it is read from what CMS published on the row (D42): the comparison category 'too_few' or footnote 1
-- ('too few to report') give too_few_to_report, footnote 7 ('no cases met the criteria') gives no_cases, and the
-- remaining rows keep the sentinel's own reason (not_available). The score sentinel alone is always 'Not Available'.
INSERT INTO dw.reject_fact_unplanned_visit (_row_num, facility_id, measure_id, reject_reason)
SELECT s._row_num, s.facility_id, s.measure_id, 'hospital_not_in_dim'
FROM stg.unplanned AS s
LEFT JOIN dw.dim_hospital AS h ON h.facility_id = s.facility_id
WHERE h.hospital_key IS NULL;

INSERT INTO dw.fact_unplanned_visit (
    hospital_key, measure_key, period_key, denominator, score, lower_estimate, higher_estimate,
    comparison_category, comparison_label, patients, patients_returned, footnote_codes, not_reported_reason)
SELECT
    h.hospital_key, m.measure_key, p.period_key, s.denominator, s.score, s.lower_estimate, s.higher_estimate,
    s.comparison_category, s.comparison_label, s.patients, s.patients_returned, s.footnote_codes,
    CASE WHEN s.score IS NOT NULL THEN NULL
         WHEN s.comparison_category = 'too_few' OR fc.codes LIKE '%,1,%' THEN 'too_few_to_report'
         WHEN fc.codes LIKE '%,7,%'                                      THEN 'no_cases'
         ELSE s.score_reason END
FROM stg.unplanned AS s
CROSS APPLY (SELECT CONCAT(',', REPLACE(ISNULL(s.footnote_codes, ''), ' ', ''), ',') AS codes) AS fc
JOIN dw.dim_hospital AS h ON h.facility_id = s.facility_id
JOIN dw.dim_measure  AS m ON m.measure_id  = s.measure_id AND m.measure_family = 'UNPLANNED'
JOIN dw.dim_period   AS p ON p.start_date  = s.start_date AND p.end_date = s.end_date;

DECLARE @stg INT = (SELECT COUNT(*) FROM stg.unplanned),
        @dw  INT = (SELECT COUNT(*) FROM dw.fact_unplanned_visit),
        @rej INT = (SELECT COUNT(*) FROM dw.reject_fact_unplanned_visit);
IF @stg <> @dw + @rej
BEGIN
    DECLARE @m NVARCHAR(200) = CONCAT('stg.unplanned ', @stg, ' <> fact_unplanned_visit ', @dw, ' + rejects ', @rej);
    THROW 50016, @m, 1;
END;
