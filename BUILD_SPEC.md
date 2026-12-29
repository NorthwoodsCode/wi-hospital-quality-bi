# BUILD_SPEC — `wi-hospital-quality-bi`

| | |
|---|---|
| Spec version | 1.0 (2026-12-28) |
| Owner | NorthwoodsCode |
| Executor | Claude Code, working in an empty local git repo |
| Place this file at | repo root, as `BUILD_SPEC.md` (it is committed) |
| Repo visibility | Public portfolio repo |

---

## 0. How to execute this spec (read first)

1. Read this whole file before writing anything.
2. Build **phase by phase** (§12). Each phase ends at a **gate**: run the gate commands, confirm every acceptance check, commit, then stop and report. Do not start the next phase on a red gate.
3. **The data wins over this spec.** Column names and dataset IDs below were taken from CMS documentation, not from a live download (§3.4 lists what is verified). Phase 1 profiles the real files. If reality differs, follow reality, and log the difference in `docs/DEVIATIONS.md` (what the spec said, what the file says, what you did).
4. Decide, don't ask, for anything in the defaults table (§13). Stop and ask only for items marked **HUMAN** (§14).
5. Never invent data. No synthetic rows anywhere except unit-test edge cases that are clearly labeled as such in `tests/`.
6. Do not create a remote, push, or publish anything unless the human explicitly says so.
7. Transform logic lives in **SQL**. Python downloads, lands raw data, runs SQL files in order, and exports. Do not move cleaning or business logic into pandas.

---

## 1. Purpose

A small, finished, reproducible healthcare BI project that answers one question:

> **Which Wisconsin hospitals have more Medicare readmissions than expected, how do they compare with state and national peers, and what does that mean for payment?**

It demonstrates, end to end: relational modeling, T-SQL analytics, applied statistics on finance-relevant measures, data-quality engineering, and a dashboard built on a clean semantic layer.

### 1.1 Skills the repo must visibly prove

| Skill | Where it shows |
|---|---|
| Relational database and query design | Star schema (§7), DDL, ERD |
| SQL depth | Named query catalog (§9): windows, CTEs, anti-joins, pivots, `STRING_SPLIT` |
| Statistics applied to finance and anomaly detection | z-scores, percentiles, Tukey fences, penalty percentage (§8) |
| Report and dashboard design | Semantic views + build sheet (§10) |
| Data quality discipline | Suppression handling, reconciliation, drift tests (§6, §11) |
| Healthcare domain literacy | HRRP mechanics, critical access exemption, method-change caveat (§8) |

### 1.2 Non-goals (do not build)

- No patient-level data, no synthetic patients, no schema imitating a vendor EHR database.
- No web app, API, or auth.
- No ML or forecasting.
- No dollar penalty estimates from assumed hospital revenue (see M6).
- No incremental loads or slowly changing dimensions. Full rebuild every run; say so in an ADR.
- No second dashboard, no generated dashboard file. The dashboard is built by hand (§10, H3).

---

## 2. Hard constraints

| # | Constraint |
|---|---|
| C1 | **Public aggregate data only.** CMS and AHRQ public files. The repo contains no PHI and says so in the README. |
| C2 | **No organization is named in prose, branch names, or commit messages** except as a data source. Health systems appear only as data values. The human supplies any further terms to keep out (H6). |
| C3 | **Neutral language.** Say "higher than expected" or "excess readmission ratio above 1.0". Never "worst", "bad", "failing". No editorial findings about any named organization; findings are stated as numbers with their source and period. |
| C4 | **Every number in the README or docs comes from a query.** No hand-typed statistics. `make findings` regenerates them. |
| C5 | Not affiliated with or endorsed by CMS, AHRQ, or any health system. State this in the README. |
| C6 | Secrets only in `.env` (gitignored). Commit `.env.example`. |
| C7 | `make all` is idempotent: running it twice yields identical row counts and identical exports (apart from a load timestamp). |
| C8 | Personal notes and demo scripts go in `private/`, which is gitignored. |

---

## 3. Data sources

### 3.1 CMS Provider Data Catalog (PDC)

API base: `https://data.cms.gov/provider-data/api/1`

| Call | Use |
|---|---|
| `GET /metastore/schemas/dataset/items` | Full catalog. Fallback: find a dataset by title. |
| `GET /metastore/schemas/dataset/items/{id}` | One dataset's metadata. Read `title`, `modified`, and the CSV link under `distribution[].downloadURL`. Inspect the JSON once before coding against it. |

No API key. Download the **whole national CSV** via `downloadURL`. Do not page the datastore query endpoint.

| Key | Title must contain | ID to try first | Phase | Required |
|---|---|---|---|---|
| `hgi` | `Hospital General Information` | `xubh-q36u` | 1 | Yes |
| `hrrp` | `Hospital Readmissions Reduction Program` | `9n3s-kdb3` | 1 | Yes |
| `unplanned` | `Unplanned Hospital Visits` and `Hospital` | `632h-zaca` | 5 | Yes |
| `footnotes` | `Footnote Crosswalk` | `y9us-9xdf` | 5 | Yes |
| `hcahps` | `HCAHPS` and `Hospital` | `dgck-syfz` | 7 | Stretch |
| `mspb` | `Spending Per` and `Hospital` | `rrqw-56er` | 7 | Stretch |

