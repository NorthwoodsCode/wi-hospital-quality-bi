# ADR 0001: SQL Server in Docker, T-SQL transforms, full rebuild on every run

Date: 2026-12-29
Status: Accepted

## Context

The repository is a portfolio piece that shows healthcare BI work: a typed warehouse built from public CMS
files, queried in SQL, and read through a hand-built dashboard. [BUILD_SPEC.md](../../BUILD_SPEC.md) section 4
names the dialect it wants to show (T-SQL) and section 1.2 rules out incremental loads and slowly changing
dimensions. The source files are small enough to reload whole, and they are republished as complete files, not
as change feeds.

Three questions had to be settled: where the database runs, where the transformation logic lives, and what a
"run" means when the data already exists.

## Decision

**Engine.** SQL Server 2022 Developer runs in a Docker container ([docker-compose.yml](../../docker-compose.yml)),
with a healthcheck so `make up` waits until it accepts connections. CI uses the same image as a service
container and loads small fixture files only, with no calls to CMS ([ci.yml](../../.github/workflows/ci.yml)).

**Transforms in T-SQL, Python as glue.** Every cleaning, typing, keying and aggregation step is a `.sql` file
under `sql/20_stg`, `sql/30_dw` and `sql/40_mart`. Python does four things for the data: download the source files
(`ingest`), land them untouched as text (`load`, [land.py](../../src/hqbi/land.py)), run the SQL files in
lexical order ([run_sql.py](../../src/hqbi/run_sql.py), [transform.py](../../src/hqbi/transform.py)), and export
the mart views to CSV. Its other commands write documents or committed files (`profile`, `fixtures`, `seedmap`, `findings`, `query`, `preview`, `screenshots`), and none of them cleans or transforms data. There is no cleaning logic in pandas. File names carry a numeric prefix so lexical order
is dependency order: the sentinel map before the staging files, each dimension before the facts that read it, tables before views.

**Rerunnable files.** Each file can be run again against a database that already holds its output:

- staging and warehouse tables are created with `DROP TABLE IF EXISTS` followed by `CREATE TABLE`;
- the mart views use `CREATE OR ALTER VIEW`;
- schemas are created only when `SCHEMA_ID` is null ([00_schemas.sql](../../sql/00_schemas.sql));
- files that need a new compilation unit (an `INSERT` after a table changed shape, a view that must be the first
  statement in its batch) are split with `GO` lines, which the runner splits on and sends batch by batch, naming
  the file and batch number when one fails.

**Full rebuild every run.** The raw tables are dropped and recreated on every load, and every staging and
warehouse table is dropped and rebuilt on every transform. There are no incremental loads, no merge logic and
no slowly changing dimensions: a dimension row is the current state of the entity in the files just loaded, and
history exists only as the multi-year windows the source itself publishes (see
[ADR 0002](0002-star-schema-grain-and-no-date-dimension.md)). Test T12 runs the transform and export twice and
compares counts and file hashes, so "rebuild gives the same answer" is checked, not assumed.

**Driver.** The spec preferred the vendor ODBC driver with `pyodbc` and allowed `pymssql` as a logged
fallback. Installing the vendor driver needs root, which the build host did not have, so the project uses
`pymssql` (bundled FreeTDS) and the SQLAlchemy URL `mssql+pymssql://` ([db.py](../../src/hqbi/db.py);
[DEVIATIONS.md](../DEVIATIONS.md) D02). Connections are autocommit so that DDL and `THROW` behave per batch.
Dependencies are pinned from the venv that passed the tests (D04). Docker itself arrived after the first
phases were written; the compose file and healthcheck were then exercised on the host (D01, D03).

## Consequences

- The reader sees the logic where a SQL reviewer expects it: in files, in order, diffable. A reviewer who knows
  T-SQL needs no Python to follow a transform.
- A run is slower than an incremental load would be, and it discards anything not in the files. For files of
  this size that cost is small, and it removes a class of defects (stale rows, partial updates, drift between a
  merge rule and the data).
- Because history is not kept, a dimension attribute that changes in a later release of a source file simply
  changes. Nothing here answers "what did the file say last month". That is a stated non-goal.
- Python stays untested for business rules because it holds none. Tests assert against the database
  (T1 to T15), and the Python modules are covered by unit tests for parsing and file handling only.
- Running on SQL Server ties the project to an x86-64 host with Docker. The layers below the dashboard stay
  tool-agnostic because the mart views are exported as flat CSV.
- The `GO` splitter is line-based: a `GO` alone on a line inside a string literal or block comment would split
  there, and `GO 5` is not supported. Project SQL does neither, and [run_sql.py](../../src/hqbi/run_sql.py)
  documents the limit.

## Backed by

- [BUILD_SPEC.md](../../BUILD_SPEC.md) sections 1.2, 4 and 6.1
- [docker-compose.yml](../../docker-compose.yml)
- [.github/workflows/ci.yml](../../.github/workflows/ci.yml)
- [Makefile](../../Makefile) (`up`, `load`, `transform`, `all`)
- [src/hqbi/land.py](../../src/hqbi/land.py) (raw tables dropped and recreated)
- [src/hqbi/run_sql.py](../../src/hqbi/run_sql.py) (GO batches, lexical order, loud failure)
- [src/hqbi/transform.py](../../src/hqbi/transform.py) (runs `00_schemas.sql`, then `20_stg`, `30_dw`, `40_mart`)
- [src/hqbi/db.py](../../src/hqbi/db.py) (pymssql connection)
- [sql/00_schemas.sql](../../sql/00_schemas.sql)
- [sql/30_dw/00_dw_tables.sql](../../sql/30_dw/00_dw_tables.sql) (drop and create of every warehouse table)
- [tests/test_t12_idempotency.py](../../tests/test_t12_idempotency.py)
- [docs/DEVIATIONS.md](../DEVIATIONS.md) D01 to D04
