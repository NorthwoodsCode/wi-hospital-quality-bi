# wi-hospital-quality-bi

> **Which Wisconsin hospitals have more Medicare readmissions than expected, how do they compare with state and national peers, and what does that mean for payment?**

A small, reproducible healthcare BI project built spec-first from [`BUILD_SPEC.md`](BUILD_SPEC.md): CMS public data lands in SQL Server, T-SQL builds a star schema and the analytics, flat semantic views feed a hand-built dashboard.

**Status:** Phase 0 built (its `make up` gate check is pending a Docker host, see D01 in `docs/DEVIATIONS.md`) and Phase 1 complete (ingest and profile of the CMS files, see `docs/DATA_PROFILE.md`). Phases 2 onward need SQL Server running. The README is rewritten with real, query-generated numbers at Phase 4.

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

## Licence

MIT for the code. The data is United States government public data.

Built spec-first with AI pair-programming; the spec, data decisions, and validation are the author's.