Several of these also exist as `State` and `National` roll-ups. The hospital-level file is the one wanted: reject any title containing `State` or `National`.

**Resolution rule:** fetch by ID, then assert the returned `title` passes the check above (case-insensitive). On mismatch or 404, search the catalog by title, use that ID, and log a deviation. Fail loudly if neither works.

### 3.2 HRRP payment adjustment factors (Phase 6)

Published with each fiscal year's IPPS final rule on cms.gov, as a ZIP.

| Program FY | Page |
|---|---|
| FY 2027 | `https://www.cms.gov/medicare/payment/prospective-payment-systems/acute-inpatient-pps/fy-2027-ipps-final-rule-home-page` (item "Hospital Readmissions Reduction Program Supplemental Data File"; direct link `https://www.cms.gov/files/zip/fy-2027-hospital-readmissions-reduction-program-supplemental-data-file.zip`) |
| FY 2026 | `https://www.cms.gov/medicare/payment/prospective-payment-systems/acute-inpatient-pps/fy-2026-ipps-final-rule-home-page` (find the equivalent item) |

The internal layout of these ZIPs is **unverified**. Unzip, inspect, write what you find to `docs/DATA_PROFILE.md`, then code the loader. Expect a workbook keyed by CCN with a payment adjustment factor column.

### 3.3 Health-system affiliation (Phase 3)

CMS hospital files carry **no health-system field**. Source: AHRQ Compendium of U.S. Health Systems, 2023, Hospital Linkage File: `https://www.ahrq.gov/chsp/data-resources/compendium-2023.html`. Expect CCN, a system ID, and a system name; verify on download.

The Compendium is 2023 data and ownership has changed since. See §6.4 for the override mechanism and H2 for the required human review.

### 3.4 Verification status of this spec

| Item | Status |
|---|---|
| PDC API base and metastore endpoints | Verified |
| IDs `xubh-q36u` (general information), `9n3s-kdb3` (HRRP) | Verified |
| ID `dgck-syfz` | Exists in the catalog; its title was not confirmed. |
| IDs `632h-zaca`, `rrqw-56er`, `y9us-9xdf` | **Unverified.** Rely on the resolution rule. |
| Column lists in §5 | From the CMS hospital data dictionary, July 2026 release. Not checked against a live file. |
| HRRP measure-name strings | **Unverified.** Normalize by pattern (R6), never by exact match. |
| FY 2027 supplemental file link | Verified to exist. Layout unverified. |
| AHRQ 2023 linkage file | Page verified to exist. Columns unverified. |
| Hospital-type labels, sentinel strings, "Compared to National" labels | **Unverified.** Enumerate in the profile step. |

Reference: data dictionary `https://data.cms.gov/provider-data/sites/default/files/data_dictionaries/hospital/HOSPITAL_Data_Dictionary.pdf`; HRRP program page `https://www.cms.gov/medicare/payment/prospective-payment-systems/acute-inpatient-pps/hospital-readmissions-reduction-program-hrrp`; payment methodology infographic `https://www.cms.gov/files/document/fy-2027-hrrp-infographic-pdf.pdf`.

---

## 4. Stack

| Layer | Choice | Why |
|---|---|---|
| Database | SQL Server 2022 Developer, Docker image `mcr.microsoft.com/mssql/server:2022-latest` | T-SQL is the dialect this project is meant to show. Needs an x86-64 host. |
| Orchestration | Python 3.11+, `requests`, `pandas`, `SQLAlchemy`, `pyodbc`, `PyYAML`, `openpyxl` | Thin glue only. |
| DB driver | Microsoft ODBC Driver 18. Fallback `pymssql` if the driver install blocks you; log a deviation. | |
| Tests | `pytest` | Runs SQL assertions against the database. |
| Task runner | `Makefile` | One command per stage. |
| CI | GitHub Actions with a SQL Server service container, running on fixtures | No network calls to CMS in CI. |
| BI tool | **HUMAN decision H1.** Default Power BI Desktop. | Layer below it is tool-agnostic (§10). |
| License | MIT for code. Data is U.S. government public data. | |

Pin dependencies by running `pip freeze > requirements.txt` after the first green `make all`. Do not guess version numbers.

`docker-compose.yml` requirements:

```yaml
services:
  mssql:
    image: mcr.microsoft.com/mssql/server:2022-latest
    environment:
      ACCEPT_EULA: ${ACCEPT_EULA}          # human sets this in .env (H0)
      MSSQL_PID: Developer
      MSSQL_SA_PASSWORD: ${MSSQL_SA_PASSWORD}
    ports: ["1433:1433"]
    volumes: ["mssql_data:/var/opt/mssql"]
    healthcheck:
      # verify the sqlcmd path inside the image before relying on it
      test: ["CMD-SHELL", "/opt/mssql-tools18/bin/sqlcmd -C -S localhost -U sa -P \"$$MSSQL_SA_PASSWORD\" -Q 'SELECT 1' || exit 1"]
      interval: 10s
      retries: 12
volumes:
  mssql_data:
```

