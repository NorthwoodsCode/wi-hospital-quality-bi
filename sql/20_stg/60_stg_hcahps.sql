-- stg.hcahps: one row per hospital x HCAHPS measure, typed and cleaned per BUILD_SPEC §6.2 (Phase 7, D60).
-- The file carries 107 measure ids of three types, each with its value in one of three columns and 'Not
-- Applicable' in the other two: *_STAR_RATING (1 to 5 stars), *_LINEAR_SCORE (a 0 to 100 linear mean) and the
-- answer percentages (the share of patients who gave one answer to a question). The type, the direction in which
-- a higher value is the more favourable answer (higher for the "Always", "Yes, definitely", "9 or 10" and
-- "definitely recommend" answers and for stars and linear scores; lower for "Sometimes or Never", "No", "0 to 6"
-- and "would not recommend"; none for a middle answer) and the question group (the id without its answer suffix)
-- are derived from the id by suffix pattern, never an exact list of ids (R6 style), so a new question lands
-- without a code change and an unknown suffix is a reject. `value` is the typed value of the row's own type;
-- a number in a column that is not the row's type is a reject. Sentinels become NULL plus a *_reason (R3);
-- rejects go to stg.reject_hcahps with every reason (R12). The primary key makes a duplicate natural key fail (R9).
DROP TABLE IF EXISTS stg.hcahps;
DROP TABLE IF EXISTS stg.reject_hcahps;

CREATE TABLE stg.hcahps (
    facility_id              CHAR(6)       NOT NULL,
    measure_id               NVARCHAR(40)  NOT NULL,
    facility_name            NVARCHAR(150) NULL,
    city                     NVARCHAR(60)  NULL,
    state                    CHAR(2)       NULL,
    zip_code                 CHAR(5)       NULL,
    county                   NVARCHAR(60)  NULL,
    question                 NVARCHAR(250) NOT NULL,     -- 'HCAHPS Question', as published
    answer_description       NVARCHAR(150) NOT NULL,     -- 'HCAHPS Answer Description', as published
    measure_type             NVARCHAR(10)  NOT NULL,     -- star | linear | percent
    question_group           NVARCHAR(40)  NOT NULL,     -- the id without its answer suffix: H_COMP_1, H_HSP_RATING, H_RECMND ...
    better_direction         VARCHAR(6)    NOT NULL,     -- higher | lower | none (varchar: 'none' must not be padded)
    value                    DECIMAL(5,1)  NULL,         -- the row's own value: stars, answer percent or linear mean
    value_reason             NVARCHAR(40)  NULL,
    star_rating              TINYINT       NULL,
    star_rating_reason       NVARCHAR(40)  NULL,
    answer_percent           DECIMAL(5,1)  NULL,
    answer_percent_reason    NVARCHAR(40)  NULL,
    linear_mean              DECIMAL(5,1)  NULL,
    linear_mean_reason       NVARCHAR(40)  NULL,
    completed_surveys        INT           NULL,         -- hospital-level, repeated on every row of the hospital
    completed_surveys_reason NVARCHAR(40)  NULL,
    response_rate_pct        DECIMAL(5,1)  NULL,         -- hospital-level, repeated on every row of the hospital
    response_rate_reason     NVARCHAR(40)  NULL,
    footnote_codes           NVARCHAR(40)  NULL,         -- the footnote of the row's own value, raw (R7): stars or percent; the file has no footnote column
                                                          --   for a linear score, so a withheld linear score carries none (its group's star row explains)
    surveys_footnote_codes   NVARCHAR(40)  NULL,         -- 'Number of Completed Surveys Footnote' (the response-rate footnote repeats it)
    start_date               DATE          NOT NULL,
    end_date                 DATE          NOT NULL,
    _row_num                 INT           NOT NULL,
    CONSTRAINT pk_stg_hcahps PRIMARY KEY (facility_id, measure_id)
);

CREATE TABLE stg.reject_hcahps (
    _row_num        INT            NOT NULL CONSTRAINT pk_stg_reject_hcahps PRIMARY KEY,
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
        FROM raw.hcahps AS r
        CROSS APPLY (VALUES
            ('patient_survey_star_rating',   r.patient_survey_star_rating),
            ('hcahps_answer_percent',        r.hcahps_answer_percent),
            ('hcahps_linear_mean_value',     r.hcahps_linear_mean_value),
            ('number_of_completed_surveys',  r.number_of_completed_surveys),
            ('survey_response_rate_percent', r.survey_response_rate_percent)
        ) AS v(col, val)
        WHERE NULLIF(LTRIM(RTRIM(v.val)), '') IS NOT NULL
          AND TRY_CONVERT(DECIMAL(18,6), LTRIM(RTRIM(v.val))) IS NULL
          AND LTRIM(RTRIM(v.val)) LIKE '%[A-Za-z]%'
          AND NOT EXISTS (SELECT 1 FROM stg.sentinel_map AS m WHERE m.sentinel = LTRIM(RTRIM(v.val)) AND m.applies_to = 'all')
    ) AS x
);
IF @bad IS NOT NULL
BEGIN
    DECLARE @msg NVARCHAR(2048) = CONCAT('raw.hcahps: non-numeric values not in stg.sentinel_map (R3): ', LEFT(@bad, 1900));
    THROW 50001, @msg, 1;
