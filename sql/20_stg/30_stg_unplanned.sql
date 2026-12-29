-- stg.unplanned: one row per hospital x unplanned-visit measure, typed and cleaned per BUILD_SPEC §6.2.
-- measure_id is kept as CMS publishes it (EDAC_30_AMI, READM_30_HIP_KNEE, OP_32 ...); condition_code and
-- measure_unit are derived from it (D38). 'Compared to National' is normalised through stg.comparison_map
-- (R11) and the label is kept. Sentinels become NULL plus a *_reason (R3); rejects go to stg.reject_unplanned
-- with every reason (R12). The primary key makes a duplicate natural key fail (R9).
DROP TABLE IF EXISTS stg.unplanned;
DROP TABLE IF EXISTS stg.reject_unplanned;

CREATE TABLE stg.unplanned (
    facility_id             CHAR(6)       NOT NULL,
    measure_id              NVARCHAR(40)  NOT NULL,
    facility_name           NVARCHAR(150) NULL,
    city                    NVARCHAR(60)  NULL,
    state                   CHAR(2)       NULL,
    zip_code                CHAR(5)       NULL,
    county                  NVARCHAR(60)  NULL,
    measure_name            NVARCHAR(250) NOT NULL,     -- source string, kept as published
    condition_code          NVARCHAR(20)  NOT NULL,     -- AMI | HF | PN | COPD | CABG | HIPKNEE | HWR | COLONOSCOPY | CHEMO_ADM | CHEMO_ED | OUTPATIENT_SURGERY
    measure_unit            NVARCHAR(30)  NOT NULL,     -- rate_pct | days_per_100 | per_1000 | ratio
    comparison_label        NVARCHAR(60)  NOT NULL,     -- 'Compared to National' as published
    comparison_category     NVARCHAR(20)  NOT NULL,     -- R11: better | no_different | worse | too_few | not_available
    denominator             INT           NULL,
    denominator_reason      NVARCHAR(40)  NULL,
    score                   DECIMAL(9,4)  NULL,
    score_reason            NVARCHAR(40)  NULL,
    lower_estimate          DECIMAL(9,4)  NULL,
    lower_estimate_reason   NVARCHAR(40)  NULL,
    higher_estimate         DECIMAL(9,4)  NULL,
    higher_estimate_reason  NVARCHAR(40)  NULL,
    patients                INT           NULL,
    patients_reason         NVARCHAR(40)  NULL,
    patients_returned       INT           NULL,
    patients_returned_reason NVARCHAR(40) NULL,
    footnote_codes          NVARCHAR(40)  NULL,         -- raw code string (R7)
    start_date              DATE          NOT NULL,
    end_date                DATE          NOT NULL,
    _row_num                INT           NOT NULL,
    CONSTRAINT pk_stg_unplanned PRIMARY KEY (facility_id, measure_id)
);

CREATE TABLE stg.reject_unplanned (
    _row_num        INT            NOT NULL CONSTRAINT pk_stg_reject_unplanned PRIMARY KEY,
    facility_id_raw NVARCHAR(1000) NULL,
    measure_id_raw  NVARCHAR(1000) NULL,
    state_raw       NVARCHAR(1000) NULL,
    reject_reason   NVARCHAR(1000) NOT NULL
);
GO

