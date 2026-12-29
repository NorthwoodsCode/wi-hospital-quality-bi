-- Layer schemas (BUILD_SPEC §6.1). Rerunnable.
--   raw  : exact CSV content, national, all NVARCHAR, plus load metadata
--   stg  : typed and cleaned, one object per source, plus reject tables
--   dw   : star schema
--   mart : flat semantic views for BI, scoped to settings.states
IF SCHEMA_ID('raw')  IS NULL EXEC('CREATE SCHEMA raw');
IF SCHEMA_ID('stg')  IS NULL EXEC('CREATE SCHEMA stg');
IF SCHEMA_ID('dw')   IS NULL EXEC('CREATE SCHEMA dw');
IF SCHEMA_ID('mart') IS NULL EXEC('CREATE SCHEMA mart');
