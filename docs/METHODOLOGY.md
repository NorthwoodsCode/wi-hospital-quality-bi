# Methodology

The method rules of `BUILD_SPEC.md` §8, and how each one is applied in this repository. Numbers are never
quoted here; they live in `docs/FINDINGS.md`, which `make findings` writes from queries (C4).

## What the measure is (M1)

The **excess readmission ratio** is CMS's risk-standardised ratio of a hospital's predicted 30-day readmissions
to its expected readmissions for the same patients, over a multi-year performance period, for six conditions
and procedures (AMI, CABG, COPD, heart failure, hip or knee replacement, pneumonia). The period is three years
of discharges through program FY 2026 (the FY 2025 and FY 2026 ratio files loaded here each name a three-year
window, one year apart); the FY 2027 payment file's variable-description tab states a two-year data period,
July 1, 2023 to June 30, 2025 (M5). A ratio above 1.0 means
more readmissions than expected for that hospital's patients; below 1.0 means fewer. It is not a raw rate, and
two hospitals with the same raw rate can sit on opposite sides of 1.0. The fact table keeps the ratio, the
predicted and expected rates, and the published discharge and readmission counts; `excess_flag` is the ratio
above 1.0 (`sql/20_stg/20_stg_hrrp.sql`).

Language follows the spec's constraint C3: results are "above 1.0" or "higher than expected", never "worst" or
"failing". A statistical outlier is a statistical statement, not a rating.

## Small volumes (M2)

Rows with fewer discharges than `low_volume_threshold` in `config/settings.yml` carry `low_volume_flag = 1`.
They are shown, flagged, and left out of every peer statistic (rank, z-score, percentile, quartile, Tukey
fences). A withheld discharge count is unknown volume, not low volume: CMS withholds the count when the
readmission count is too few to report, and such rows still carry a ratio, so they stay in the peer set with
`low_volume_flag = NULL`. Q06 and finding F08 show how often each case occurs, including how many low-volume
rows carry a ratio at all (CMS applies its own minimum case count before computing one).

## Peer groups (M3)

**The peer groups here are not CMS's peer groups.** State peers are the hospitals in the same state that report
the measure for the same program fiscal year; national peers are all reporting hospitals. CMS's payment
calculation groups hospitals into five peer groups by their share of dual-eligible patients. The hospital-level
ratio files do not carry that grouping; the IPPS supplemental file loaded in Phase 6 does (D51), so `vw_penalty`
passes CMS's dual proportion and peer group assignment through as published and `vw_penalty_measure` carries
the CMS peer-group median ERR per condition. The two kinds of peer are never mixed: every rank, z-score and
percentile on a ratio uses state or national peers and carries a `rank_basis` column or a header caveat saying
so, the dashboard footer repeats it, and nothing recomputes CMS's grouping.

## Statistics (M4)

- **z-score** = (ratio − peer mean) / peer sample standard deviation (`STDEV`), over the state peer set, `NULL`
  when fewer than `min_peers_for_z` hospitals report (Q02, `mart.vw_hrrp_scorecard.state_z`).
- **National position** = `PERCENT_RANK()` (share of national peers with a lower ratio, shown as a percentile)
  and `NTILE(4)` (quartile 1 = lowest ratios, 4 = highest) over national peers (Q03).
- **Robust outliers** = Tukey fences at Q1 − k × IQR and Q3 + k × IQR, quartiles from `PERCENTILE_CONT`,
  k = `outlier_fence_multiplier` (Q08, `state_tukey_outlier`). Fences are applied only when the peer count
  reaches `min_peers_for_z`.
- **Rank** = `DENSE_RANK()` ascending on the ratio, so rank 1 is the lowest ratio among state peers (Q01).

All peer statistics use the same peer set: reporting hospitals not flagged low-volume.

## The FY 2027 method change (M5)

From program FY 2027 CMS computes the ratios from Medicare Advantage plus fee-for-service claims; earlier years
used fee-for-service only. The FY 2027 payment file's variable-description tab also states a shorter data
period, July 1, 2023 to June 30, 2025 (two years), where the FY 2026 file states July 1, 2021 to June 30, 2024
(three years). Any view that places two program years side by side must carry a visible break marker between
FY 2026 and FY 2027, and no trend line may cross it unflagged.