END;
GO

DROP TABLE IF EXISTS #hcahps;
SELECT
    r._row_num,
    r.facility_id       AS facility_id_raw,
    r.hcahps_measure_id AS measure_id_raw,
    r.state             AS state_raw,
    CASE WHEN LEN(t.facility_id) <= 6 THEN RIGHT(REPLICATE('0', 6) + t.facility_id, 6) END AS facility_id,
    t.measure_id,
    t.facility_name,
    t.city_town                                              AS city,
    t.state,
    CASE WHEN LEN(t.zip5) <= 5 THEN RIGHT(REPLICATE('0', 5) + t.zip5, 5) END AS zip_code,
    t.county_parish                                          AS county,
    t.question,
    t.answer                                                 AS answer_description,
    k.measure_type,
    k.question_group,
    k.better_direction,
    CASE k.measure_type WHEN 'star'    THEN TRY_CONVERT(DECIMAL(5,1), t.star)
                        WHEN 'percent' THEN TRY_CONVERT(DECIMAL(5,1), t.pct)
                        WHEN 'linear'  THEN TRY_CONVERT(DECIMAL(5,1), t.lin) END AS value,
    CASE k.measure_type WHEN 'star' THEN m_s.reason WHEN 'percent' THEN m_p.reason WHEN 'linear' THEN m_l.reason END AS value_reason,
    TRY_CONVERT(TINYINT, t.star)                             AS star_rating,
    m_s.reason                                               AS star_rating_reason,
    TRY_CONVERT(DECIMAL(5,1), t.pct)                         AS answer_percent,
    m_p.reason                                               AS answer_percent_reason,
    TRY_CONVERT(DECIMAL(5,1), t.lin)                         AS linear_mean,
    m_l.reason                                               AS linear_mean_reason,
    TRY_CONVERT(INT, t.surveys)                              AS completed_surveys,
    m_n.reason                                               AS completed_surveys_reason,
    TRY_CONVERT(DECIMAL(5,1), t.resp)                        AS response_rate_pct,
    m_r.reason                                               AS response_rate_reason,
    CASE k.measure_type WHEN 'star' THEN t.star_fn WHEN 'percent' THEN t.pct_fn END AS footnote_codes,
    t.surveys_fn                                             AS surveys_footnote_codes,
    TRY_CONVERT(date, t.start_date, 101)                     AS start_date,
    TRY_CONVERT(date, t.end_date, 101)                       AS end_date,
    CONCAT_WS('; ',
        CASE WHEN t.facility_id IS NULL THEN 'facility_id_missing' END,
        CASE WHEN LEN(t.facility_id) > 6 THEN 'facility_id_too_long' END,
        CASE WHEN LEN(t.facility_id) <= 6 AND RIGHT(REPLICATE('0', 6) + t.facility_id, 6) COLLATE Latin1_General_BIN
                  NOT LIKE '[0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z]' THEN 'facility_id_invalid_chars' END,
        CASE WHEN t.measure_id IS NULL THEN 'measure_id_missing' END,
        CASE WHEN t.measure_id IS NOT NULL AND k.measure_type IS NULL THEN 'measure_type_unrecognised' END,
        CASE WHEN t.question IS NULL THEN 'question_missing' END,
        CASE WHEN t.answer IS NULL THEN 'answer_description_missing' END,
        CASE WHEN t.state IS NOT NULL AND LEN(t.state) <> 2 THEN 'state_invalid' END,
        CASE WHEN t.zip5 IS NOT NULL AND (LEN(t.zip5) > 5 OR RIGHT(REPLICATE('0', 5) + t.zip5, 5) NOT LIKE '[0-9][0-9][0-9][0-9][0-9]') THEN 'zip_invalid' END,
        CASE WHEN t.start_date IS NULL THEN 'start_date_missing' WHEN TRY_CONVERT(date, t.start_date, 101) IS NULL THEN 'start_date_invalid' END,
        CASE WHEN t.end_date IS NULL THEN 'end_date_missing' WHEN TRY_CONVERT(date, t.end_date, 101) IS NULL THEN 'end_date_invalid' END,
        CASE WHEN t.star    IS NOT NULL AND m_s.reason IS NULL AND TRY_CONVERT(TINYINT, t.star)      IS NULL THEN 'unparseable:patient_survey_star_rating' END,
        CASE WHEN t.pct     IS NOT NULL AND m_p.reason IS NULL AND TRY_CONVERT(DECIMAL(5,1), t.pct)  IS NULL THEN 'unparseable:hcahps_answer_percent' END,
        CASE WHEN t.lin     IS NOT NULL AND m_l.reason IS NULL AND TRY_CONVERT(DECIMAL(5,1), t.lin)  IS NULL THEN 'unparseable:hcahps_linear_mean_value' END,
        CASE WHEN t.surveys IS NOT NULL AND m_n.reason IS NULL AND TRY_CONVERT(INT, t.surveys)       IS NULL THEN 'unparseable:number_of_completed_surveys' END,
        CASE WHEN t.resp    IS NOT NULL AND m_r.reason IS NULL AND TRY_CONVERT(DECIMAL(5,1), t.resp) IS NULL THEN 'unparseable:survey_response_rate_percent' END,
        -- a value with more decimals than the typed column would be rounded silently; refuse instead
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.pct)  <> TRY_CONVERT(DECIMAL(5,1), t.pct)  THEN 'precision_exceeds:hcahps_answer_percent' END,
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.lin)  <> TRY_CONVERT(DECIMAL(5,1), t.lin)  THEN 'precision_exceeds:hcahps_linear_mean_value' END,
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.resp) <> TRY_CONVERT(DECIMAL(5,1), t.resp) THEN 'precision_exceeds:survey_response_rate_percent' END,
        -- published ranges: stars 1 to 5, percentages 0 to 100 (a NULL comparison yields no term)
        CASE WHEN TRY_CONVERT(TINYINT, t.star)      NOT BETWEEN 1 AND 5   THEN 'star_rating_out_of_range' END,
        CASE WHEN TRY_CONVERT(DECIMAL(5,1), t.pct)  NOT BETWEEN 0 AND 100 THEN 'answer_percent_out_of_range' END,
        CASE WHEN TRY_CONVERT(DECIMAL(5,1), t.lin)  NOT BETWEEN 0 AND 100 THEN 'linear_mean_out_of_range' END,
        CASE WHEN TRY_CONVERT(DECIMAL(5,1), t.resp) NOT BETWEEN 0 AND 100 THEN 'response_rate_out_of_range' END,
        -- the id says one type and a cell of another type holds a number: the row contradicts itself (D60)
        CASE WHEN k.measure_type IS NOT NULL AND k.measure_type <> 'star'    AND t.star IS NOT NULL AND m_s.reason IS NULL THEN 'value_in_unexpected_column:patient_survey_star_rating' END,
        CASE WHEN k.measure_type IS NOT NULL AND k.measure_type <> 'percent' AND t.pct  IS NOT NULL AND m_p.reason IS NULL THEN 'value_in_unexpected_column:hcahps_answer_percent' END,
        CASE WHEN k.measure_type IS NOT NULL AND k.measure_type <> 'linear'  AND t.lin  IS NOT NULL AND m_l.reason IS NULL THEN 'value_in_unexpected_column:hcahps_linear_mean_value' END
    ) AS reject_reason
