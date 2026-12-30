# Walkthrough

This is the plain-language tour of the repository: what question it answers, how the data moves, why each
modelling choice was made, what every query in the catalog does, and what protects the numbers. It is written
for a reader who knows SQL and BI but has not seen this repo. It follows the code as it is today; where a
sentence names a file, that file is the place to check it.

No statistic is typed in this document (C4). When a number would be wanted, the text points to a heading of
[FINDINGS.md](FINDINGS.md), which `make findings` writes from the SQL in [`sql/findings/`](../sql/findings/), or to a
view whose export is in [`exports/`](../exports/).

**Reading the labels.** The repo tags rules with short ids so a comment, a test and a document can point at the
same thing:

| Label | Meaning | Where it is defined |
|---|---|---|
| R1 to R12 | Cleaning rules for the staging layer (trim, sentinels, keys, rejects) | [BUILD_SPEC.md](../BUILD_SPEC.md) section 6, applied in [`sql/20_stg/`](../sql/20_stg/) |
| M1 to M12 | Method rules (what a ratio is, peers, the method change, the penalty) | [METHODOLOGY.md](METHODOLOGY.md) |
| D01 to D78 | Deviations: places where the data or the environment overrode the spec | [DEVIATIONS.md](DEVIATIONS.md) |
| T1 to T20 | The numbered tests | [`tests/`](../tests/), summarised in section 6 below |
| C1 to C8, H0 to H6 | Hard constraints and the steps only the owner can do | [BUILD_SPEC.md](../BUILD_SPEC.md) sections 2 and 14 |

The repository is not affiliated with or endorsed by CMS, AHRQ or any health system (C5). It uses public aggregate
data only: no patient-level data of any kind.

---

## 1. The question and the data

### The question

> Which hospitals in the chosen state have more Medicare readmissions than expected, how do they compare with
> state and national peers, and what does that mean for payment?

The state is not typed anywhere in SQL. It is `states` in [`config/settings.yml`](../config/settings.yml) (one
value today), and the SQL reads it back through a view (section 3, "Warehouse is national, the mart is scoped").

### What is being measured

CMS runs the Hospital Readmissions Reduction Program (HRRP). For six conditions and procedures (heart attack, bypass
surgery, COPD, heart failure, hip or knee replacement, pneumonia) it publishes, per hospital, an **excess
readmission ratio**:

```
excess readmission ratio  =  predicted 30-day readmissions  /  expected 30-day readmissions
```

"Predicted" is what the model says this hospital's readmissions will be given its own patients and its own
performance; "expected" is what the same patients would produce at an average hospital. Both are risk-standardised,
so the ratio is **not** a raw rate. That is why **1.0 is the line**: at 1.0 the hospital has exactly the
readmissions expected for its patients, above 1.0 it has more, below 1.0 fewer. Two hospitals with the same raw
readmission rate can sit on opposite sides of 1.0. Every document in the repo says "above 1.0" or "higher than
expected" and never gives a hospital a verdict (C3). See M1 in [METHODOLOGY.md](METHODOLOGY.md).

### What a CCN is

A **CCN** (CMS Certification Number) is the six-character identifier of a Medicare-certified facility. It is the
join key between every source file in this project. Three properties matter:

- It is **text**, never a number. Many CCNs start with zero, and some end in a letter. The repo keeps it as
  `CHAR(6)` everywhere, pads short values on the left, and a test (T2) checks that every id in staging and the
  warehouse matches six characters of digits or capital letters.
- Characters 3 and 4 encode the provider type. The value `13` marks a critical access hospital. The repo derives
  "critical access" from the hospital type text and cross-checks it against the CCN as a warning-level check (D21).
- The export writer quotes every text column, so a BI tool reading `exports/*.csv` does not strip leading zeros.

### The sources

Every source is declared in [`config/datasets.yml`](../config/datasets.yml) with its catalog id or URL, its
expected header and its natural key. The raw table for each has the same key as the dataset (`raw.hgi`, `raw.hrrp`,
and so on).

| Key | What it is | Grain | Period | Program year |
|---|---|---|---|---|
| `hgi` | Hospital General Information from the CMS Provider Data Catalog (PDC): name, address, type, ownership, emergency services, overall rating | One row per hospital (CCN) | Current file, no performance period | not applicable |
| `hrrp` | HRRP excess readmission ratios, current file | One row per hospital x HRRP measure | A multi-year discharge window, in the file's Start Date and End Date | The newest program FY loaded (read from the file name, not a column) |
| `hrrp_fy2025` | The prior program year of the same file, taken from a dated PDC archive snapshot (D58) | Same as `hrrp` | Its own multi-year window | FY 2025 |
| `unplanned` | Unplanned Hospital Visits: 30-day readmission rates, excess days in acute care, hospital-wide readmission, four outpatient measures | One row per hospital x measure | Several windows across its measures | not applicable |
| `footnotes` | The Footnote Crosswalk: the text behind each footnote code | One row per code | none | not applicable |
| `hcahps` | Patient survey results (HCAHPS): stars, linear scores and answer percentages | One row per hospital x survey measure | One calendar year | not applicable |
| `mspb` | Medicare Spending Per Beneficiary | One row per hospital (one measure) | One calendar year | not applicable |
| `penalty_fy2026`, `penalty_fy2027` | The HRRP supplemental data files that accompany the IPPS final rule on cms.gov: the payment adjustment factor and the per-condition inputs (D45) | One row per hospital per file, with six condition blocks side by side | The rule's own data period (M5) | FY 2026 and FY 2027, one raw table each |

Two seed files are also landed: `data/seed/health_system_map.csv` and `data/seed/health_system_overrides.csv`. They
say which health system a hospital belongs to (section 3, "The seed map and the Unreviewed system (H2)").

Three things to hold on to from this table:

1. **"Program FY" is the fiscal year of the HRRP rule, not a calendar year.** The ratio files name it in the file
   name (`FY_2026_...csv`), which is why staging parses it from `_source_file`. The discharges behind a ratio span
   several earlier years.
2. **The payment files are one program year ahead of the ratio file.** The newest payment file is for a year whose
   ratio file is not loaded. That asymmetry drives M7 (a factor is joined to a ratio only on the same program FY).
3. **Different files describe different periods.** The ratios, the unplanned-visit measures, the survey and the
   spending file each carry their own window, and every view and every dashboard card shows it.

The exact current periods and refresh dates are in the "Data sources" section at the end of
[FINDINGS.md](FINDINGS.md) and in `exports/vw_data_quality.csv`.

---

## 2. How the pipeline is laid out

### Four layers, one schema each

[`sql/00_schemas.sql`](../sql/00_schemas.sql) creates four schemas if they do not exist: The README's Model section draws this path as a diagram, with the test that guards each hop beside it.

| Schema | Holds | Think of it as |
|---|---|---|
| `raw` | The CSV content exactly as published, every column `NVARCHAR(1000)`, plus five metadata columns (`_dataset_id`, `_source_file`, `_source_modified`, `_loaded_at`, `_row_num`) | The evidence: nothing cleaned, nothing dropped |
| `stg` | One typed, cleaned table per source, a `reject_*` table beside it, and the lookup tables (`sentinel_map`, `comparison_map`, `settings`) | The place where text becomes numbers and every doubt is recorded |
| `dw` | The star schema: dimensions, facts, and reject tables for facts whose hospital is unknown | The model |
| `mart` | Flat views (`vw_*`) for BI and queries, scoped to the chosen state, plus three small helper views (`scope_states`, `scope_settings`, `method_breaks`) | The semantic layer |

### Why the transforms are SQL and Python only moves files

The convention in [CLAUDE.md](../CLAUDE.md) is blunt: **transform logic lives in SQL; Python only downloads, lands
raw data, runs SQL files in order, and exports.** Two reasons. A reviewer who knows SQL can read every business
rule in one language, in the files that run in the database, with no second implementation in pandas to drift
away from it. And the same SQL runs in the CI job and on the owner's machine without a data-frame library in
between.

What the Python modules in [`src/hqbi/`](../src/hqbi/) do, and nothing more:

| Module | Job |
|---|---|
| [`catalog.py`](../src/hqbi/catalog.py) | Resolve each dataset by id, check its title against the rules in `datasets.yml`, download the file to `data/raw/<key>/<modified date>/`, write `data/manifest.json` |
| [`reader.py`](../src/hqbi/reader.py) | Read a file under a declared layout (plain CSV, or the tab-delimited workbook export with a title line, padded headers and a trailer row). Cells are never changed |
| [`land.py`](../src/hqbi/land.py) | Check headers (T1), then drop and recreate each `raw` table and insert the rows. It also writes the table DDL to `sql/10_raw/<key>.sql` so the raw schema is reviewable |
| [`run_sql.py`](../src/hqbi/run_sql.py) | Split a file on `GO` lines and run the batches, stopping with the file name and batch number on the first error |
| [`transform.py`](../src/hqbi/transform.py) | Write `config/settings.yml` into `stg.settings`, run the three SQL directories in order, then run Q12 and stop if anything is unexplained |
| [`export.py`](../src/hqbi/export.py) | Write every `mart.vw_*` view to `exports/<view>.csv`, deterministically |
| [`findings.py`](../src/hqbi/findings.py) | Run `sql/findings/F*.sql` and render [FINDINGS.md](FINDINGS.md) and three blocks of the README |
| [`profile.py`](../src/hqbi/profile.py), [`fixtures.py`](../src/hqbi/fixtures.py), [`seedmap.py`](../src/hqbi/seedmap.py) | Write the data profile, write small real slices of the raw files for CI, build the health-system seed map |
| [`config.py`](../src/hqbi/config.py), [`db.py`](../src/hqbi/db.py), [`naming.py`](../src/hqbi/naming.py), [`cli.py`](../src/hqbi/cli.py) | Paths and settings, connections, the header-to-column naming rule, the `hqbi` command line |

`findings.py` does format numbers (thousands separators, yes/no) but computes none; the arithmetic is in the SQL.

### The run, step by step

`make all` is `up -> ingest -> load -> transform -> test -> export -> findings` ([`Makefile`](../Makefile)). Each is
also its own target; `make help` lists them.

1. `make up` starts SQL Server in a container and waits until it answers.
2. `make ingest` resolves and downloads the source files and writes the manifest.
3. `make load` lands the raw tables (below).
4. `make transform` runs the SQL (below).
5. `make test` runs pytest against the database (section 6).
6. `make export` writes the `exports/*.csv` files.
7. `make findings` renders the findings document and the README blocks (section 5).

### Lexical file order and GO batches

`hqbi transform` runs `sql/00_schemas.sql`, writes the settings, then runs the files of
[`20_stg`](../sql/20_stg/), [`30_dw`](../sql/30_dw/) and [`40_mart`](../sql/40_mart/) **in that directory order and,
inside each, in sorted file-name order**. That is why the files carry numeric prefixes: the order is the dependency
order.