Two program years of hospital-level ratios are loaded (FY 2025 from the Provider Data Catalog archive and
FY 2026, DEVIATIONS D58) and two of payment adjustment factors (FY 2026 and FY 2027). The year pair of ratios
is the year-over-year view, `mart.vw_hrrp_trend`: each hospital × measure × FY row carries the hospital's own
prior year, a change only where both years report, and the state and national medians of both years. The
break is a setting, not a literal: `config/settings.yml` `method_break_after_fy` (2026) reaches
`mart.method_breaks` and `mart.scope_settings`, and `method_break_flag` with `break_note` is set on any pair of
years that straddles it (D59). Both loaded ratio years are before the break, so no flag is set today and F21
says so in words; when FY 2027 ratios are loaded the flag fires without a code change, and the dashboard draws
the marker from it (build sheet page 3, visual 9). The factors remain the other place two years sit side by
side: listed, never trended, with `vw_penalty.fy_label` carrying the M5 note on every FY 2027 row, findings
F15 and F17 and Q11 repeating it, and the FY 2027 factors never joined to the FY 2026 ratios (M7, T14).

## Penalty (M6)

The penalty is the **payment adjustment factor** CMS publishes per hospital and program fiscal year in the IPPS
final rule's HRRP supplemental data file (D45). `penalty_pct = (1 − payment_adjustment_factor) × 100` is the
percentage by which that hospital's base operating DRG payments are reduced in that year. The factor runs from
0.97, the 3% maximum reduction (`at_cap_flag`), to 1.0, no reduction (`reduction_flag = 0`). CMS publishes the
same number as a 'Payment reduction percentage'; the repository keeps it beside the computed value
(`penalty_pct_published`) and rejects a row where the two disagree by more than rounding (`stg.reject_penalty`,
reason `reduction_pct_disagrees`; a test states that no row does). The files carry no payments, so **no dollar
amount is computed anywhere in this repository**: the dashboard's 'What-if Penalty $' multiplies a number the
user types (assumed base operating DRG payments) by the hospital's penalty percentage and says so on the page;
it is never derived from revenue, cost-report or discharge fields. The supplemental file also carries the
per-condition inputs to the factor (eligible discharges, the payment file's own ERR, the CMS peer-group median
ERR, a Y/N penalty indicator and the DRG payment ratio); `fact_hrrp_penalty_measure` and `vw_penalty_measure`
reproduce them as published (D47, D52). Since Phase 10 the reduction is also **recomputed from those inputs**
(M12) and shown beside the published factor as a check; the published factor remains the reported value, and the
recomputation never replaces it.

## Program years and the ratio join (M7)

Two program years of factors are loaded: the year of the hospital-level ratio file and the newest year (§13).
A factor joins to a ratio **only on the same program FY**. `vw_penalty_measure` is the only view that carries
both: its PDC ratio column is filled only where `program_fy` matches, and `pdc_ratio_file_loaded` says whether a
ratio file for that year exists at all. `vw_penalty` carries no ratio column and labels every row (`fy_label`,
`ratio_file_fy_matches`) with whether the loaded ratio file is of the same year. The newest factor file is a
year ahead of the ratio file, so its factors are shown apart, in their own rows and their own sentence (F15),
never beside the older ratios in one row. T14 fails the build if any view breaks this, structurally (a mart view
with both kinds of column must carry `program_fy` and be named in the test) and on the data (every PDC ratio on
a row is the same-year ratio of that hospital and measure). Where the two files share a year, the payment
file's ERR and the PDC ratio are compared as a consistency check (F16, D53); agreement is a property of the
files, not a finding about hospitals.

## Critical access hospitals (M8)

HRRP applies to hospitals paid under the inpatient prospective payment system. Critical access hospitals are
paid outside it and are not in HRRP; psychiatric, children's and Veterans Administration hospitals are outside
it too, and the coverage view shows each by hospital type. The absence of these hospitals from `dw.fact_hrrp`
is expected, not missing data. `dw.dim_hospital.is_critical_access` is derived
from the hospital type (with a warn-level cross-check on CCN characters 3–4, DEVIATIONS D21);
`mart.vw_coverage` and Q07 report the absence by hospital type with the reason `critical_access_exempt`.
The survey (HCAHPS) and spending (MSPB) files are different: both carry critical access hospitals, the
spending file with every score withheld and a footnote, so there a critical access hospital is
`present_all_suppressed` and its own rows say why (D61); `critical_access_exempt` is an HRRP and payment-file
reason only.

## System-level figures (M9)

A health system's figure is the discharge-weighted mean of its hospitals' ratios,
`Σ ratio × discharges / Σ discharges`, shown next to the simple mean (Q05, `mart.vw_system_scorecard`). Both
are labelled "descriptive, not a CMS measure": CMS evaluates hospitals, not systems. The weighted mean can only
use hospitals whose discharge count is published; the view says how many that is.

## Published comparisons beat home-made ones (M10) — Phase 5