Database name: `hqbi`. Python package name: `hqbi`.

---

## 5. Source contracts (expected columns)

Land every column as `NVARCHAR`, read with `dtype=str` and `keep_default_na=False`, so leading zeros and sentinel strings survive. Raw column names are the snake_case of the CSV header (`City/Town` → `city_town`, `ZIP Code` → `zip_code`, `County/Parish` → `county_parish`).

Every raw table also gets: `_dataset_id`, `_source_file`, `_source_modified`, `_loaded_at`, `_row_num`.

**`raw.hgi`** — one row per hospital
`Facility ID, Facility Name, Address, City/Town, State, ZIP Code, County/Parish, Telephone Number, Hospital Type, Hospital Ownership, Emergency Services, Meets criteria for birthing friendly designation, Hospital overall rating, Hospital overall rating footnote, MORT Group Measure Count, Count of Facility MORT Measures, Count of MORT Measures Better, Count of MORT Measures No Different, Count of MORT Measures Worse, MORT Group Footnote, Safety Group Measure Count, Count of Facility Safety Measures, Count of Safety Measures Better, Count of Safety Measures No Different, Count of Safety Measures Worse, Safety Group Footnote, READM Group Measure Count, Count of Facility READM Measures, Count of READM Measures Better, Count of READM Measures No Different, Count of READM Measures Worse, READM Group Footnote, Pt Exp Group Measure Count, Count of Facility Pt Exp Measures, Pt Exp Group Footnote, TE Group Measure Count, Count of Facility TE Measures, TE Group Footnote`

**`raw.hrrp`** — one row per hospital × measure (six measures: AMI, HF, pneumonia, COPD, CABG, hip/knee)
`Facility Name, Facility ID, State, Measure Name, Number of Discharges, Footnote, Excess Readmission Ratio, Predicted Readmission Rate, Expected Readmission Rate, Number of Readmissions, Start Date, End Date`
The program fiscal year is in the **file name** (`FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv`), not in a column. Parse it from the download URL.

**`raw.unplanned`** — one row per hospital × measure
`Facility ID, Facility Name, Address, City/Town, State, ZIP Code, County/Parish, Telephone Number, Measure ID, Measure Name, Compared to National, Denominator, Score, Lower Estimate, Higher Estimate, Number of Patients, Number of Patients Returned, Footnote, Start Date, End Date`

**`raw.footnotes`** — `Footnote, Footnote Text`

**`raw.hcahps`** (stretch) — `Facility ID, Facility Name, Address, City/Town, State, ZIP Code, County/Parish, Telephone Number, HCAHPS Measure ID, HCAHPS Question, HCAHPS Answer Description, Patient Survey Star Rating, Patient Survey Star Rating Footnote, HCAHPS Answer Percent, HCAHPS Answer Percent Footnote, HCAHPS Linear Mean Value, Number of Completed Surveys, Number of Completed Surveys Footnote, Survey Response Rate Percent, Survey Response Rate Percent Footnote, Start Date, End Date`

**`raw.mspb`** (stretch) — `Facility ID, Facility Name, Address, City/Town, State, ZIP Code, County/Parish, Telephone Number, Measure ID, Measure Name, Score, Footnote, Start Date, End Date`

Expected header lists live in `config/datasets.yml`. A header mismatch fails the load with a printed diff (test T1).

---

## 6. Cleaning rules (`stg` schema)

### 6.1 Layering

| Schema | Content | Types |
|---|---|---|
| `raw` | Exact CSV content, national, plus load metadata | All `NVARCHAR` |
| `stg` | Typed, cleaned, one view or table per source; reject tables | Typed |
| `dw` | Star schema | Typed, keyed |
| `mart` | Flat semantic views for BI | Friendly names |

Load **national** data through `dw`. Scope to `settings.states` only in `mart` views and exports, so national percentiles stay computable.

### 6.2 Rules

| # | Rule |
|---|---|
| R1 | Trim every string. Empty string → `NULL`. |
| R2 | **Facility ID is a 6-character string.** Strip, then left-pad with zeros to 6. The dictionary types it as numeric in the HRRP file, so leading zeros may be missing there. Never cast it to an integer. |
| R3 | **Sentinels.** Values such as `N/A`, `Not Available`, `Too Few to Report`, `Not Applicable` in numeric columns become `NULL` in the typed column, with the original text normalized into a `*_reason` column. Keep the list in `stg.sentinel_map`. The transform must **fail** if a non-numeric value appears that is not in the map. |
| R4 | Dates: `TRY_CONVERT(date, x, 101)`. A non-null raw value that fails to parse is a reject. |
| R5 | Numerics: `TRY_CONVERT` to the target type. Non-sentinel values that fail are rejects, never silent NULLs. |
| R6 | **Measure normalization.** Map HRRP `Measure Name` to a canonical `READM-30-<COND>-HRRP` where `<COND>` ∈ {`AMI`,`HF`,`PN`,`COPD`,`CABG`,`HIPKNEE`}, by pattern on the condition token. Assert exactly six distinct canonical values. |
| R7 | Footnote columns can hold several codes (`"1, 28"`). Keep the raw string on the fact; split with `STRING_SPLIT` in a view when needed. |
| R8 | ZIP: left-pad to 5 characters. |
| R9 | **No silent dedup.** Assert natural-key uniqueness in `stg`. A duplicate is a test failure, not a `DISTINCT`. |
| R10 | `Emergency Services` Yes/No → `BIT`. `Hospital overall rating` non-numeric → `NULL`. |
| R11 | `Compared to National` → normalized `comparison_category` ∈ {`better`,`no_different`,`worse`,`too_few`,`not_available`} via a mapping table built from the profiled distinct values. Keep the original label too. |
| R12 | Rejects go to `stg.reject_<source>` with `reject_reason`. Row counts must reconcile: `raw = stg + rejects` (test T5). |

