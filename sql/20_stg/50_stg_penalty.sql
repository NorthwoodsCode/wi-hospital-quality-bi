-- stg.penalty: one row per hospital x program fiscal year from the IPPS supplemental files (BUILD_SPEC §3.2,
-- §6.2), typed and cleaned; stg.penalty_measure unpivots the six per-condition blocks of the same rows
-- (CROSS APPLY VALUES). The two raw tables (one per FY, D45) are read together; program_fy comes from the member
-- file name (§6.3). '.' and a blank cell become NULL plus a reason (R3, D46); counts written with thousands
-- separators ('1,110') are numbers (D50). Rejects carry every reason (R12); the primary key makes a duplicate
-- natural key fail (R9).
DROP TABLE IF EXISTS stg.penalty_measure;
DROP TABLE IF EXISTS stg.penalty;
DROP TABLE IF EXISTS stg.reject_penalty;

CREATE TABLE stg.penalty (
    facility_id                   CHAR(6)      NOT NULL,
    program_fy                    SMALLINT     NOT NULL,
    payment_adjustment_factor     DECIMAL(6,4) NOT NULL,
    factor_reason                 NVARCHAR(40) NULL,          -- always NULL: a missing factor is a reject
    penalty_pct_published         DECIMAL(5,2) NULL,          -- 'Payment reduction percentage' without the % sign
    dual_proportion               DECIMAL(5,4) NULL,
    dual_proportion_reason        NVARCHAR(40) NULL,
    cms_peer_group                TINYINT      NULL,
    cms_peer_group_reason         NVARCHAR(40) NULL,
    neutrality_modifier           DECIMAL(6,4) NULL,
    neutrality_modifier_reason    NVARCHAR(40) NULL,
    _row_num                      INT          NOT NULL,      -- row in the raw table of that program FY
    CONSTRAINT pk_stg_penalty PRIMARY KEY (facility_id, program_fy)
);

CREATE TABLE stg.penalty_measure (
    facility_id                 CHAR(6)      NOT NULL,
    program_fy                  SMALLINT     NOT NULL,
    condition_code              NVARCHAR(20) NOT NULL,        -- AMI | COPD | HF | PN | CABG | HIPKNEE (R6 codes)
    eligible_discharges         INT          NULL,
    eligible_discharges_reason  NVARCHAR(40) NULL,
    err                         DECIMAL(6,4) NULL,
    err_reason                  NVARCHAR(40) NULL,
    peer_group_median_err       DECIMAL(6,4) NULL,
    peer_group_median_err_reason NVARCHAR(40) NULL,
    penalty_indicator           BIT          NULL,            -- Y -> 1, N -> 0, blank -> NULL
    drg_payment_ratio           DECIMAL(6,4) NULL,
    drg_payment_ratio_reason    NVARCHAR(40) NULL,
    _row_num                    INT          NOT NULL,
    CONSTRAINT pk_stg_penalty_measure PRIMARY KEY (facility_id, program_fy, condition_code)
);

CREATE TABLE stg.reject_penalty (
    program_fy       SMALLINT       NULL,
    _row_num         INT            NOT NULL,
    _source_file     NVARCHAR(400)  NOT NULL,
    facility_id_raw  NVARCHAR(1000) NULL,
    factor_raw       NVARCHAR(1000) NULL,
    reject_reason    NVARCHAR(1000) NOT NULL,
    CONSTRAINT pk_stg_reject_penalty PRIMARY KEY (_source_file, _row_num)
);
GO

-- Both program years, one shape. Every numeric column is listed once here and reused by the guard below.
DROP TABLE IF EXISTS #raw_penalty;
SELECT * INTO #raw_penalty FROM raw.penalty_fy2027
UNION ALL
SELECT * FROM raw.penalty_fy2026;