- `20_stg/00_sentinel_map.sql` and `01_comparison_map.sql` come first because every staging file reads them.
- `30_dw/00_dw_tables.sql` creates every dimension and fact; `10` to `95` fill them. `20_dim_hospital` needs
  `10_dim_health_system`; every fact file needs the dimensions; `50_fact_hrrp` needs `30_dim_measure` and
  `40_dim_period`.
- `40_mart/00_scope.sql` defines the helper views the other views read.

`sql/10_raw/` is not run by `transform`: `load` runs those files itself. `sql/queries/` and `sql/findings/` are
never run by the transform either, with one exception: the transform runs `Q12_reconciliation.sql` at the end as
its own verification.

A SQL file is a list of **batches** separated by a line that holds only `GO`. The splitter in `run_sql.py` is
line-based and says so: a `GO` alone on a line inside a string or a block comment would split too, and the `GO 5`
repeat form is not supported. Batches matter in practice, not just in style:

- A `CREATE TABLE` and the `INSERT` that follows it must be separate batches, because T-SQL compiles a batch
  before running it and would not see the new shape (a comment in `00_sentinel_map.sql` says exactly this).
- A temp table (`#hrrp`) lives for the session, so a guard batch and a parse batch can both read it, while a
  `DECLARE` lives only for its batch.
- A `CREATE OR ALTER VIEW` must be alone in its batch, so every mart view ends with `GO`.
- The connection runs in autocommit and the transform is **not** one transaction. A `THROW` stops the run at that
  batch; the files before it have already run. Because every file drops and recreates what it builds, the answer
  to a stopped run is to fix the cause and run `make transform` again.

### Full rebuild, every run

Nothing is incremental. `load` drops and recreates each `raw` table; each staging file drops and recreates its
tables; `00_dw_tables.sql` drops every fact and dimension (facts first) and recreates them; the mart uses
`CREATE OR ALTER VIEW`. There is no slowly changing dimension. The surrogate keys (`IDENTITY`) are therefore not
stable between runs, and nothing downstream exposes them: the views and exports carry the natural keys. Test T12
rebuilds twice and compares counts and export hashes to prove the result does not depend on the run.

### Settings: one file, read by SQL

Thresholds and the state scope live in [`config/settings.yml`](../config/settings.yml): `states`,
`low_volume_threshold`, `min_peers_for_z`, `outlier_fence_multiplier`, `method_break_after_fy`, and a few others.
Before running any SQL, `transform.py` flattens the scalar values into the table `stg.settings` (`key`, `value`,
a list joined with commas). SQL reads them with a lookup, for example
`SELECT value FROM stg.settings WHERE [key] = 'low_volume_threshold'`, and `stg.hrrp` stops with an error if the
key is missing. Changing a threshold is a change to one YAML file and a re-run, with no SQL edit.

### Fixtures and CI

`make fixtures` writes small **real** slices of the raw files to `data/fixtures/`: every row for the in-scope
state, plus a deterministic set of out-of-state rows chosen so that every sentinel string in every numeric column,
leading-zero CCNs and letter-suffixed CCNs are present. A file with no State column (the payment files) is sliced
by CCN, and a small lookup file (the footnote crosswalk) is copied whole. `HQBI_SOURCE=fixtures make load` loads
them instead of the full files.

The CI workflow ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)) starts a SQL Server service container,
loads the fixtures, runs the transform and runs `make test`. It never calls the CMS network. Because fixtures hold
every in-scope row but only a slice of the national rows, national statistics differ on fixtures, so the one test
that compares the committed exports with the database is skipped there.

### Loading: guard rails before the first drop

`hqbi load` checks **every** source header against `expected_headers` in `datasets.yml` (T1) and every seed file
**before** it drops any table, so a changed CMS header stops the run with a printed diff and leaves the previous
raw layer intact. It also checks that the landed row count equals the file's row count.

---

## 3. Model decisions, one by one

Each decision below has the same shape: what was decided, why, and what it costs.

### Sentinel strings become NULL plus a reason (R3)

**Decided.** CMS writes text where a number belongs: `N/A`, `Not Available`, `Too Few to Report`,
`Not Applicable`, and in the payment files a single `.` or a blank cell. Staging turns each into `NULL` in the
typed column **and** puts a reason code in a sibling column (`discharges_reason`, `err_reason`,
`predicted_rate_reason` and so on). The map is a real table,
[`stg.sentinel_map`](../sql/20_stg/00_sentinel_map.sql), with three columns: the sentinel text, the reason code
(`not_available`, `too_few_to_report`, `not_applicable`, `no_eligible_discharges`, `blank`) and `applies_to`.

**The `applies_to` scope.** The entries `.` and blank are scoped to `'penalty'`. Only the payment-file staging
reads them. In a Provider Data Catalog file a `.` is not a sentinel, so it falls through and becomes an
`unparseable:<column>` reject instead of being quietly accepted. The PDC staging files read only `'all'`.

**The decision order.** For each numeric column, staging behaves like this (D18):

1. The text converts to a number: it is typed.
2. The text is in `sentinel_map` (for the right scope): `NULL` plus the reason.
3. The text has letters in it and is in neither case: an **unknown sentinel**. A guard batch collects every such
   (column, value) pair and `THROW`s, stopping the whole transform with the list.
4. Anything else that fails to convert (no letters, so not a suppression code) is a row **reject** with reason
   `unparseable:<column>`.

**Why.** A model that silently coerces `Too Few to Report` to zero or drops the row would make a suppressed
result look like a measured one. The reason code is also information: "too few to report" and "not available" are
different things to a reader, and F09 counts them separately. And a new CMS suppression word should stop the build
until a person decides what it means; it must not slide in as NULL.

**What it costs.** A new sentinel stops `make transform` until someone adds a row to the map on purpose. The fact
table also carries `NULL` in value columns, so every aggregate has to say whether it counts or skips them, and
this repo does so in the column names (`reported_flag`, `hospitals_reporting`).

A related rule: `fact_hrrp.not_reported_reason` is `NULL` whenever the ratio is present. A suppressed discharge
count is a different fact from a missing ratio and has its own reason columns (`discharges_reason`,
`readmissions_reason`).

### Reject tables and the two reconciliation identities (R12, Q12, T5)

**Decided.** A row that breaks a staging rule is **not** deleted. It goes to `stg.reject_<source>` with a
`reject_reason` that lists **every** reason the row broke (the reasons are joined with `CONCAT_WS('; ', ...)`
from a list of `CASE` expressions, so a row with two problems shows two). The reject table keeps the raw
identifiers (`facility_id_raw`, and so on) and the row's position in the file. The same pattern repeats one layer
up: a fact row whose hospital is not in `dim_hospital` goes to `dw.reject_fact_<name>` with reason
`hospital_not_in_dim`, and no placeholder hospital is invented (D25, D30, D50).

**The two identities.** Every source must satisfy both:

```
raw rows  =  stg rows  +  stg reject rows
stg rows  =  dw rows   +  dw reject rows        (dim_hospital and dim_footnote are built one-to-one from a staged table and have no reject path, so stg = dw)
```

They are checked in three places, each doing a different job:

- **Inside the SQL.** Each staging file ends with an assertion (a `THROW`) that raw equals staged plus rejected;
  each warehouse file that loads one staged table (dim_hospital, dim_footnote and every fact) ends with the second identity (a `THROW` in the 50010 to 50019 range). A failure stops the transform at the file
  that lost a row.
- **Q12** ([`Q12_reconciliation.sql`](../sql/queries/Q12_reconciliation.sql)) prints the counts for every source in
  one result with two `unexplained_*` columns, both of which must be zero. `transform.py` runs it as its last step
  and stops if any `unexplained*` column is non-zero.
- **T5** repeats the identities as pytest checks, and `mart.vw_data_quality` exports the same counts, so the
  dashboard's data-quality page shows them.

**Why.** A pipeline that drops rows without saying so cannot be trusted. Here a row can end in only three places
(staged, rejected, or lost to a thrown error), and the count identity makes a fourth place impossible.

**What it costs.** Two reject tables per source and the discipline to put every new rule through the `reject_reason`
list rather than a `WHERE`. It also means a hospital that appears in a measure file but not in Hospital General
Information is visible as a reject rather than quietly joined with null attributes; the coverage view recovers it
as the reason `not_in_hospital_file` (D34).

### Natural keys, and THROW on duplicates (R9)

**Decided.** Every staging table has a primary key on its natural key (for example hospital + measure + program FY
for `stg.hrrp`). Before inserting, each file checks the accepted rows for duplicates on that key and, if there are
any, `THROW`s a readable error that lists up to ten of them.

**Why.** The easy fix for a duplicate is `SELECT DISTINCT` or `ROW_NUMBER() ... WHERE rn = 1`, and either one
quietly chooses a winner. If CMS publishes the same hospital and measure twice, a person should look. T4 tests
that natural keys are unique in every staging and warehouse table.

**What it costs.** A duplicate in a CMS file stops the run until a person decides what to do. In practice that is
what a reconciliation-minded pipeline wants.

### The star schema: the grain of every table

The warehouse is a small star schema in schema `dw`. Every table has a stated grain; the full list with columns
and a diagram is in [DATA_MODEL.md](DATA_MODEL.md). In plain words:

| Table | One row per | Why it is shaped that way |
|---|---|---|
| `dim_health_system` | health-system name, including two fixed rows, `Independent` and `Unreviewed` | The two fixed rows exist so that every hospital has a non-null system key and so "nobody has looked yet" is a value, not a blank |
| `dim_hospital` | CCN, national | Built from `stg.hgi`, with the system joined from the seed map. `is_critical_access` is derived once, in `stg.hgi` (from the hospital type), and copied here |
| `dim_measure` | normalised measure id, across four families (`HRRP`, `UNPLANNED`, `HCAHPS`, `MSPB`) | One place for names, the condition code, the unit and `better_direction`. Before inserting, the file checks that one measure id never carries two names, units or directions (`THROW 50017`) |
| `dim_period` | distinct (start date, end date) window | See "No date dimension" below |
| `dim_footnote` | footnote code, with CMS's text | Facts do not carry a foreign key to it (see "Footnotes kept raw") |
| `fact_hrrp` | hospital x HRRP measure x program FY | Holds the ratio, predicted and expected rates, discharges and readmissions, the footnote string, the reasons and two flags (`low_volume_flag`, `excess_flag`). `period_key` is an attribute, because a program FY fixes the window |
| `fact_unplanned_visit` | hospital x unplanned-visit measure x period | Holds CMS's score, interval, category as published, and counts |
| `fact_hrrp_penalty` | hospital x program FY | The factor and the figures derived from it (below). It has **no** `period_key`: a factor belongs to a program year |
| `fact_hrrp_penalty_measure` | hospital x HRRP condition x program FY | The six per-condition blocks of a payment-file row, unpivoted. Built with `CROSS APPLY (VALUES ...)` in staging and joined to `dim_measure` on the condition code with `measure_family = 'HRRP'`. Warehouse build asserts that this fact has exactly six rows per `fact_hrrp_penalty` row |
| `fact_hcahps` | hospital x survey measure x period | One value column, typed by the measure (see "HCAHPS is typed by measure-id suffix") |
| `fact_mspb` | hospital x MSPB measure x period | One measure in the file, so effectively one row per hospital |

