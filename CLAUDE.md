# CLAUDE.md

Working notes for AI pair-programming in this repo. The contract is `BUILD_SPEC.md`; read it first and build phase by phase (§12). `BUILD_SPEC_ADDENDUM.md` extends it with phases 9 to 14 (worksheet for the health-system review, penalty contribution by condition, request log, hospital summary, optional R cross-check, which was skipped: D73); its A2 table lists the only amendments. Data profiles win over the spec; every difference goes in `docs/DEVIATIONS.md`.

## Commands

| Command | Does |
|---|---|
| `make venv` | create `.venv` and install `requirements.txt` (pinned by `pip freeze`) |
| `make up` / `make down` | start SQL Server 2022 in Docker and wait for it / stop it |
| `make ingest` | resolve CMS datasets, download to `data/raw/<key>/<modified>/`, write `data/manifest.json` |
| `make profile` | write `docs/DATA_PROFILE.md` from the raw files |
| `make load` | land raw CSVs into schema `raw` (`HQBI_SOURCE=fixtures` uses `data/fixtures/`) |
| `make transform` | run `sql/` in lexical order: `stg` → `dw` → `mart` |
| `make test` | pytest; `RELEASE=1 make test` adds the release-only checks |
| `make fixtures` / `make export` / `make findings` | fixtures to `data/fixtures/`, mart views to `exports/`, numbers to `docs/FINDINGS.md` |
| `make preview` | write `bi/preview/index.html`, the rendered dashboard preview, from `exports/` (D67); no database; `make all` runs it after `export` |
| `make screenshots` | render the preview's three pages to `bi/screenshots/page<n>.png` with a headless Chrome (`CHROME=/path` overrides) |
| `make query Q=Q08` | run one catalog query standalone and print its result sets (`LIMIT=20` caps the rows); `hqbi query` behind it |
| `make worksheet` / `make seedmap-apply` | write `private/H2_REVIEW.csv`, the health-system review worksheet (one row per in-scope hospital: current map, AHRQ system, name-group hint, decision columns; merges into an existing file), and merge its filled decisions into `data/seed/health_system_overrides.csv` and rebuild the map (`WS=path` overrides; both need a full load; `hqbi seedmap --worksheet` / `--apply-worksheet` behind them) |
| `make seedmap` | rebuild `data/seed/health_system_map.csv` from `stg.hgi`, the AHRQ linkage file (if saved under `data/raw/ahrq/2023/`) and the overrides; then `make load` and `make transform` again. Needs a full (non-fixtures) load; `hqbi seedmap --check` only reports, `--force` allows dropping AHRQ matches when the file is gone |
| `make all` | up → ingest → load → transform → test → export → preview → findings; idempotent |

The CLI behind these is `PYTHONPATH=src .venv/bin/python -m hqbi <command>`.

## Conventions