-- R3 guard: a non-numeric value with letters that is not a known sentinel fails the whole transform.
DECLARE @bad NVARCHAR(MAX) = (
    SELECT STRING_AGG(CONCAT(col, '=', QUOTENAME(val, '''')), '; ')
    FROM (
        SELECT DISTINCT v.col, LTRIM(RTRIM(v.val)) AS val
        FROM raw.unplanned AS r
        CROSS APPLY (VALUES
            ('denominator',                 r.denominator),
            ('score',                       r.score),
            ('lower_estimate',              r.lower_estimate),
            ('higher_estimate',             r.higher_estimate),
            ('number_of_patients',          r.number_of_patients),
            ('number_of_patients_returned', r.number_of_patients_returned)
        ) AS v(col, val)
        WHERE NULLIF(LTRIM(RTRIM(v.val)), '') IS NOT NULL
          AND TRY_CONVERT(DECIMAL(18,6), LTRIM(RTRIM(v.val))) IS NULL
          AND LTRIM(RTRIM(v.val)) LIKE '%[A-Za-z]%'
          AND NOT EXISTS (SELECT 1 FROM stg.sentinel_map AS m WHERE m.sentinel = LTRIM(RTRIM(v.val)) AND m.applies_to = 'all')
    ) AS x
);
IF @bad IS NOT NULL
BEGIN
    DECLARE @msg NVARCHAR(2048) = CONCAT('raw.unplanned: non-numeric values not in stg.sentinel_map (R3): ', LEFT(@bad, 1900));
    THROW 50001, @msg, 1;
END;

-- R11 guard: a 'Compared to National' label that is not in stg.comparison_map fails the transform.
DECLARE @badlabel NVARCHAR(MAX) = (
    SELECT STRING_AGG(QUOTENAME(lbl, ''''), '; ')
    FROM (SELECT DISTINCT LTRIM(RTRIM(compared_to_national)) AS lbl FROM raw.unplanned
          WHERE NULLIF(LTRIM(RTRIM(compared_to_national)), '') IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM stg.comparison_map AS c WHERE c.label_key = LOWER(LTRIM(RTRIM(raw.unplanned.compared_to_national))))) AS x
);
IF @badlabel IS NOT NULL
BEGIN
    DECLARE @msg2 NVARCHAR(2048) = CONCAT('raw.unplanned: ''Compared to National'' labels not in stg.comparison_map (R11): ', LEFT(@badlabel, 1900));
    THROW 50002, @msg2, 1;
END;
GO

DROP TABLE IF EXISTS #unplanned;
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
    mm.condition_code,
    mm.measure_unit,
    t.compared_to_national                                   AS comparison_label,
    cm.category                                              AS comparison_category,
    TRY_CONVERT(INT, t.denominator)                          AS denominator,
    m_den.reason                                             AS denominator_reason,
    TRY_CONVERT(DECIMAL(9,4), t.score)                       AS score,
    m_sc.reason                                              AS score_reason,
    TRY_CONVERT(DECIMAL(9,4), t.lower_estimate)              AS lower_estimate,
    m_lo.reason                                              AS lower_estimate_reason,
    TRY_CONVERT(DECIMAL(9,4), t.higher_estimate)             AS higher_estimate,
    m_hi.reason                                              AS higher_estimate_reason,
    TRY_CONVERT(INT, t.number_of_patients)                   AS patients,
    m_pt.reason                                              AS patients_reason,
    TRY_CONVERT(INT, t.number_of_patients_returned)          AS patients_returned,
    m_pr.reason                                              AS patients_returned_reason,
    t.footnote                                               AS footnote_codes,
    TRY_CONVERT(date, t.start_date, 101)                     AS start_date,
    TRY_CONVERT(date, t.end_date, 101)                       AS end_date,
    CONCAT_WS('; ',
        CASE WHEN t.facility_id IS NULL THEN 'facility_id_missing' END,
        CASE WHEN LEN(t.facility_id) > 6 THEN 'facility_id_too_long' END,
        CASE WHEN LEN(t.facility_id) <= 6 AND RIGHT(REPLICATE('0', 6) + t.facility_id, 6) COLLATE Latin1_General_BIN
                  NOT LIKE '[0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z]' THEN 'facility_id_invalid_chars' END,
        CASE WHEN t.measure_id IS NULL THEN 'measure_id_missing' END,
        CASE WHEN t.measure_id IS NOT NULL AND mm.condition_code IS NULL THEN 'measure_not_recognised' END,
        CASE WHEN t.measure_name IS NULL THEN 'measure_name_missing' END,
        CASE WHEN t.compared_to_national IS NULL THEN 'comparison_label_missing' END,
        CASE WHEN t.state IS NOT NULL AND LEN(t.state) <> 2 THEN 'state_invalid' END,
        CASE WHEN t.zip5 IS NOT NULL AND (LEN(t.zip5) > 5 OR RIGHT(REPLICATE('0', 5) + t.zip5, 5) NOT LIKE '[0-9][0-9][0-9][0-9][0-9]') THEN 'zip_invalid' END,
        CASE WHEN t.start_date IS NULL THEN 'start_date_missing' WHEN TRY_CONVERT(date, t.start_date, 101) IS NULL THEN 'start_date_invalid' END,
        CASE WHEN t.end_date IS NULL THEN 'end_date_missing' WHEN TRY_CONVERT(date, t.end_date, 101) IS NULL THEN 'end_date_invalid' END,
        CASE WHEN t.denominator IS NOT NULL AND TRY_CONVERT(INT, t.denominator) IS NULL AND m_den.reason IS NULL THEN 'unparseable:denominator' END,
        CASE WHEN t.score IS NOT NULL AND TRY_CONVERT(DECIMAL(9,4), t.score) IS NULL AND m_sc.reason IS NULL THEN 'unparseable:score' END,
        CASE WHEN t.lower_estimate IS NOT NULL AND TRY_CONVERT(DECIMAL(9,4), t.lower_estimate) IS NULL AND m_lo.reason IS NULL THEN 'unparseable:lower_estimate' END,
        CASE WHEN t.higher_estimate IS NOT NULL AND TRY_CONVERT(DECIMAL(9,4), t.higher_estimate) IS NULL AND m_hi.reason IS NULL THEN 'unparseable:higher_estimate' END,
        CASE WHEN t.number_of_patients IS NOT NULL AND TRY_CONVERT(INT, t.number_of_patients) IS NULL AND m_pt.reason IS NULL THEN 'unparseable:number_of_patients' END,
        CASE WHEN t.number_of_patients_returned IS NOT NULL AND TRY_CONVERT(INT, t.number_of_patients_returned) IS NULL AND m_pr.reason IS NULL THEN 'unparseable:number_of_patients_returned' END,
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.score)           <> TRY_CONVERT(DECIMAL(9,4), t.score)           THEN 'precision_exceeds:score' END,
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.lower_estimate)  <> TRY_CONVERT(DECIMAL(9,4), t.lower_estimate)  THEN 'precision_exceeds:lower_estimate' END,
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.higher_estimate) <> TRY_CONVERT(DECIMAL(9,4), t.higher_estimate) THEN 'precision_exceeds:higher_estimate' END
    ) AS reject_reason