A foreign-key constraint from every fact to every dimension it uses lets the database itself reject an orphan key,
and T7 checks that every fact row joins to every dimension.

### No date dimension

A date dimension earns its place when facts are reported on days or months. Here every measure is reported over a
**window**: a multi-year performance period, a calendar-year survey, or several windows in the unplanned-visit file.
There is nothing to roll up by month. The window itself is the dimension: `dim_period` holds each distinct
(`start_date`, `end_date`) pair seen in any source, with a text label of the form `<start date> to <end date>`. The cost
is that you cannot slice by calendar month; in this data set there is no month to slice by.
The decision record is [ADR 0002](adr/0002-star-schema-grain-and-no-date-dimension.md).

### Warehouse is national, the mart is scoped (`mart.scope_states`)

**Decided.** `dw` holds **every** hospital nationally. The `mart` views and the exports filter to the states in
`settings.states` by joining or filtering on `mart.scope_states`, a view that splits `stg.settings.states` with
`STRING_SPLIT`.

**Why.** National peer statistics (a national percentile, a national quartile, a national median) need the national
data. Peer statistics are computed with window functions, and the state filter is applied **after** the window
runs. In `mart.vw_hrrp_scorecard`, for example, the national windows are in an inner CTE and the
`WHERE st.state IN (SELECT state FROM mart.scope_states)` is in the outer query. Filter first and the "national"
percentile would be a percentile among one state's hospitals.

**What it costs.** The warehouse is much bigger than the question needs, and a reader
must remember that a `dw` query without a `WHERE h.state = ...` is national. Changing the state is a one-line
settings edit, since no state literal appears in the SQL.

### The seed map and the Unreviewed system (H2)

The CMS files say nothing about which **health system** owns a hospital. The system comes from a committed seed
file, [`data/seed/health_system_map.csv`](../data/seed/health_system_map.csv), that `make seedmap` builds in a
fixed order:

1. In-scope hospitals from `stg.hgi` are joined on CCN to the AHRQ Compendium hospital linkage file (saved by the
   owner under `data/raw/ahrq/2023/`, D11): `mapping_source = ahrq_2023`.
2. Hospitals with no match are given the system `Unreviewed` and `mapping_source = none`.
3. [`data/seed/health_system_overrides.csv`](../data/seed/health_system_overrides.csv), maintained by hand, is
   applied last and wins. Its sources are `owner_review` (a human confirmed it, the only way to get `Independent`,
   and it needs a verified date) or `name_heuristic` (a guess from the name, marked for review).

