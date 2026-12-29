# exports/

CSV copies of the `mart` views, written by `make export` and committed so the dashboard (and anyone without
SQL Server) can use them. One file per view, header row, UTF-8, LF line endings, rows ordered by every column,
`NULL` as an empty cell, bits as 1/0, dates as ISO 8601. The scope is `settings.states`; national comparison
values are precomputed columns. See `docs/DATA_MODEL.md` (Semantic layer) for the grain of each file and
`bi/DASHBOARD_BUILD_SHEET.md` for how they are loaded. `tests/test_exports_current.py` fails when these files
are older than the database they were exported from.