### 6.3 Derived attributes

| Attribute | Definition |
|---|---|
| `is_critical_access` | `hospital_type LIKE 'Critical Access%'` (confirm the label in the profile). |
| `ccn_type_check` | Warn-level cross-check: characters 3–4 of the CCN equal `13` for critical access hospitals. Report disagreements, do not fail. |
| `program_fy` | Parsed from the HRRP source file name. |
| `low_volume_flag` | `discharges < settings.low_volume_threshold` (default 25). |
| `excess_flag` | `excess_readmission_ratio > 1.0`. |

### 6.4 Health-system map

`data/seed/health_system_map.csv` (committed): `facility_id, health_system_name, mapping_source, source_url, verified_date, note`

Build order:
1. Join in-scope hospitals to the AHRQ linkage file on CCN → `mapping_source = ahrq_2023`.
2. Unmatched hospitals → `health_system_name = 'Unreviewed'`, `mapping_source = none`.
3. Apply `data/seed/health_system_overrides.csv` (same columns, hand-maintained) last; it wins.

Hospitals with no system are `Independent` once a human confirms it. A release build fails while any in-scope hospital is still `Unreviewed` (test T9). Never guess an affiliation from a hospital's name without marking it `name_heuristic` for review.

---

## 7. Data model (`dw` schema)

Grain statements are part of the deliverable; repeat them in `docs/DATA_MODEL.md` with a Mermaid ERD.

| Table | Grain |
|---|---|
| `dim_hospital` | One row per CCN |
| `dim_health_system` | One row per system name (includes `Independent`, `Unreviewed`) |
| `dim_measure` | One row per normalized measure |
| `dim_period` | One row per distinct (start_date, end_date) |
| `dim_footnote` | One row per footnote code |
| `fact_hrrp` | Hospital × HRRP measure × program FY |
| `fact_unplanned_visit` | Hospital × measure × period |
| `fact_hrrp_penalty` | Hospital × program FY (Phase 6) |
| `fact_hcahps`, `fact_mspb` | Hospital × measure × period (stretch) |

There is no date dimension: measures are reported over multi-year windows, not days. Say so in an ADR.

```sql
CREATE TABLE dw.dim_health_system (
    health_system_key  INT IDENTITY(1,1) PRIMARY KEY,
    health_system_name NVARCHAR(150) NOT NULL UNIQUE,
    mapping_source     NVARCHAR(40)  NOT NULL,
    verified_date      DATE          NULL
);

CREATE TABLE dw.dim_hospital (
    hospital_key           INT IDENTITY(1,1) PRIMARY KEY,
    facility_id            CHAR(6)       NOT NULL UNIQUE,
    facility_name          NVARCHAR(150) NOT NULL,
    city                   NVARCHAR(60)  NULL,
    state                  CHAR(2)       NOT NULL,
    zip_code               CHAR(5)       NULL,
    county                 NVARCHAR(60)  NULL,
    hospital_type          NVARCHAR(60)  NOT NULL,
    ownership              NVARCHAR(80)  NULL,
    has_emergency_services BIT           NULL,
    overall_rating         TINYINT       NULL,
    is_critical_access     BIT           NOT NULL,
    health_system_key      INT           NOT NULL
        REFERENCES dw.dim_health_system (health_system_key)
);

CREATE TABLE dw.dim_measure (
    measure_key      INT IDENTITY(1,1) PRIMARY KEY,
    measure_id       NVARCHAR(40)  NOT NULL UNIQUE,
    measure_name     NVARCHAR(250) NOT NULL,
    measure_family   NVARCHAR(20)  NOT NULL,   -- HRRP | UNPLANNED | HCAHPS | MSPB
    condition_code   NVARCHAR(20)  NULL,       -- AMI | HF | PN | COPD | CABG | HIPKNEE | HWR ...
    unit             NVARCHAR(30)  NOT NULL,   -- ratio | rate_pct | days_per_100 | stars | index
    better_direction CHAR(6)       NOT NULL    -- lower | higher
);

CREATE TABLE dw.dim_period (
    period_key   INT IDENTITY(1,1) PRIMARY KEY,
    start_date   DATE     NOT NULL,
    end_date     DATE     NOT NULL,
    period_label CHAR(24) NOT NULL,            -- 'YYYY-MM-DD to YYYY-MM-DD'
    CONSTRAINT uq_dim_period UNIQUE (start_date, end_date)
);

CREATE TABLE dw.fact_hrrp (
    hospital_key             INT NOT NULL REFERENCES dw.dim_hospital (hospital_key),
    measure_key              INT NOT NULL REFERENCES dw.dim_measure (measure_key),
    period_key               INT NOT NULL REFERENCES dw.dim_period (period_key),
    program_fy               SMALLINT NOT NULL,
    discharges               INT NULL,
    readmissions             INT NULL,
    excess_readmission_ratio DECIMAL(6,4) NULL,
    predicted_rate           DECIMAL(7,4) NULL,
    expected_rate            DECIMAL(7,4) NULL,
    footnote_codes           NVARCHAR(40) NULL,
    not_reported_reason      NVARCHAR(40) NULL,   -- NULL when the ratio is present
    low_volume_flag          BIT NULL,
    CONSTRAINT pk_fact_hrrp PRIMARY KEY (hospital_key, measure_key, program_fy)
);
```

