-- stg.hgi: one row per hospital (natural key facility_id), typed and cleaned per BUILD_SPEC §6.2.
-- Stages the columns the model uses (§7 dim_hospital) plus the READM measure-group counts; the other
-- measure-group counts stay in raw. Rows that break a rule go to stg.reject_hgi with every reason
-- (R12); nothing is silently dropped or deduplicated (R9: the primary key makes a duplicate fail).
DROP TABLE IF EXISTS stg.hgi;
DROP TABLE IF EXISTS stg.reject_hgi;

CREATE TABLE stg.hgi (
    facility_id                       CHAR(6)       NOT NULL CONSTRAINT pk_stg_hgi PRIMARY KEY,
    facility_name                     NVARCHAR(150) NOT NULL,
    address                           NVARCHAR(150) NULL,
    city                              NVARCHAR(60)  NULL,
    state                             CHAR(2)       NOT NULL,
    zip_code                          CHAR(5)       NULL,
    county                            NVARCHAR(60)  NULL,
    telephone                         NVARCHAR(20)  NULL,
    hospital_type                     NVARCHAR(60)  NOT NULL,
    ownership                         NVARCHAR(80)  NULL,
    has_emergency_services            BIT           NULL,
    birthing_friendly                 BIT           NOT NULL,   -- 'Y' -> 1, blank -> 0 (R10 style)
    overall_rating                    TINYINT       NULL,
    overall_rating_reason             NVARCHAR(40)  NULL,
    overall_rating_footnote           NVARCHAR(40)  NULL,       -- raw code string, may hold several codes (R7)
    readm_group_measure_count         INT           NULL,
    readm_group_measure_count_reason  NVARCHAR(40)  NULL,
    readm_measures_count              INT           NULL,
    readm_measures_count_reason       NVARCHAR(40)  NULL,
    readm_measures_better             INT           NULL,
    readm_measures_better_reason      NVARCHAR(40)  NULL,
    readm_measures_no_different       INT           NULL,
    readm_measures_no_different_reason NVARCHAR(40) NULL,
    readm_measures_worse              INT           NULL,
    readm_measures_worse_reason       NVARCHAR(40)  NULL,
    readm_group_footnote              NVARCHAR(40)  NULL,
    is_critical_access                BIT           NOT NULL,   -- §6.3: hospital_type LIKE 'Critical Access%'
    ccn_type_agrees                   BIT           NOT NULL,   -- §6.3 warn-level: CCN chars 3-4 = '13' <=> critical access
    _row_num                          INT           NOT NULL
);

CREATE TABLE stg.reject_hgi (
    _row_num          INT            NOT NULL CONSTRAINT pk_stg_reject_hgi PRIMARY KEY,
    facility_id_raw   NVARCHAR(1000) NULL,
    facility_name_raw NVARCHAR(1000) NULL,
    state_raw         NVARCHAR(1000) NULL,
    reject_reason     NVARCHAR(1000) NOT NULL
);
GO

