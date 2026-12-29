-- stg.footnotes: one row per footnote code from the CMS Footnote Crosswalk (BUILD_SPEC §5). Codes are short
-- strings ('1', '29', '*', 'a'), never numbers. Rejects: missing code or text, over-long code (R12).
DROP TABLE IF EXISTS stg.footnotes;
DROP TABLE IF EXISTS stg.reject_footnotes;

CREATE TABLE stg.footnotes (
    footnote_code NVARCHAR(5)   NOT NULL CONSTRAINT pk_stg_footnotes PRIMARY KEY,
    footnote_text NVARCHAR(400) NOT NULL,
    _row_num      INT           NOT NULL
);

CREATE TABLE stg.reject_footnotes (
    _row_num          INT            NOT NULL CONSTRAINT pk_stg_reject_footnotes PRIMARY KEY,
    footnote_raw      NVARCHAR(1000) NULL,
    footnote_text_raw NVARCHAR(1000) NULL,
    reject_reason     NVARCHAR(1000) NOT NULL
);
GO

DROP TABLE IF EXISTS #footnotes;
SELECT
    r._row_num,
    r.footnote      AS footnote_raw,
    r.footnote_text AS footnote_text_raw,
    t.footnote_code,
    t.footnote_text,
    CONCAT_WS('; ',
        CASE WHEN t.footnote_code IS NULL THEN 'footnote_missing' END,
        CASE WHEN LEN(t.footnote_code) > 5 THEN 'footnote_too_long' END,
        CASE WHEN t.footnote_text IS NULL THEN 'footnote_text_missing' END,
        CASE WHEN LEN(t.footnote_text) > 400 THEN 'footnote_text_too_long' END
    ) AS reject_reason
INTO #footnotes
FROM raw.footnotes AS r
CROSS APPLY (SELECT NULLIF(LTRIM(RTRIM(r.footnote)), '') AS footnote_code, NULLIF(LTRIM(RTRIM(r.footnote_text)), '') AS footnote_text) AS t;

IF EXISTS (SELECT 1 FROM #footnotes WHERE reject_reason = '' GROUP BY footnote_code HAVING COUNT(*) > 1)
BEGIN
    DECLARE @dups NVARCHAR(400) = (SELECT STRING_AGG(footnote_code, ', ') FROM (
        SELECT TOP 10 footnote_code FROM #footnotes WHERE reject_reason = '' GROUP BY footnote_code HAVING COUNT(*) > 1) AS d);
    DECLARE @m2 NVARCHAR(600) = CONCAT('stg.footnotes: duplicate footnote code (R9): ', @dups);
    THROW 50004, @m2, 1;
END;

INSERT INTO stg.reject_footnotes (_row_num, footnote_raw, footnote_text_raw, reject_reason)
SELECT _row_num, footnote_raw, footnote_text_raw, reject_reason FROM #footnotes WHERE reject_reason <> '';

INSERT INTO stg.footnotes (footnote_code, footnote_text, _row_num)
SELECT footnote_code, footnote_text, _row_num FROM #footnotes WHERE reject_reason = '';

DECLARE @raw INT = (SELECT COUNT(*) FROM raw.footnotes), @stg INT = (SELECT COUNT(*) FROM stg.footnotes), @rej INT = (SELECT COUNT(*) FROM stg.reject_footnotes);
IF @raw <> @stg + @rej
BEGIN
    DECLARE @m NVARCHAR(200) = CONCAT('raw.footnotes ', @raw, ' <> stg ', @stg, ' + rejects ', @rej);
    THROW 50005, @m, 1;
END;
