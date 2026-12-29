# ADR 0004: The penalty is a percentage, never a dollar figure derived from the data

Date: 2026-12-29
Status: Accepted
Superseded in part by [ADR 0006](0006-penalty-attribution-as-a-reconciled-derivation.md): the reduction is now also recomputed from the per-condition inputs as a check beside the published factor, which remains the reported value.

## Context

The Hospital Readmissions Reduction Program reduces a hospital's Medicare payments for a program fiscal year.
CMS publishes, in the supplemental data file of the annual IPPS final rule, a payment adjustment factor per
hospital and program year. The factor runs from 1.0 (no reduction) down to 0.97, which is the 3% maximum, and it
applies to the hospital's base operating DRG payments.

Those payments are not in any file this project loads. A dollar penalty would need an assumed revenue base,
and any such base taken from another field (discharges, cost reports, other payment columns) would be a guess
presented as a measurement. [BUILD_SPEC.md](../../BUILD_SPEC.md) section 1.2 lists "no dollar penalty
estimates from assumed hospital revenue" as a non-goal, and method rule M6 says what to do instead.

A second issue sits beside it. The newest factor file can be a year ahead of the newest hospital-level ratio
file. Putting a factor and a ratio from different program years in one row would suggest the ratio caused the
reduction, which it did not.

## Decision

**Percentage as fact.** `penalty_pct = (1 - payment_adjustment_factor) x 100`, computed in
[80_fact_hrrp_penalty.sql](../../sql/30_dw/80_fact_hrrp_penalty.sql) as `DECIMAL(5,3)` and described as a
percentage of base operating DRG payments. CMS's own published "Payment reduction percentage" is kept beside
it (`penalty_pct_published`), and a staged row where the two disagree by more than rounding is rejected
(`reduction_pct_disagrees`; D47). `at_cap_flag` marks a factor at or below 0.97 and `reduction_flag` a factor
below 1.0. The factor itself is stored as published and is never recomputed from the per-condition inputs; those
are reproduced as published in `fact_hrrp_penalty_measure` (D47, D52).

**No dollars in the data layers.** No table, view, query or export computes a dollar amount.
[70_vw_penalty.sql](../../sql/40_mart/70_vw_penalty.sql) states the basis in a column (`penalty_basis`) on every
row.

**One dollar figure, typed by the user.** The dashboard has a what-if parameter, "Assumed Base Operating DRG
Payments", that the viewer types. The measure `What-if Penalty $` multiplies that amount by `(1 - factor)`
([measures.dax](../../bi/measures.dax)); it is blank unless exactly one hospital and one program FY are
selected, and it shows zero while the parameter is zero. The page text says that dollars come only from the
amount entered, because the CMS files carry no payments ([DASHBOARD_BUILD_SHEET.md](../../bi/DASHBOARD_BUILD_SHEET.md)).

**Hospital-level guards.** `Penalty Factor`, `Penalty %` and `Penalty At Cap` return a value only when one
hospital and one program FY are in the filter context (`HASONEVALUE`). A factor is therefore never summed or
averaged across hospitals or years by a visual, and the percentage cannot be turned into a total.

**Same program FY only (M7).** A factor joins to a ratio only on a matching `program_fy`.
`mart.vw_penalty` carries no ratio column; it labels each row (`fy_label`, `ratio_file_fy_matches`) with whether
a ratio file of that year is loaded, and adds the M5 break note for program years from the method change.
`mart.vw_penalty_measure` is the only view that holds both kinds of figure; it joins on hospital, measure and
program FY, and its ratio columns are `NULL` when no ratio file of that year exists. Test T14 fails the build if
a view mixes them structurally or if a ratio on a row is not the same-year ratio.

## Consequences

- The dashboard can state a reduction as a percentage with confidence and says plainly that it cannot state
  dollars. Anyone wanting dollars supplies their own assumption and sees it labelled as one.
- Percentages from different program years are listed side by side but not trended: the program years differ in
  data period and population (M5), and a visible break marker accompanies them.
- The newest factors appear in their own rows and their own sentence in [FINDINGS.md](../FINDINGS.md)
  (see the section "Payment reductions under HRRP, by program fiscal year"), never next to the older ratios. Where the two files share a program year, a consistency check
  compares their ratios (see the section "The payment file's excess readmission ratios against the PDC ratio file, same program FY"; D53).
- Peer comparisons of penalty percentages use the state or national set in the file. They are not CMS's peer
  groups, which the file carries as separate columns (M3, D51).
- The file's column set is larger than the spec's four-column fact; the extra columns are additions only (D47).
  A CCN in a payment file that is missing from the hospital dimension is rejected, not given a placeholder (D50).
- Critical access hospitals are outside the program (M8), so their absence from these facts is expected.

## Backed by

- [BUILD_SPEC.md](../../BUILD_SPEC.md) sections 1.2, 7, 8 (M5, M6, M7) and 10.1
- [sql/20_stg/50_stg_penalty.sql](../../sql/20_stg/50_stg_penalty.sql) (staging and the published-percentage check)
- [sql/30_dw/00_dw_tables.sql](../../sql/30_dw/00_dw_tables.sql) (`fact_hrrp_penalty`)
- [sql/30_dw/80_fact_hrrp_penalty.sql](../../sql/30_dw/80_fact_hrrp_penalty.sql)
- [sql/40_mart/70_vw_penalty.sql](../../sql/40_mart/70_vw_penalty.sql)
- [bi/measures.dax](../../bi/measures.dax)
- [bi/DASHBOARD_BUILD_SHEET.md](../../bi/DASHBOARD_BUILD_SHEET.md)
- [docs/METHODOLOGY.md](../METHODOLOGY.md) ("Penalty (M6)", "Program years and the ratio join (M7)")
- [tests/test_t14_penalty_fy_join.py](../../tests/test_t14_penalty_fy_join.py), [tests/test_penalty_assumptions.py](../../tests/test_penalty_assumptions.py)
- [docs/DEVIATIONS.md](../DEVIATIONS.md) D47, D50, D53
