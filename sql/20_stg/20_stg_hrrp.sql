-- stg.hrrp: one row per hospital x HRRP measure x program fiscal year, typed and cleaned per BUILD_SPEC §6.2.
-- Two raw tables feed it (D58): raw.hrrp, the current catalog file, and raw.hrrp_fy2025, the prior program
-- year's file from the Provider Data Catalog archive; they share one header and are read as one set, with
-- _source_file naming the file each row came from. program_fy comes from the source file name (§6.3);
-- measure_id is the canonical READM-30-<COND>-HRRP found by pattern on the condition token (R6); sentinels become
-- NULL plus a *_reason (R3); rejects go to stg.reject_hrrp with every reason (R12), keyed by file and row because
-- _row_num restarts in every file. The primary key makes a duplicate natural key fail (R9).
DROP TABLE IF EXISTS stg.hrrp;
DROP TABLE IF EXISTS stg.reject_hrrp;

CREATE TABLE stg.hrrp (
    facility_id              CHAR(6)       NOT NULL,
    measure_id               NVARCHAR(40)  NOT NULL,
    program_fy               SMALLINT      NOT NULL,
    facility_name            NVARCHAR(150) NULL,
    state                    CHAR(2)       NULL,
    measure_name             NVARCHAR(250) NOT NULL,     -- source string, kept as published
    condition_code           NVARCHAR(20)  NOT NULL,     -- AMI | HF | PN | COPD | CABG | HIPKNEE
    discharges               INT           NULL,
    discharges_reason        NVARCHAR(40)  NULL,
    readmissions             INT           NULL,
    readmissions_reason      NVARCHAR(40)  NULL,
    excess_readmission_ratio DECIMAL(6,4)  NULL,
    err_reason               NVARCHAR(40)  NULL,
    predicted_rate           DECIMAL(7,4)  NULL,
    predicted_rate_reason    NVARCHAR(40)  NULL,
    expected_rate            DECIMAL(7,4)  NULL,
    expected_rate_reason     NVARCHAR(40)  NULL,
    footnote_codes           NVARCHAR(40)  NULL,         -- raw code string (R7)
    start_date               DATE          NOT NULL,
    end_date                 DATE          NOT NULL,
    low_volume_flag          BIT           NULL,         -- M2: discharges < settings.low_volume_threshold; NULL when unknown
    excess_flag              BIT           NULL,         -- excess_readmission_ratio > 1.0
    _source_file             NVARCHAR(260) NOT NULL,     -- the raw file the row came from (D58)
    _row_num                 INT           NOT NULL,     -- the row's position in that file
    CONSTRAINT pk_stg_hrrp PRIMARY KEY (facility_id, measure_id, program_fy)
);

CREATE TABLE stg.reject_hrrp (
    _source_file     NVARCHAR(260)  NOT NULL,
    _row_num         INT            NOT NULL,
    facility_id_raw  NVARCHAR(1000) NULL,
    measure_name_raw NVARCHAR(1000) NULL,
    state_raw        NVARCHAR(1000) NULL,
    reject_reason    NVARCHAR(1000) NOT NULL,
    CONSTRAINT pk_stg_reject_hrrp PRIMARY KEY (_source_file, _row_num)
);
GO

-- The raw files as one set. Both carry the same twelve columns (config/datasets.yml shares the header); a
-- temp table lives for the session, so the guard and the parse batches below both read it.
DROP TABLE IF EXISTS #raw_hrrp;
SELECT _source_file, _row_num, facility_id, facility_name, state, measure_name, number_of_discharges, footnote,
       excess_readmission_ratio, predicted_readmission_rate, expected_readmission_rate, number_of_readmissions,
       start_date, end_date
INTO #raw_hrrp
FROM raw.hrrp
UNION ALL
SELECT _source_file, _row_num, facility_id, facility_name, state, measure_name, number_of_discharges, footnote,
       excess_readmission_ratio, predicted_readmission_rate, expected_readmission_rate, number_of_readmissions,
       start_date, end_date