Where CMS publishes an interval or a comparison category, the repository prefers it over its own z-score
for "different from national". In the current unplanned-visits release the category and the interval exist
for the four outpatient measures only (D39; finding F12 counts both by measure): `vw_unplanned_visits`
carries them as published (`comparison_category`, `comparison_label`, `lower_estimate`, `higher_estimate`)
and the dashboard shows those labels, never a recoloured version of them. The readmission rows carry the
rate and the counts, no interval and 'Not Available' as the category, so the comparison to expected for
readmissions rests on the HRRP ratio. Q09 and finding F13 report, per condition, how alike the HRRP ratio and the 30-day
readmission rate rank hospitals (a Pearson correlation over the hospitals that have both, `NULL` below
`min_peers_for_z` pairs); that describes two statistics, it is not a category, and no hospital is labelled
by it.

## Patient experience and spending beside the ratios (M11) — Phase 7

The HCAHPS survey file and the Medicare Spending Per Beneficiary file are modelled as two further measure
families, kept beside the readmission ratios and never combined with them by value. HCAHPS rows are of three
kinds, told apart by the measure id's suffix in staging (D60): a **star rating** (1 to 5, CMS's own summary of
a domain's linear score), a **linear mean score** (0 to 100) and an **answer percentage** (the share of
patients giving one answer). The direction in which a value is more favourable is part of the measure
(`dim_measure.better_direction`): higher for stars, linear scores and the "Always", "Yes, definitely", "9 or 10"
and "definitely recommend" answers, lower for "Sometimes or Never", "No", "0 to 6" and "would not recommend",
and none for a middle answer ("Usually", "7 or 8", "probably"), which `vw_hcahps` leaves unranked. These are
patient-reported experience, not clinical outcomes, and a hospital without a rating is one whose rating CMS
withheld, not a low one.

The MSPB score is CMS's risk-adjusted, price-standardised Medicare spending for an episode around an inpatient
stay divided by the national median, so 1.0 is that median by construction and lower is less spending (D61); it
is spending, not quality. `vw_mspb` ranks state peers (1 = lowest score) and gives the national percentile and
quartile; its `state_median` and `national_median` are medians of the published scores over reporting hospitals,
a different statistic from CMS's 1.0, which they need not equal, and `score_above_one_flag` reads the 1.0 line.

The same peer rules as M3 and M4 apply: state peers are same-state hospitals reporting the measure, national
peers are all reporting hospitals, medians are over reporting hospitals, and `rank_basis` says so on every
row. Q14 puts a hospital's MSPB score, its current-FY HRRP counts and its summary star on one row for reading
side by side; the three rest on three different periods and populations, and nothing is inferred from one to
another. The survey and spending periods are calendar years and differ from the HRRP performance period; every
row names its own.

## Contribution by condition (M12) — Phase 10

For one hospital and one program FY, using only columns of the payment adjustment file:

```
contribution_pct(c) = neutrality_modifier × drg_payment_ratio(c) × max(ERR(c) − peer_group_median_ERR(c), 0) × 100
                      where the penalty indicator of condition c is Y; otherwise (N or NULL) 0
penalty_uncapped_pct   = Σ contribution_pct(c) over the six conditions
penalty_recomputed_pct = min(3, penalty_uncapped_pct)        -- 3 is the M6 cap (factor 0.97)
```

The same computation as a path, one hospital and one program FY at a time:

```mermaid
flowchart TD
    inp["Payment adjustment file, per condition:<br/>ERR, CMS peer-group median ERR, DRG payment ratio,<br/>neutrality modifier, penalty indicator"] --> ind{"penalty indicator Y?"}
    ind -- "N or NULL" --> zero["contribution = 0"]
    ind -- "Y" --> med{"ERR at or below the<br/>peer-group median?"}
    med -- "yes, a tie at four<br/>decimals too (D52)" --> zero
    med -- "no: above it, or the ERR<br/>or the median is withheld" --> wh{"every input published?"}
    wh -- "no (D69)" --> nul["contribution NULL, and the whole hospital-year's<br/>recomputation, shares and ranks are NULL"]
    wh -- "yes" --> con["contribution = modifier × DRG payment ratio<br/>× (ERR − median) × 100"]
    zero --> sum["uncapped sum over the six conditions,<br/>unrounded (rounding is for display only)"]
    con --> sum
    sum --> cap["recomputed = min(3, uncapped sum),<br/>still unrounded"] --> cmp{"within the tolerance of the published<br/>reduction, (1 − factor) × 100?"}
    cmp -- "yes" --> ok["recompute_matches = 1;<br/>the published factor stays the fact (M6)"]
    cmp -- "no" --> res["recompute_matches = 0,<br/>residual shown beside the factor"]
    sum --> sha["shares of the uncapped sum; rank by contribution,<br/>ties by condition code; rank one is the largest contribution<br/>(NULL when nothing contributes or the year is not recomputable)"]
```