-- R3 guard: a value with letters that is not a known sentinel fails the whole transform; so does a penalty
-- indicator other than Y, N or blank.
DECLARE @bad NVARCHAR(MAX) = (
    SELECT STRING_AGG(CONCAT(col, '=', QUOTENAME(val, '''')), '; ')
    FROM (
        SELECT DISTINCT v.col, LTRIM(RTRIM(v.val)) AS val
        FROM #raw_penalty AS r
        CROSS APPLY (VALUES
            ('payment_adjustment_factor', r.payment_adjustment_factor), ('dual_proportion', r.dual_proportion),
            ('peer_group_assignment', r.peer_group_assignment), ('neutrality_modifier', r.neutrality_modifier),
            ('number_of_eligible_discharges_for_ami', r.number_of_eligible_discharges_for_ami), ('err_for_ami', r.err_for_ami),
            ('peer_group_median_err_for_ami', r.peer_group_median_err_for_ami), ('drg_payment_ratio_for_ami', r.drg_payment_ratio_for_ami),
            ('number_of_eligible_discharges_for_copd', r.number_of_eligible_discharges_for_copd), ('err_for_copd', r.err_for_copd),
            ('peer_group_median_err_for_copd', r.peer_group_median_err_for_copd), ('drg_payment_ratio_for_copd', r.drg_payment_ratio_for_copd),
            ('number_of_eligible_discharges_for_hf', r.number_of_eligible_discharges_for_hf), ('err_for_hf', r.err_for_hf),
            ('peer_group_median_err_for_hf', r.peer_group_median_err_for_hf), ('drg_payment_ratio_for_hf', r.drg_payment_ratio_for_hf),
            ('number_of_eligible_discharges_for_pneumonia', r.number_of_eligible_discharges_for_pneumonia), ('err_for_pneumonia', r.err_for_pneumonia),
            ('peer_group_median_err_for_pneumonia', r.peer_group_median_err_for_pneumonia), ('drg_payment_ratio_for_pneumonia', r.drg_payment_ratio_for_pneumonia),
            ('number_of_eligible_discharges_for_cabg', r.number_of_eligible_discharges_for_cabg), ('err_for_cabg', r.err_for_cabg),
            ('peer_group_median_err_for_cabg', r.peer_group_median_err_for_cabg), ('drg_payment_ratio_for_cabg', r.drg_payment_ratio_for_cabg),
            ('number_of_eligible_discharges_for_tha_tka', r.number_of_eligible_discharges_for_tha_tka), ('err_for_tha_tka', r.err_for_tha_tka),
            ('peer_group_median_err_for_tha_tka', r.peer_group_median_err_for_tha_tka), ('drg_payment_ratio_for_tha_tka', r.drg_payment_ratio_for_tha_tka)
        ) AS v(col, val)
        WHERE NULLIF(LTRIM(RTRIM(v.val)), '') IS NOT NULL
          AND TRY_CONVERT(DECIMAL(18,6), REPLACE(LTRIM(RTRIM(v.val)), ',', '')) IS NULL
          AND LTRIM(RTRIM(v.val)) LIKE '%[A-Za-z]%'
          AND NOT EXISTS (SELECT 1 FROM stg.sentinel_map AS m WHERE m.sentinel = LTRIM(RTRIM(v.val)))
    ) AS x
);
IF @bad IS NOT NULL
BEGIN
    DECLARE @msg NVARCHAR(2048) = CONCAT('raw.penalty_*: non-numeric values not in stg.sentinel_map (R3): ', LEFT(@bad, 1900));
    THROW 50001, @msg, 1;
END;
DECLARE @badind NVARCHAR(MAX) = (
    SELECT STRING_AGG(QUOTENAME(val, ''''), '; ')
    FROM (SELECT DISTINCT UPPER(LTRIM(RTRIM(v.val))) AS val
          FROM #raw_penalty AS r
          CROSS APPLY (VALUES (r.penalty_indicator_for_ami), (r.penalty_indicator_for_copd), (r.penalty_indicator_for_hf),
                              (r.penalty_indicator_for_pneumonia), (r.penalty_indicator_for_cabg), (r.penalty_indicator_for_tha_tka)) AS v(val)
          WHERE UPPER(LTRIM(RTRIM(v.val))) NOT IN ('Y', 'N', '')) AS x);
IF @badind IS NOT NULL
BEGIN
    DECLARE @msg2 NVARCHAR(1024) = CONCAT('raw.penalty_*: penalty indicator values other than Y/N/blank: ', LEFT(@badind, 900));
    THROW 50001, @msg2, 1;
END;
GO

DROP TABLE IF EXISTS #pen;
SELECT
    r._row_num,
    r._source_file,
    r.hospital_ccn               AS facility_id_raw,
    r.payment_adjustment_factor  AS factor_raw,
    CASE WHEN LEN(t.facility_id) <= 6 THEN RIGHT(REPLICATE('0', 6) + t.facility_id, 6) END AS facility_id,
    fy.program_fy,
    TRY_CONVERT(DECIMAL(6,4), t.factor)                                   AS payment_adjustment_factor,
    m_f.reason                                                            AS factor_reason,
    TRY_CONVERT(DECIMAL(5,2), REPLACE(t.pct, '%', ''))                    AS penalty_pct_published,
    TRY_CONVERT(DECIMAL(5,4), t.dual)                                     AS dual_proportion,
    COALESCE(m_d.reason, CASE WHEN t.dual IS NULL THEN 'blank' END)       AS dual_proportion_reason,
    TRY_CONVERT(TINYINT, t.peer)                                          AS cms_peer_group,
    COALESCE(m_p.reason, CASE WHEN t.peer IS NULL THEN 'blank' END)       AS cms_peer_group_reason,
    TRY_CONVERT(DECIMAL(6,4), t.neut)                                     AS neutrality_modifier,
    COALESCE(m_n.reason, CASE WHEN t.neut IS NULL THEN 'blank' END)       AS neutrality_modifier_reason,
    CONCAT_WS('; ',
        CASE WHEN t.facility_id IS NULL THEN 'facility_id_missing' END,
        CASE WHEN LEN(t.facility_id) > 6 THEN 'facility_id_too_long' END,
        CASE WHEN LEN(t.facility_id) <= 6 AND RIGHT(REPLICATE('0', 6) + t.facility_id, 6) COLLATE Latin1_General_BIN
                  NOT LIKE '[0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z]' THEN 'facility_id_invalid_chars' END,
        CASE WHEN fy.program_fy IS NULL THEN 'program_fy_unparsed' END,
        CASE WHEN t.factor IS NULL OR m_f.reason IS NOT NULL THEN 'factor_missing' END,
        CASE WHEN t.factor IS NOT NULL AND m_f.reason IS NULL AND TRY_CONVERT(DECIMAL(6,4), t.factor) IS NULL THEN 'factor_unparseable' END,
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.factor) <> TRY_CONVERT(DECIMAL(6,4), t.factor) THEN 'precision_exceeds:payment_adjustment_factor' END,
        CASE WHEN t.pct IS NOT NULL AND (t.pct NOT LIKE '%[%]' OR TRY_CONVERT(DECIMAL(5,2), REPLACE(t.pct, '%', '')) IS NULL) THEN 'reduction_pct_unparseable' END,
        CASE WHEN TRY_CONVERT(DECIMAL(6,4), t.factor) IS NOT NULL AND TRY_CONVERT(DECIMAL(5,2), REPLACE(t.pct, '%', '')) IS NOT NULL
                  AND ABS((1 - TRY_CONVERT(DECIMAL(6,4), t.factor)) * 100 - TRY_CONVERT(DECIMAL(5,2), REPLACE(t.pct, '%', ''))) > 0.005 THEN 'reduction_pct_disagrees' END,
        CASE WHEN t.dual IS NOT NULL AND m_d.reason IS NULL AND TRY_CONVERT(DECIMAL(5,4), t.dual) IS NULL THEN 'unparseable:dual_proportion' END,
        CASE WHEN t.peer IS NOT NULL AND m_p.reason IS NULL AND (TRY_CONVERT(TINYINT, t.peer) IS NULL OR TRY_CONVERT(TINYINT, t.peer) NOT BETWEEN 1 AND 5) THEN 'peer_group_invalid' END,
        CASE WHEN t.neut IS NOT NULL AND m_n.reason IS NULL AND TRY_CONVERT(DECIMAL(6,4), t.neut) IS NULL THEN 'unparseable:neutrality_modifier' END,
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.dual) <> TRY_CONVERT(DECIMAL(5,4), t.dual) THEN 'precision_exceeds:dual_proportion' END,
        CASE WHEN TRY_CONVERT(DECIMAL(18,8), t.neut) <> TRY_CONVERT(DECIMAL(6,4), t.neut) THEN 'precision_exceeds:neutrality_modifier' END,
        c.reasons                                                 -- the six condition blocks (CROSS APPLY c below)
    ) AS reject_reason
INTO #pen
FROM #raw_penalty AS r
CROSS APPLY (SELECT                                             -- R1: trim, empty -> NULL
    UPPER(NULLIF(LTRIM(RTRIM(r.hospital_ccn)), ''))             AS facility_id,
    NULLIF(LTRIM(RTRIM(r.payment_adjustment_factor)), '')       AS factor,
    NULLIF(LTRIM(RTRIM(r.payment_reduction_percentage)), '')    AS pct,
    NULLIF(LTRIM(RTRIM(r.dual_proportion)), '')                 AS dual,
    NULLIF(LTRIM(RTRIM(r.peer_group_assignment)), '')           AS peer,
    NULLIF(LTRIM(RTRIM(r.neutrality_modifier)), '')             AS neut
) AS t
CROSS APPLY (SELECT                                             -- the six condition blocks (R5): every numeric cell parses at the typed
    STRING_AGG(rr.reason, '; ') WITHIN GROUP (ORDER BY six.ord, rr.ord) AS reasons   -- precision or is a sentinel, else the row is a reject
    FROM (VALUES
        (1, 'ami',       r.number_of_eligible_discharges_for_ami,       r.err_for_ami,       r.peer_group_median_err_for_ami,       r.drg_payment_ratio_for_ami),
        (2, 'copd',      r.number_of_eligible_discharges_for_copd,      r.err_for_copd,      r.peer_group_median_err_for_copd,      r.drg_payment_ratio_for_copd),
        (3, 'hf',        r.number_of_eligible_discharges_for_hf,        r.err_for_hf,        r.peer_group_median_err_for_hf,        r.drg_payment_ratio_for_hf),
        (4, 'pneumonia', r.number_of_eligible_discharges_for_pneumonia, r.err_for_pneumonia, r.peer_group_median_err_for_pneumonia, r.drg_payment_ratio_for_pneumonia),
        (5, 'cabg',      r.number_of_eligible_discharges_for_cabg,      r.err_for_cabg,      r.peer_group_median_err_for_cabg,      r.drg_payment_ratio_for_cabg),
        (6, 'tha_tka',   r.number_of_eligible_discharges_for_tha_tka,   r.err_for_tha_tka,   r.peer_group_median_err_for_tha_tka,   r.drg_payment_ratio_for_tha_tka)
    ) AS six(ord, cond, d, e, med, drg)
    CROSS APPLY (SELECT NULLIF(LTRIM(RTRIM(six.d)), '') AS d, NULLIF(LTRIM(RTRIM(six.e)), '') AS e,
                        NULLIF(LTRIM(RTRIM(six.med)), '') AS med, NULLIF(LTRIM(RTRIM(six.drg)), '') AS drg) AS v
    CROSS APPLY (SELECT                                         -- 1 where the cell is a known sentinel
        CASE WHEN EXISTS (SELECT 1 FROM stg.sentinel_map AS m WHERE m.sentinel = v.d)   THEN 1 ELSE 0 END AS d_s,
        CASE WHEN EXISTS (SELECT 1 FROM stg.sentinel_map AS m WHERE m.sentinel = v.e)   THEN 1 ELSE 0 END AS e_s,
        CASE WHEN EXISTS (SELECT 1 FROM stg.sentinel_map AS m WHERE m.sentinel = v.med) THEN 1 ELSE 0 END AS med_s,
        CASE WHEN EXISTS (SELECT 1 FROM stg.sentinel_map AS m WHERE m.sentinel = v.drg) THEN 1 ELSE 0 END AS drg_s) AS s
    CROSS APPLY (VALUES                                         -- a count is an integer after removing thousands separators (D49); a ratio a DECIMAL(6,4)
        (1, CASE WHEN v.d   IS NOT NULL AND s.d_s   = 0 AND TRY_CONVERT(INT, REPLACE(v.d, ',', '')) IS NULL THEN 'unparseable:number_of_eligible_discharges_for_' + six.cond END),
        (2, CASE WHEN v.e   IS NOT NULL AND s.e_s   = 0 AND TRY_CONVERT(DECIMAL(6,4), v.e)   IS NULL THEN 'unparseable:err_for_' + six.cond END),
        (3, CASE WHEN TRY_CONVERT(DECIMAL(18,8), v.e)   <> TRY_CONVERT(DECIMAL(6,4), v.e)   THEN 'precision_exceeds:err_for_' + six.cond END),
        (4, CASE WHEN v.med IS NOT NULL AND s.med_s = 0 AND TRY_CONVERT(DECIMAL(6,4), v.med) IS NULL THEN 'unparseable:peer_group_median_err_for_' + six.cond END),
        (5, CASE WHEN TRY_CONVERT(DECIMAL(18,8), v.med) <> TRY_CONVERT(DECIMAL(6,4), v.med) THEN 'precision_exceeds:peer_group_median_err_for_' + six.cond END),
        (6, CASE WHEN v.drg IS NOT NULL AND s.drg_s = 0 AND TRY_CONVERT(DECIMAL(6,4), v.drg) IS NULL THEN 'unparseable:drg_payment_ratio_for_' + six.cond END),
        (7, CASE WHEN TRY_CONVERT(DECIMAL(18,8), v.drg) <> TRY_CONVERT(DECIMAL(6,4), v.drg) THEN 'precision_exceeds:drg_payment_ratio_for_' + six.cond END)
    ) AS rr(ord, reason)
    WHERE rr.reason IS NOT NULL
) AS c
CROSS APPLY (SELECT                                             -- §6.3: program fiscal year from the member file name ('FY2027_...' or 'FR FY 2026.txt';
    CASE WHEN PATINDEX('%FY[0-9][0-9][0-9][0-9]%', UPPER(r._source_file)) > 0                                    -- a fixture is 'penalty_fy2027.csv')
         THEN TRY_CONVERT(SMALLINT, SUBSTRING(r._source_file, PATINDEX('%FY[0-9][0-9][0-9][0-9]%', UPPER(r._source_file)) + 2, 4))
         WHEN PATINDEX('%FY[ _-][0-9][0-9][0-9][0-9]%', UPPER(r._source_file)) > 0
         THEN TRY_CONVERT(SMALLINT, SUBSTRING(r._source_file, PATINDEX('%FY[ _-][0-9][0-9][0-9][0-9]%', UPPER(r._source_file)) + 3, 4))
    END AS program_fy
) AS fy
LEFT JOIN stg.sentinel_map AS m_f ON m_f.sentinel = t.factor
LEFT JOIN stg.sentinel_map AS m_d ON m_d.sentinel = t.dual
LEFT JOIN stg.sentinel_map AS m_p ON m_p.sentinel = t.peer
LEFT JOIN stg.sentinel_map AS m_n ON m_n.sentinel = t.neut;

-- R9: a duplicate natural key is a readable failure, not a DISTINCT.
IF EXISTS (SELECT 1 FROM #pen WHERE reject_reason = '' GROUP BY facility_id, program_fy HAVING COUNT(*) > 1)
BEGIN
    DECLARE @dups NVARCHAR(400) = (SELECT STRING_AGG(CONCAT(facility_id, '/', program_fy), ', ') FROM (
        SELECT TOP 10 facility_id, program_fy FROM #pen WHERE reject_reason = '' GROUP BY facility_id, program_fy HAVING COUNT(*) > 1) AS d);
    DECLARE @m2 NVARCHAR(600) = CONCAT('stg.penalty: duplicate natural key (R9): ', @dups);
    THROW 50004, @m2, 1;
END;

INSERT INTO stg.reject_penalty (program_fy, _row_num, _source_file, facility_id_raw, factor_raw, reject_reason)
SELECT program_fy, _row_num, _source_file, facility_id_raw, factor_raw, reject_reason
FROM #pen
WHERE reject_reason <> '';

INSERT INTO stg.penalty (facility_id, program_fy, payment_adjustment_factor, factor_reason, penalty_pct_published,
                         dual_proportion, dual_proportion_reason, cms_peer_group, cms_peer_group_reason,
                         neutrality_modifier, neutrality_modifier_reason, _row_num)
SELECT facility_id, program_fy, payment_adjustment_factor, factor_reason, penalty_pct_published,
       dual_proportion, dual_proportion_reason, cms_peer_group, cms_peer_group_reason,
       neutrality_modifier, neutrality_modifier_reason, _row_num
FROM #pen
WHERE reject_reason = '';

-- Unpivot the six condition blocks of every accepted row (CROSS APPLY VALUES, one row per condition).
INSERT INTO stg.penalty_measure (facility_id, program_fy, condition_code, eligible_discharges, eligible_discharges_reason,
                                 err, err_reason, peer_group_median_err, peer_group_median_err_reason, penalty_indicator,
                                 drg_payment_ratio, drg_payment_ratio_reason, _row_num)
SELECT
    p.facility_id, p.program_fy, v.condition_code,
    TRY_CONVERT(INT, REPLACE(v.d, ',', ''))                                               AS eligible_discharges,
    COALESCE(m_d.reason, CASE WHEN v.d IS NULL THEN 'blank' END)                          AS eligible_discharges_reason,
    TRY_CONVERT(DECIMAL(6,4), v.e)                                                        AS err,
    COALESCE(m_e.reason, CASE WHEN v.e IS NULL THEN 'blank' END)                          AS err_reason,
    TRY_CONVERT(DECIMAL(6,4), v.med)                                                      AS peer_group_median_err,
    COALESCE(m_m.reason, CASE WHEN v.med IS NULL THEN 'blank' END)                        AS peer_group_median_err_reason,
    CASE UPPER(v.ind) WHEN 'Y' THEN 1 WHEN 'N' THEN 0 END                                 AS penalty_indicator,
    TRY_CONVERT(DECIMAL(6,4), v.drg)                                                      AS drg_payment_ratio,
    -- '.' means no eligible discharges, except where discharges exist: CMS then says the ratio is simply missing
    CASE WHEN m_g.reason = 'no_eligible_discharges' AND TRY_CONVERT(INT, REPLACE(v.d, ',', '')) IS NOT NULL THEN 'not_available'
         ELSE COALESCE(m_g.reason, CASE WHEN v.drg IS NULL THEN 'blank' END) END         AS drg_payment_ratio_reason,
    p._row_num
FROM #pen AS p
JOIN #raw_penalty AS r ON r._row_num = p._row_num AND r._source_file = p._source_file
CROSS APPLY (VALUES
    ('AMI',     r.number_of_eligible_discharges_for_ami,       r.err_for_ami,       r.peer_group_median_err_for_ami,       r.penalty_indicator_for_ami,       r.drg_payment_ratio_for_ami),
    ('COPD',    r.number_of_eligible_discharges_for_copd,      r.err_for_copd,      r.peer_group_median_err_for_copd,      r.penalty_indicator_for_copd,      r.drg_payment_ratio_for_copd),
    ('HF',      r.number_of_eligible_discharges_for_hf,        r.err_for_hf,        r.peer_group_median_err_for_hf,        r.penalty_indicator_for_hf,        r.drg_payment_ratio_for_hf),
    ('PN',      r.number_of_eligible_discharges_for_pneumonia, r.err_for_pneumonia, r.peer_group_median_err_for_pneumonia, r.penalty_indicator_for_pneumonia, r.drg_payment_ratio_for_pneumonia),
    ('CABG',    r.number_of_eligible_discharges_for_cabg,      r.err_for_cabg,      r.peer_group_median_err_for_cabg,      r.penalty_indicator_for_cabg,      r.drg_payment_ratio_for_cabg),
    ('HIPKNEE', r.number_of_eligible_discharges_for_tha_tka,   r.err_for_tha_tka,   r.peer_group_median_err_for_tha_tka,   r.penalty_indicator_for_tha_tka,   r.drg_payment_ratio_for_tha_tka)
) AS raw6(condition_code, d, e, med, ind, drg)
CROSS APPLY (SELECT raw6.condition_code,
                    NULLIF(LTRIM(RTRIM(raw6.d)), '') AS d, NULLIF(LTRIM(RTRIM(raw6.e)), '') AS e, NULLIF(LTRIM(RTRIM(raw6.med)), '') AS med,
                    NULLIF(LTRIM(RTRIM(raw6.ind)), '') AS ind, NULLIF(LTRIM(RTRIM(raw6.drg)), '') AS drg) AS v
LEFT JOIN stg.sentinel_map AS m_d ON m_d.sentinel = v.d
LEFT JOIN stg.sentinel_map AS m_e ON m_e.sentinel = v.e
LEFT JOIN stg.sentinel_map AS m_m ON m_m.sentinel = v.med
LEFT JOIN stg.sentinel_map AS m_g ON m_g.sentinel = v.drg
WHERE p.reject_reason = '';

DROP TABLE IF EXISTS #pen;
DROP TABLE IF EXISTS #raw_penalty;
GO

-- Assertions: six condition rows per accepted hospital row; every program FY in the raw tables is staged.
DECLARE @n INT = (SELECT COUNT(*) FROM stg.penalty), @m INT = (SELECT COUNT(*) FROM stg.penalty_measure);
IF @m <> 6 * @n
BEGIN
    DECLARE @msg NVARCHAR(200) = CONCAT('stg.penalty_measure holds ', @m, ' rows, expected 6 x ', @n);
    THROW 50002, @msg, 1;
END;
IF (SELECT COUNT(DISTINCT program_fy) FROM stg.penalty) < 1
    THROW 50002, 'stg.penalty holds no program fiscal year', 1;