INTO #hcahps
FROM raw.hcahps AS r
CROSS APPLY (SELECT                                             -- R1: trim, empty -> NULL
    UPPER(NULLIF(LTRIM(RTRIM(r.facility_id)), ''))              AS facility_id,
    NULLIF(LTRIM(RTRIM(r.hcahps_measure_id)), '')               AS measure_id,
    NULLIF(LTRIM(RTRIM(r.facility_name)), '')                   AS facility_name,
    NULLIF(LTRIM(RTRIM(r.city_town)), '')                       AS city_town,
    NULLIF(LTRIM(RTRIM(r.state)), '')                           AS state,
    CASE WHEN LTRIM(RTRIM(r.zip_code)) LIKE '[0-9][0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9]'
         THEN LEFT(LTRIM(RTRIM(r.zip_code)), 5) ELSE NULLIF(LTRIM(RTRIM(r.zip_code)), '') END AS zip5,
    NULLIF(LTRIM(RTRIM(r.county_parish)), '')                   AS county_parish,
    NULLIF(LTRIM(RTRIM(r.hcahps_question)), '')                 AS question,
    NULLIF(LTRIM(RTRIM(r.hcahps_answer_description)), '')       AS answer,
    NULLIF(LTRIM(RTRIM(r.patient_survey_star_rating)), '')      AS star,
    NULLIF(LTRIM(RTRIM(r.hcahps_answer_percent)), '')           AS pct,
    NULLIF(LTRIM(RTRIM(r.hcahps_linear_mean_value)), '')        AS lin,
    NULLIF(LTRIM(RTRIM(r.number_of_completed_surveys)), '')     AS surveys,
    NULLIF(LTRIM(RTRIM(r.survey_response_rate_percent)), '')    AS resp,
    NULLIF(LTRIM(RTRIM(r.patient_survey_star_rating_footnote)), '')   AS star_fn,
    NULLIF(LTRIM(RTRIM(r.hcahps_answer_percent_footnote)), '')        AS pct_fn,
    NULLIF(LTRIM(RTRIM(r.number_of_completed_surveys_footnote)), '')  AS surveys_fn,
    NULLIF(LTRIM(RTRIM(r.start_date)), '')                      AS start_date,
    NULLIF(LTRIM(RTRIM(r.end_date)), '')                        AS end_date
) AS t
OUTER APPLY (SELECT TOP 1 sx.suffix, sx.measure_type, sx.better_direction   -- the longest matching answer suffix wins
             FROM (VALUES
                 ('_STAR_RATING',  'star',    'higher'),
                 ('_LINEAR_SCORE', 'linear',  'higher'),
                 ('_A_P',   'percent', 'higher'),   -- "Always"
                 ('_Y_P',   'percent', 'higher'),   -- "Yes"
                 ('_DY',    'percent', 'higher'),   -- "Yes, definitely recommend"
                 ('_9_10',  'percent', 'higher'),   -- rating of 9 or 10
                 ('_Y_D_P', 'percent', 'higher'),   -- "Yes, definitely"
                 ('_SN_P',  'percent', 'lower'),    -- "Sometimes" or "Never"
                 ('_N_P',   'percent', 'lower'),    -- "No"
                 ('_DN',    'percent', 'lower'),    -- "No, would not recommend"
                 ('_0_6',   'percent', 'lower'),    -- rating of 6 or lower
                 ('_U_P',   'percent', 'none'),     -- "Usually" (middle answer)
                 ('_PY',    'percent', 'none'),     -- "Yes, probably recommend" (middle answer)
                 ('_7_8',   'percent', 'none'),     -- rating of 7 or 8 (middle answer)
                 ('_Y_SW_P','percent', 'none')      -- "Yes, somewhat" (middle answer)
             ) AS sx(suffix, measure_type, better_direction)
             WHERE t.measure_id IS NOT NULL AND LEN(t.measure_id) > LEN(sx.suffix)
               AND RIGHT(t.measure_id, LEN(sx.suffix)) = sx.suffix
             ORDER BY LEN(sx.suffix) DESC) AS sfx
