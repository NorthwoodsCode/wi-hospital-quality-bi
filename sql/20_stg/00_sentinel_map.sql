-- stg.sentinel_map: the strings CMS publishes in place of a number (BUILD_SPEC R3).
-- A numeric column may hold a number, an empty string, or one of these. Any other text with letters
-- fails the transform (see the guard batch in each stg file), so a new suppression code has to be
-- added here on purpose. The reason codes are what the *_reason columns carry downstream.
-- applies_to scopes a sentinel: 'all' is read by every staging file, 'penalty' only by the payment
-- adjustment files (50_stg_penalty.sql), so a '.' in a Provider Data Catalog file stays an unparseable reject.
DROP TABLE IF EXISTS stg.sentinel_map;
CREATE TABLE stg.sentinel_map (
    sentinel   NVARCHAR(50) NOT NULL CONSTRAINT pk_stg_sentinel_map PRIMARY KEY,
    reason     NVARCHAR(40) NOT NULL,
    applies_to NVARCHAR(20) NOT NULL CONSTRAINT ck_stg_sentinel_map_scope CHECK (applies_to IN (N'all', N'penalty'))
);
GO
-- a separate batch: the INSERT is compiled after the new table shape exists
INSERT INTO stg.sentinel_map (sentinel, reason, applies_to) VALUES
    (N'N/A',               N'not_available',     N'all'),
    (N'Not Available',     N'not_available',     N'all'),
    (N'Too Few to Report', N'too_few_to_report', N'all'),
    (N'Not Applicable',    N'not_applicable',    N'all'),
    -- IPPS supplemental files (Phase 6): CMS writes '.' where a hospital has no eligible discharges for a
    -- measure (variable description tab); the FY 2026 file leaves some cells blank instead (D46).
    (N'.',                 N'no_eligible_discharges', N'penalty'),
    (N'',                  N'blank',                  N'penalty');