INTO #unplanned
FROM raw.unplanned AS r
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
    NULLIF(LTRIM(RTRIM(r.compared_to_national)), '')            AS compared_to_national,
    NULLIF(LTRIM(RTRIM(r.denominator)), '')                     AS denominator,
    NULLIF(LTRIM(RTRIM(r.score)), '')                           AS score,
    NULLIF(LTRIM(RTRIM(r.lower_estimate)), '')                  AS lower_estimate,
    NULLIF(LTRIM(RTRIM(r.higher_estimate)), '')                 AS higher_estimate,
    NULLIF(LTRIM(RTRIM(r.number_of_patients)), '')              AS number_of_patients,
    NULLIF(LTRIM(RTRIM(r.number_of_patients_returned)), '')     AS number_of_patients_returned,
    NULLIF(LTRIM(RTRIM(r.footnote)), '')                        AS footnote,
    NULLIF(LTRIM(RTRIM(r.start_date)), '')                      AS start_date,
    NULLIF(LTRIM(RTRIM(r.end_date)), '')                        AS end_date
) AS t
CROSS APPLY (SELECT                                             -- D38: condition and unit from the published measure id
    CASE t.measure_id
        WHEN 'EDAC_30_AMI'       THEN 'AMI'      WHEN 'EDAC_30_HF'  THEN 'HF'   WHEN 'EDAC_30_PN'   THEN 'PN'
        WHEN 'READM_30_AMI'      THEN 'AMI'      WHEN 'READM_30_HF' THEN 'HF'   WHEN 'READM_30_PN'  THEN 'PN'
        WHEN 'READM_30_CABG'     THEN 'CABG'     WHEN 'READM_30_COPD' THEN 'COPD'
        WHEN 'READM_30_HIP_KNEE' THEN 'HIPKNEE'  WHEN 'Hybrid_HWR'  THEN 'HWR'
        WHEN 'OP_32'             THEN 'COLONOSCOPY' WHEN 'OP_35_ADM' THEN 'CHEMO_ADM' WHEN 'OP_35_ED' THEN 'CHEMO_ED'
        WHEN 'OP_36'             THEN 'OUTPATIENT_SURGERY' END AS condition_code,
    CASE WHEN t.measure_id LIKE 'EDAC[_]%'  THEN 'days_per_100'
         WHEN t.measure_id LIKE 'READM[_]%' OR t.measure_id = 'Hybrid_HWR' OR t.measure_id LIKE 'OP[_]35%' THEN 'rate_pct'
         WHEN t.measure_id = 'OP_32'        THEN 'per_1000'
         WHEN t.measure_id = 'OP_36'        THEN 'ratio' END AS measure_unit
) AS mm
LEFT JOIN stg.comparison_map AS cm    ON cm.label_key = LOWER(t.compared_to_national)
LEFT JOIN stg.sentinel_map   AS m_den ON m_den.sentinel = t.denominator AND m_den.applies_to = 'all'
LEFT JOIN stg.sentinel_map   AS m_sc  ON m_sc.sentinel  = t.score AND m_sc.applies_to = 'all'
LEFT JOIN stg.sentinel_map   AS m_lo  ON m_lo.sentinel  = t.lower_estimate AND m_lo.applies_to = 'all'
LEFT JOIN stg.sentinel_map   AS m_hi  ON m_hi.sentinel  = t.higher_estimate AND m_hi.applies_to = 'all'
LEFT JOIN stg.sentinel_map   AS m_pt  ON m_pt.sentinel  = t.number_of_patients AND m_pt.applies_to = 'all'
LEFT JOIN stg.sentinel_map   AS m_pr  ON m_pr.sentinel  = t.number_of_patients_returned AND m_pr.applies_to = 'all';