CROSS APPLY (SELECT sfx.measure_type, sfx.better_direction,
                    -- the question group is the id without its suffix; a bare 'H' means the measure is its own group (the summary star rating)
                    CASE WHEN sfx.suffix IS NULL THEN NULL
                         WHEN LEFT(t.measure_id, LEN(t.measure_id) - LEN(sfx.suffix)) = 'H' THEN t.measure_id
                         ELSE LEFT(t.measure_id, LEN(t.measure_id) - LEN(sfx.suffix)) END AS question_group) AS k
LEFT JOIN stg.sentinel_map AS m_s ON m_s.sentinel = t.star    AND m_s.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_p ON m_p.sentinel = t.pct     AND m_p.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_l ON m_l.sentinel = t.lin     AND m_l.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_n ON m_n.sentinel = t.surveys AND m_n.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_r ON m_r.sentinel = t.resp    AND m_r.applies_to = 'all';

-- R9: a duplicate natural key is a readable failure, not a DISTINCT.
IF EXISTS (SELECT 1 FROM #hcahps WHERE reject_reason = '' GROUP BY facility_id, measure_id HAVING COUNT(*) > 1)
BEGIN
    DECLARE @dups NVARCHAR(400) = (SELECT STRING_AGG(CONCAT(facility_id, '/', measure_id), ', ') FROM (
        SELECT TOP 10 facility_id, measure_id FROM #hcahps WHERE reject_reason = '' GROUP BY facility_id, measure_id HAVING COUNT(*) > 1) AS d);
    DECLARE @m2 NVARCHAR(600) = CONCAT('stg.hcahps: duplicate natural key (R9): ', @dups);
    THROW 50004, @m2, 1;
END;

INSERT INTO stg.reject_hcahps (_row_num, facility_id_raw, measure_id_raw, state_raw, reject_reason)
SELECT _row_num, facility_id_raw, measure_id_raw, state_raw, reject_reason
FROM #hcahps
WHERE reject_reason <> '';

INSERT INTO stg.hcahps (
    facility_id, measure_id, facility_name, city, state, zip_code, county, question, answer_description,
    measure_type, question_group, better_direction, value, value_reason,
    star_rating, star_rating_reason, answer_percent, answer_percent_reason, linear_mean, linear_mean_reason,
    completed_surveys, completed_surveys_reason, response_rate_pct, response_rate_reason,
    footnote_codes, surveys_footnote_codes, start_date, end_date, _row_num)
SELECT
    facility_id, measure_id, facility_name, city, state, zip_code, county, question, answer_description,
    measure_type, question_group, better_direction, value, value_reason,
    star_rating, star_rating_reason, answer_percent, answer_percent_reason, linear_mean, linear_mean_reason,
    completed_surveys, completed_surveys_reason, response_rate_pct, response_rate_reason,
    footnote_codes, surveys_footnote_codes, start_date, end_date, _row_num
FROM #hcahps
WHERE reject_reason = '';

DROP TABLE IF EXISTS #hcahps;

-- R12: raw = stg + rejects
DECLARE @raw INT = (SELECT COUNT(*) FROM raw.hcahps), @stg INT = (SELECT COUNT(*) FROM stg.hcahps), @rej INT = (SELECT COUNT(*) FROM stg.reject_hcahps);
IF @raw <> @stg + @rej
BEGIN
    DECLARE @m NVARCHAR(200) = CONCAT('raw.hcahps ', @raw, ' <> stg ', @stg, ' + rejects ', @rej);
    THROW 50005, @m, 1;
END;
GO

-- Every staged row of a type carries its value or a reason for its absence, never neither.
IF EXISTS (SELECT 1 FROM stg.hcahps WHERE value IS NULL AND value_reason IS NULL)
BEGIN
    THROW 50006, 'stg.hcahps: a row has neither a value nor a value_reason (R3/R5)', 1;
END;