`fact_unplanned_visit` columns: keys as above, plus `denominator INT`, `score DECIMAL(9,4)`, `lower_estimate`, `higher_estimate`, `comparison_category`, `comparison_label`, `patients INT`, `patients_returned INT`, `footnote_codes`, `not_reported_reason`.

`fact_hrrp_penalty` columns: `hospital_key`, `program_fy`, `payment_adjustment_factor DECIMAL(6,4)`, `penalty_pct DECIMAL(5,3)`.

Facts that reference a hospital missing from `dim_hospital` go to the reject table with reason `hospital_not_in_dim`. Do not create placeholder hospitals.

---

## 8. Method rules (write these up in `docs/METHODOLOGY.md`)

| # | Rule |
|---|---|
| M1 | An excess readmission ratio above 1.0 means more readmissions than expected for that hospital's patients; below 1.0 means fewer. It is a risk-standardized ratio, not a raw rate. |
| M2 | **Small volumes are noisy.** Flag rows under 25 discharges and exclude them from outlier statistics by default. Show them, flagged. |
| M3 | **Peer groups here are not CMS's peer groups.** State peers = hospitals in the same state reporting that measure. National = all reporting hospitals. CMS's own penalty calculation groups hospitals by their share of dual-eligible patients, which these files do not carry. Say this plainly wherever a rank appears. |
| M4 | z-score = (value − peer mean) / peer sample standard deviation (`STDEV`). Require at least 10 peers, otherwise `NULL`. Also compute a robust outlier flag with Tukey fences (1.5 × IQR via `PERCENTILE_CONT`). |
| M5 | **Do not trend across the FY 2027 method change without a flag.** From FY 2027, CMS computes these ratios from Medicare Advantage plus fee-for-service data; earlier years used fee-for-service only. Any year-over-year view must carry a visible break marker. |
| M6 | **Penalty.** `penalty_pct = (1 − payment_adjustment_factor) × 100`. The reduction is capped at 3% (factor 0.97) and applies to base operating DRG payments, which are not in these files. So: report the penalty **percentage** as fact; show **dollars only as a user-entered what-if** (assumed base operating DRG payments × penalty). Never derive dollars from other revenue fields. |
| M7 | Join penalty factors to ratios **only on matching program FY**. The newest penalty file can be a year ahead of the newest hospital-level ratio file. If the years differ, show both, labeled, and do not put them in one row. |
| M8 | **Critical access hospitals are outside HRRP.** Their absence from `fact_hrrp` is expected, not missing data. The coverage view must show this by hospital type. |
| M9 | System-level figures are a discharge-weighted mean of hospital ratios. Label them "descriptive, not a CMS measure". |
| M10 | Where the source publishes an interval or a comparison category (unplanned visits), prefer it over a home-made z-score for "different from national". |

---

## 9. Query catalog (`sql/queries/`)

One file per query, named `Qnn_<slug>.sql`. Each file starts with a header comment: business question, technique, grain of the result, caveats. Parameters are declared at the top (`@state`, `@program_fy`, `@condition`). Every query runs standalone in a SQL client and is executed by `pytest` (T10).

| # | Business question | Technique | Phase |
|---|---|---|---|
| Q01 | How do a state's hospitals rank on each HRRP measure? | `DENSE_RANK() OVER (PARTITION BY …)` | 4 |
| Q02 | Which hospitals are statistical outliers among state peers? | `AVG`/`STDEV` windows, `NULLIF`, peer-count guard | 4 |
| Q03 | Where does each hospital sit nationally? | `PERCENT_RANK`, `NTILE(4)` | 4 |
| Q04 | One row per hospital, six measures across | Conditional aggregation pivot; count of measures above 1.0 | 4 |
| Q05 | How do health systems compare? | Discharge-weighted vs simple mean, side by side | 4 |
| Q06 | Which results rest on small volumes? | Threshold filter, share of rows flagged | 4 |
| Q07 | Which hospitals have no HRRP data, and why? | `LEFT JOIN … IS NULL` anti-join grouped by hospital type | 4 |
| Q08 | Robust outliers | `PERCENTILE_CONT` quartiles, Tukey fences | 4 |
| Q09 | Do HRRP ratios agree with the unplanned-visit comparison category? | Cross-fact join on condition; disagreement list | 5 |
| Q10 | What is suppressed, and under which footnote? | `CROSS APPLY STRING_SPLIT`, join to `dim_footnote` | 5 |
| Q11 | Who carries a payment reduction, and how large? | Penalty percentage, rank, cap check | 6 |
| Q12 | Did every row survive the pipeline? | Row-count reconciliation across layers | 2 |

