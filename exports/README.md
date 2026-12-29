# exports/

CSV copies of the `mart` views, written by `make export` and committed so the dashboard (and anyone without
SQL Server) can use them. One file per view, header row, UTF-8, LF line endings, rows ordered by every column,
`NULL` as an empty cell, bits as 1/0, dates as ISO 8601. Text columns are quoted and numbers are not, so a
CCN such as `"010008"` is read as text and keeps its leading zeros in BI tools and spreadsheets; the build sheet
still sets the type explicitly. The scope is `settings.states`; national comparison values are precomputed
columns. See `docs/DATA_MODEL.md` (Semantic layer) for the grain of each file and `bi/DASHBOARD_BUILD_SHEET.md`
for how they are loaded. `tests/test_exports_current.py` fails when a view has no file here and warns when a
file differs from the database (D41).

`vw_hrrp_scorecard.csv` holds two program fiscal years of ratios (the current catalog file and the prior year
from the Provider Data Catalog archive, D58); a single-year reading filters `program_fy` to its maximum, which
is what the build sheet's `Is Current FY` column does. `vw_hrrp_trend.csv` has the same rows with each
hospital's prior year beside them, `ratio_change` where both years report, and `method_break_flag` on a pair of
years that straddles the M5 method break (none today, D59). `vw_hcahps.csv` has one row per in-scope hospital
and HCAHPS measure (every measure in the file for every hospital in it: stars, linear scores and answer percentages, told apart by
`measure_type`, with `better_direction` per measure, D60); `vw_mspb.csv` one row per in-scope hospital in the
Medicare Spending Per Beneficiary file (D61).

`vw_penalty.csv` has one row per in-scope hospital and program fiscal year (two years today) and
`vw_penalty_measure.csv` six rows per hospital and year, one per HRRP condition. Rows of the newer year carry no
PDC ratio (`pdc_ratio_file_loaded` 0) because no hospital-level ratio file of that year is loaded; a factor is
joined to a ratio only on the same program FY (M7).

`vw_scope_settings.csv` is one row: the thresholds the mart read from `config/settings.yml` in the run that wrote the
other files (`low_volume_threshold`, `min_peers_for_z`, `outlier_fence_multiplier`, `method_break_after_fy`,
`penalty_recompute_tolerance_pct`, `current_hrrp_fy`, `states`). The rendered preview and the build sheet read the
recompute tolerance from it, so the M12 check names the threshold it used and no constant is typed into a page.
