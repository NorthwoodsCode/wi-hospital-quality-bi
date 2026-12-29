# Methodology

The method rules of `BUILD_SPEC.md` §8, and how each one is applied in this repository. Numbers are never
quoted here; they live in `docs/FINDINGS.md`, which `make findings` writes from queries (C4).

## What the measure is (M1)

The **excess readmission ratio** is CMS's risk-standardised ratio of a hospital's predicted 30-day readmissions
to its expected readmissions for the same patients, over a three-year performance period, for six conditions
and procedures (AMI, CABG, COPD, heart failure, hip or knee replacement, pneumonia). A ratio above 1.0 means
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
calculation groups hospitals into five peer groups by their share of dual-eligible patients, which these public
files do not carry. Every rank, z-score and percentile in the views and queries carries a `rank_basis` column or
a header caveat saying so, and the dashboard footer repeats it.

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
used fee-for-service only. Any view that places two program years side by side must carry a visible break
marker between FY 2026 and FY 2027, and no trend line may cross it unflagged. The current build holds one
program year of HRRP ratios; the rule is stated as a note on build-sheet page 3, and the break marker itself is
specified when a second program year is loaded (Phase 6 brings the FY 2027 payment factors, which are shown
labelled and apart, never in one row with FY 2026 ratios, M7).

## Penalty (M6, M7) — Phase 6

`penalty_pct = (1 − payment_adjustment_factor) × 100`, capped at 3% (factor 0.97), applied to base operating
DRG payments that these files do not contain. The repository reports the penalty **percentage** as fact and
shows dollars only as a user-entered what-if (assumed base operating DRG payments × penalty) in the dashboard,
never derived from other revenue fields. Penalty factors join to ratios only on a matching program FY; when the
newest factor file is a year ahead of the ratio file, both are shown, labelled, and never in one row (T14).

## Critical access hospitals (M8)

HRRP applies to hospitals paid under the inpatient prospective payment system. Critical access hospitals are
paid outside it and are not in HRRP; psychiatric, children's and Veterans Administration hospitals are outside
it too, and the coverage view shows each by hospital type. The absence of these hospitals from `dw.fact_hrrp`
is expected, not missing data. `dw.dim_hospital.is_critical_access` is derived
from the hospital type (with a warn-level cross-check on CCN characters 3–4, DEVIATIONS D21);
`mart.vw_coverage` and Q07 report the absence by hospital type with the reason `critical_access_exempt`.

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

## Sources for the program rules

The rules above come from `BUILD_SPEC.md` §8, which states them as the contract for this repository; the
program mechanics (the six measures, the three-year performance period, the dual-eligible peer groups, the
3% cap, the FY 2027 change in the data used) are CMS program facts as described on CMS's Hospital Readmissions
Reduction Program page (cms.gov, Acute Inpatient PPS, HRRP). Nothing in this file is derived from this
repository's data; the data facts are in `docs/FINDINGS.md`.

## Suppression

Sentinel strings in the source (`N/A`, `Not Available`, `Too Few to Report`, `Not Applicable`) become `NULL`
plus a `*_reason` column (`stg.sentinel_map`); an unknown sentinel fails the transform rather than passing
silently. `not_reported_reason` on the fact is `NULL` whenever the ratio is present. Finding F09 counts each
reason by measure.
