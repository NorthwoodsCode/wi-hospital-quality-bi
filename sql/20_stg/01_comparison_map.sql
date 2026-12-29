-- stg.comparison_map: the 'Compared to National' labels CMS publishes, normalised to five categories
-- (BUILD_SPEC R11). Built from the profiled distinct values (docs/DATA_PROFILE.md, unplanned); labels are
-- matched case-insensitively after trimming. A non-empty label that is not here fails the transform, like an
-- unknown sentinel (R3), so a new wording has to be added on purpose. The original label is kept on the fact.
DROP TABLE IF EXISTS stg.comparison_map;
CREATE TABLE stg.comparison_map (
    label_key NVARCHAR(60) NOT NULL CONSTRAINT pk_stg_comparison_map PRIMARY KEY,   -- lower-cased, trimmed label
    category  NVARCHAR(20) NOT NULL                                                  -- better | no_different | worse | too_few | not_available
);
INSERT INTO stg.comparison_map (label_key, category) VALUES
    (N'better than the national rate',       N'better'),
    (N'better than expected',                N'better'),
    (N'no different than the national rate', N'no_different'),
    (N'no different than expected',          N'no_different'),
    (N'worse than the national rate',        N'worse'),
    (N'worse than expected',                 N'worse'),
    (N'number of cases too small',           N'too_few'),
    (N'not available',                       N'not_available');