Reference implementation for Q02 (style to follow):

```sql
-- Q02  Which hospitals are statistical outliers on a readmission measure among state peers?
-- Technique: window aggregates over a filtered peer set. Grain: one row per hospital.
-- Caveat: state peers are not CMS peer groups (M3). Low-volume rows excluded (M2).
DECLARE @state CHAR(2) = 'WI', @program_fy SMALLINT = 2026, @condition NVARCHAR(20) = 'HF';

WITH peers AS (
    SELECT h.facility_id, h.facility_name,
           f.excess_readmission_ratio AS err, f.discharges
    FROM dw.fact_hrrp AS f
    JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key
    JOIN dw.dim_measure  AS m ON m.measure_key  = f.measure_key
    WHERE h.state = @state
      AND f.program_fy = @program_fy
      AND m.measure_family = 'HRRP' AND m.condition_code = @condition
      AND f.excess_readmission_ratio IS NOT NULL
      AND ISNULL(f.low_volume_flag, 0) = 0
)
SELECT facility_id, facility_name, err, discharges,
       COUNT(*) OVER () AS peer_n,
       CASE WHEN COUNT(*) OVER () >= 10
            THEN CAST((err - AVG(err) OVER ()) / NULLIF(STDEV(err) OVER (), 0) AS DECIMAL(6,2))
       END AS z_vs_state_peers
FROM peers
ORDER BY z_vs_state_peers DESC;
```

---

## 10. BI layer

### 10.1 Semantic views (`mart` schema) and exports

Each view is flat, uses readable column names, is scoped to `settings.states`, and is exported to `exports/<view>.csv` (committed). National and state comparison values are precomputed as columns so no BI tool needs the database.

| View | Grain | Key columns |
|---|---|---|
| `mart.vw_hospital` | Hospital | id, name, city, county, type, critical-access flag, system, overall rating |
| `mart.vw_hrrp_scorecard` | Hospital × HRRP measure | ratio, discharges, readmissions, state rank, state z, national percentile, national quartile, excess flag, low-volume flag, reported flag, not-reported reason, period label, program FY |
| `mart.vw_system_scorecard` | System × HRRP measure | hospitals reporting, weighted ratio, simple mean ratio, count above 1.0 |
| `mart.vw_unplanned_visits` | Hospital × measure | score, interval, comparison category, denominator |
| `mart.vw_coverage` | Hospital × dataset | present flag, reason (e.g. `critical_access_exempt`, `not_in_file`) |
| `mart.vw_penalty` | Hospital × program FY | factor, penalty percentage (Phase 6) |
| `mart.vw_data_quality` | Layer × source | row counts raw/stg/dw/rejects, source modified date, loaded-at |

### 10.2 Dashboard build sheet (`bi/DASHBOARD_BUILD_SHEET.md`)

Do **not** generate a dashboard file. Write a build sheet a person follows by hand in the tool chosen in H1: data source steps, relationships, every measure with its formula, and each visual with its fields. Also write `bi/measures.md`; if the tool is Power BI, add `bi/measures.dax`.

| Page | Question in the title | Visuals |
|---|---|---|
| 1. State overview | "Which hospitals have more readmissions than expected?" | KPI cards (hospitals in scope, hospitals reporting, share of results above 1.0, median ratio); bar chart of ratio by hospital with a reference line at 1.0; scatter of ratio vs discharges (shows small-volume noise); slicers for measure, system, hospital type |
| 2. Hospital and system drill-down | "How does this hospital compare with its peers?" | Six-measure matrix with a diverging scale centred on 1.0; state rank and national percentile; unplanned-visit comparison categories; penalty percentage; what-if input for assumed base operating DRG payments |
| 3. Data quality and coverage | "What is in this data, and what is not?" | Row counts by layer; source periods and refresh dates; coverage matrix by hospital type; suppressed results by reason; method-change note (M5); peer-group note (M3) |

Design rules: colour-blind-safe diverging palette, never red/green alone; every page footer shows source, period, and program FY; tooltips define the measure; no 3-D, no pie charts for more than three slices; page 3 is not optional.

Measure definitions to include (tool-neutral names): Hospitals In Scope, Hospitals Reporting, Share Above 1.0, Median Ratio, Weighted Ratio (`Σ ratio×discharges / Σ discharges`), Penalty % (hospital-level only), What-if Penalty $ (`assumed payments × (1 − factor)`).

---

## 11. Tests (`pytest`, all run by `make test`)