- Transform logic lives in **SQL** (`sql/20_stg`, `30_dw`, `40_mart`). Python only downloads, lands raw data, runs SQL files in order, and exports. No cleaning or business logic in pandas.
- SQL files are rerunnable: `CREATE OR ALTER` for views, drop-and-create or truncate-and-load for tables. Batches are separated by a line containing only `GO`.
- Raw columns are the snake_case of the CSV header; every raw column is `NVARCHAR`; CSVs are read with `dtype=str, keep_default_na=False`.
- Facility ID is a 6-character string, never an integer. Sentinel strings become `NULL` plus a `*_reason` column; unknown sentinels fail the transform. `stg.sentinel_map.applies_to` scopes the payment-file-only sentinels (`.`, blank) to penalty staging; PDC staging reads only `'all'`.
- Datasets with `source: cms_zip` (the IPPS final-rule supplemental files) are fetched by fixed URL, dated by HTTP Last-Modified, one named member is extracted, and the file is read through `src/hqbi/reader.py` with the dataset's `layout` (tab-delimited, title line, padded headers, trailer row, blank trailing column). Datasets with `source: pdc_archive` (a prior year from the Provider Data Catalog archive, D58) are a fixed snapshot ZIP that must appear once in the archive listing, dated by the listing's snapshot date, one CSV member extracted; the key is `<table>_fy<nnnn>` and shares the current file's header. Fixtures are always plain CSV; a file without a State column is sliced by CCN (`fixture_scope: ccn`).
- Several raw tables may feed one stg table: the payment adjustment files (one per program FY) feed `stg.penalty` and `stg.penalty_measure`, and `raw.hrrp` plus `raw.hrrp_fy2025` feed `stg.hrrp`, split by `program_fy` (rows carry `_source_file`; rejects are keyed by file and row). Tests map a raw key to its staging table through `stg_location` in `tests/conftest.py`, the profiler through `stg_table_for` (both strip `_fy<nnnn>` and know `SHARED_STG_TABLES`), and `vw_data_quality` and Q12 list one source per raw table (the HRRP split reads the file name as a scalar, D63). Single-year HRRP findings and queries filter to `mart.scope_settings.current_hrrp_fy`; two program years meet only in `mart.vw_hrrp_trend`, where `method_break_flag` comes from `settings.method_break_after_fy` (M5, D59). A payment factor and a ratio meet only in `mart.vw_penalty_measure`, on equal `program_fy` (M7, T14).
- The M12 recomputation of the payment reduction (ADDENDUM Phase 10) is written once, in the national helpers `mart.penalty_contribution` and `mart.penalty_recompute` (`sql/40_mart/70_vw_penalty.sql`, not exported); `vw_penalty`, `vw_penalty_measure`, Q16, F22/F23, the profile section and T18 read them. `penalty_pct` stays the published value; `recompute_matches` uses `settings.penalty_recompute_tolerance_pct`; the 3-point cap is a literal written once per layer (0.97 in dw, 3 in the mart) and T18 asserts they agree. A Y row above the median with a withheld input leaves the whole hospital-year's recompute `NULL`, shares and ranks included; a Y row at or below the median contributes 0 whatever its ratio (D69).
- `mart.vw_hospital_summary` (ADDENDUM Phase 12, `sql/40_mart/95_vw_hospital_summary.sql`) is one row per in-scope hospital for the current program FY with no penalty column (M7); page 2 visual 18 and the DAX measure `Hospital Summary` fill fixed sentence templates from it and from `vw_penalty` rows (12.2). The templates live in three places, the build sheet row 18, `bi/measures.dax` and `src/hqbi/preview_template.html` between the `visual 18 templates` markers; T20 greps all three for judgement words and for their shared phrases, so change the wording in all three together and never add an adjective.
- HCAHPS rows are typed by the measure id's suffix in `sql/20_stg/60_stg_hcahps.sql` (star | linear | percent, direction higher | lower | none); `dim_measure.better_direction` is not always `lower` any more, so ranks and colour scales read it (D60). The MSPB file carries critical access hospitals with the score withheld, so coverage calls them `present_all_suppressed` (D61).
- Staging SQL pattern (`sql/20_stg`): drop-and-create typed table + reject table; an R3 guard batch that `THROW`s on unknown sentinel text; one parse into a temp table with every reject reason in `reject_reason` (`CONCAT_WS`); rejects then good rows; assertions last. Thresholds come from `stg.settings`, written by `hqbi transform` from `config/settings.yml`.
- Queries live in `sql/queries/Qnn_<slug>.sql`, each with a header comment (question, technique, grain, caveats) and parameters declared at the top; defaults come from `mart.scope_states`, `mart.scope_settings` and the data, never literals (D32). `national` is a reserved word in T-SQL; do not use it as an alias.
- Mart views (`sql/40_mart`) are `CREATE OR ALTER VIEW`, one view per batch (`GO`), scoped through `mart.scope_states`; only `vw_*` views are exported. Findings are SQL files in `sql/findings/Fnn_<slug>.sql` with `-- title:` / `-- template:` / `-- note:` / `-- readme: yes|first|no` directives; `make findings` renders them into `docs/FINDINGS.md` and the three marked blocks of `README.md`, and fails unless exactly three sentences are marked for the README. Integer columns whose name ends in `_fy`, `_year`, `_id`, `_code`, `_key` or `zip` render without thousands separators, so never name a count column that way (`rows_with_footnote`, not `rows_with_code`); a unit test scans for it.
- The rendered preview (`src/hqbi/preview.py`, template `src/hqbi/preview_template.html`) is generated: never edit `bi/preview/index.html` by hand; `make preview` after every `make export`, and `tests/test_preview.py` fails when the committed page differs from the exports. The page computes every card, colour and footer in the browser from the embedded exports (no typed numbers, no timestamps), is labelled a preview of the build sheet (not the dashboard file, which is the owner's H3), and `.github/workflows/pages.yml` publishes `bi/preview/` to GitHub Pages after rebuilding and diffing it. Data values reach the DOM through `textContent` only. Screenshots in `bi/screenshots/` are renders of the preview until H4.
- Decisions that outlive a phase are ADRs in `docs/adr/` (0001 SQL-first transforms and full rebuilds, 0002 star schema grain and no date dimension, 0003 suppression as `NULL` plus a reason, 0004 penalty as a percentage, 0005 the rendered preview beside the hand-built dashboard, 0006 penalty attribution as a reconciled derivation); `docs/WALKTHROUGH.md` explains every query and model decision in plain language and is kept current when a query, view or test changes. `docs/REQUESTS.md` (ADDENDUM Phase 11) holds illustrative requests by role, each with the same six parts and no number from the data; T19 checks every reference in it resolves and that no digit appears outside the reference tokens, so add nothing numeric there. The walkthrough's index rows (`M1 to Mn`, `D01 to Dn`, `T1 to Tn`) and the README's `tests T1 to Tn` are checked by `tests/test_doc_index_ranges.py` against the highest id in `docs/METHODOLOGY.md`, `docs/DEVIATIONS.md` and `tests/`, so extend them whenever a rule, deviation or numbered test is added. The owner's notes live in `private/` (gitignored, C8): `DEMO_SCRIPT.md`, `QUESTIONS.md` and `H6_TERMS.txt`, the term list that T16 (`tests/test_repo_hygiene.py`) greps across tracked files (skipped while the file is absent; T16 also asserts nothing under `private/` or `data/raw/` is tracked).
- Commit messages are conventional (`feat:`, `test:`, `docs:`, `chore:`), one commit per phase gate.
- Python: stdlib `argparse`, small modules, no frameworks. Tests are `pytest` and assert against the database.

## Rules that are not negotiable

1. **Public aggregate data only.** No PHI, no patient-level or synthetic patient data. Say so in the README.
2. **No organization is named in prose, branch names or commit messages** except as a data source. Health systems and hospitals appear only as data values.
3. **Neutral language.** "Higher than expected", "ratio above 1.0". Never "worst", "bad", "failing". Findings are numbers with source and period.
4. **Every number in README or docs comes from a query** (`make findings`). No hand-typed statistics.
5. **Never invent data.** No synthetic rows outside clearly labelled unit-test edge cases in `tests/`.
6. **Do not create a remote, push, or publish** unless the human says so. Secrets only in `.env`; personal notes only in `private/`.
7. **Decide, don't ask** for anything in BUILD_SPEC §13. Stop only for the HUMAN steps in §14 (H0 `.env`, H1 BI tool, H2 health-system review, H3–H6).
8. Not affiliated with or endorsed by CMS, AHRQ, or any health system.

## Local environment notes

- The SQL driver is `pymssql` (bundled FreeTDS); the Microsoft ODBC driver needs root to install. See `docs/DEVIATIONS.md`.
- Downloaded files are untrusted input: they live under `data/raw/` and are only ever read as data.