Rules that go with it:

1. **The published factor is the reported fact (M6).** The recomputation is shown beside it as a check, never in
   its place: `vw_penalty.penalty_pct` is the reported value, `penalty_recomputed_pct` the check, and
   `recompute_residual_pct` their difference.
2. The unit is **percentage points of base operating DRG payments**. No dollars (M6).
3. `ERR` is the payment file's own ERR. The Provider Data Catalog ratio is never used here (M7).
4. The unrounded contributions are summed, then the outputs are rounded. Summing rounded contributions drifts.
5. When the cap binds (`cap_binds_flag`), contributions are shown uncapped and labelled; shares
   (`contribution_share_pct`) are shares of the uncapped sum.
6. A contribution describes one hospital's own payment base. Contributions are **never added or averaged across
   hospitals**; finding F23 counts hospitals and takes a median, it does not sum.
7. "Matches" (`recompute_matches`) means the absolute residual is within `settings.penalty_recompute_tolerance_pct`,
   default 0.01: one unit of the factor's fourth published decimal.
8. The cap is a program constant, not a setting. `at_cap_flag` writes it as the literal 0.97 in
   `sql/30_dw/80_fact_hrrp_penalty.sql`; `mart.penalty_recompute` writes it once as 3, with a comment naming M6,
   and T18 asserts the two agree.
9. A Y indicator on a tie at four decimals (D52) contributes 0, whatever its DRG payment ratio. A Y row that is
   not at or below the median (above it, or with the ERR or the median itself withheld) and has a withheld input (a `.` in the DRG payment ratio, D69) leaves its contribution, and the whole
   hospital-year's recomputation, `NULL`, including every condition's share and rank: a partial sum is never shown
   as a match, and a partial ranking never names a top condition.

The formula is written once, in `mart.penalty_contribution` and `mart.penalty_recompute`
(`sql/40_mart/70_vw_penalty.sql`); `vw_penalty`, `vw_penalty_measure`, Q16, findings F22 and F23, the profile
section and T18 all read those. The `docs/DATA_PROFILE.md` section "Penalty recomputed from its per-condition
inputs" reports how every hospital-year in the file reconciles, nationally and in scope; the numbers are the
view's own, never typed here.

## Sources for the program rules

The rules above come from `BUILD_SPEC.md` §8, which states them as the contract for this repository; the
program mechanics (the six measures, each program year's data period, the dual-eligible peer groups, the
3% cap, the FY 2027 change in the data used) are CMS program facts as described on CMS's Hospital Readmissions
Reduction Program page (cms.gov, Acute Inpatient PPS, HRRP) and in the variable-description tab of the
supplemental data files (the `.` convention, the 25-discharge minimum for a condition to count). The meaning
of the HCAHPS star rating, linear mean score and answer percentages and of the MSPB score follows the
Provider Data Catalog's data dictionaries for the two files and CMS's Care Compare measure descriptions
(M11). The contribution rule (M12) follows CMS's HRRP payment methodology as described in the HRRP payment
methodology infographic on the same CMS page, the variable-description tab of the supplemental data files, and
42 CFR 412.152 and 412.154 (the definitions of the excess readmission ratio and the payment adjustment factor);
they are cited, not quoted. Nothing in this file is derived from this repository's data; the data facts are in
`docs/FINDINGS.md`.

## Suppression

Sentinel strings in the source (`N/A`, `Not Available`, `Too Few to Report`, `Not Applicable`) become `NULL`
plus a `*_reason` column (`stg.sentinel_map`); an unknown sentinel fails the transform rather than passing
silently. The payment adjustment file writes `.` where a hospital has no eligible discharges for a condition
(`no_eligible_discharges`) and, in the FY 2026 file, leaves some pneumonia cells blank instead (`blank`, D46);
a `.` in a DRG payment ratio where discharges exist is `not_available`. Those two sentinels are scoped to the
payment files (`stg.sentinel_map.applies_to = 'penalty'`), so a `.` in a Provider Data Catalog file is an
`unparseable:*` reject, not a reason. `not_reported_reason` on the ratio fact
is `NULL` whenever the ratio is present. Finding F09 counts each reason by measure. In the HCAHPS file
`Not Applicable` marks the two value columns that are not the row's type and is never a row's own value;
a withheld star or percentage is `Not Available` with a footnote on the row, and a withheld linear score is
`Not Available` without one, because the file has no footnote column for linear scores (D60). The MSPB file
withholds a score as `Not Available` with a footnote (D61). F14 and Q10 count the footnotes of all four files.