| # | Test | Level |
|---|---|---|
| T1 | Raw CSV headers equal the expected list in `config/datasets.yml`; failure prints the diff | Fail |
| T2 | Every `facility_id` in `stg` and `dw` matches `^[0-9A-Z]{6}$`; none shorter than 6 | Fail |
| T3 | No sentinel text remains in any typed numeric column; no unmapped non-numeric value | Fail |
| T4 | Natural keys unique in every `stg` and `dw` table | Fail |
| T5 | Reconciliation: `raw = stg + rejects` and `stg = dw + rejects` for every source | Fail |
| T6 | Exactly six HRRP measures; `program_fy` parsed and plausible | Fail |
| T7 | Every fact row joins to every dimension (no orphan keys) | Fail |
| T8 | No critical access hospital appears in `fact_hrrp`; if any do, report them | Warn |
| T9 | No in-scope hospital has system `Unreviewed` (enforced when `RELEASE=1`) | Fail on release |
| T10 | Every file in `sql/queries/` executes and returns at least one row on fixtures | Fail |
| T11 | Ratios within a sanity band (0.5–2.0); penalty factor between 0.97 and 1.0 | Warn |
| T12 | Idempotency: two consecutive `make all` runs give identical counts and export hashes (ignoring load timestamp) | Fail |
| T13 | In-scope hospital count within the band in `settings.yml` (default 100–200 for WI) | Warn |
| T14 | Penalty and ratio never share a row unless `program_fy` matches (M7) | Fail |

**Fixtures:** `make fixtures` writes small real slices of the raw files to `data/fixtures/` (all in-scope-state rows for `hgi` and `hrrp`, plus about 30 out-of-state rows chosen to include leading-zero CCNs and every sentinel value). CI loads fixtures only.

---

## 12. Phases and gates

Commit at each gate with a conventional message (`feat:`, `test:`, `docs:`, `chore:`). After Phase 4 the repo is demo-ready; every later phase must leave it demo-ready.

### Phase 0 — Scaffold
Create the layout in §15, `Makefile`, `docker-compose.yml`, `.env.example`, `.gitignore` (`data/raw/`, `private/`, `.env`, BI temp files), MIT `LICENSE`, CI workflow, and a short `CLAUDE.md` (commands, conventions, the rules in §0 and §2).
**Gate:** `make up` brings SQL Server to healthy; `make test` runs (zero tests is acceptable); CI file lints.

### Phase 1 — Ingest and profile
`hqbi ingest` resolves datasets (§3.1), downloads to `data/raw/<key>/<modified>/`, writes `data/manifest.json` (id, title, modified, URL, sha256, rows, columns). `hqbi profile` writes `docs/DATA_PROFILE.md`: headers, row counts, distinct values of every categorical and every non-numeric value found in numeric columns, date formats, hospital-type labels, CCN length distribution per file.
**Gate:** manifest committed; profile committed; `docs/DEVIATIONS.md` exists (even if empty); `config/datasets.yml` updated to match reality.

### Phase 2 — Raw and staging (`hgi`, `hrrp`)
Land raw; build `stg` per §6; reject tables; Q12; tests T1–T6; `make fixtures`.
**Gate:** T1–T6 green on real data and on fixtures (T5: the `raw = stg + rejects` half only; the `dw` half arrives in Phase 3); reject counts explained in the profile doc.

### Phase 3 — Star schema and health-system map
Build `dw` per §7; load AHRQ linkage; create the seed map and empty overrides file; tests T4, T5, T7, T9 (non-release), T13. Write `docs/DATA_MODEL.md` with the ERD and grain statements. **Then stop for H2.**
**Gate:** tests green; list of `Unreviewed` hospitals printed for the human.

### Phase 4 — Analytics and semantic layer (MVP)
Q01–Q08; `mart` views for hospital, HRRP scorecard, system scorecard, coverage, data quality; `hqbi export`; `make findings` writes `docs/FINDINGS.md` from query output; README v1; build sheet pages 1 and 3.
**Gate:** T10–T13 green; exports committed; README renders with real numbers; `make all` from a clean clone works.

### Phase 5 — Unplanned visits and footnotes
Add both sources through all layers; Q09, Q10; `mart.vw_unplanned_visits`; extend coverage view and build sheet page 2.
**Gate:** all tests green; reconciliation holds for the new sources.

### Phase 6 — Penalty
Inspect and load the supplemental file(s) (§3.2); `fact_hrrp_penalty`; Q11; `mart.vw_penalty`; T14; what-if measure in the build sheet; `docs/METHODOLOGY.md` complete.
**Gate:** T11 and T14 green; methodology doc states M5, M6, M7 in plain words.

### Phase 7 — Stretch (only if asked)
HCAHPS star ratings and MSPB; prior-year HRRP from the PDC archive for a year-over-year view with the M5 break marker.

### Phase 8 — Finish
ADRs (§15), `docs/WALKTHROUGH.md` (every query and model decision explained in plain language), `private/DEMO_SCRIPT.md` (a 90-second path and a 5-minute path through the dashboard and two queries) and `private/QUESTIONS.md` (likely technical questions about this repo, each with a short answer and the file that backs it), final README, T12, `RELEASE=1 make test`.
**Gate:** everything green with `RELEASE=1`; `git status` clean; nothing under `private/` or `data/raw/` tracked; a grep of tracked files for the terms supplied in H6 returns nothing.

### Makefile targets
`up`, `down`, `ingest`, `profile`, `load`, `transform`, `test`, `fixtures`, `export`, `findings`, `all` (= up → ingest → load → transform → test → export → findings), `clean`.

---

## 13. Defaults (decide, don't ask)