-- R9: a duplicate natural key is a readable failure, not a DISTINCT.
IF EXISTS (SELECT 1 FROM #unplanned WHERE reject_reason = '' GROUP BY facility_id, measure_id HAVING COUNT(*) > 1)
BEGIN
    DECLARE @dups NVARCHAR(400) = (SELECT STRING_AGG(CONCAT(facility_id, '/', measure_id), ', ') FROM (
        SELECT TOP 10 facility_id, measure_id FROM #unplanned WHERE reject_reason = '' GROUP BY facility_id, measure_id HAVING COUNT(*) > 1) AS d);
    DECLARE @m2 NVARCHAR(600) = CONCAT('stg.unplanned: duplicate natural key (R9): ', @dups);
    THROW 50004, @m2, 1;
END;

INSERT INTO stg.reject_unplanned (_row_num, facility_id_raw, measure_id_raw, state_raw, reject_reason)
SELECT _row_num, facility_id_raw, measure_id_raw, state_raw, reject_reason
FROM #unplanned
WHERE reject_reason <> '';

INSERT INTO stg.unplanned (
    facility_id, measure_id, facility_name, city, state, zip_code, county, measure_name, condition_code, measure_unit,
    comparison_label, comparison_category, denominator, denominator_reason, score, score_reason,
    lower_estimate, lower_estimate_reason, higher_estimate, higher_estimate_reason,
    patients, patients_reason, patients_returned, patients_returned_reason, footnote_codes, start_date, end_date, _row_num)
SELECT
    facility_id, measure_id, facility_name, city, state, zip_code, county, measure_name, condition_code, measure_unit,
    comparison_label, comparison_category, denominator, denominator_reason, score, score_reason,
    lower_estimate, lower_estimate_reason, higher_estimate, higher_estimate_reason,
    patients, patients_reason, patients_returned, patients_returned_reason, footnote_codes, start_date, end_date, _row_num
FROM #unplanned
WHERE reject_reason = '';

-- R12: raw = stg + rejects
DECLARE @raw INT = (SELECT COUNT(*) FROM raw.unplanned), @stg INT = (SELECT COUNT(*) FROM stg.unplanned), @rej INT = (SELECT COUNT(*) FROM stg.reject_unplanned);
IF @raw <> @stg + @rej
BEGIN
    DECLARE @m NVARCHAR(200) = CONCAT('raw.unplanned ', @raw, ' <> stg ', @stg, ' + rejects ', @rej);
    THROW 50005, @m, 1;
END;