FROM raw.hrrp_fy2025;

-- Each raw table holds exactly one file (hqbi load lands one file per table), so vw_data_quality and Q12 may read
-- the file name as a scalar; and the two tables must not hold the same file (R9 would also catch it).
IF (SELECT COUNT(DISTINCT _source_file) FROM raw.hrrp) <> 1 OR (SELECT COUNT(DISTINCT _source_file) FROM raw.hrrp_fy2025) <> 1
BEGIN
    THROW 50008, 'stg.hrrp: a raw HRRP table holds other than one source file (D58)', 1;
END;
IF EXISTS (SELECT 1 FROM (SELECT DISTINCT _source_file FROM raw.hrrp INTERSECT SELECT DISTINCT _source_file FROM raw.hrrp_fy2025) AS d)
BEGIN
    THROW 50008, 'stg.hrrp: raw.hrrp and raw.hrrp_fy2025 hold a file of the same name (D58)', 1;
END;
GO

-- R3 guard: a non-numeric value with letters that is not a known sentinel fails the whole transform.
DECLARE @bad NVARCHAR(MAX) = (
    SELECT STRING_AGG(CONCAT(col, '=', QUOTENAME(val, '''')), '; ')
    FROM (
        SELECT DISTINCT v.col, LTRIM(RTRIM(v.val)) AS val
        FROM #raw_hrrp AS r
        CROSS APPLY (VALUES
            ('number_of_discharges',       r.number_of_discharges),
            ('excess_readmission_ratio',   r.excess_readmission_ratio),
            ('predicted_readmission_rate', r.predicted_readmission_rate),
            ('expected_readmission_rate',  r.expected_readmission_rate),
            ('number_of_readmissions',     r.number_of_readmissions)
        ) AS v(col, val)
        WHERE NULLIF(LTRIM(RTRIM(v.val)), '') IS NOT NULL
          AND TRY_CONVERT(DECIMAL(18,6), LTRIM(RTRIM(v.val))) IS NULL
          AND LTRIM(RTRIM(v.val)) LIKE '%[A-Za-z]%'
          AND NOT EXISTS (SELECT 1 FROM stg.sentinel_map AS m WHERE m.sentinel = LTRIM(RTRIM(v.val)) AND m.applies_to = 'all')
    ) AS x
);
IF @bad IS NOT NULL
BEGIN
    DECLARE @msg NVARCHAR(2048) = CONCAT('raw.hrrp: non-numeric values not in stg.sentinel_map (R3): ', LEFT(@bad, 1900));
    THROW 50001, @msg, 1;
END;
GO

DECLARE @low_volume INT = (SELECT TRY_CONVERT(INT, [value]) FROM stg.settings WHERE [key] = 'low_volume_threshold');
IF @low_volume IS NULL THROW 50003, 'stg.settings has no low_volume_threshold; hqbi transform writes it from config/settings.yml', 1;

DROP TABLE IF EXISTS #hrrp;
SELECT
    r._source_file,
    r._row_num,
    r.facility_id  AS facility_id_raw,
    r.measure_name AS measure_name_raw,
    r.state        AS state_raw,
    CASE WHEN LEN(t.facility_id) <= 6 THEN RIGHT(REPLICATE('0', 6) + t.facility_id, 6) END AS facility_id,
    c.condition_code,
    CASE WHEN c.condition_code IS NOT NULL THEN CONCAT('READM-30-', c.condition_code, '-HRRP') END AS measure_id,
    fy.program_fy,
    t.facility_name,
    t.state,
    t.measure_name,
    TRY_CONVERT(INT, t.number_of_discharges)                 AS discharges,
    m_d.reason                                               AS discharges_reason,
    TRY_CONVERT(INT, t.number_of_readmissions)               AS readmissions,
    m_r.reason                                               AS readmissions_reason,
    TRY_CONVERT(DECIMAL(6,4), t.excess_readmission_ratio)    AS excess_readmission_ratio,
    m_e.reason                                               AS err_reason,
    TRY_CONVERT(DECIMAL(7,4), t.predicted_readmission_rate)  AS predicted_rate,
    m_p.reason                                               AS predicted_rate_reason,
    TRY_CONVERT(DECIMAL(7,4), t.expected_readmission_rate)   AS expected_rate,
    m_x.reason                                               AS expected_rate_reason,
    t.footnote                                               AS footnote_codes,
    TRY_CONVERT(date, t.start_date, 101)                     AS start_date,
    TRY_CONVERT(date, t.end_date, 101)                       AS end_date,
    CASE WHEN TRY_CONVERT(INT, t.number_of_discharges) IS NULL THEN NULL
         WHEN TRY_CONVERT(INT, t.number_of_discharges) < @low_volume THEN 1 ELSE 0 END AS low_volume_flag,
    CASE WHEN TRY_CONVERT(DECIMAL(6,4), t.excess_readmission_ratio) IS NULL THEN NULL
         WHEN TRY_CONVERT(DECIMAL(6,4), t.excess_readmission_ratio) > 1.0 THEN 1 ELSE 0 END AS excess_flag,
    CONCAT_WS('; ',
        CASE WHEN t.facility_id IS NULL THEN 'facility_id_missing' END,
        CASE WHEN LEN(t.facility_id) > 6 THEN 'facility_id_too_long' END,
        CASE WHEN LEN(t.facility_id) <= 6 AND RIGHT(REPLICATE('0', 6) + t.facility_id, 6) COLLATE Latin1_General_BIN
                  NOT LIKE '[0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z]' THEN 'facility_id_invalid_chars' END,
        CASE WHEN t.measure_name IS NULL THEN 'measure_name_missing' END,
        CASE WHEN t.measure_name IS NOT NULL AND c.condition_code IS NULL THEN 'measure_not_recognised' END,
        CASE WHEN fy.program_fy IS NULL THEN 'program_fy_unparsed' END,
        CASE WHEN t.state IS NOT NULL AND LEN(t.state) <> 2 THEN 'state_invalid' END,
        CASE WHEN t.start_date IS NULL THEN 'start_date_missing' WHEN TRY_CONVERT(date, t.start_date, 101) IS NULL THEN 'start_date_invalid' END,
        CASE WHEN t.end_date IS NULL THEN 'end_date_missing' WHEN TRY_CONVERT(date, t.end_date, 101) IS NULL THEN 'end_date_invalid' END,
        CASE WHEN t.number_of_discharges IS NOT NULL AND TRY_CONVERT(INT, t.number_of_discharges) IS NULL AND m_d.reason IS NULL THEN 'unparseable:number_of_discharges' END,
        CASE WHEN t.number_of_readmissions IS NOT NULL AND TRY_CONVERT(INT, t.number_of_readmissions) IS NULL AND m_r.reason IS NULL THEN 'unparseable:number_of_readmissions' END,
        CASE WHEN t.excess_readmission_ratio IS NOT NULL AND TRY_CONVERT(DECIMAL(6,4), t.excess_readmission_ratio) IS NULL AND m_e.reason IS NULL THEN 'unparseable:excess_readmission_ratio' END,
        CASE WHEN t.predicted_readmission_rate IS NOT NULL AND TRY_CONVERT(DECIMAL(7,4), t.predicted_readmission_rate) IS NULL AND m_p.reason IS NULL THEN 'unparseable:predicted_readmission_rate' END,
        CASE WHEN t.expected_readmission_rate IS NOT NULL AND TRY_CONVERT(DECIMAL(7,4), t.expected_readmission_rate) IS NULL AND m_x.reason IS NULL THEN 'unparseable:expected_readmission_rate' END,
        -- a value with more decimals than the typed column would be rounded silently; refuse instead
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.excess_readmission_ratio)   <> TRY_CONVERT(DECIMAL(6,4), t.excess_readmission_ratio)   THEN 'precision_exceeds:excess_readmission_ratio' END,
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.predicted_readmission_rate) <> TRY_CONVERT(DECIMAL(7,4), t.predicted_readmission_rate) THEN 'precision_exceeds:predicted_readmission_rate' END,
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.expected_readmission_rate)  <> TRY_CONVERT(DECIMAL(7,4), t.expected_readmission_rate)  THEN 'precision_exceeds:expected_readmission_rate' END
    ) AS reject_reason
INTO #hrrp
FROM #raw_hrrp AS r
CROSS APPLY (SELECT                                             -- R1: trim, empty -> NULL
    UPPER(NULLIF(LTRIM(RTRIM(r.facility_id)), ''))         AS facility_id,
    NULLIF(LTRIM(RTRIM(r.facility_name)), '')              AS facility_name,
    NULLIF(LTRIM(RTRIM(r.state)), '')                      AS state,
    NULLIF(LTRIM(RTRIM(r.measure_name)), '')               AS measure_name,
    NULLIF(LTRIM(RTRIM(r.number_of_discharges)), '')       AS number_of_discharges,
    NULLIF(LTRIM(RTRIM(r.footnote)), '')                   AS footnote,
    NULLIF(LTRIM(RTRIM(r.excess_readmission_ratio)), '')   AS excess_readmission_ratio,
    NULLIF(LTRIM(RTRIM(r.predicted_readmission_rate)), '') AS predicted_readmission_rate,
    NULLIF(LTRIM(RTRIM(r.expected_readmission_rate)), '')  AS expected_readmission_rate,
    NULLIF(LTRIM(RTRIM(r.number_of_readmissions)), '')     AS number_of_readmissions,
    NULLIF(LTRIM(RTRIM(r.start_date)), '')                 AS start_date,
    NULLIF(LTRIM(RTRIM(r.end_date)), '')                   AS end_date
) AS t
CROSS APPLY (SELECT                                             -- R6: condition token by pattern, never exact match
    CASE WHEN t.measure_name NOT LIKE '%READM%' THEN NULL       -- a readmission measure, not a mortality look-alike
         WHEN t.measure_name LIKE '%-AMI-%'    THEN 'AMI'
         WHEN t.measure_name LIKE '%-CABG-%'   THEN 'CABG'
         WHEN t.measure_name LIKE '%-COPD-%'   THEN 'COPD'
         WHEN t.measure_name LIKE '%-HF-%'     THEN 'HF'
         WHEN t.measure_name LIKE '%HIP%KNEE%' THEN 'HIPKNEE'
         WHEN t.measure_name LIKE '%-PN-%'     THEN 'PN'
    END AS condition_code
) AS c
CROSS APPLY (SELECT                                             -- §6.3: program fiscal year from the file name
    CASE WHEN PATINDEX('%FY[_ -][0-9][0-9][0-9][0-9]%', r._source_file) > 0
         THEN TRY_CONVERT(SMALLINT, SUBSTRING(r._source_file, PATINDEX('%FY[_ -][0-9][0-9][0-9][0-9]%', r._source_file) + 3, 4))
    END AS program_fy
) AS fy
LEFT JOIN stg.sentinel_map AS m_d ON m_d.sentinel = t.number_of_discharges AND m_d.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_r ON m_r.sentinel = t.number_of_readmissions AND m_r.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_e ON m_e.sentinel = t.excess_readmission_ratio AND m_e.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_p ON m_p.sentinel = t.predicted_readmission_rate AND m_p.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_x ON m_x.sentinel = t.expected_readmission_rate AND m_x.applies_to = 'all';

-- R9: a duplicate natural key is a readable failure, not a DISTINCT.
IF EXISTS (SELECT 1 FROM #hrrp WHERE reject_reason = '' GROUP BY facility_id, measure_id, program_fy HAVING COUNT(*) > 1)
BEGIN
    DECLARE @dups NVARCHAR(400) = (SELECT STRING_AGG(CONCAT(facility_id, '/', measure_id, '/', program_fy), ', ') FROM (
        SELECT TOP 10 facility_id, measure_id, program_fy FROM #hrrp WHERE reject_reason = ''
        GROUP BY facility_id, measure_id, program_fy HAVING COUNT(*) > 1) AS d);
    DECLARE @m2 NVARCHAR(600) = CONCAT('stg.hrrp: duplicate natural key (R9): ', @dups);
    THROW 50004, @m2, 1;
END;

INSERT INTO stg.reject_hrrp (_source_file, _row_num, facility_id_raw, measure_name_raw, state_raw, reject_reason)
SELECT _source_file, _row_num, facility_id_raw, measure_name_raw, state_raw, reject_reason
FROM #hrrp
WHERE reject_reason <> '';

INSERT INTO stg.hrrp (
    facility_id, measure_id, program_fy, facility_name, state, measure_name, condition_code,
    discharges, discharges_reason, readmissions, readmissions_reason, excess_readmission_ratio, err_reason,
    predicted_rate, predicted_rate_reason, expected_rate, expected_rate_reason, footnote_codes,
    start_date, end_date, low_volume_flag, excess_flag, _source_file, _row_num)
SELECT
    facility_id, measure_id, program_fy, facility_name, state, measure_name, condition_code,
    discharges, discharges_reason, readmissions, readmissions_reason, excess_readmission_ratio, err_reason,
    predicted_rate, predicted_rate_reason, expected_rate, expected_rate_reason, footnote_codes,
    start_date, end_date, low_volume_flag, excess_flag, _source_file, _row_num
FROM #hrrp
WHERE reject_reason = '';

DROP TABLE IF EXISTS #hrrp;
GO

-- R12 per file: every raw file is accounted for in stg + rejects, so a file that parsed to nothing is visible.
DECLARE @missing NVARCHAR(600) = (
    SELECT STRING_AGG(f._source_file, ', ')
    FROM (SELECT DISTINCT _source_file FROM #raw_hrrp) AS f
    WHERE NOT EXISTS (SELECT 1 FROM stg.hrrp s WHERE s._source_file = f._source_file)
      AND NOT EXISTS (SELECT 1 FROM stg.reject_hrrp r WHERE r._source_file = f._source_file));
IF @missing IS NOT NULL
BEGIN
    DECLARE @m3 NVARCHAR(800) = CONCAT('stg.hrrp: no staged or rejected row from ', @missing);
    THROW 50005, @m3, 1;
END;
DECLARE @raw INT = (SELECT COUNT(*) FROM #raw_hrrp), @stg INT = (SELECT COUNT(*) FROM stg.hrrp), @rej INT = (SELECT COUNT(*) FROM stg.reject_hrrp);
IF @raw <> @stg + @rej
BEGIN
    DECLARE @m4 NVARCHAR(200) = CONCAT('raw hrrp files ', @raw, ' <> stg ', @stg, ' + rejects ', @rej);
    THROW 50005, @m4, 1;
END;
DROP TABLE IF EXISTS #raw_hrrp;
GO

-- R6 assertion: exactly six canonical measures, in every program FY.
DECLARE @n INT = (SELECT COUNT(DISTINCT measure_id) FROM stg.hrrp);
IF @n <> 6
BEGIN
    DECLARE @m NVARCHAR(200) = CONCAT('stg.hrrp holds ', @n, ' distinct measures, expected exactly 6 (R6)');
    THROW 50002, @m, 1;
END;
IF EXISTS (SELECT 1 FROM stg.hrrp GROUP BY program_fy HAVING COUNT(DISTINCT measure_id) <> 6)
BEGIN
    THROW 50002, 'stg.hrrp: a program FY does not carry all six measures (R6)', 1;
END;