`Unreviewed` means "nobody has looked", which is different from `Independent` ("a human confirmed there is no
system"). Keeping those apart is the point: a dashboard that showed unmapped hospitals as independent would
overstate what is known. `dim_hospital.system_mapping_source` carries the source on each hospital, and the
dashboard's hospital card keeps it visible.

The protections around the map are deliberate, because it is a reviewed artefact:

- `make seedmap` refuses to run against a fixtures load, refuses to replace AHRQ matches with `Unreviewed` when the
  linkage file has gone missing (unless `--force`), prints every row it would add, remove or change, and with
  `--check` writes nothing and exits non-zero when the file would change.
- `20_dim_hospital.sql` refuses a map row whose id is longer than six characters, refuses two map rows that are the
  same CCN after padding, and refuses an overrides row that the map does not reflect (so an edited overrides file
  without a `make seedmap` rerun stops loudly instead of being ignored).
- Test T9 fails under `RELEASE=1` while any in-scope hospital is still `Unreviewed`. That is H2, the owner's review.
  Without `RELEASE=1` it only reports.

Cost: the review is manual work, and until it is done every in-scope hospital sits in one row of the system
queries (Q05 says so in its header).

**The review worksheet (H2 tooling).** `make worksheet` writes `private/H2_REVIEW.csv` (gitignored): one row per
in-scope hospital with the map's current system and source, the AHRQ system when the linkage file is present, a
`name_group_hint` (the longest leading run of words that two or more in-scope hospital names share, ignoring a run
of generic words such as HOSPITAL or MEMORIAL; computed from the names in the file, never stored elsewhere) and
the decision columns the owner fills: `decision_system`, `decision_source`, `source_url`, `verified_date`, `note`.
Running it again merges, keeping every filled decision. `make seedmap-apply` turns the filled rows into override
rows (the same validation as the overrides file plus one rule: an `owner_review` decision needs a `source_url` as
well as a date), keeps override rows that are not in the worksheet, rebuilds the map and prints the diff; a second
run changes nothing. The hint is for the reviewer and never reaches the map (T17). While the data holds one system,
the dashboard's system slicer is disabled with a caption saying the review is pending, and page 3 shows how each
hospital got its system (visual 11, `[Systems In Scope]`).

### Several raw tables feed one staging table; `_source_file` carries the year

**Decided.** The payment files are one raw table per program FY (`raw.penalty_fy2026`, `raw.penalty_fy2027`), and
the ratio files are `raw.hrrp` (the current file) and `raw.hrrp_fy2025` (the prior year). Each pair feeds **one**
staging table (`stg.penalty`, `stg.hrrp`). Staging reads the raw tables as one set with `UNION ALL` into a temp
table and takes the program FY from the **file name** in `_source_file` (a `PATINDEX` pattern for `FY_` or `FY ` or
`FY-` followed by four digits; the payment files use a slightly different pattern, D55).

**Why.** The two years have the same shape, so one staging table with `program_fy` as part of the key is the model
that makes year-over-year queries a simple window function. Keeping each year in its own raw table keeps the raw
layer faithful: one table, one file, one load date. The program FY is read from the file name because CMS puts it
there and not in a column. A name without a year is a reject (`program_fy_unparsed`), never a default.
Fixtures keep the source's original file name in `_source_file` (`sliced_from`, D20), so the same SQL parses real
data and fixtures.

**Guard rails.** Staging asserts that each raw HRRP table holds exactly one source file and that the two tables do
not hold a file of the same name. That is what lets Q12 and `vw_data_quality` read the file name as a single value
instead of a slow `IN (SELECT ...)` against a wide, unindexed raw table (D63). Rejects are keyed by
(`_source_file`, `_row_num`), because every file numbers its rows from 1.

**What it costs.** A new program year is a new dataset key **and** a few manual edits: the `UNION ALL` in the
staging file, and one block each in `vw_data_quality` and Q12. A comment in
`50_vw_data_quality.sql` says so. It is a conscious trade of generated SQL for plain, readable SQL.

### `current_hrrp_fy`: single-year readings filter to it

**Decided.** `mart.scope_settings.current_hrrp_fy` is `MAX(program_fy)` over `dw.fact_hrrp`. Anything that reads a
single year of ratios (a finding, a query, a dashboard visual) filters to it; the one place two program years meet
is `mart.vw_hrrp_trend`.

**Why.** `vw_hrrp_scorecard` holds both years, so a count or an average that forgot the filter would silently mix
two periods. Computing the newest year from the data, rather than typing 2026, means loading a new year moves every
single-year reading to it without a code change. Test T15 scans the findings that read the scorecard or the fact for the missing filter, and checks
that scorecard peer statistics are partitioned per program year (the windows partition by program FY).

**What it costs.** Anyone who writes a new query against the scorecard has to remember the filter. The queries that read a single year declare `@program_fy` at the start, and the scan in T15 catches a finding that
forgets it.

### The M5 break marker is data, not a literal

**Background (M5).** From program FY 2027 CMS computes the ratios from Medicare Advantage plus fee-for-service
claims over a shorter period, where earlier years used fee-for-service only. A line chart that connects FY 2026 to
FY 2027 without saying so would present two different measurements as one trend.

**Decided.** The year is a setting: `method_break_after_fy` in `config/settings.yml`. It reaches the SQL in three
steps: `stg.settings`, then `mart.method_breaks` (one row with `last_fy_before_break`, `first_fy_after_break` and
the sentence to show), then the flag. `mart.vw_hrrp_trend` sets `method_break_flag = 1` on any pair of years where
the prior year is at or before the break year and the current year is after it, and carries the note on that
row. The dashboard draws its marker from that flag (section 7).

**Today** both loaded ratio years are before the break, so no row carries the flag, and finding F21 says so in
words. When a later ratio file is loaded the flag fires without a code change.

**The payment view reads the same setting.** The `fy_label` column of `mart.vw_penalty` appends the method-change
note to a payment-factor year after `method_break_after_fy`, read from `mart.scope_settings`; payment years are
listed, never trended, so the note is a caption there, not a marker on a line.

### HCAHPS is typed by the measure id's suffix

**Decided.** The survey file has many measure ids for every hospital, of three kinds, each with its value in one of
three columns and `Not Applicable` in the other two: a **star** rating (1 to 5), a **linear** mean score (0 to 100)
and an **answer percentage** (the share of patients who gave one answer to a question). Staging tells them apart
by the **suffix** of the measure id (`_STAR_RATING`, `_LINEAR_SCORE`, `_A_P`, `_SN_P`, `_9_10`, and so on), using
an `OUTER APPLY` over a `VALUES` list of suffixes that keeps only the first row after ordering by suffix length,
longest first, so that the longest matching suffix wins. The same lookup assigns a **direction** (`better_direction`): `higher` for stars, linear scores and
the "always", "yes, definitely", "9 or 10" and "definitely recommend" answers; `lower` for "sometimes or never",
"no", "0 to 6" and "would not recommend"; `none` for a middle answer ("usually", "7 or 8", "probably"). The
question group is the id without its suffix.

**Why.** The ids are many, and CMS may add one. Matching by suffix pattern, not an exact list, means a new question
lands without a code change; an id with an unknown suffix becomes a reject (`measure_type_unrecognised`) rather than
being guessed. A row whose id says one type but whose number sits in another type's column is rejected too
(`value_in_unexpected_column:...`), and ranges are enforced (stars 1 to 5, percentages 0 to 100).

**What it costs, and why the direction is stored.** `dim_measure.better_direction` is not always `lower` any
more. A rank has to run in the measure's favourable direction, so `vw_hcahps` ranks `DESC` where the direction is
`higher`, `ASC` where it is `lower`, and leaves the rank **NULL** for a middle answer, which has no favourable
direction (D60). Anyone adding a view over HCAHPS must read `better_direction` instead of assuming one. Q13's list
of star ids is the one place that names ids explicitly, because a pivot has to name its columns; its header says so.

### MSPB: 1.0 versus the published median

The spending score is a hospital's risk-adjusted, price-standardised Medicare spending around an inpatient stay
**divided by the national median that CMS computed**, so **1.0 is that median by construction** and a lower score
is less spending (D61). It measures spending, not quality. `vw_mspb` carries two different reference values, which
it keeps apart: `score_above_one_flag` reads the 1.0 line, while `national_median` and `state_median` are the
medians of the **published scores** over hospitals that report (a different statistic that need not equal 1.0).
The two are not interchangeable and both are labelled.

### Penalty is a percentage, never dollars (M6, M7)

**Decided.** The payment files give a **payment adjustment factor** per hospital and program FY, from 1.0 (no
reduction) down to 0.97 (the 3% maximum). The warehouse stores:

- `penalty_pct = (1 - factor) x 100`, a percentage of base operating DRG payments, computed once, at warehouse
  load, as `DECIMAL(5,3)`;
- `penalty_pct_published`, CMS's own "Payment reduction percentage", kept beside it. Staging rejects a row where
  the two disagree by more than rounding (`reduction_pct_disagrees`), so agreement is a checked property of the
  file;
- `at_cap_flag` (factor at or below 0.97) and `reduction_flag` (factor below 1.0).

**No dollar figure is computed anywhere in the repo.** The files contain no payments. The dashboard's "What-if
Penalty $" multiplies a number **the user types** by the hospital's percentage, and the page says so.

**The program-year rule (M7).** A factor is joined to a ratio **only on the same program FY**. The newest payment
file is a year ahead of the ratio files, so a naive join by hospital would place a newer factor beside an older
ratio. `mart.vw_penalty_measure` is the one view that carries both: its `pdc_excess_readmission_ratio` is filled
only where the program FY matches, and `pdc_ratio_file_loaded` says whether a ratio file for that year exists at
all. `mart.vw_penalty` has no ratio column at all and labels every row (`fy_label`, `ratio_file_fy_matches`).
Test T14 enforces this on the data and structurally: any mart view that carries both a factor column and a ratio
column must carry `program_fy` and be named in the test.

**The indicator is as published.** CMS's Y/N penalty indicator per condition is reproduced and never recomputed
(D52); `measures_eligible` counts conditions with at least 25 eligible discharges. That 25 is CMS's minimum for a
condition to count and is a literal in `80_fact_hrrp_penalty.sql`, with a comment, not the repo's own
`low_volume_threshold` setting. They are two different thresholds that happen to be equal.

### The reduction recomputed from its per-condition inputs (M12, Phase 10)

**Decided.** The payment file carries, beside each factor, the per-condition inputs CMS used: the neutrality
modifier, and per condition the ERR, the peer-group median ERR, the Y/N indicator and the DRG payment ratio.
`BUILD_SPEC_ADDENDUM.md` (A5) states the rule as M12: a condition's contribution is
`modifier × DRG payment ratio × max(ERR − median, 0) × 100` where the indicator is Y, the six contributions sum
to the uncapped reduction, and the reduction is the smaller of that sum and the 3-point cap. The repository
computes it **once**, in two national helper views in `sql/40_mart/70_vw_penalty.sql`:
`mart.penalty_contribution` (one row per hospital × condition × program FY, unrounded) and
`mart.penalty_recompute` (the sums, the cap, the residual against the published `penalty_pct`, and the match
within `settings.penalty_recompute_tolerance_pct`). `vw_penalty_measure` shows each condition's contribution, its
share of the uncapped sum and its rank; `vw_penalty` shows the uncapped sum, the capped recomputation, the
residual, `recompute_matches`, `cap_binds_flag`, `conditions_contributing` and `top_contributing_condition`.

**The published factor stays the fact.** Nothing reads the recomputed value as the penalty: `penalty_pct`,
`payment_adjustment_factor`, the state ranks, the card on page 2 and the what-if are untouched. The recomputation
is the check beside them (page 2 visual 17), and ADR 0006 records why the derivation is allowed where ADR 0004
had said "never recomputed": the profile (`docs/DATA_PROFILE.md`, "Penalty recomputed from its per-condition
inputs") reproduced the published reduction on every hospital-year of both files whose inputs are present, within
one unit of the factor's fourth published decimal.

**Honest NULLs.** A Y row whose DRG payment ratio CMS withheld (D69: a few rows of one state in the newer file,
none in scope) leaves its contribution `NULL`, and every recomputed column of that hospital-year is `NULL` too; a
partial sum that happened to land within the tolerance would otherwise read as a match. A Y row on a tie at four
decimals (D52) contributes exactly 0 and has no rank.

**The cap is written once per layer.** `at_cap_flag` uses the literal 0.97 in the warehouse; the mart writes 3,
once, in a CTE with a comment naming M6; T18 parses both files and asserts `(1 − 0.97) × 100 = 3`, and checks
on the data that a binding cap appears only on hospital-years CMS published at the cap. It is a program rule,
not a setting.

**What it costs.** Seven more columns on one export and four on another, a bar chart and a card on page 2, and a
test (T18) that has to be kept honest: it recomputes nothing itself, it reads the helpers and compares, and it
inserts five labelled synthetic hospital-years inside a rolled-back transaction (a tie, a binding cap, no
indicator at all, a withheld input, an out-of-tolerance residual) to pin the edge behaviour.

### One row per hospital, fixed sentences (Phase 12)

`mart.vw_hospital_summary` is one row per in-scope hospital for the current program FY: how many HRRP measures
have rows and how many report, how many sit above 1.0 and at or below, how many rest on few discharges (M2), how
many have an unknown discharge count, how many fall outside the state Tukey fences, and the lowest and highest
ratio with their conditions (ties break on `condition_code`). It carries no penalty column (M7, T14): the
payment lines of the summary come from `vw_penalty`, one per program FY, each naming its own year.

**Why fixed sentences.** Page 2 visual 18 and the measure `Hospital Summary` fill templates from that row and
from the `vw_penalty` rows: "Program FY {fy} ({period}): {reported} of {with_rows} HRRP measures reported; {above}
above 1.0, {at_or_below} at or below. Lowest ratio: … Highest: …", the M2 line when low-volume rows exist, the
not-reported reason otherwise (critical access hospitals are outside HRRP, M8; not in the file; every result
withheld), then "Program FY {fy}: payment reduction {pct}% of base operating DRG payments; largest contribution:
{condition} ({share}%)." or "no payment reduction.", ending with "; at the 3% maximum." when the cap binds (D72). Counts and
values only: no adjective can appear, because the templates are the only words and T20 greps them (in the build
sheet, the DAX and the preview) for worst, bad, failing, best, strong, weak, poor and good. The threshold the M2
line names is a column of the view, read from settings, so no number is typed (D70); the share is a column of
`vw_penalty` so the line is formatted from one row (D71).

### Footnotes are kept raw and split at read time (R7, Q10)

**Decided.** A fact row keeps CMS's footnote string exactly as published (`1, 29`, for example), and there is
**no foreign key** from a fact to `dim_footnote`. Where the codes are wanted, they are split at read time:
`CROSS APPLY STRING_SPLIT(footnote_codes, ',')` joined to `dim_footnote`.

**Why.** A row can carry several codes, and codes are short strings (`1`, `29`, `*`, `a`), not numbers. A bridge
table would be a model for something CMS publishes as one cell. Keeping the string preserves what was published
and makes a code the crosswalk does not know visible: the views write `(code not in the footnote crosswalk)`
instead of dropping it.

**Where it is used.** `vw_unplanned_visits`, `vw_hcahps` and `vw_mspb` build `footnote_texts` with an
`OUTER APPLY` that splits, joins and re-aggregates with `STRING_AGG ... WITHIN GROUP (ORDER BY ...)`, ordering
codes numerically. Q10 counts rows per code. The unplanned-visit fact also reads the codes to give a reason: a
suppressed row with footnote 1 is `too_few_to_report`, with footnote 7 is `no_cases`, otherwise the sentinel's own
`not_available` (D42). The check wraps the string in commas (`',1,'`) so that code `1` does not match `10`.

**What it costs.** A query that wants the footnote text has to do the split; this is why the `footnote_texts`
column exists in the views.

### The low-volume flag and peer statistics (M2, M3, M4)

**The flag.** `fact_hrrp.low_volume_flag` is `1` when discharges are below `low_volume_threshold`, `0` when at or
above it, and **`NULL` when discharges are unknown**. CMS withholds the discharge count on rows whose readmission
count is too few to report, yet those rows still carry a ratio. A withheld count is unknown volume, not low volume
(D15), so those rows stay in the peer set.

**One peer set.** Every rank, z-score, percentile, quartile and fence uses the same peer set: hospitals that
report the measure and are **not** flagged low-volume (D36). In `vw_hrrp_scorecard` this is the column
`in_peer_stats`. A low-volume row is shown, flagged, with its ratio, but with `NULL` statistics.

**State peers are not CMS's peer groups.** State peers are same-state hospitals that report the measure for the
same program FY. National peers are all reporting hospitals that are not flagged low-volume. CMS's payment calculation groups hospitals into five
peer groups by their dual-eligible share, and the ratio files do not carry that; the payment file does, and
`vw_penalty` passes it through as published (D51). The two kinds of peer are never mixed, and the views carry a
`rank_basis` column that says which one applies.

**The statistics and their T-SQL:**

| Statistic | Meaning | Technique |
|---|---|---|
| State rank | 1 = lowest ratio among state peers | `DENSE_RANK() OVER (PARTITION BY state, measure, program FY, in_peer_stats ORDER BY ratio)`. Ties share a rank and no number is skipped. Partitioning on `in_peer_stats` is what makes a low-volume row's rank `NULL` |
| z-score | Distance from the state peer mean in sample standard deviations | `(ratio - AVG) / NULLIF(STDEV, 0)`, over the peer set, `NULL` when fewer than `min_peers_for_z` peers |
| National percentile | Share of national peers with a **lower** ratio | `PERCENT_RANK()` x 100 |
| National quartile | 1 = lowest quarter, 4 = highest | `NTILE(4)` ordered by ratio and then CCN, so a tie that straddles a boundary splits the same way every run |
| Tukey fences | Q1 - k x IQR and Q3 + k x IQR | `PERCENTILE_CONT(0.25)` and `(0.75) WITHIN GROUP (ORDER BY ...) OVER (PARTITION BY ...)`; k is `outlier_fence_multiplier`; applied only when the peer count reaches `min_peers_for_z` |

The peer-set column holds the ratio only for peer rows (`CASE WHEN in_peer_stats = 1 THEN ratio END`), so
`AVG`, `STDEV` and `PERCENTILE_CONT` skip the others by the usual rule that aggregates ignore `NULL`.

### Why the published "Compared to National" category and not a home-made one (M10)

For "is this hospital different from the nation", CMS sometimes publishes its own interval and its own comparison
category. Where it does, the repo uses **that**, as published, rather than build a z-score and a label of its own.
In the unplanned-visit file the category is run through a small lookup, `stg.comparison_map` (R11), into five
values (`better`, `no_different`, `worse`, `too_few`, `not_available`), and the original label is **kept**
(`comparison_label`) and is what the dashboard shows. A label not in the map stops the transform, like an unknown
sentinel. In the current release CMS publishes the category and interval for the outpatient measures only (D39);
the readmission rows carry the rate and the counts with "Not Available" as the category (finding F12 counts them),
so for readmissions the comparison to expected rests on the HRRP ratio. Q09 therefore reports how alike the ratio
and the published rate rank hospitals (a correlation) and states that it is not a category; no hospital is labelled
by it. A test (`test_doc_assumptions.py`) fails if a later CMS release changes these facts, so this prose cannot go
stale.

### Critical access hospitals (M8)

Critical access hospitals are paid outside the inpatient prospective payment system and are **not in HRRP**.
Their absence from `dw.fact_hrrp` is expected, not missing data. `dim_hospital` keeps them; `vw_coverage` and Q07
report their absence by hospital type with the reason `critical_access_exempt`. T8 warns if one ever appears in
`fact_hrrp`. The survey and spending files **do** carry them, the spending file with every score withheld, so there
the reason is `present_all_suppressed` (D61) and `critical_access_exempt` is reserved for HRRP and the payment
file.

### System-level figures (M9)

A health system's figure is the **discharge-weighted** mean of its hospitals' ratios, shown next to the simple
mean. It is labelled "descriptive, not a CMS measure", since CMS evaluates hospitals, not systems. Only hospitals
whose discharge count is published can enter the weighted mean, and the view says how many did
(`hospitals_in_weighted_mean`).

---

## 4. The query catalog

Sixteen queries live in [`sql/queries/`](../sql/queries/), named `Qnn_<slug>.sql`. BUILD_SPEC section 9 asks for
Q01 to Q12; Q13 to Q15 were added for the survey, spending and year-over-year material, and Q16 (addendum Phase 10)
for the penalty attribution. Each file starts with a
header comment giving the question, the technique, the grain and the caveats, and declares its **parameters at the
start** as `DECLARE` statements.

### Where parameter defaults come from (D32)

A literal `'WI'` or `2026` typed into a query would drift the moment the scope or the file changed. So defaults are
read from the data and the settings:

| Parameter | Default | Read from |
|---|---|---|
| `@state` | The first state, alphabetically, in the scope | `mart.scope_states`, which reads `states` in `config/settings.yml` |
| `@program_fy` | The newest HRRP program year loaded | `MAX(program_fy)` over `dw.fact_hrrp`, or `current_hrrp_fy` in `mart.scope_settings`, which is the same value |
| `@min_peers`, `@min_pairs` | `min_peers_for_z` | `mart.scope_settings` (from `settings.yml`) |
| `@k` | `outlier_fence_multiplier` | `mart.scope_settings` |
| `@threshold` | `low_volume_threshold` | `mart.scope_settings` |
| `@condition` (Q02, Q05) | `'HF'` | A literal. It is a choice of which condition to look at, not a quantity in the data; change it at the start of the file |

`national` is a reserved word in T-SQL, so no query uses it as an alias.

### How to run one query on its own

```bash
make query Q=Q08            # any catalog id; LIMIT=20 prints the first 20 rows of each result set
```

`make query` calls `hqbi query` ([`src/hqbi/query.py`](../src/hqbi/query.py)), which resolves the id to the file in
[`sql/queries/`](../sql/queries/), splits it on `GO` exactly as the transform runner does, runs the batches in order
and prints every result set as a plain text table with its row count. A file name (`Q08_robust_outliers.sql`) or a
path to any `.sql` file works too, and an unknown id lists the catalog. The queries declare their parameters at the
top and take no arguments; to change one, edit the `DECLARE` line and run again. To run **all** of them as a check,
`.venv/bin/python -m pytest -q tests/test_t10_queries.py` (T10: every query file runs standalone and returns at least
one row). The file text can also be pasted into any SQL client pointed at the `hqbi` database.

### Q01 State rank

- **Business question.** How do a state's hospitals rank on each of the six HRRP measures?
- **How the SQL answers it.** It selects the state's reported ratios for the current program FY, then ranks them
  within each condition with `DENSE_RANK() OVER (PARTITION BY condition_code, in_rank ORDER BY err)`. A second window,
  `SUM(in_rank) OVER (PARTITION BY condition_code)`, gives the peer count beside every rank so a rank is never read
  without its denominator.
- **Parameters.** `@state`, `@program_fy`.
- **Watch for.** Rank 1 is the **lowest** ratio. Ties share a rank. A low-volume row is listed with its ratio and
  flags but has a `NULL` rank, because `in_rank` is part of the partition. The `rank_basis` column says these are
  state peers, not CMS peer groups.
- **Rules.** M1, M2, M3, M4 (rank); D36 (one peer set).

### Q02 State outliers by z-score

- **Business question.** Which hospitals are statistical outliers on one condition among their state peers?
- **How.** A CTE restricts to the peer set (same state, reported ratio, not low-volume). The select then uses
  empty-`OVER ()` window aggregates, `AVG(err)` and `STDEV(err)`, over the whole peer set to compute
  `(err - AVG) / NULLIF(STDEV, 0)`. `NULLIF` guards a zero spread; a `COUNT(*) OVER ()` guard returns `NULL` when
  fewer than `min_peers_for_z` hospitals report. `outlier_2sd` flags an absolute z of 2 or more.
- **Parameters.** `@state`, `@program_fy`, `@condition` (default `HF`), `@min_peers`.
- **Watch for.** A z of 2 means two sample standard deviations above or below the state peer mean. It is a
  statistical statement, not a CMS judgement and not a rating. With few peers the standard deviation is unstable,
  which is why the guard exists.
- **Rules.** M2, M3, M4, D36.

### Q03 National position

- **Business question.** Where does each hospital sit nationally on each measure?
- **How.** The ranking windows run over **every** reporting hospital in the country that is not flagged low-volume,
  for the same measure and program FY, and the state filter is applied **afterwards**: `PERCENT_RANK()` for the percentile and `NTILE(4)` for the
  quartile, ordered by ratio and then CCN so a tie that straddles a quartile boundary splits the same way each run.
  `COUNT(*) OVER (PARTITION BY measure_key)` gives the national peer count.
- **Parameters.** `@state`, `@program_fy`.
- **Watch for.** The percentile is the share of national reporting hospitals with a **lower** ratio; quartile 1 holds
  the lowest ratios and 4 the highest. Hospitals tied on a ratio share a percentile. National peers are all
  reporting hospitals that are not flagged low-volume (M2), not how CMS groups hospitals for payment. This is the query that most clearly shows why the
  warehouse is national (section 3).
- **Rules.** M2, M3, M4, D36.

### Q04 Hospital pivot

- **Business question.** What does each hospital look like across all six measures in one row?
- **How.** Conditional aggregation: `MAX(CASE WHEN condition_code = 'AMI' THEN ratio END)` once per condition turns
  the six rows per hospital into six columns, with `SUM(CASE ...)` counts of measures reported, above 1.0 and
  low-volume. `GROUP BY` hospital.
- **Parameters.** `@state`, `@program_fy`.
- **Watch for.** A `NULL` cell is a suppressed or not-reported result, not a zero. Compare counts above 1.0 only
  between hospitals with similar `measures_reported`. Unlike the peer statistics, this pivot does **not** drop
  low-volume rows; it counts them in `measures_low_volume` so they stay visible.
- **Rules.** M1, M2.

### Q05 System comparison

- **Business question.** How do health systems compare on one condition?
- **How.** `GROUP BY` health system with the discharge-weighted mean, `SUM(ratio x discharges) / SUM(discharges)`,
  next to `AVG(ratio)`, and counts of hospitals with rows, reporting and in the weighted mean. The same expression is
  in `mart.vw_system_scorecard`.
- **Parameters.** `@state`, `@program_fy`, `@condition` (default `HF`).
- **Watch for.** System figures are descriptive, **not a CMS measure** (M9). The weighted mean only uses hospitals
  whose discharge count is published, and `hospitals_in_weighted_mean` says how many. Until the H2 review is done
  every hospital may sit under `Unreviewed`, which then shows as one row (D28). This query does not exclude
  low-volume rows from the means.
- **Rules.** M9, D26, D28.

### Q06 Small volumes

- **Business question.** Which results rest on small volumes?
- **How.** A threshold filter against `low_volume_threshold`, summarised per condition: how many rows have a ratio,
  how many have a published discharge count, how many are low-volume, and the share of low-volume rows among rows
  with a known count (`NULLIF` against a zero denominator), plus the smallest and largest discharge counts.
- **Parameters.** `@state`, `@program_fy`, `@threshold`.
- **Watch for.** A `NULL` discharge count is **unknown** volume, not low volume: CMS withholds the count when the
  readmission count is too few to report, and those rows still carry a ratio (`ratio_with_unknown_volume`). The
  column `low_volume_with_ratio` shows how many low-volume rows carry a ratio at all.
- **Rules.** M2, D15.

### Q07 Coverage gaps

- **Business question.** Which hospitals have no HRRP data for the current program year, and why?
- **How.** An **anti-join**: `dim_hospital LEFT JOIN fact_hrrp ... WHERE f.hospital_key IS NULL`, with the program
  FY in the `ON` clause (so a hospital present only in an earlier year is correctly absent), grouped by hospital
  type. The reason is derived from the type: `critical_access_exempt` or `not_in_file`. A `UNION ALL` adds the CCNs
  that the HRRP file carries and the general-information file does not, taken from `dw.reject_fact_hrrp`, with the
  reason `not_in_hospital_file`. `STRING_AGG(... ) WITHIN GROUP (ORDER BY ...)` lists the ids.
- **Parameters.** `@state`, `@program_fy` (taken from `current_hrrp_fy`).
- **Watch for.** Critical access hospitals are outside HRRP by design (M8): their absence is expected, not missing
  data. Hospitals in the second block are never given a placeholder dimension row.
- **Rules.** M8, D30, D34, D58.

### Q08 Robust outliers (Tukey fences)

- **Business question.** Which hospitals fall outside the Tukey fences on a measure, among state peers?
- **How.** `PERCENTILE_CONT(0.25)` and `(0.75) WITHIN GROUP (ORDER BY ratio) OVER (PARTITION BY condition_code)`
  give each condition's quartiles over the peer set. Fences are `Q1 - k x IQR` and `Q3 + k x IQR`. A second CTE
  flags rows above or below, and the final select aggregates per condition and lists the offending hospitals with
  `STRING_AGG`.
- **Parameters.** `@state`, `@program_fy`, `@k`, `@min_peers`.
- **Watch for.** Below `min_peers_for_z` peers the row says "too few peers for fences" and flags nothing. A
  hospital outside a fence has a ratio unusual for its state peers; that is a statistical statement, not a rating.
  The two `STRING_AGG` lists use the same ordering because SQL Server allows one `WITHIN GROUP` ordering per scope
  (a comment in the file says so). The same fences are on `vw_hrrp_scorecard` as `state_lower_fence`,
  `state_upper_fence` and `state_tukey_outlier`.
- **Rules.** M2, M3, M4, D36.

### Q09 HRRP ratio against the published readmission rate

- **Business question.** Do HRRP excess readmission ratios and CMS's published 30-day readmission rates rank
  hospitals alike?
- **How.** Two CTEs, one per fact, joined with a **`FULL OUTER JOIN`** on hospital and condition so a hospital
  present on one side only stays visible. The unplanned side is restricted to `READM[_]30[_]%` measures, because
  `condition_code` is not unique across families (a bare condition join would multiply rows). Per condition it counts
  pairs with both, one or neither statistic, and computes a **Pearson correlation from plain aggregates**
  (`SUM(x)`, `SUM(y)`, `SUM(x*y)`, `SUM(x*x)`, `SUM(y*y)` in the textbook formula), plus the mean rate on either
  side of ratio 1.0.
- **Parameters.** `@state`, `@program_fy`, `@min_pairs`.
- **Watch for.** BUILD_SPEC asks about CMS's comparison category; the release does not publish one for these rows
  (D39), so the correlation stands in as a description of how alike two statistics rank hospitals. It is `NULL` below
  `min_peers_for_z` pairs. The two statistics cover different windows (both shown) and are built differently; the
  query labels no hospital.
- **Rules.** M10, D36, D38, D39, D43.

### Q10 Footnotes

- **Business question.** What is suppressed, and under which footnote?
- **How.** A `UNION ALL` of the four fact tables' footnote strings, each with a `not_reported` flag, then
  `CROSS APPLY STRING_SPLIT(footnote_codes, ',')` to one row per code, then a `LEFT JOIN` to `dim_footnote` for the
  text. Rows with no footnote are counted as `(none)`. Grouped by dataset and code.
- **Parameters.** `@state`.
- **Watch for.** A row with two codes counts once per code. The HRRP block reads the current program FY only. The
  HCAHPS survey-count footnote (on the hospital-level counts) is not counted here. A code the crosswalk does not
  know shows as `(code not in the footnote crosswalk)`.
- **Rules.** R7, D14, D42, D62.

### Q11 Payment reductions

- **Business question.** Who carries a payment reduction, and how large is it?
- **How.** A select over `mart.vw_penalty`, whose ranks come from `DENSE_RANK() OVER (PARTITION BY state, program_fy
  ORDER BY penalty_pct DESC)` (rank 1 = largest reduction in the state), `PERCENT_RANK()` for the national position
  and `PERCENTILE_CONT(0.5)` for medians. The query adds a cap check (factor 0.97 is the 3% maximum) and a check
  that CMS's published percentage equals `(1 - factor) x 100` to within rounding.
- **Parameters.** `@state`.
- **Watch for.** The penalty is a **percentage** of base operating DRG payments; the files carry no payments and no
  dollar figure is computed. Two program years are listed and labelled in `fy_label`; the newer year has no ratio
  file loaded, so nothing here joins a factor to a ratio of another year (M7). The two years differ in data period and
  population (M5), so they are listed, not trended.
- **Rules.** M5, M6, M7, D45, D47, D52, D54.

### Q12 Reconciliation

- **Business question.** Did every row survive the pipeline?
- **How.** One `UNION ALL` branch per source, each a list of scalar `COUNT(*)` subqueries: raw, staged, staging
  rejects, warehouse, warehouse rejects, and two `unexplained_*` columns that are the raw-minus-staged-minus-rejected
  and the staged-minus-warehouse-minus-rejected differences. The HRRP and payment sources are split by file or
  program year because several raw tables share one staging table.
- **Parameters.** None.
- **Watch for.** Both `unexplained` columns must be zero for every source. This is the one query the pipeline runs
  itself: `hqbi transform` runs it last and stops if any `unexplained*` column is non-zero. A new program year needs a
  new branch here and a block in `vw_data_quality` (D63).
- **Rules.** R12, T5, D33, D63.

### Q13 HCAHPS star ratings

- **Business question.** How do the state's hospitals rate on the survey's star measures?
- **How.** A conditional-aggregation pivot over `mart.vw_hcahps`, one column per star measure (`MAX(CASE WHEN
  measure_id = ... THEN value END)`), with counts of star measures reported and in the file and the hospital-level
  survey counts. The ids are listed because a pivot has to name its columns; staging recognises the star measures by
  suffix, so a new star measure would reach `vw_hcahps` without appearing here (the header says so).
- **Parameters.** `@state`.
- **Watch for.** Stars are CMS's 1 to 5 summary of the linear scores and are published only for hospitals with enough
  completed surveys. A `NULL` is a **withheld** rating, not a low one. Stars are patient-reported experience, not
  clinical outcomes.
- **Rules.** M11, D60.

### Q14 Spending beside readmissions

- **Business question.** How does Medicare spending per beneficiary sit beside each hospital's readmission results?
- **How.** Starting from `mart.vw_hospital` (one row per in-scope hospital), three `LEFT JOIN`s: to `vw_mspb`, to a
  derived table that aggregates the current-FY `vw_hrrp_scorecard` rows per hospital (measures reported, measures
  above 1.0), and to the summary star in `vw_hcahps`. Hospitals with no score sort last.
- **Parameters.** `@state`; the HRRP year is `current_hrrp_fy`.
- **Watch for.** Three statistics on three **different periods and populations** (the spending calendar year, the
  HRRP performance period, the survey year) sit on one row for reading side by side. Nothing is inferred from one to
  another. A critical access hospital is listed with its score withheld, with the reason shown. MSPB 1.0 is CMS's
  national median, which is not the same number as the `national_median` column.
- **Rules.** M11, D61.

### Q15 Year over year

- **Business question.** How did each hospital's ratios move from the prior program year?
- **How.** The work is in `mart.vw_hrrp_trend`: `LAG(ratio) OVER (PARTITION BY hospital, measure ORDER BY
  program_fy)` (and `LAG` of the year, the period, the discharges, the flag and both medians) puts the prior year on
  the same row. Q15 filters that view to the current program FY and orders by change.
- **Parameters.** `@state`, `@program_fy` (from `current_hrrp_fy`).
- **Watch for.** A change is computed **only when both years report**. A ratio that appears or disappears is a change
  in reporting, not in readmissions; `change_status` says which of `first_year_held`, `neither_year_reported`,
  `current_year_not_reported`, `prior_year_not_reported`, `rose`, `fell` or `unchanged` applies. `method_break_flag`
  marks a pair that straddles the M5 method change; no loaded pair does, and the flag is there for when one does.
- **Rules.** M5, D58, D59, T15.

### Q16 Penalty contribution

- **Business question.** Which condition accounts for a hospital's payment reduction?
- **How.** The six rows of `mart.vw_penalty_measure` for one hospital and one program FY, each with its M12
  contribution; the share is a windowed `SUM() OVER (PARTITION BY hospital, program FY)` of the uncapped sum, the
  order is `ROW_NUMBER()` by contribution descending with `condition_code` as the tie-break, and the row is joined
  to `mart.vw_penalty` for the published reduction, the recomputed one, the residual and the match flag. A second
  result set reconciles the state's hospital-years per program FY: how many match within the tolerance, how many
  are not recomputable, the largest absolute residual, how many bind the cap.
- **Parameters.** `@program_fy` (the newest in the view), `@hospital_id` (the in-scope hospital with the most
  contributing conditions in that year, then the largest uncapped sum, then CCN: a default with several rows to
  attribute, not a ranking of hospitals).
- **Watch for.** Contributions are percentage points of **that hospital's** base operating DRG payments: no
  dollars, and never added or averaged across hospitals (M12 rule 6). When the cap binds the bars are shown
  uncapped and the shares are shares of the uncapped sum. The published factor is the fact; the recomputation is
  the check (M6). A withheld input on a Y row above the median leaves the whole recompute `NULL`, shares and
  ranks included; a Y row at or below the median contributes 0 whatever its ratio (D69).
- **Rules.** M6, M7, M12, D52, D68, D69, T18.

---

## 5. The findings and the README

A **finding** is a query whose output becomes a sentence or a table in [FINDINGS.md](FINDINGS.md). Each lives in
[`sql/findings/Fnn_<slug>.sql`](../sql/findings/) and starts with directive comments that `findings.py` reads:

| Directive | Meaning |
|---|---|
| `-- title:` | The section heading in FINDINGS.md. Required |
| `-- template:` | A sentence with `{column}` placeholders, rendered once per result row. If absent, the result is a table |
| `-- note:` | A caveat line printed under the section in italics |
| `-- readme:` | `yes` (every sentence also goes to the README), `first` (only the first), or `no` (the default) |

`make findings` runs every `F*.sql` against the database, fills each template from the result row, and writes
FINDINGS.md. Numbers are formatted in Python (thousands separators, `n/a` for `NULL`, yes/no for bits) but never
computed there. Integer columns whose name ends in `_fy`, `_year`, `_id`, `_code`, `_key` or `zip` print **without**
thousands separators, since they are labels and not counts; the rule is why a count column must not be named, say,
`rows_with_code`, and a unit test scans the findings for that mistake.

**Why no number is typed by hand (C4).** A number typed into prose goes stale the first time a CMS file refreshes,
and nothing says so. Here the sentence is a template and the numbers are columns of a query result, so the document
and the data cannot disagree; the next `make findings` rewrites it. The hand-written documents (this one, the
METHODOLOGY, the README prose) carry **no** statistics at all and point at a finding by its heading instead.
Where a hand-written sentence states a fact about the data (for example, "CMS publishes the comparison category for
the four outpatient measures only"), a test asserts it (section 6), so the sentence cannot silently go stale.

### The request log (Phase 11)

[REQUESTS.md](REQUESTS.md) is the step before a query: five illustrative requests, each from a role (never a named
person or organization, C2), turned into a definition the requester could agree to. Every entry has the same six
parts: the request as asked, two to four questions back (which hospitals, compared with whom, which period, rate
or ratio), the agreed definition, what answers it (a query of section 4, a mart view, a build-sheet visual), the
caveats by rule code, and what this data cannot answer. The fifth entry declines part of its request: a patient
experience score and a readmission ratio come from different periods and populations, so they are shown side by
side and no association is computed (M11). The file holds no number from the data (C4): it names the query that
holds the number, and T19 checks that every query, view, column, value, rule code and visual it names exists and
that no digit appears outside those reference tokens, so a count or a year cannot slip in.

### The three README sentences

The README has three marked blocks (`status`, `findings` and `sources`, each between `<!-- hqbi:<name>:start -->`
and `<!-- hqbi:<name>:end -->`), and `findings.py` rewrites the text between the markers and nothing outside them. The `findings` block must hold **exactly three**
sentences: BUILD_SPEC section 16 asks for three findings in the README, and `write_findings` stops with an error
if the count is anything else, or if a finding marked for the README returns no rows (the README would lose
a finding). With the directives as they are today, the three come from F02 (`readme: yes`, one sentence), F13
(`readme: first`) and F15 (`readme: first`). F13 and F15 render one sentence per condition and per program year
respectively, and `first` takes the first row of an ordering the SQL chose (D43, D54), so the data decides which
sentence appears. All other findings are `readme: no`, and appear only in FINDINGS.md.

Every README block and FINDINGS.md is prepared **before** either file is written, so a missing marker leaves both
files untouched. The `status` block (rows by layer) is read from `mart.vw_data_quality`, and the `sources` block
from `data/manifest.json` and `config/datasets.yml`.

A finding may legitimately return no rows (T10 allows this for findings, because, for example, there may be no
outlier); the document then says "No rows."

Phase 10 adds F22 (how many hospital-years recompute within the tolerance, in scope and nationally, with the
largest residual) and F23 (per program FY and condition: hospitals where it is the top contributing condition,
hospitals with any contribution, the median contribution among them). Both are `readme: no`, so the README
keeps its three sentences; F23 deliberately has no total row, because contributions are never added across
hospitals (M12 rule 6).

---

## 6. What the tests protect

`make test` runs the whole pytest suite against the database. Most tests read the database, so they check the
**built** result, not the code in isolation. Tests T8, T11 and T13 are warning-level: pytest has no warn outcome,
so they pass and print a Python warning with the detail (D29); they are marked `warn` in `pyproject.toml`.

| Test | What it protects |
|---|---|
| **T1** | Every raw CSV header equals `expected_headers` in `datasets.yml`; a mismatch prints the diff (also enforced at load time, before any table is dropped) |
| **T2** | Every facility id in staging and the warehouse is exactly six characters of digits or capital letters, never shorter |
| **T3** | No sentinel text remains in any typed numeric column; no unmapped non-numeric value in raw; a reason exists exactly where a value is `NULL` |
| **T4** | Natural keys are unique in every staging and warehouse table; reject row numbers are unique within a file |
| **T5** | Reconciliation: `raw = stg + rejects` and `stg = dw + rejects` for every source |
| **T6** | Exactly six HRRP measures; the program FY parsed from the file name is plausible; the payment measure rows cover the six conditions |
| **T7** | Every fact row joins to every dimension: no orphan keys |
| **T8** (warn) | No critical access hospital appears in `fact_hrrp`; if any do, they are listed (M8) |
| **T9** (release) | No in-scope hospital is `Unreviewed`; enforced under `RELEASE=1`, otherwise reported (H2) |
| **T10** | Every `Qnn` query runs standalone and returns at least one row; every finding query runs |
| **T11** (warn) | Ratios and spending scores within a sanity band, penalty factors between 0.97 and 1.0, survey values within their published ranges |
| **T12** | Idempotency: the rebuild, run twice, gives identical counts and export hashes, ignoring the load timestamp (D33) |
| **T13** (warn) | The in-scope hospital count is inside the band in `settings.yml` |
| **T14** | A payment factor and a ratio never share a row unless the program FY matches (M7), on the view's data and structurally for every mart view |
| **T15** | The year-over-year view compares a hospital's measure only with its own prior year, computes a change only when both report, flags the method break exactly as `settings.yml` places it, keeps single-year findings on the current FY, and partitions scorecard statistics per program FY (Phase 7) |
| **T16** | Repository hygiene for the release gate: nothing under `private/` or `data/raw/` and no `.env` is tracked, and no term from the owner's own list (`private/H6_TERMS.txt`, H6) appears in a tracked text file; without the list the term check is skipped, with a warning under `RELEASE=1` |
| **T17** | The H2 review worksheet: the name-group hint rule, one row per in-scope hospital sorted by CCN, decisions kept on a re-run, orphan rows reported, the apply step's rejections (missing date or source, `Unreviewed`, `Independent` without `owner_review`), other overrides kept, the hint never written to the map, and (with Chrome) the preview's system select disabled iff one system is exported (Phase 9) |
| **T18** | The M12 recomputation: the cap constant agrees between the warehouse (0.97) and the mart (3) and is written once; every in-scope hospital-year recomputes within `settings.penalty_recompute_tolerance_pct` with no withheld input (fail); nationally every recomputable hospital-year matches (fail) and the withheld-input class is listed (warn, D69); the two exported views agree with the helpers and each other (sums, shares, ranks, top condition); Q16 runs; five labelled synthetic hospital-years in a rolled-back transaction pin a tie (with its ratio withheld), a binding cap, no indicator, a withheld input and an out-of-tolerance residual (Phase 10) |
| **T19** | [`REQUESTS.md`](REQUESTS.md) carries its label line verbatim; every query, view, column, data value, rule code, build-sheet visual, setting and path it names exists; it holds no percentage, no decimal and no digit outside the reference tokens (C4); five entries, each with the six parts and two to four questions back; RQ5 declines part of its request (addendum Phase 11); a fenced Mermaid block is skipped by the backticked-name check only, the digit rule still reads it |
| **T20** | `vw_hospital_summary`: one row per hospital in `vw_hospital` for the current program FY; every count equals the aggregate of `vw_hrrp_scorecard` for that year; lowest ≤ highest and both are the scorecard's extremes with `condition_code` as the tie-break; `hrrp_status` is the coverage reason; no penalty column (M7); the top condition's share on `vw_penalty` equals the rank-1 share in `vw_penalty_measure` (D71); the summary templates in the build sheet, the DAX measure and the preview carry no judgement word and share their fixed phrases (addendum Phase 12) |

T1 to T14 are the BUILD_SPEC section 11 tests. T15 was added with the year-over-year view, T16 with the release
gate, T17 with the review worksheet, T18 with the M12 recomputation, T19 with the request log and T20 with the
hospital summary (addendum Phases 9 to 12); all six are in the suite and in this table.

The addendum's T21, a rerun of the peer statistics and the recomputation in R, has no file: Phase 13 was skipped
because R is not on the build host and T18 already checks the recomputation against the factor CMS published, an
external value, for every in-scope hospital-year (D73). Nothing reads R's output, so the script can be added later without touching the suite.

### The edge-case tests and what a synthetic row may be

Staging rules cannot be proved on real data alone, because the real files do not contain every malformed case.
[`tests/test_stg_edge_cases.py`](../tests/test_stg_edge_cases.py) therefore appends a few **synthetic** rows to
the raw tables **inside one transaction**, reruns the staging SQL on that connection, asserts what the rules did
(rejected, padded, stopped with a readable error on a duplicate or an unknown sentinel), and **rolls the
transaction back**. SQL Server rolls back DDL as well, so the database is as it was; one test then checks that no
synthetic row survived and that every table's row count is unchanged.

The rule (rule 5 in BUILD_SPEC section 0 and in [CLAUDE.md](../CLAUDE.md): never invent data) is that a synthetic row is allowed **only** in `tests/`,
only as a clearly labelled edge case, and never reaches `data/`, the warehouse, an export or a document. The same
applies to the unit tests with made-up CSV text (the profiler, the reader, the catalog with a fake HTTP session, the
seed-map helpers): they have no database and write nothing real.

### The assumption tests

Some hand-written documents state facts about CMS's files. The assumption tests turn those sentences into
assertions, so a CMS release that changes the facts breaks the build and leaves no stale prose:

- [`test_doc_assumptions.py`](../tests/test_doc_assumptions.py): the unplanned-visit category and interval exist for
  the outpatient measures only (D39, M10).
- [`test_t18_penalty_recompute.py`](../tests/test_t18_penalty_recompute.py): the M12 recomputation, as in the table
  above; it reads `mart.penalty_recompute` and the exported views, recomputes nothing on its own, and rolls back
  its synthetic rows.
- [`test_penalty_assumptions.py`](../tests/test_penalty_assumptions.py): the published reduction percentage equals
  `(1 - factor) x 100`; the payment-file ratio equals the catalog ratio where both report; the penalty indicator
  follows the published rule up to ties; no critical access hospital is in the payment file; the two program years
  are the ratio file's year and the newest; the blank pneumonia cells in one year coincide with "no eligible
  discharges".
- [`test_hcahps_assumptions.py`](../tests/test_hcahps_assumptions.py): the three measure types by suffix; the value
  sits in exactly the column its type names; every hospital carries the full set of measures; a question's answer
  percentages sum to one hundred where all are published; survey counts are hospital-level.
- [`test_mspb_assumptions.py`](../tests/test_mspb_assumptions.py): one measure, one period; scores are positive
  ratios around one; critical access hospitals are in the file without a score.

The remaining tests guard the machinery: the export format and hash, the findings renderer (including a
scratch-copy render of every finding), the committed exports against a fresh export, the seed files, the fixtures
against the manifest, the YAML files, the `GO` splitter, and the config.

---

## 7. The dashboard

The dashboard is built **by hand** from [`bi/DASHBOARD_BUILD_SHEET.md`](../bi/DASHBOARD_BUILD_SHEET.md), in the
BI tool named by `bi_tool` in `config/settings.yml`. No dashboard file is committed; the sheet, plus the measures in
[`bi/measures.dax`](../bi/measures.dax) (with tool-neutral definitions in [`bi/measures.md`](../bi/measures.md)), is
the specification. Screenshots are saved to [`bi/screenshots/`](../bi/screenshots/) as step H4; until then that
folder holds renders of the preview described next.

### The rendered preview

Because the BI tool cannot run on the build host, and because the design should be readable without it, the
repository carries a **rendered preview** of the three pages: one static HTML page, [`bi/preview/index.html`](../bi/preview/index.html),
written by `make preview` ([`src/hqbi/preview.py`](../src/hqbi/preview.py)) from the committed exports and published
to GitHub Pages by [`.github/workflows/pages.yml`](../.github/workflows/pages.yml). The page embeds the rows the
sheet's visuals need, typed the way the sheet's Power Query step types them (identifiers stay text, a blank is
null), and computes every card, colour, reference line and footer in the browser, the same arithmetic as the DAX
measures. It has the sheet's slicers as filters (with Reset filters on every page), its tooltip wording, a table view under every chart, a light and
a dark palette, the sheet's own checks (§7) computed live on page 3, and deep links in the URL hash
(`#page=2&hospital=<CCN>`). Page 1 opens with three findings sentences computed for the selection (how many reporting
hospitals are above expected, with a ratio of exactly 1.0 counted at expected; the selection's median beside the
state median the warehouse computed; how many ratios have a published discharge count). Page 2 shows the published
reduction first and the recomputed one beside it with the residual and the tolerance it was judged against, read
from `exports/vw_scope_settings.csv` (one row of the thresholds, from the same run as the other exports). Page 3 gives
each source one of four reconciliation states, and a missing layer count is "Check unavailable", never a pass.
These sentences and states are checked in a headless Chrome by `tests/test_preview_dom.py`, which builds pages from
patched copies of the exports for the edge cases (a ratio of exactly 1.0, no reporter, a removed layer count).

The page opens in a **Business** view (plain labels: "Heart failure", "Hospitals selected", "Are all source records
accounted for?"; identifiers, source files and method references out of the way) and switches to a **Technical** view
(CMS measure ids, source files, the M and D references, calculation details, layer names) at the top or with
`view=technical` in the hash. One display dictionary in the template maps each label, code, coverage reason,
mapping source and layer name; an unknown code falls back to the source's own label; database names, export keys
and the visual 18 sentence templates never change (D75, ADR 0005 amendment). The title names the subject, the
subtitle still says it is a rendered preview of the build sheet and not the dashboard file, and "About this report"
holds the full disclosure; the DOM tests read both views.

"Why these counts?" under the page 1 tiles walks from the hospitals selected to the published ratios to the plotted
points and names every hospital left out at each step with its reason (the scorecard's own reason, else the coverage
reason, else "needs review"), each name a link to its profile; the equations are printed so the steps reconcile by
eye. The profile answers "how has this hospital changed?" from the current-FY row of `vw_hrrp_trend`: both
measurement windows and their overlap in months, both ratios, discharges and state medians, and the signed change only
when both ratios exist and the method did not change between the years (M5); otherwise the card says "Change not
stated" and why. A critical access hospital's profile opens with the coverage explanation (M8) and every blank row
carries its reason. The visits, payment and survey/spending visuals sit in three expandable sections under the fixed
summary; the star tile counts the hospitals that share the rating instead of ranking them (D76).

The data quality page is written for the person asked "why is this hospital missing?" (D77): it opens with the
question, every card carries a scope chip (Selected hospital, Statewide, Full source files), the hospital a viewer
came from leads with its coverage reason per file and a way back, coverage and the unmatched source ids come before
the counts, four tiles summarise the reconciliation, every source row can show its calculation (both equations with
the counts, differences first, the CMS refresh date), and "How was this checked?" names the source, calculation and
scope of each check, with `vw_coverage` (Q07 is its HRRP-only form), `vw_data_quality`/Q12, `vw_hrrp_trend`/Q15 and `vw_penalty_measure`/Q16
in the Technical view. Browser checks compute from the exports; the warehouse tests are separate.

On a tablet (D78) a tap pins a chart mark's tooltip with a Close button (Escape or a tap elsewhere releases it and
focus returns to the mark), every control shows a visible focus ring, focus and open panels survive a filter, view,
theme or orientation change, a panel that opens redraws its charts at their real width, a table that overflows its box says it
scrolls, controls are at least 44 px tall under a coarse pointer, and at landscape heights the spacing is compact so
the findings and the first chart heading fit the opening screen. The DOM tests measure these in a headless Chrome
at 1280 by 800, 1024 by 768 and 800 by 1280; a test also checks the page loads nothing from the network.

It is labelled, on the page and in the README, as a preview of the sheet and not as the dashboard file; the
hand-built dashboard stays the owner's step. Nothing on it is typed: a test fails when the committed page differs
from a fresh render of the exports, and the Pages workflow refuses to publish a page that differs from the
committed one. The decision record is [ADR 0005](adr/0005-rendered-preview-beside-the-hand-built-dashboard.md)
and the deviation is D67.

### Why the exports need no database

The dashboard reads the CSVs in [`exports/`](../exports/), one per `mart.vw_*` view. That works because the views
**precompute** every comparison value a visual needs: state rank, z-score, fences, state and national medians,
percentiles, quartiles, the prior year beside the current one. The BI tool only filters, lays out and formats. It
recomputes no peer statistic. The export is deterministic (every column sorted, text always quoted, `NULL` empty,
bits as 1 or 0), so a committed file changes only when the data does, and a text-typed CCN keeps its leading zeros.

### Three pages

1. **State overview.** "Which hospitals have more readmissions than expected?" Cards for hospitals in scope,
   reporting, the share above 1.0 and the median ratio; a bar chart of ratios with a constant line at 1.0; a
   scatter of ratio against discharges (small volumes scatter more, M2) with a card for reported ratios whose
   discharge count is withheld; a per-condition table; and the peer-group note (M3).
2. **Hospital and system drill-down.** "How does this hospital compare with its peers?" A hospital slicer, a
   hospital card (with the mapping source visible), the six measures with rank, percentile, z-score and
   `rank_basis`, the unplanned-visit table exactly as CMS publishes it, the footnote texts, the penalty block, the
   survey summary star and the spending score.
3. **Data quality and coverage.** "What is in this data, and what is not?" The row counts by layer (Q12), source
   files and load time, the program year and period cards, coverage by hospital type and reason, results by
   reporting status, volumes behind the ratios, the M5 note, and the year-over-year chart and table.

Every page has a footer card whose text is built by a measure from the data (program FY, period), so nothing is
typed; every ratio visual has a reference line at 1.0; the colour scale is diverging and centred on 1.0, with a
label or a line behind every colour cue.

### The Is Current FY filter

`vw_hrrp_scorecard` and `vw_system_scorecard` hold two program years. The build sheet adds a calculated column,
`Is Current FY`, equal to 1 where the row's `program_fy` is the maximum in the table, and a **page-level filter**
`Is Current FY = 1` from each table on every page. Every single-year visual then reads the current year, and the
year is never typed, the same principle as `current_hrrp_fy` in SQL. Two visuals on page 3 read `vw_hrrp_trend`
instead, which is where two years are meant to meet, and they keep both.

### Hospital-level guards in the measures

Some quantities are only meaningful for one hospital and, for a payment factor, one program year. The measures
refuse to compute otherwise:

- `Penalty Contribution`, `Penalty Uncapped %`, `Penalty Recomputed %`, `Top Contributing Condition`, `Contribution
  Title` and `Recompute Note` (Phase 10, M12) use the same guard: visual 16 draws the per-condition contributions
  in one colour (a magnitude, not the diverging ratio scale) and visual 17 shows the recomputed reduction with a
  caption that says "matches", gives the residual, or names the uncapped sum "before the 3% cap"; the published
  value in visual 8 is never replaced.
- `Penalty Factor` returns a value only when `HASONEVALUE` is true for both the hospital id and the program FY in
  the filter context, so it can never be summed or averaged across hospitals. `Penalty %`, `Penalty At Cap` and
  the what-if measure are blank until one hospital and one year are chosen.
- `Summary Star` and `MSPB Score` use `HASONEVALUE` on the hospital id for the same reason: a star or a spending
  score is never averaged across hospitals.

### The what-if parameter

The one source of dollars is a **what-if parameter**, "Assumed Base Operating DRG Payments", created in the BI tool
(a number the viewer types or slides). The measure `What-if Penalty $` multiplies that number by `(1 - factor)`, and
the card is labelled as a what-if. The page text says the CMS files carry no payments (M6). Dollars never come
from a data column.

### The M5 marker is drawn from the flag

On the year-over-year chart, the marker is a constant line on the year axis between `[Last FY Before Break]` and
`[First FY After Break]`, drawn only when `[Years Straddle Break]` is 1, which is a count of `method_break_flag = 1`
rows in `vw_hrrp_trend`. `[Last FY Before Break]` is read from the **rows that carry a break note**, because the
setting itself is not in any export. With both loaded years before the break the measure is blank and the marker is
absent, and finding F21 says the same in words. The marker is therefore data-driven end to end: settings, then
`mart.method_breaks`, then the flag, then the line.

### Relationships that are deliberately absent

The build sheet's model view relates each view to `vw_hospital` and to a measure list, and **never** relates
`vw_penalty` or `vw_penalty_measure` to `vw_hrrp_scorecard` (a model relationship would let a newer factor sit next
to an older ratio, which M7 forbids), nor `vw_hcahps` or `vw_mspb` to the ratio views (they meet through
`vw_hospital` only, and no visual combines a star, a spending score and a ratio by value, M11).
`vw_data_quality` is unrelated and stands alone on page 3. The "Checks before saving" list at the end of the sheet
ties the dashboard back to the exports and to FINDINGS.md.

---

## 8. Where the data overrode the spec

[DEVIATIONS.md](DEVIATIONS.md) is the log of every place the data or the environment differed from
[BUILD_SPEC.md](../BUILD_SPEC.md). The rule from the spec is that **the data wins**: when a profile of the real
files contradicts what the spec assumed, the repo follows the data and writes down what the spec said, what was
found and what was done, with a number (D01, D02, and so on). The entries are of a few kinds:

- **Environment.** The container runtime, the SQL driver and the host firewall: the spec's driver could not be
  installed without root, so another driver is used (D02), and a host networking override is needed on this machine
  (D17).
- **Source shape.** Files that did not look the way the spec expected: the supplemental payment files are workbook
  tabs in archives outside the data catalog (D12, D45), they write a `.` for "no eligible discharges" (D46), and
  they use thousands separators inside quoted counts (D49).
- **Missing or surprising values.** The discharge count is withheld on rows that still carry a ratio, so a low-volume
  flag needs a third state, `NULL` (D15), and some measure files carry hospitals that the general-information file
  does not (D30).
- **Features the spec expected that the release does not have.** The comparison category the spec wanted to compare
  against is published for the outpatient measures only (D39).
- **Added structure.** A prior program year had to come from a dated archive snapshot (D58), and the method-change
  marker became a setting-driven view (D59).
- **Method decisions that the spec left open,** such as using one peer set for every statistic (D36).
- **Amendments from the addendum.** M6's "never recomputed" became "recomputed beside, never replaced" once the
  profile showed the rule reproduces the published reduction (D68), and the profile's one surprise, indicator rows
  with a withheld DRG payment ratio, became a listed class with honest `NULL`s (D69); the summary's cap note became
  the last clause of its line (D72), and the optional R cross-check was left unbuilt once the published factor itself
  served as the check (D73).

Two entries are worth reading first, because they explain a lot of shape elsewhere in this document: D15 (why a
withheld count is not a small one) and D39 (why Q09 is a correlation and not a category comparison). The log
itself is a table; the test `test_doc_assumptions.py` and its siblings in section 6 are what keep the data facts
quoted in it true.

---

## Where to go next

- Run a query: section 4. Open a finding: its heading in [FINDINGS.md](FINDINGS.md).
- Check a method rule: [METHODOLOGY.md](METHODOLOGY.md). Check a table or a column: [DATA_MODEL.md](DATA_MODEL.md).
- Check why something is the way it is: its D-number in [DEVIATIONS.md](DEVIATIONS.md).
- Check what the files look like: [DATA_PROFILE.md](DATA_PROFILE.md), written by `make profile`.
- See a request turned into a definition before any query is written: [REQUESTS.md](REQUESTS.md).
- See the whole build on one slide: [media/architecture.png](media/architecture.png), rendered by `make media` from its HTML source beside it.