-- R3 guard: a non-numeric value with letters that is not a known sentinel fails the whole transform.
DECLARE @bad NVARCHAR(MAX) = (
    SELECT STRING_AGG(CONCAT(col, '=', QUOTENAME(val, '''')), '; ')
    FROM (
        SELECT DISTINCT v.col, LTRIM(RTRIM(v.val)) AS val
        FROM raw.hgi AS r
        CROSS APPLY (VALUES
            ('hospital_overall_rating',              r.hospital_overall_rating),
            ('mort_group_measure_count',             r.mort_group_measure_count),
            ('count_of_facility_mort_measures',      r.count_of_facility_mort_measures),
            ('count_of_mort_measures_better',        r.count_of_mort_measures_better),
            ('count_of_mort_measures_no_different',  r.count_of_mort_measures_no_different),
            ('count_of_mort_measures_worse',         r.count_of_mort_measures_worse),
            ('safety_group_measure_count',           r.safety_group_measure_count),
            ('count_of_facility_safety_measures',    r.count_of_facility_safety_measures),
            ('count_of_safety_measures_better',      r.count_of_safety_measures_better),
            ('count_of_safety_measures_no_different', r.count_of_safety_measures_no_different),
            ('count_of_safety_measures_worse',       r.count_of_safety_measures_worse),
            ('readm_group_measure_count',            r.readm_group_measure_count),
            ('count_of_facility_readm_measures',     r.count_of_facility_readm_measures),
            ('count_of_readm_measures_better',       r.count_of_readm_measures_better),
            ('count_of_readm_measures_no_different', r.count_of_readm_measures_no_different),
            ('count_of_readm_measures_worse',        r.count_of_readm_measures_worse),
            ('pt_exp_group_measure_count',           r.pt_exp_group_measure_count),
            ('count_of_facility_pt_exp_measures',    r.count_of_facility_pt_exp_measures),
            ('te_group_measure_count',               r.te_group_measure_count),
            ('count_of_facility_te_measures',        r.count_of_facility_te_measures)
        ) AS v(col, val)
        WHERE NULLIF(LTRIM(RTRIM(v.val)), '') IS NOT NULL
          AND TRY_CONVERT(INT, LTRIM(RTRIM(v.val))) IS NULL
          AND LTRIM(RTRIM(v.val)) LIKE '%[A-Za-z]%'
          AND NOT EXISTS (SELECT 1 FROM stg.sentinel_map AS m WHERE m.sentinel = LTRIM(RTRIM(v.val)) AND m.applies_to = 'all')
    ) AS x
);
IF @bad IS NOT NULL
BEGIN
    DECLARE @msg NVARCHAR(2048) = CONCAT('raw.hgi: non-numeric values not in stg.sentinel_map (R3): ', LEFT(@bad, 1900));
    THROW 50001, @msg, 1;
END;
GO

-- Parse once into a temp table, then split into stg.hgi and stg.reject_hgi.
DROP TABLE IF EXISTS #hgi;
SELECT
    r._row_num,
    r.facility_id    AS facility_id_raw,
    r.facility_name  AS facility_name_raw,
    r.state          AS state_raw,
    CASE WHEN LEN(t.facility_id) <= 6 THEN RIGHT(REPLICATE('0', 6) + t.facility_id, 6) END AS facility_id,
    t.facility_name,
    t.address,
    t.city_town                                              AS city,
    t.state,
    CASE WHEN LEN(t.zip5) <= 5 THEN RIGHT(REPLICATE('0', 5) + t.zip5, 5) END AS zip_code,
    t.county_parish                                          AS county,
    t.telephone_number                                       AS telephone,
    t.hospital_type,
    t.hospital_ownership                                     AS ownership,
    CASE t.emergency_services WHEN 'Yes' THEN 1 WHEN 'No' THEN 0 END AS has_emergency_services,
    CASE WHEN t.birthing IS NULL THEN 0 WHEN t.birthing = 'Y' THEN 1 END AS birthing_friendly,
    TRY_CONVERT(TINYINT, t.hospital_overall_rating)          AS overall_rating,
    m_rating.reason                                          AS overall_rating_reason,
    t.hospital_overall_rating_footnote                       AS overall_rating_footnote,
    TRY_CONVERT(INT, t.readm_group_measure_count)            AS readm_group_measure_count,
    m_rgmc.reason                                            AS readm_group_measure_count_reason,
    TRY_CONVERT(INT, t.count_of_facility_readm_measures)     AS readm_measures_count,
    m_rmc.reason                                             AS readm_measures_count_reason,
    TRY_CONVERT(INT, t.count_of_readm_measures_better)       AS readm_measures_better,
    m_rmb.reason                                             AS readm_measures_better_reason,
    TRY_CONVERT(INT, t.count_of_readm_measures_no_different) AS readm_measures_no_different,
    m_rmn.reason                                             AS readm_measures_no_different_reason,
    TRY_CONVERT(INT, t.count_of_readm_measures_worse)        AS readm_measures_worse,
    m_rmw.reason                                             AS readm_measures_worse_reason,
    t.readm_group_footnote,
    CASE WHEN t.hospital_type LIKE 'Critical Access%' THEN 1 ELSE 0 END AS is_critical_access,
    CASE WHEN (SUBSTRING(ISNULL(RIGHT(REPLICATE('0', 6) + t.facility_id, 6), ''), 3, 2) = '13'
               AND t.hospital_type LIKE 'Critical Access%')
           OR (SUBSTRING(ISNULL(RIGHT(REPLICATE('0', 6) + t.facility_id, 6), ''), 3, 2) <> '13'
               AND ISNULL(t.hospital_type, '') NOT LIKE 'Critical Access%')
         THEN 1 ELSE 0 END                                   AS ccn_type_agrees,
    CONCAT_WS('; ',
        CASE WHEN t.facility_id IS NULL THEN 'facility_id_missing' END,
        CASE WHEN LEN(t.facility_id) > 6 THEN 'facility_id_too_long' END,
        CASE WHEN LEN(t.facility_id) <= 6 AND RIGHT(REPLICATE('0', 6) + t.facility_id, 6) COLLATE Latin1_General_BIN
                  NOT LIKE '[0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z][0-9A-Z]' THEN 'facility_id_invalid_chars' END,
        CASE WHEN t.facility_name IS NULL THEN 'facility_name_missing' END,
        CASE WHEN t.state IS NULL OR LEN(t.state) <> 2 THEN 'state_invalid' END,
        CASE WHEN t.zip5 IS NOT NULL AND (LEN(t.zip5) > 5 OR RIGHT(REPLICATE('0', 5) + t.zip5, 5) NOT LIKE '[0-9][0-9][0-9][0-9][0-9]') THEN 'zip_invalid' END,
        CASE WHEN TRY_CONVERT(TINYINT, t.hospital_overall_rating) NOT BETWEEN 1 AND 5 THEN 'rating_out_of_range' END,
        CASE WHEN t.hospital_type IS NULL THEN 'hospital_type_missing' END,
        CASE WHEN t.emergency_services IS NOT NULL AND t.emergency_services NOT IN ('Yes', 'No') THEN 'emergency_services_unrecognised' END,
        CASE WHEN t.birthing IS NOT NULL AND t.birthing <> 'Y' THEN 'birthing_flag_unrecognised' END,
        CASE WHEN t.hospital_overall_rating IS NOT NULL AND TRY_CONVERT(TINYINT, t.hospital_overall_rating) IS NULL AND m_rating.reason IS NULL THEN 'unparseable:hospital_overall_rating' END,
        CASE WHEN t.readm_group_measure_count IS NOT NULL AND TRY_CONVERT(INT, t.readm_group_measure_count) IS NULL AND m_rgmc.reason IS NULL THEN 'unparseable:readm_group_measure_count' END,
        CASE WHEN t.count_of_facility_readm_measures IS NOT NULL AND TRY_CONVERT(INT, t.count_of_facility_readm_measures) IS NULL AND m_rmc.reason IS NULL THEN 'unparseable:count_of_facility_readm_measures' END,
        CASE WHEN t.count_of_readm_measures_better IS NOT NULL AND TRY_CONVERT(INT, t.count_of_readm_measures_better) IS NULL AND m_rmb.reason IS NULL THEN 'unparseable:count_of_readm_measures_better' END,
        CASE WHEN t.count_of_readm_measures_no_different IS NOT NULL AND TRY_CONVERT(INT, t.count_of_readm_measures_no_different) IS NULL AND m_rmn.reason IS NULL THEN 'unparseable:count_of_readm_measures_no_different' END,
        CASE WHEN t.count_of_readm_measures_worse IS NOT NULL AND TRY_CONVERT(INT, t.count_of_readm_measures_worse) IS NULL AND m_rmw.reason IS NULL THEN 'unparseable:count_of_readm_measures_worse' END
    ) AS reject_reason
INTO #hgi
FROM raw.hgi AS r
CROSS APPLY (SELECT                                             -- R1: trim, empty -> NULL
    UPPER(NULLIF(LTRIM(RTRIM(r.facility_id)), ''))                                 AS facility_id,
    NULLIF(LTRIM(RTRIM(r.facility_name)), '')                                      AS facility_name,
    NULLIF(LTRIM(RTRIM(r.address)), '')                                            AS address,
    NULLIF(LTRIM(RTRIM(r.city_town)), '')                                          AS city_town,
    NULLIF(LTRIM(RTRIM(r.state)), '')                                              AS state,
    -- R8: a ZIP+4 keeps its first five digits; anything else is padded to five and must be all digits
    CASE WHEN LTRIM(RTRIM(r.zip_code)) LIKE '[0-9][0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9]'
         THEN LEFT(LTRIM(RTRIM(r.zip_code)), 5) ELSE NULLIF(LTRIM(RTRIM(r.zip_code)), '') END AS zip5,
    NULLIF(LTRIM(RTRIM(r.county_parish)), '')                                      AS county_parish,
    NULLIF(LTRIM(RTRIM(r.telephone_number)), '')                                   AS telephone_number,
    NULLIF(LTRIM(RTRIM(r.hospital_type)), '')                                      AS hospital_type,
    NULLIF(LTRIM(RTRIM(r.hospital_ownership)), '')                                 AS hospital_ownership,
    NULLIF(LTRIM(RTRIM(r.emergency_services)), '')                                 AS emergency_services,
    NULLIF(LTRIM(RTRIM(r.meets_criteria_for_birthing_friendly_designation)), '')   AS birthing,
    NULLIF(LTRIM(RTRIM(r.hospital_overall_rating)), '')                            AS hospital_overall_rating,
    NULLIF(LTRIM(RTRIM(r.hospital_overall_rating_footnote)), '')                   AS hospital_overall_rating_footnote,
    NULLIF(LTRIM(RTRIM(r.readm_group_measure_count)), '')                          AS readm_group_measure_count,
    NULLIF(LTRIM(RTRIM(r.count_of_facility_readm_measures)), '')                   AS count_of_facility_readm_measures,
    NULLIF(LTRIM(RTRIM(r.count_of_readm_measures_better)), '')                     AS count_of_readm_measures_better,
    NULLIF(LTRIM(RTRIM(r.count_of_readm_measures_no_different)), '')               AS count_of_readm_measures_no_different,
    NULLIF(LTRIM(RTRIM(r.count_of_readm_measures_worse)), '')                      AS count_of_readm_measures_worse,
    NULLIF(LTRIM(RTRIM(r.readm_group_footnote)), '')                               AS readm_group_footnote
) AS t
LEFT JOIN stg.sentinel_map AS m_rating ON m_rating.sentinel = t.hospital_overall_rating AND m_rating.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_rgmc   ON m_rgmc.sentinel   = t.readm_group_measure_count AND m_rgmc.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_rmc    ON m_rmc.sentinel    = t.count_of_facility_readm_measures AND m_rmc.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_rmb    ON m_rmb.sentinel    = t.count_of_readm_measures_better AND m_rmb.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_rmn    ON m_rmn.sentinel    = t.count_of_readm_measures_no_different AND m_rmn.applies_to = 'all'
LEFT JOIN stg.sentinel_map AS m_rmw    ON m_rmw.sentinel    = t.count_of_readm_measures_worse AND m_rmw.applies_to = 'all';

-- R9: a duplicate natural key is a readable failure, not a DISTINCT.
IF EXISTS (SELECT 1 FROM #hgi WHERE reject_reason = '' GROUP BY facility_id HAVING COUNT(*) > 1)
BEGIN
    DECLARE @dups NVARCHAR(400) = (SELECT STRING_AGG(facility_id, ', ') FROM (
        SELECT TOP 10 facility_id FROM #hgi WHERE reject_reason = '' GROUP BY facility_id HAVING COUNT(*) > 1) AS d);
    DECLARE @m2 NVARCHAR(600) = CONCAT('stg.hgi: duplicate facility_id (R9): ', @dups);
    THROW 50004, @m2, 1;
END;

INSERT INTO stg.reject_hgi (_row_num, facility_id_raw, facility_name_raw, state_raw, reject_reason)
SELECT _row_num, facility_id_raw, facility_name_raw, state_raw, reject_reason
FROM #hgi
WHERE reject_reason <> '';

INSERT INTO stg.hgi (
    facility_id, facility_name, address, city, state, zip_code, county, telephone, hospital_type, ownership,
    has_emergency_services, birthing_friendly, overall_rating, overall_rating_reason, overall_rating_footnote,
    readm_group_measure_count, readm_group_measure_count_reason, readm_measures_count, readm_measures_count_reason,
    readm_measures_better, readm_measures_better_reason, readm_measures_no_different, readm_measures_no_different_reason,
    readm_measures_worse, readm_measures_worse_reason, readm_group_footnote, is_critical_access, ccn_type_agrees, _row_num)
SELECT
    facility_id, facility_name, address, city, state, zip_code, county, telephone, hospital_type, ownership,
    has_emergency_services, birthing_friendly, overall_rating, overall_rating_reason, overall_rating_footnote,
    readm_group_measure_count, readm_group_measure_count_reason, readm_measures_count, readm_measures_count_reason,
    readm_measures_better, readm_measures_better_reason, readm_measures_no_different, readm_measures_no_different_reason,
    readm_measures_worse, readm_measures_worse_reason, readm_group_footnote, is_critical_access, ccn_type_agrees, _row_num
FROM #hgi
WHERE reject_reason = '';

DROP TABLE IF EXISTS #hgi;
