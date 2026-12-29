-- stg.sentinel_map: the strings CMS publishes in place of a number (BUILD_SPEC R3).
-- A numeric column may hold a number, an empty string, or one of these. Any other text with letters
-- fails the transform (see the guard batch in each stg file), so a new suppression code has to be
-- added here on purpose. The reason codes are what the *_reason columns carry downstream.
DROP TABLE IF EXISTS stg.sentinel_map;
CREATE TABLE stg.sentinel_map (
    sentinel NVARCHAR(50) NOT NULL CONSTRAINT pk_stg_sentinel_map PRIMARY KEY,
    reason   NVARCHAR(40) NOT NULL
);
INSERT INTO stg.sentinel_map (sentinel, reason) VALUES
    (N'N/A',               N'not_available'),
    (N'Not Available',     N'not_available'),
    (N'Too Few to Report', N'too_few_to_report'),
    (N'Not Applicable',    N'not_applicable'),
    -- IPPS supplemental files (Phase 6): CMS writes '.' where a hospital has no eligible discharges for a
    -- measure (variable description tab); the FY 2026 file leaves some cells blank instead (D46).
    (N'.',                 N'no_eligible_discharges'),
    (N'',                  N'blank');
