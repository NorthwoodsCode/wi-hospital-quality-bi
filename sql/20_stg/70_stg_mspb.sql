-- stg.mspb: one row per hospital x Medicare Spending Per Beneficiary measure (Phase 7, D61). The file carries one
-- measure, MSPB-1: the hospital's risk-adjusted Medicare spending per episode around an inpatient stay divided by
-- the national median, so 1.0 is the national median and lower is less spending. Sentinels become NULL plus a
-- *_reason (R3); rejects go to stg.reject_mspb with every reason (R12). The primary key makes a duplicate fail (R9).
DROP TABLE IF EXISTS stg.mspb;
DROP TABLE IF EXISTS stg.reject_mspb;

CREATE TABLE stg.mspb (
    facility_id    CHAR(6)       NOT NULL,
    measure_id     NVARCHAR(40)  NOT NULL,
    facility_name  NVARCHAR(150) NULL,
    city           NVARCHAR(60)  NULL,
    state          CHAR(2)       NULL,
    zip_code       CHAR(5)       NULL,
    county         NVARCHAR(60)  NULL,
    measure_name   NVARCHAR(250) NOT NULL,     -- source string, kept as published
    score          DECIMAL(6,3)  NULL,         -- spending per beneficiary over the national median (1.0 = median)
    score_reason   NVARCHAR(40)  NULL,
    footnote_codes NVARCHAR(40)  NULL,         -- raw code string (R7)
    start_date     DATE          NOT NULL,
    end_date       DATE          NOT NULL,
    _row_num       INT           NOT NULL,
    CONSTRAINT pk_stg_mspb PRIMARY KEY (facility_id, measure_id)
);

CREATE TABLE stg.reject_mspb (
    _row_num        INT            NOT NULL CONSTRAINT pk_stg_reject_mspb PRIMARY KEY,
    facility_id_raw NVARCHAR(1000) NULL,
    measure_id_raw  NVARCHAR(1000) NULL,
    state_raw       NVARCHAR(1000) NULL,
    reject_reason   NVARCHAR(1000) NOT NULL
);
GO

