-- dw.dim_footnote: one row per footnote code (BUILD_SPEC §7). Facts keep the raw code string (R7) and Q10
-- splits it with STRING_SPLIT to join here.
INSERT INTO dw.dim_footnote (footnote_code, footnote_text)
SELECT footnote_code, footnote_text FROM stg.footnotes ORDER BY footnote_code;

DECLARE @stg INT = (SELECT COUNT(*) FROM stg.footnotes), @dim INT = (SELECT COUNT(*) FROM dw.dim_footnote);
IF @stg <> @dim
BEGIN
    DECLARE @m NVARCHAR(200) = CONCAT('dw.dim_footnote has ', @dim, ' rows but stg.footnotes has ', @stg);
    THROW 50015, @m, 1;
END;
