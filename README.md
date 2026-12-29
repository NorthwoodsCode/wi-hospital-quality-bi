# wi-hospital-quality-bi

> **Which Wisconsin hospitals have more Medicare readmissions than expected, how do they compare with state and national peers, and what does that mean for payment?**

A small, reproducible healthcare BI project built spec-first from [`BUILD_SPEC.md`](BUILD_SPEC.md): CMS public data lands in SQL Server, T-SQL builds a star schema and the analytics, flat semantic views feed a hand-built dashboard.

**Status:** Phases 0 to 3 built: scaffold with `make up` green; ingest and profile of the CMS files (`docs/DATA_PROFILE.md`); raw and staging layers with reject tables and reconciliation (Q12); the `dw` star schema (`docs/DATA_MODEL.md`) and the health-system seed map. The health-system review (H2) is pending, so every hospital is still `Unreviewed`. Phase 4 (queries, semantic views, findings) is next. The README is rewritten with real, query-generated numbers at Phase 4.

## What this will show

| Skill | Where it shows |
|---|---|
| Relational database and query design | Star schema, DDL, ERD (`sql/30_dw`, `docs/DATA_MODEL.md`) |
| SQL depth | Named query catalog (`sql/queries/`): windows, CTEs, anti-joins, pivots, `STRING_SPLIT` |
| Statistics applied to finance and anomaly detection | z-scores, percentiles, Tukey fences, penalty percentage |
| Report and dashboard design | Semantic views (`sql/40_mart`) and the build sheet (`bi/`) |
| Data quality discipline | Suppression handling, reconciliation, drift tests (`tests/`) |
| Healthcare domain literacy | HRRP mechanics, critical access exemption, method-change caveat (`docs/METHODOLOGY.md`) |

## Data

Public aggregate data only, from the CMS Provider Data Catalog and AHRQ. **This repository contains no protected health information and no patient-level data.** It is not affiliated with or endorsed by CMS, AHRQ, or any health system.

## Quick start

Prerequisites: Docker with Compose v2 on an x86-64 host, Python 3.11+, GNU make.

```bash
cp .env.example .env     # set MSSQL_SA_PASSWORD; setting ACCEPT_EULA=Y accepts Microsoft's licence terms
make all                 # up -> ingest -> load -> transform -> test -> export -> findings
```

If `make up` reports the container healthy but then times out waiting for a connection, the host firewall is dropping traffic to Docker's bridge network. Copy `docker-compose.override.example.yml` to `docker-compose.override.yml` (gitignored) to run SQL Server on host networking instead, then run `make up` again.

## Licence

MIT for the code. The data is United States government public data.

Built spec-first with AI pair-programming; the spec, data decisions, and validation are the author's.