-- R3 guard: a non-numeric value with letters that is not a known sentinel fails the whole transform.
DECLARE @bad NVARCHAR(MAX) = (
    SELECT STRING_AGG(QUOTENAME(val, ''''), '; ')
    FROM (SELECT DISTINCT LTRIM(RTRIM(r.score)) AS val
          FROM raw.mspb AS r
          WHERE NULLIF(LTRIM(RTRIM(r.score)), '') IS NOT NULL
            AND TRY_CONVERT(DECIMAL(18,6), LTRIM(RTRIM(r.score))) IS NULL
            AND LTRIM(RTRIM(r.score)) LIKE '%[A-Za-z]%'
            AND NOT EXISTS (SELECT 1 FROM stg.sentinel_map AS m WHERE m.sentinel = LTRIM(RTRIM(r.score)) AND m.applies_to = 'all')) AS x
);
IF @bad IS NOT NULL
BEGIN
    DECLARE @msg NVARCHAR(2048) = CONCAT('raw.mspb: score values not in stg.sentinel_map (R3): ', LEFT(@bad, 1900));
    THROW 50001, @msg, 1;
END;
GO

DROP TABLE IF EXISTS #mspb;
SELECT
    r._row_num,
    r.facility_id AS facility_id_raw,
    r.measure_id  AS measure_id_raw,
    r.state       AS state_raw,
    CASE WHEN LEN(t.facility_id) <= 6 THEN RIGHT(REPLICATE('0', 6) + t.facility_id, 6) END AS facility_id,
    t.measure_id,
    t.facility_name,
    t.city_town                                              AS city,
    t.state,
    CASE WHEN LEN(t.zip5) <= 5 THEN RIGHT(REPLICATE('0', 5) + t.zip5, 5) END AS zip_code,
    t.county_parish                                          AS county,
    t.measure_name,
    TRY_CONVERT(DECIMAL(6,3), t.score)                       AS score,
    m_sc.reason                                              AS score_reason,
    t.footnote                                               AS footnote_codes,
    TRY_CONVERT(date, t.start_date, 101)                     AS start_date,
    TRY_CONVERT(date, t.end_date, 101)                       AS end_date,
    CONCAT_WS('; ',
        CASE WHEN t.facility_id IS NULL THEN 'facility_id_missing' END,
        CASE WHEN LEN(t.facility_id) > 6 THEN 'facility_id_too_long' END,
        CASE WHEN LEN(t.facility_id) <= 6 AND RIGHT(REPLICATE('0', 6) + t.facility_id, 6) COLLATE Latin1_General_BIN
                  NOT LIKE '[0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z]' THEN 'facility_id_invalid_chars' END,
        CASE WHEN t.measure_id IS NULL THEN 'measure_id_missing' END,
        CASE WHEN t.measure_name IS NULL THEN 'measure_name_missing' END,
        CASE WHEN t.state IS NOT NULL AND LEN(t.state) <> 2 THEN 'state_invalid' END,
        CASE WHEN t.zip5 IS NOT NULL AND (LEN(t.zip5) > 5 OR RIGHT(REPLICATE('0', 5) + t.zip5, 5) NOT LIKE '[0-9][0-9][0-9][0-9][0-9]') THEN 'zip_invalid' END,
        CASE WHEN t.start_date IS NULL THEN 'start_date_missing' WHEN TRY_CONVERT(date, t.start_date, 101) IS NULL THEN 'start_date_invalid' END,
        CASE WHEN t.end_date IS NULL THEN 'end_date_missing' WHEN TRY_CONVERT(date, t.end_date, 101) IS NULL THEN 'end_date_invalid' END,
        CASE WHEN t.score IS NOT NULL AND m_sc.reason IS NULL AND TRY_CONVERT(DECIMAL(6,3), t.score) IS NULL THEN 'unparseable:score' END,
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.score) <> TRY_CONVERT(DECIMAL(6,3), t.score) THEN 'precision_exceeds:score' END,
        CASE WHEN TRY_CONVERT(DECIMAL(6,3), t.score) <= 0 THEN 'score_not_positive' END   -- a spending ratio is positive by construction
    ) AS reject_reason
INTO #mspb
FROM raw.mspb AS r
CROSS APPLY (SELECT                                             -- R1: trim, empty -> NULL
    UPPER(NULLIF(LTRIM(RTRIM(r.facility_id)), ''))              AS facility_id,
    NULLIF(LTRIM(RTRIM(r.measure_id)), '')                      AS measure_id,
    NULLIF(LTRIM(RTRIM(r.facility_name)), '')                   AS facility_name,
    NULLIF(LTRIM(RTRIM(r.city_town)), '')                       AS city_town,
    NULLIF(LTRIM(RTRIM(r.state)), '')                           AS state,
    CASE WHEN LTRIM(RTRIM(r.zip_code)) LIKE '[0-9][0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9]'
         THEN LEFT(LTRIM(RTRIM(r.zip_code)), 5) ELSE NULLIF(LTRIM(RTRIM(r.zip_code)), '') END AS zip5,
    NULLIF(LTRIM(RTRIM(r.county_parish)), '')                   AS county_parish,
    NULLIF(LTRIM(RTRIM(r.measure_name)), '')                    AS measure_name,
    NULLIF(LTRIM(RTRIM(r.score)), '')                           AS score,
    NULLIF(LTRIM(RTRIM(r.footnote)), '')                        AS footnote,
    NULLIF(LTRIM(RTRIM(r.start_date)), '')                      AS start_date,
    NULLIF(LTRIM(RTRIM(r.end_date)), '')                        AS end_date
) AS t
LEFT JOIN stg.sentinel_map AS m_sc ON m_sc.sentinel = t.score AND m_sc.applies_to = 'all';

-- R9: a duplicate natural key is a readable failure, not a DISTINCT.
IF EXISTS (SELECT 1 FROM #mspb WHERE reject_reason = '' GROUP BY facility_id, measure_id HAVING COUNT(*) > 1)
BEGIN
    DECLARE @dups NVARCHAR(400) = (SELECT STRING_AGG(CONCAT(facility_id, '/', measure_id), ', ') FROM (
        SELECT TOP 10 facility_id, measure_id FROM #mspb WHERE reject_reason = '' GROUP BY facility_id, measure_id HAVING COUNT(*) > 1) AS d);
    DECLARE @m2 NVARCHAR(600) = CONCAT('stg.mspb: duplicate natural key (R9): ', @dups);
    THROW 50004, @m2, 1;
END;

INSERT INTO stg.reject_mspb (_row_num, facility_id_raw, measure_id_raw, state_raw, reject_reason)
SELECT _row_num, facility_id_raw, measure_id_raw, state_raw, reject_reason FROM #mspb WHERE reject_reason <> '';

INSERT INTO stg.mspb (facility_id, measure_id, facility_name, city, state, zip_code, county, measure_name,
                      score, score_reason, footnote_codes, start_date, end_date, _row_num)
SELECT facility_id, measure_id, facility_name, city, state, zip_code, county, measure_name,
       score, score_reason, footnote_codes, start_date, end_date, _row_num
FROM #mspb WHERE reject_reason = '';

DROP TABLE IF EXISTS #mspb;

-- R12: raw = stg + rejects
DECLARE @raw INT = (SELECT COUNT(*) FROM raw.mspb), @stg INT = (SELECT COUNT(*) FROM stg.mspb), @rej INT = (SELECT COUNT(*) FROM stg.reject_mspb);
IF @raw <> @stg + @rej
BEGIN
    DECLARE @m NVARCHAR(200) = CONCAT('raw.mspb ', @raw, ' <> stg ', @stg, ' + rejects ', @rej);
    THROW 50005, @m, 1;
END;