| Setting | Default | Where |
|---|---|---|
| States in scope | `["WI"]` | `config/settings.yml` |
| Low-volume threshold | 25 discharges | settings |
| Minimum peers for z-score | 10 | settings |
| Outlier fence multiplier | 1.5 × IQR | settings |
| HRRP program FY | Whatever the current PDC file is; read it from the file name | manifest |
| Penalty years loaded | The FY matching the ratio file, plus the newest FY, labeled separately | settings |
| BI tool for the build sheet | Power BI Desktop, unless H1 says otherwise | settings |
| README AI-assistance line | Included: "Built spec-first with AI pair-programming; the spec, data decisions, and validation are the author's." | README |

---

## 14. HUMAN steps (stop and hand over)

| # | Step | When |
|---|---|---|
| H0 | Create `.env` from `.env.example`. Set a strong `MSSQL_SA_PASSWORD`. Setting `ACCEPT_EULA=Y` accepts Microsoft's SQL Server licence terms; that is the human's decision. | Before Phase 0 gate |
| H1 | Choose the BI tool: Power BI Desktop, Tableau Public, or Qlik. Tableau Public reads files, so it uses `exports/`. | Before Phase 4 build sheet |
| H2 | Review every row of `health_system_map.csv` for in-scope hospitals. AHRQ data is from 2023; check mergers, sales, and closures since then and record corrections in the overrides file with a source URL and date. | After Phase 3 |
| H3 | Build the dashboard by hand from the build sheet. | After Phase 4, extended after 5 and 6 |
| H4 | Export the dashboard to PDF and save page screenshots to `bi/screenshots/`. | After H3 |
| H5 | Read `docs/WALKTHROUGH.md` and be able to explain every query and modeling choice without notes. | Phase 8 |
| H6 | Supply any terms that must not appear in the repo (C2). Approve creating the GitHub repo and pushing. | Phase 8 |

---

## 15. Repo layout

```
wi-hospital-quality-bi/
├── BUILD_SPEC.md
├── CLAUDE.md
├── README.md
├── LICENSE
├── Makefile
├── docker-compose.yml
├── .env.example
├── requirements.txt
├── config/
│   ├── datasets.yml            # ids, expected titles, expected headers
│   └── settings.yml            # states, thresholds, BI tool
├── data/
│   ├── raw/                    # gitignored
│   ├── fixtures/               # committed real slices
│   ├── seed/
│   │   ├── health_system_map.csv
│   │   └── health_system_overrides.csv
│   └── manifest.json
├── src/hqbi/
│   ├── cli.py                  # ingest | profile | load | transform | export | findings | fixtures
│   ├── catalog.py              # resolve + download
│   ├── land.py                 # CSV -> raw.*
│   ├── run_sql.py              # ordered SQL runner
│   ├── profile.py
│   └── export.py
├── sql/
│   ├── 00_schemas.sql
│   ├── 10_raw/
│   ├── 20_stg/
│   ├── 30_dw/
│   ├── 40_mart/
│   └── queries/                # Q01 … Q12
├── tests/
├── exports/                    # committed CSVs of mart views
├── bi/
│   ├── DASHBOARD_BUILD_SHEET.md
│   ├── measures.md
│   └── screenshots/
├── docs/
│   ├── DATA_MODEL.md
│   ├── DATA_PROFILE.md
│   ├── METHODOLOGY.md
│   ├── FINDINGS.md
│   ├── WALKTHROUGH.md
│   ├── DEVIATIONS.md
│   └── adr/
│       ├── 0001-sql-server-and-sql-first-transforms.md
│       ├── 0002-star-schema-grain-and-no-date-dimension.md
│       ├── 0003-suppression-as-null-plus-reason.md
│       └── 0004-penalty-percent-not-dollars.md
├── private/                    # gitignored
└── .github/workflows/ci.yml
```

SQL files run in lexical order and are rerunnable (`CREATE OR ALTER` for views; drop-and-create or truncate-and-load for tables).

---

## 16. README requirements

1. One-sentence question (§1) and one dashboard screenshot at the top.
2. "What this shows" as the skills table from §1.1, each row linking to the file that proves it.
3. Three findings pulled from `docs/FINDINGS.md`, each with measure, period, and program FY (C3, C4).
4. Data sources with links, refresh dates from the manifest, and the statements required by C1 and C5.
5. "Read this before trusting a number": M2, M3, M5, M8 in four short bullets.
6. Quick start: prerequisites, `cp .env.example .env`, `make all`, how to open the dashboard.
7. Model diagram and link to the query catalog.
8. Limitations and next steps (honest, short).

---

## 17. Definition of done

- [ ] Fresh clone + `.env` + `make all` succeeds end to end.
- [ ] `RELEASE=1 make test` is green; CI is green on fixtures.
- [ ] Q01–Q12 run standalone and are documented in `docs/WALKTHROUGH.md`.
- [ ] `exports/` is committed and loads in the chosen BI tool with no database.
- [ ] Dashboard has all three pages; PDF and screenshots are committed (H3, H4).
- [ ] No hand-typed numbers; no `Unreviewed` systems; no H6 terms; nothing private tracked.
- [ ] `docs/DEVIATIONS.md` lists every place the data differed from this spec.
