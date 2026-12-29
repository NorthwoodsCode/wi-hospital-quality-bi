# ADR 0002: Star schema, stated grain, and no date dimension

Date: 2026-12-29
Status: Accepted

## Context

The sources are hospital-level measure files from CMS: readmission ratios by condition, unplanned-visit scores,
patient-survey and spending measures, and payment adjustment factors by program year. Each reports a value per
hospital and measure over a window that spans years (a performance period, a program fiscal year), never per
day. The project also adds a health-system label from a reviewed seed file.

[BUILD_SPEC.md](../../BUILD_SPEC.md) section 7 makes the grain of every table part of the deliverable and
states: "There is no date dimension: measures are reported over multi-year windows, not days. Say so in an ADR."
This is that ADR. The model itself is drawn in [DATA_MODEL.md](../DATA_MODEL.md).

## Decision

**A star schema in the `dw` schema, one grain per table.**

| Table | Grain |
|---|---|
| `dim_hospital` | one row per CCN (`facility_id`) |
| `dim_health_system` | one row per system name, including `Independent` and `Unreviewed` |
| `dim_measure` | one row per normalised measure |
| `dim_period` | one row per distinct (`start_date`, `end_date`) window |
| `dim_footnote` | one row per footnote code |
| `fact_hrrp` | hospital x HRRP measure x program FY |
| `fact_unplanned_visit`, `fact_hcahps`, `fact_mspb` | hospital x measure x period |
| `fact_hrrp_penalty` | hospital x program FY |
| `fact_hrrp_penalty_measure` | hospital x HRRP condition x program FY |

Each grain is enforced in [00_dw_tables.sql](../../sql/30_dw/00_dw_tables.sql): by the composite primary key on a
fact, and by a `UNIQUE` constraint on the natural key of a dimension (whose primary key is the surrogate), so a
second row at the same grain fails the build instead of being summed or dropped (rule R9, test T4).

**Surrogate keys, natural keys kept.** Dimensions have `INT IDENTITY` keys that facts reference by foreign
key. The natural key stays on the dimension as a `UNIQUE` column (`facility_id`, `measure_id`,
`health_system_name`, `footnote_code`). The facility ID is a six-character string and is never cast to a
number, so leading zeros survive. Because the warehouse is rebuilt every run
([ADR 0001](0001-sql-server-and-sql-first-transforms.md)), surrogate key values are not stable across runs and
must never be stored outside the database; exports carry the natural keys.

**National in `dw`, scoped in `mart`.** The warehouse loads every hospital in the files. The state list in
[config/settings.yml](../../config/settings.yml) (`states`) is applied only in the mart views and exports, through
`mart.scope_states` ([00_scope.sql](../../sql/40_mart/00_scope.sql)). National quartiles and peer statistics
therefore stay computable for a state view.

**No date dimension; `dim_period` holds windows.** `dim_period` has one row per distinct pair of start and end
date found in any staged source, with a label of the form "start to end"
([40_dim_period.sql](../../sql/30_dw/40_dim_period.sql)). A calendar table was rejected because no fact has a day,
month or quarter to join to: the finest unit any source reports is a multi-year window, so a date dimension
would hold rows that nothing references and would invite a daily-grain reading the data cannot
support. A window is the unit the sources publish, and it is the unit the model keeps.

**`program_fy` on the HRRP facts.** The readmission file is published once per program fiscal year with a
performance window that differs from the year label. `fact_hrrp` carries `program_fy` (parsed from the source
file name) in its primary key and a `period_key` for the window. `fact_hrrp_penalty` carries `program_fy` and no
period, because the payment files are keyed by program year alone. This is what lets a factor be joined to a
ratio only on a matching year (method rule M7, [ADR 0004](0004-penalty-percent-not-dollars.md)).

**Shared staging tables.** A staging table is per logical source, not per file. `stg.hrrp` is fed by two raw
tables (the current catalog file and the prior program year's archived file) and `stg.penalty` by one raw table
per program year; each row keeps `_source_file` and `_row_num`. Rejects are keyed on both, because row numbers
restart in every file ([20_stg_hrrp.sql](../../sql/20_stg/20_stg_hrrp.sql)).

## Consequences

- Any question over time is a question over windows or program years. A year-over-year view compares a
  hospital's own two years (`mart.vw_hrrp_trend`) and carries the method-break marker (M5). There is no
  "by month" view and none can be built from these files.
- If a daily or monthly source is ever added, a date dimension becomes justified and this ADR is superseded.
- A fact whose hospital is missing from `dim_hospital` is rejected with reason `hospital_not_in_dim`; no
  placeholder dimension row is created (see [ADR 0003](0003-suppression-as-null-plus-reason.md)).
- Adding a program year means adding one more raw table to a shared staging table, not a new fact.
- The HRRP rows are normalised to exactly six canonical conditions (rule R6), which
  test T6 asserts.

## Backed by

- [BUILD_SPEC.md](../../BUILD_SPEC.md) sections 6.1 and 7
- [docs/DATA_MODEL.md](../DATA_MODEL.md)
- [sql/30_dw/00_dw_tables.sql](../../sql/30_dw/00_dw_tables.sql)
- [sql/30_dw/40_dim_period.sql](../../sql/30_dw/40_dim_period.sql)
- [sql/30_dw/50_fact_hrrp.sql](../../sql/30_dw/50_fact_hrrp.sql)
- [sql/30_dw/80_fact_hrrp_penalty.sql](../../sql/30_dw/80_fact_hrrp_penalty.sql)
- [sql/20_stg/20_stg_hrrp.sql](../../sql/20_stg/20_stg_hrrp.sql)
- [sql/20_stg/50_stg_penalty.sql](../../sql/20_stg/50_stg_penalty.sql)
- [sql/40_mart/00_scope.sql](../../sql/40_mart/00_scope.sql)
- [config/settings.yml](../../config/settings.yml)
- [tests/test_t04_natural_keys.py](../../tests/test_t04_natural_keys.py), [tests/test_t07_orphans.py](../../tests/test_t07_orphans.py)
