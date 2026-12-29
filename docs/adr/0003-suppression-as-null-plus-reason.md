# ADR 0003: Suppression is NULL plus a reason, and nothing is dropped silently

Date: 2026-12-29
Status: Accepted

## Context

CMS suppresses or withholds a value for several reasons and writes the reason in the value column itself:
`Not Available`, `Too Few to Report`, `N/A`, `Not Applicable`, and in the payment files a `.` or an empty cell.
These strings share a column with real numbers. A cast that turns them into zero would put suppressed
hospitals at one end of every ranking and pull every mean towards zero. A cast that turns them into `NULL`
with nothing else loses the reason, which is itself information (too few cases is not the same as not
available), and lets a new, unrecognised code pass unseen.

[BUILD_SPEC.md](../../BUILD_SPEC.md) section 6.2 sets the rules (R1 to R12); this ADR records the decision
behind R3, R5 and R12 and what it asks of every consumer of the data.

## Decision

**Sentinel to NULL, with a reason column.** In staging, a numeric column that holds a mapped sentinel is typed
`NULL`, and a sibling `*_reason` column carries the normalised reason (for example `err_reason`,
`discharges_reason`, `readmissions_reason`). The typed column and its reason are never both filled. Test T3
checks that no sentinel text survives in a typed column, that every typed column has a numeric SQL type, and
that a reason implies `NULL` and a non-empty raw value typed `NULL` has a reason.

**The sentinel map.** The strings live in one table, `stg.sentinel_map`, built by
[00_sentinel_map.sql](../../sql/20_stg/00_sentinel_map.sql) with columns `sentinel`, `reason` and `applies_to`.
`applies_to` is `all` or `penalty`. Provider Data Catalog staging reads only `all`; the payment-file staging also
reads `penalty`, which adds `.` (reason `no_eligible_discharges`) and the empty string (reason `blank`). The
scope keeps a `.` in a catalog file from being read as a suppression: there it stays an unparseable reject
([DEVIATIONS.md](../DEVIATIONS.md) D46).

**Unknown sentinels fail the transform.** Each staging file that types numeric columns has a guard batch that lists every
non-numeric value containing a letter that is not in the map for its scope, and, if any exist, calls
`THROW 50001` with the column and value. The runner stops and names the file and batch
([run_sql.py](../../src/hqbi/run_sql.py)). A new CMS suppression code therefore cannot reach the warehouse
unseen: someone adds it to the map on purpose, with a reason. A value without letters that still does not
convert (a malformed number such as `1.2.3`) is not a sentinel; it is a reject (D18).

**Reject tables.** A row that cannot be typed, has no usable key, or breaks a rule goes to
`stg.reject_<source>` with a `reject_reason` that lists every reason found (for example
`unparseable:excess_readmission_ratio`). A published figure that disagrees with its recomputation beyond rounding
is also a reject (`reduction_pct_disagrees`, D47). A staged fact whose hospital is not in `dim_hospital` goes to
`dw.reject_fact_*` with reason `hospital_not_in_dim`; no placeholder hospital is created (D30, D50). Rejects are
kept and reported, not deleted. Natural-key duplicates are not rejects: the primary key makes them fail the
load (R9).

**Reconciliation identities.** Every source reconciles at both steps: `raw = stg + stg rejects` and
`stg = dw + dw rejects`. Each warehouse load file for a staged table (dim_hospital, dim_footnote and every fact)
ends with a check that throws if its identity fails (for example [80_fact_hrrp_penalty.sql](../../sql/30_dw/80_fact_hrrp_penalty.sql)); `hqbi transform` then runs
[Q12](../../sql/queries/Q12_reconciliation.sql) and stops if any `unexplained_*` column is not zero; test T5
asserts the same identities for every staged source. `mart.vw_data_quality` exposes the counts by layer to the
dashboard.

**Reasons stay specific and sourced.** Where a fact has a combined `not_reported_reason`, it is built only from
what CMS published on that row (for example the comparison category or footnote code), never inferred from
other rows (D42). Footnote codes are kept as the published string (R7).

## Consequences

- **A NULL is never a zero.** Every consumer must treat `NULL` as "no value reported". The mart views carry
  `reported_flag`, `not_reported_reason` and the `*_reason` columns beside the number; medians, means, ranks and
  z-scores are computed over reported rows only, and a missing value is shown as blank with its reason.
- Counts of hospitals "reporting" and "above 1.0" have different denominators; the methodology states which one
  each figure uses ([METHODOLOGY.md](../METHODOLOGY.md)). Suppression is reported as its own finding
  (the FINDINGS.md section "Suppressed and not-reported results, by measure and reason", in [FINDINGS.md](../FINDINGS.md)), not hidden in a footnote.
- Adding a source means adding its sentinels to the map or the build fails. That friction is intended.
- A blank cell in a payment file keeps its own reason (`blank`) and is not read as `no_eligible_discharges`;
  where the two co-occur a test checks it, without inferring one from the other (D46).
- Every row of every source is accounted for at every layer, so a reviewer can answer "where did that row go"
  with a query.

## Backed by

- [BUILD_SPEC.md](../../BUILD_SPEC.md) sections 6.2 (R3, R5, R9, R12) and 7
- [sql/20_stg/00_sentinel_map.sql](../../sql/20_stg/00_sentinel_map.sql)
- [sql/20_stg/20_stg_hrrp.sql](../../sql/20_stg/20_stg_hrrp.sql) (guard batch, `*_reason` columns, `stg.reject_hrrp`)
- [sql/20_stg/50_stg_penalty.sql](../../sql/20_stg/50_stg_penalty.sql) (`penalty` scope, `stg.reject_penalty`)
- [sql/30_dw/00_dw_tables.sql](../../sql/30_dw/00_dw_tables.sql) (`dw.reject_fact_*`)
- [sql/30_dw/50_fact_hrrp.sql](../../sql/30_dw/50_fact_hrrp.sql), [sql/30_dw/80_fact_hrrp_penalty.sql](../../sql/30_dw/80_fact_hrrp_penalty.sql)
- [sql/queries/Q12_reconciliation.sql](../../sql/queries/Q12_reconciliation.sql)
- [sql/40_mart/50_vw_data_quality.sql](../../sql/40_mart/50_vw_data_quality.sql)
- [src/hqbi/transform.py](../../src/hqbi/transform.py) (runs Q12 and fails on unexplained rows)
- [tests/test_t03_sentinels.py](../../tests/test_t03_sentinels.py), [tests/test_t05_reconciliation.py](../../tests/test_t05_reconciliation.py), [tests/test_stg_edge_cases.py](../../tests/test_stg_edge_cases.py)
- [docs/DEVIATIONS.md](../DEVIATIONS.md) D18, D30, D42, D46, D47, D50
