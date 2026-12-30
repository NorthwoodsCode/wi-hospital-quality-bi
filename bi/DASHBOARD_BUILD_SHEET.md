# Dashboard build sheet

A person builds the dashboard by hand from this sheet in **Power BI Desktop** (BUILD_SPEC H1, decided by the
owner on 2026-12-29; it is also the §13 default). No BI-tool file is generated
or committed (BUILD_SPEC §1.2); a rendered preview of these three pages, `bi/preview/index.html`, is written by
`make preview` from the exports so the sheet can be read without the tool (D67, ADR 0005). It is a preview of this
sheet, not the dashboard. Pages 1, 2 and 3 are specified, including the penalty card,
the per-year payment table and the what-if parameter on page 2 (Phase 6, `vw_penalty` and `vw_penalty_measure`),
the HCAHPS stars and MSPB score on page 2 and the year-over-year chart with the M5 break marker on page 3
(Phase 7, `vw_hcahps`, `vw_mspb`, `vw_hrrp_trend`).

Every number the dashboard shows comes from the CSVs in `exports/`, written by `make export` from the `mart`
views. The dashboard needs no database.

## 1. Data source

1. **Get data > Text/CSV** for each file in `exports/`, in this order, keeping the file name as the table name:
   `vw_hospital.csv`, `vw_hrrp_scorecard.csv`, `vw_system_scorecard.csv`, `vw_unplanned_visits.csv`,
   `vw_penalty.csv`, `vw_penalty_measure.csv`, `vw_hcahps.csv`, `vw_mspb.csv`, `vw_hrrp_trend.csv`,
   `vw_coverage.csv`, `vw_data_quality.csv`, `vw_hospital_summary.csv`, `vw_scope_settings.csv` (one row, the thresholds the mart
   read; disconnected, read by `[Recompute Tolerance]` for visual 17's caption). Text columns are quoted in the files, numbers are not.
   `vw_hrrp_scorecard.csv` now holds two program fiscal years of ratios (D58); step 5 adds the column that keeps
   every single-year visual on the current year.
2. In Power Query, for every table: first row as headers (default); set types explicitly:
   - every `*_id` column and `zip_code` → **Text** (CCNs keep leading zeros);
   - `*_flag`, `is_critical_access`, `has_emergency_services`, `has_hrrp_rows`, `has_unplanned_rows`, `has_penalty_rows`,
     `has_hcahps_rows`, `has_mspb_rows`, `excess_flag`, `low_volume_flag`, `reported_flag`, `state_tukey_outlier`,
     `ratio_file_fy_matches`, `penalty_indicator`, `pdc_ratio_file_loaded`, `pdc_ratio_matches`, `prior_excess_flag`,
     `method_break_flag`, `score_above_one_flag`, `recompute_matches`, `cap_binds_flag` → **Whole number** (0/1; blank stays blank);
   - `excess_readmission_ratio`, `predicted_rate`, `expected_rate`, `state_z`, `state_peer_mean`,
     `state_peer_median`, `state_lower_fence`, `state_upper_fence`, `national_percentile`, `national_median`,
     `weighted_ratio`, `simple_mean_ratio`, `score`, `lower_estimate`, `higher_estimate`, `payment_adjustment_factor`,
     `penalty_pct`, `penalty_pct_published`, `dual_proportion`, `neutrality_modifier`, `state_median_penalty_pct`,
     `national_median_penalty_pct`, `supplemental_err`, `cms_peer_group_median_err`, `excess_vs_peer_median`,
     `drg_payment_ratio`, `pdc_excess_readmission_ratio`, `value`, `response_rate_pct`, `state_median`,
     `prior_ratio`, `ratio_change`, `prior_state_median`, `prior_national_median`, `penalty_contribution_pct`,
     `contribution_share_pct`, `penalty_uncapped_pct`, `penalty_recomputed_pct`, `recompute_residual_pct`,
     `top_contribution_share_pct`, `lowest_ratio`, `highest_ratio` → **Decimal number**;
   - `discharges`, `readmissions`, `state_rank`, `state_peer_n`, `national_quartile`, `national_peer_n`,
     `program_fy`, `rows`, `layer_order`, `measures_present`, `measures_reported`, `denominator`, `patients`,
     `patients_returned`, `cms_peer_group`, `measures_eligible`, `measures_with_penalty_indicator`,
     `eligible_discharges`, `completed_surveys`, `prior_fy`, `prior_discharges`, `years_between`, `contribution_rank`,
     `conditions_contributing`, `measures_with_rows`, `measures_above_one`, `measures_at_or_below_one`, `measures_low_volume`,
     `measures_unknown_volume`, `measures_state_tukey_outlier`, `low_volume_threshold`, counts → **Whole number**;
   - `period_start`, `period_end`, `source_modified` → **Date**; `loaded_at` → **Date/Time** (UTC).
3. Add a table **Measures** (Home > Enter data, one empty column, rename) and paste every measure from
   `bi/measures.dax`. Tool-neutral definitions are in `bi/measures.md`.
4. Add a table **Measure List** = `DISTINCT ( SELECTCOLUMNS ( vw_hrrp_scorecard, "measure_id", [measure_id], "condition_code", [condition_code], "measure_name", [measure_name] ) )`
   (Modeling > New table). It drives the measure slicer.
5. Add two calculated columns on `vw_hrrp_scorecard` (Modeling > New column):
   `Reporting Status = IF ( ISBLANK ( vw_hrrp_scorecard[not_reported_reason] ), "reported", vw_hrrp_scorecard[not_reported_reason] )`
   (page 3 visual 5 uses it as its legend), and
   `Is Current FY = IF ( vw_hrrp_scorecard[program_fy] = MAXX ( ALL ( vw_hrrp_scorecard ), vw_hrrp_scorecard[program_fy] ), 1, 0 )`.
   Add the same `Is Current FY` column to `vw_system_scorecard` (the formula with that table's name). Put a
   **page-level filter** `Is Current FY = 1` from each of the two tables on pages 1, 2 and 3, so every ratio
   visual reads the current program FY only (two years are in the file, D58). The filter touches only those two
   tables: page 3 visuals 9 and 10 read `vw_hrrp_trend`, the one place the two years meet, and keep both years.
   Nothing types the year.
6. Add the what-if parameter (Modeling > New parameter > Numeric range): name **Assumed Base Operating DRG Payments**,
   data type Whole number, minimum 0, maximum 500000000, increment 1000000, default 0, "Add slicer to this page"
   ticked while on page 2. Power BI creates a table of that name, the measure `[Assumed Base Operating DRG Payments Value]`
   and a slicer; `bi/measures.dax` refers to that measure. It is the only source of dollars on the dashboard (M6).
7. Refresh after every `make export`. The file `vw_data_quality.csv` carries the load time, which page 3 shows.

## 2. Relationships (Model view)

| From (many) | To (one) | Cardinality | Filter direction |
|---|---|---|---|
| `vw_hrrp_scorecard[hospital_id]` | `vw_hospital[hospital_id]` | many-to-one | single (hospital → scorecard) |
| `vw_coverage[hospital_id]` | `vw_hospital[hospital_id]` | many-to-one | single |
| `vw_unplanned_visits[hospital_id]` | `vw_hospital[hospital_id]` | many-to-one | single (hospital → unplanned visits) |
| `vw_penalty[hospital_id]` | `vw_hospital[hospital_id]` | many-to-one | single (hospital → penalty; two rows per hospital, one per program FY) |
| `vw_penalty_measure[hospital_id]` | `vw_hospital[hospital_id]` | many-to-one | single |
| `vw_penalty_measure[measure_id]` | `Measure List[measure_id]` | many-to-one | single |
| `vw_hrrp_scorecard[measure_id]` | `Measure List[measure_id]` | many-to-one | single |
| `vw_system_scorecard[measure_id]` | `Measure List[measure_id]` | many-to-one | single |
| `vw_system_scorecard[health_system]` | `vw_hospital[health_system]` | many-to-many | single (hospital → system scorecard) |
| `vw_hcahps[hospital_id]` | `vw_hospital[hospital_id]` | many-to-one | single (hospital → survey; one row per measure in the file) |
| `vw_mspb[hospital_id]` | `vw_hospital[hospital_id]` | many-to-one | single (hospital → spending; one row per hospital) |
| `vw_hrrp_trend[hospital_id]` | `vw_hospital[hospital_id]` | many-to-one | single |
| `vw_hrrp_trend[measure_id]` | `Measure List[measure_id]` | many-to-one | single |
| `vw_hospital_summary[hospital_id]` | `vw_hospital[hospital_id]` | one-to-one (both columns are unique, T20; Power BI detects it as such) | both (the only direction Power BI allows on one-to-one; harmless: the summary carries no measure that is summed, and the hospital slicer reaches it either way) |

Keep `vw_data_quality` unrelated: it is a standalone table for page 3. The coverage row with reason
`not_in_hospital_file` has no match in `vw_hospital`; Power BI shows it under the blank hospital, which is the
correct reading (that CCN is not in the hospital list). Do **not** relate `vw_penalty` or `vw_penalty_measure`
to `vw_hrrp_scorecard`: the only legitimate join between a factor and a ratio is already inside
`vw_penalty_measure`, on the same program FY (`pdc_excess_readmission_ratio`, M7); a model relationship would
let FY 2027 factors sit next to FY 2026 ratios. Do not relate `vw_hcahps` or `vw_mspb` to `vw_hrrp_scorecard`
or to each other: they meet through `vw_hospital` only, and no visual combines a star, a spending score and a
ratio by value (M11). `vw_system_scorecard` holds both program years; its `Is Current FY` column and the
page-level filter from §1 step 5 keep its rows to the current year wherever it is used.

## 3. Design rules (every page)

- Diverging colour scale centred on **1.0**, colour-blind safe (Power BI "Diverging" with blue below, orange
  above, light grey at 1.0). Never red/green alone; every colour cue also has a label or a reference line.
- Footer on every page: a card visual bound to the measure `[Footer Text]` from `measures.dax` (it reads the
  program FY and the performance period from `vw_hrrp_scorecard`, so nothing is typed). Card: no category label,
  small font, full page width, bottom edge.
- Tooltip on every ratio visual: "Excess readmission ratio: predicted / expected 30-day readmissions for this
  hospital's patients, risk-standardised. Above 1.0 = more readmissions than expected (M1)."
- No 3-D visuals. No pie chart with more than three slices. Page 3 is not optional.
- Language: "above 1.0", "higher than expected", "outside the fences". Never "worst", "bad", "failing" (C3).

## 4. Page 1 — State overview

**Title (text box):** *Which hospitals have more readmissions than expected?*

Slicers (top strip, horizontal): `Measure List[condition_code]` (single select, default HF),
`vw_hospital[health_system]`, `vw_hospital[hospital_type]`. **Single-system state:** while `vw_hospital[health_system]`
has one distinct value (`[Systems In Scope]` = 1), the system slicer filters nothing; disable it (Format > General >
Effects, or Edit interactions: none) and place a caption text box beside it: if the one value is `Unreviewed`,
"Health-system review pending (H2): no hospital is assigned to a system yet."; otherwise "One system in the data."
Remove the caption once the review (H2) assigns systems.

| # | Visual | Fields | Settings |
|---|---|---|---|
| 1 | Card | `[Hospitals In Scope]` | Title "Hospitals in scope" |
| 2 | Card | `[Hospitals Reporting]` | Title "Hospitals reporting this measure"; responds to the measure slicer |
| 3 | Card | `[Share Above 1.0]` | Format percentage, 1 decimal; title "Share of results above 1.0" |
| 4 | Card | `[Median Ratio]` | 4 decimals; title "Median ratio" |
| 5 | Bar chart (horizontal) | Axis `vw_hospital[hospital_name]`; value `MAX(vw_hrrp_scorecard[excess_readmission_ratio])`; legend none | Sort by value descending; **constant line at 1.0** (Analytics pane, label "expected = 1.0"); conditional colour by the diverging scale centred 1.0; filter `reported_flag = 1`; tooltip adds `discharges`, `state_rank`, `state_peer_n`, `low_volume_flag`, `rank_basis` |
| 6 | Scatter | X `discharges`, Y `excess_readmission_ratio`, details `hospital_id`, size none, legend `low_volume_flag` | Constant Y line at 1.0; title "Ratio vs discharges: small volumes scatter more (M2)"; points with blank discharges are omitted by the tool, so add a card next to it: `[Unknown-Volume Results]` titled "reported ratios with a withheld discharge count" |
| 7 | Table (small) | `condition_code`, `[Results Reported]`, `[Results Above 1.0]`, `[Share Above 1.0]`, `[Low-Volume Results]` | Ignores the measure slicer (Edit interactions: none) so all six rows show |
| 8 | Text box | Peer-group note | "State rank and z-score compare same-state hospitals reporting the measure. These are not CMS peer groups (M3)." |

Footer as in §3.

## 5. Page 2 — Hospital and system drill-down

**Title (text box):** *How does this hospital compare with its peers?*

Slicers (top strip): `vw_hospital[hospital_name]` (single select, search box on, no default: the page says
"choose a hospital" until one is picked), `vw_hospital[health_system]` (narrows the hospital list; in the
single-system state it is disabled with the same caption as on page 1).

| # | Visual | Fields | Settings |
|---|---|---|---|
| 1 | Multi-row card | `vw_hospital[hospital_name]`, `hospital_type`, `health_system`, `system_mapping_source`, `is_critical_access`, `overall_rating` | Title "Hospital"; `system_mapping_source` stays visible so an `Unreviewed` system is read as unreviewed, not as independent |
| 2 | Matrix | Rows `vw_hrrp_scorecard[condition_code]`; values `MAX(excess_readmission_ratio)`, `MAX(state_rank)`, `MAX(state_peer_n)`, `MAX(national_percentile)`, `MAX(national_quartile)`, `MAX(state_z)`, `FIRSTNONBLANK(rank_basis, 1)` | Title "Six HRRP measures, program FY {program_fy}" (bind the title to `[Program FY]`); conditional background on the ratio with the diverging scale centred 1.0; blank ratio shows `not_reported_reason` in the tooltip; a `low_volume_flag` of 1 shows the ratio in grey text (M2) |
| 3 | Clustered bar | Axis `condition_code`; values `MAX(excess_readmission_ratio)` and `MAX(state_peer_median)` | Title "This hospital against the state median"; constant line at 1.0; legend labels "hospital", "state median (reporting, not low-volume)" |
| 4 | Table | `vw_unplanned_visits[measure_name]`, `unit`, `score`, `lower_estimate`, `higher_estimate`, `denominator`, `comparison_label`, `comparison_category`, `period_label` | Title "Unplanned visits, as published by CMS"; sort by `measure_id`; conditional font colour on `comparison_label` driven by the `comparison_category` column (rules: `better` blue, `no_different` grey, `worse` orange; `too_few` and `not_available` keep the default colour), so the published label text is shown and the colour rule never parses it; `lower_estimate` and `higher_estimate` are blank on every inpatient row (D39); blank `score` rows keep `not_reported_reason` in the tooltip |
| 5 | Table (narrow) | `vw_unplanned_visits[measure_id]`, `footnote_texts` | Title "Footnotes on this hospital's rows (CMS wording)"; filter `footnote_codes` is not blank; word wrap on |
| 6 | Text box | Comparison note | "CMS publishes the 'Compared to National' category and the interval for the four outpatient measures only in this release; readmission rows show the rate and the counts, with no interval and 'Not Available' as the category. The comparison to expected for readmissions is the HRRP ratio above (M10, D39)." |
| 7 | Slicer | `vw_penalty[program_fy]` | Single select, default the newest year; placed at the top of the penalty block; drives visuals 8, 10 and 11 only |
| 8 | Card | `[Penalty %]` | Title bound to `[Penalty Title]`; format 3 decimals with a "%" suffix in the format string (`0.000"%"`); hospital-level only, so it stays blank until one hospital and one year are chosen; add `[Penalty At Cap]` as a small card beside it |
| 9 | Table | `vw_penalty[program_fy]`, `fy_label`, `payment_adjustment_factor`, `penalty_pct`, `penalty_pct_published`, `at_cap_flag`, `state_rank`, `state_peer_n`, `national_percentile`, `cms_peer_group`, `measures_eligible`, `measures_with_penalty_indicator` | Title "Payment adjustment by program FY (M6)"; both years side by side, sorted by `program_fy` descending; ignores slicer 7 (Edit interactions: none) so the two years are always both visible; `fy_label` says which year matches the ratio file (M7) and carries the M5 note on FY 2027 rows; the two years are listed, not trended: no line or delta between them, because FY 2027 rests on a different data period and population (M5, page 3 visual 7); `state_rank` 1 = largest reduction among the state's hospitals in the file |
| 10 | Slicer + card | The what-if slicer from §1 step 6 and a card `[What-if Penalty $]` | Card title "What-if: reduction on the amount you enter"; currency format, 0 decimals; a text box under it: "Dollars here come only from the amount entered above; the CMS files carry no payments (M6)" |
| 11 | Table | `vw_penalty_measure[condition_code]`, `eligible_discharges`, `supplemental_err`, `cms_peer_group_median_err`, `excess_vs_peer_median`, `penalty_indicator`, `pdc_excess_readmission_ratio`, `pdc_ratio_file_loaded`, `drg_payment_ratio`, `penalty_contribution_pct`, `contribution_share_pct` | Title "Conditions behind the factor (payment-file values; PDC ratio for the same program FY only, M7)"; filtered by slicer 7; a blank `pdc_excess_readmission_ratio` with `pdc_ratio_file_loaded` 0 is expected for the newer year; `penalty_indicator` is CMS's own Y/N (D52); the last three columns are the M12 input and outputs: the contribution in percentage points of base operating DRG payments and its share of the hospital-year's uncapped sum (visual 16); a blank contribution on a Y row is a withheld input (D69), never 0 |
| 12 | Text box | Penalty note | "The payment adjustment factor is CMS's; the penalty is (1 − factor) × 100 of base operating DRG payments, capped at 3%. CMS's peer groups (dual proportion, 1 to 5) appear here as published; the state ranks above use state peers (M3). The FY 2027 factors stand apart from the FY 2026 ratios in visual 2 and are never joined to them (M7). From FY 2027 CMS uses Medicare Advantage plus fee-for-service stays over a shorter data period, so the two years above are listed, not trended (M5)." |
| 13 | Card + matrix | Card `[Summary Star]`; matrix rows `vw_hcahps[measure_short_name]`, values `MAX(value)`, `MAX(state_median)`, `MAX(national_median)`, `MAX(state_rank)`, `MAX(state_peer_n)`; filter `measure_type = "star"` | Title bound to `[HCAHPS Title]` ("Patient experience, HCAHPS survey {period}"); the card shows the summary star rating (1 to 5) or "not published" with `not_reported_reason` in the tooltip; sort rows so `H_STAR_RATING` is first (sort by `measure_id` is enough); stars are CMS's own summary and higher is more favourable, so the colour scale here is sequential, not the 1.0 diverging scale; a blank star is a withheld rating, never a low one (D60). Place a second, collapsed matrix for `measure_type = "percent"` (`measure_short_name`, `value`, `better_direction`, `state_median`) for the reader who wants the answers behind a star; `better_direction` is shown as text so a "none" row is read as a middle answer |
| 14 | Card + table | Card `[MSPB Score]`; table `vw_mspb[score]`, `state_rank`, `state_peer_n`, `state_median`, `national_median`, `national_percentile`, `national_quartile`, `period_label`, `footnote_texts` | Title "Medicare spending per beneficiary (1.0 = national median, lower is less spending)"; card format `0.000`, "not published" when blank (critical access hospitals are in the file with the score withheld, D61); constant line at 1.0 on any bar built from `score`, with the diverging scale centred on 1.0 reused here because 1.0 is again the reference; `rank_basis` in the tooltip |
| 15 | Text box | Experience and spending note | "Stars are patient-reported experience and the spending score is Medicare episode spending over the national median; neither is a readmission result. Each sits on its own period (shown in its title) and is read beside the ratios in visual 2, never combined with them (M11)." |
| 16 | Bar chart (horizontal) | Axis `vw_penalty_measure[condition_code]`; value `[Penalty Contribution]`; legend none | Title bound to `[Contribution Title]` (names the unit and the program FY); sorted by value descending; **one colour** (a magnitude, not the diverging ratio scale: use the sequential blue); filtered by slicer 7 and the hospital; data labels on, 4 decimals; a text box under it: "Bars sum, within rounding, to the uncapped reduction: visual 17's card shows it when it is at or below the 3% cap, and its caption names it when the cap binds (M12). Each bar is this hospital's own payment base: contributions are never added across hospitals." |
| 17 | Card | `[Penalty Recomputed %]` | Title "Payment reduction recomputed from the per-condition inputs (M12)"; format `0.000"%"`; caption (a small card or text box bound to `[Recompute Note]`): "Within tolerance" or "Outside tolerance" from `recompute_matches`, then the residual in percentage points (`recompute_residual_pct`, 4 decimals, signed) and the tolerance it was judged against (`[Recompute Tolerance]`, from `vw_scope_settings.csv`, never typed), or "Cannot recompute" with the D69 reason when `penalty_recomputed_pct` is blank, and, when the cap binds, the uncapped sum and the words "before the 3% cap"; hospital-level only, blank until one hospital and one year are chosen; placed beside visual 8 so the published value and the check read together: visual 8 is the reported fact, visual 17 the check (M6, M12) |
| 18 | Text card | `[Hospital Summary]` | Title "Hospital summary"; placed directly under visual 1, the width of that column, word wrap on; blank until one hospital is chosen. The measure fills fixed templates (ADDENDUM 12.2), counts and values only, no adjective (C3; T20 greps this row, the measure and the preview for judgement words): "Program FY {fy} ({period}): {reported} of {with_rows} HRRP measures reported; {above} above 1.0, {at_or_below} at or below. Lowest ratio: {condition} {ratio}. Highest: {condition} {ratio}." then, when `measures_low_volume` > 0, "{n} rest on fewer than {threshold} discharges (M2)." (the threshold is `low_volume_threshold` on the row, D70); or, when nothing is reported, "No HRRP measure is reported for this hospital for program FY {fy}: {reason}." with `hrrp_status` read as "critical access hospitals are outside HRRP (M8)", "it is not in the HRRP file" or "every result is withheld". Then one line per `vw_penalty` row of the hospital, newest first: "Program FY {fy}: payment reduction {penalty_pct}% of base operating DRG payments; largest contribution: {condition} ({share}%)." with "not recomputable, a per-condition input is withheld (D69)" in place of the condition when `top_contributing_condition` is blank, the line ending with "; at the 3% maximum." in place of its final period when `at_cap_flag` is 1 (the cap note is appended last, as 12.2 says; D72), and the line ending at "no payment reduction." when `penalty_pct` is 0. Formats: ratios 4 decimals (as visual 2), the reduction 3 decimals (as visual 8), the share 1 decimal (as visual 16's share column), counts whole numbers. The HRRP sentence reads the current program FY (the only year in `vw_hospital_summary`); each payment line names its own year from its own row (M7). The measure is blank while no summary row is in context (T20 asserts every hospital in `vw_hospital` has one; the preview prints a one-line note in that case) |

Visual 18 reads `vw_hospital_summary` through its relationship to `vw_hospital` and `vw_penalty` by CCN inside the
measure (`ALL` plus a filter on `hospital_id`), so slicer 7 does not narrow its payment lines: both years stay.

Footer as in §3, plus a second card bound to `[Footer Text Unplanned]` under visuals 4 and 5, because that
source has its own periods (one per measure, shown per row in `period_label`), a third card bound to
`[Footer Text Penalty]` under visuals 7 to 12, and a fourth bound to `[Footer Text Experience]` under visuals
13 to 15. Interactions: slicer 1 (hospital) filters visuals 1 to 5, 7 to 11, 13 and 14; visual 2 and 3 do not
cross-filter visual 4 (Edit interactions: none), because the two sources have different measure lists;
slicer 7 filters visuals 8, 10 and 11 only; nothing in the penalty block cross-filters visual 2 or 3 (M7);
visuals 13 and 14 cross-filter nothing (M11). The page-level filter `Is Current FY = 1` (§1 step 5) keeps
visuals 2 and 3 on the current program FY; the prior year is on page 3 visual 9.

## 6. Page 3 — Data quality and coverage

**Title (text box):** *What is in this data, and what is not?*

The page-level filter `Is Current FY = 1` from §1 step 5 is on this page too: visuals 3, 5 and 6 read the
current program FY, so `[Period Label]` returns that year's performance period and the counts are one year's,
while visuals 9 and 10 read `vw_hrrp_trend` and keep both years.

| # | Visual | Fields | Settings |
|---|---|---|---|
| 1 | Matrix | Rows `vw_data_quality[source]`; columns `vw_data_quality[layer]` (sort by `layer_order`); values `SUM(rows)` | Title "Rows by layer: raw = stg + stg rejects, stg = dw + dw rejects (Q12)" |
| 2 | Table | `vw_data_quality[source]`, `source_file`, `source_modified`, `loaded_at` | Distinct rows; title "Source files, CMS refresh date, load time (UTC)" |
| 3 | Cards (three) | `[Program FY]`, `[Period Label]`, `[Prior Program FY]` | Titles "HRRP program FY", "Performance period", "Prior program FY loaded (archive)" |
| 4 | Matrix | Rows `vw_coverage[hospital_type]`; columns `vw_coverage[reason]`; values `COUNT(hospital_id)`; slicer `vw_coverage[dataset]` (single select, default `hrrp`) | Title "Coverage by hospital type"; the `critical_access_exempt` column is the M8 story; conditional background by count; the dataset slicer offers `hrrp` (the current program FY), `hrrp_fy<nnnn>` (an earlier year), `unplanned`, `hcahps`, `mspb` and one `penalty_fy<nnnn>` per loaded program FY; for `mspb` the critical access hospitals sit under `present_all_suppressed` (D61) |
| 5 | Stacked bar | Axis `vw_hrrp_scorecard[condition_code]`; values count of rows; legend `vw_hrrp_scorecard[Reporting Status]` (calculated column from §1 step 5) | Title "Results by reporting status"; add `readmissions_reason` as a second visual if space allows |
| 6 | Table | `condition_code`, `[Results Reported]`, `[Low-Volume Results]`, `[Unknown-Volume Results]`, `[Share Low Volume]` | Title "Volumes behind the ratios (M2)" |
| 7 | Text box | Method-change note | "From program FY 2027 CMS computes these ratios from Medicare Advantage plus fee-for-service data; earlier years are fee-for-service only. Do not trend across FY 2026 → FY 2027 without this break (M5)." |
| 8 | Text box | Peer-group note | Same text as page 1 visual 8 (M3), plus: "Critical access hospitals are paid outside the inpatient prospective payment system and are not in HRRP; their absence is expected (M8). The survey and spending files do carry them, the spending file with every score withheld (D61)." |
| 9 | Line chart (two points per hospital) or dumbbell | X `vw_hrrp_trend[program_fy]` (categorical, ascending); Y `MAX(excess_readmission_ratio)`; legend or small multiples `vw_hospital[hospital_name]`; slicer `Measure List[condition_code]` (single select) | Title bound to `[Trend Title]` ("Excess readmission ratio by program FY, {prior} to {current}: each hospital's own two years (D58)"); constant Y line at 1.0; **the M5 break marker**: a constant X line (Analytics pane, "X-axis constant line") placed between `[Last FY Before Break]` and `[First FY After Break]` with the label "M5 method change", drawn only when `[Years Straddle Break]` is 1 (bind the line's colour or transparency to that measure; if the tool cannot bind it, add the marker whenever both years of the chart are not on the same side of `[Last FY Before Break]`); no loaded pair straddles it today, so the chart shows two pre-break years and the marker is absent; tooltip adds `ratio_change`, `change_status`, `prior_period_label`, `period_label`, `break_note`; add a card `[Results Rose]` / `[Results Fell]` beside it, titled "ratios that rose / fell from the prior year (both years reported)" |
| 10 | Table | `vw_hrrp_trend[condition_code]`, `hospital_name`, `prior_fy`, `prior_ratio`, `program_fy`, `excess_readmission_ratio`, `ratio_change`, `change_status`, `prior_state_median`, `state_median` | Title "Year over year, current program FY rows (Q15)"; filter `program_fy` = `[Program FY]` (so each hospital × measure appears once, with its prior year beside it); sort by `ratio_change` descending; diverging colour on `ratio_change` centred on 0; a blank change keeps `change_status` visible so a change in reporting is never read as a change in readmissions |
| 11 | Table + card | Table: `vw_hospital[system_mapping_source]`, count of `hospital_id`, distinct count of `health_system`; card `[Systems In Scope]` | Title "How each hospital got its system"; card title "Systems in scope"; `none` means nobody has reviewed the hospital yet (it sits under `Unreviewed`, H2), `ahrq_2023` a match in the AHRQ linkage file, `owner_review` a person's confirmed decision (the only source that may say `Independent`), `name_heuristic` a guess from the name marked for review (§6.4) |

Footer as in §3.

## 6a. What the rendered preview adds (D74, D75)

The preview (`bi/preview/index.html`, ADR 0005) renders the visuals above and adds, on top of them: three findings
sentences at the head of page 1 computed for the selection (hospitals above expected out of those with a ratio, a
ratio of exactly 1.0 counted at expected; the selection's median beside the warehouse's state median; how many
ratios carry a discharge count), a one-line meaning of 1.0 beside visual 2, a Reset filters control on every page,
the four reconciliation states on page 3 visual 1 and the thresholds line from `vw_scope_settings.csv`; and (D76) the
"Why these counts?" breakdown under the page 1 tiles, profile links from every hospital name, the page 2 condition
filter and "Back to overview", the lead card for a critical access hospital, the change card from `vw_hrrp_trend`
(windows, overlap, signed change or "Change not stated"), the three expandable sections, the star tile's "k of N
reporting hospitals share this rating" and the duplicate-key check on page 3; and (D77) the page 3 question and scope
chips, the selected hospital's coverage card with a way back, the unmatched-id card, the four reconciliation tiles,
"Show calculation" per source, "How was this checked?" and the affiliation hint beside the system filter; and (D78)
the tablet behaviours: pinned tooltips with Close, kept focus, redrawn charts, scroll cues, 44 px targets. These are
preview extras, not sheet visuals: the hand-built dashboard (H3) is complete without them, and may add them as
cards and text boxes from the same columns.

The preview also reads this sheet's labels in two ways (D75): a **Business** view, the default, and a **Technical** view
that uses the names in this sheet. Database names, export keys and codes in links never change; only what a label says.
An unknown code falls back to the source's own label. The visual 18 templates are the same in both views (T20).

| This sheet (Technical view) | Business view |
|---|---|
| State overview / Hospital drill-down / Data quality and coverage (the Technical tab labels carry the page number) | Readmissions overview / Hospital profile / Data quality & coverage |
| Measure (condition): CMS measure id | Condition or procedure; `AMI`, `CABG`, `COPD`, `HF`, `HIPKNEE`, `PN` read Heart attack, Coronary artery bypass graft surgery, Chronic obstructive pulmonary disease (COPD), Heart failure, Hip or knee replacement, Pneumonia |
| Hospitals in scope / Hospitals reporting this measure | Hospitals selected / Hospitals with a published ratio |
| Share of results above 1.0 / Median ratio | Hospitals above expected / Median for selected hospitals |
| Ratio vs discharges: small volumes scatter more (M2) | Readmission ratio by discharge volume |
| Every HRRP measure at once / Peer groups (M3) | All six conditions and procedures (the count is computed) / Who is included in the comparison? |
| CCN / State peers / State z / National pct / Rank basis / Not reported | not shown (Technical only) / Hospitals compared / Standard deviations from state mean / National percentile / not shown (Technical only) / Why no ratio |
| Hospital summary (visual 18 …) / Payment adjustment (M6, M7) | Hospital summary / Medicare payment adjustment |
| Rows by layer … (Q12) with raw, stg, stg_reject, dw, dw_reject | Are all source records accounted for? with Source rows, Staged rows, Rejected during validation, Warehouse rows, Rejected during warehouse loading |
| critical_access_exempt / present_all_suppressed / not_in_file / not_in_hospital_file | Outside this program (critical access hospital) / All results withheld / Absent from this dataset / Unmatched hospital ID |
| ahrq_2023 / none / owner_review / name_heuristic | AHRQ 2023 affiliation / Affiliation unreviewed / Confirmed by review / Guessed from the name, for review |
| (M2), (M3), (D15), (visual 7) and other references in titles and notes | Stated in words; the references appear in the Technical view only |

## 7. Checks before saving (H3)

- Page 1 card "Hospitals in scope" equals the row count of `exports/vw_hospital.csv`.
- Page 1 table visual 7, summed over measures, equals the F02 finding in `docs/FINDINGS.md`.
- Page 2 visual 4, for any hospital with unplanned-visit rows, lists as many rows as that hospital has in
  `exports/vw_unplanned_visits.csv`; its `comparison_label` values are CMS's text, not a recoloured scale.
- Page 2 visual 9, for any hospital, lists as many rows as that hospital has in `exports/vw_penalty.csv` (one per
  program FY), and the card in visual 8 equals (1 − `payment_adjustment_factor`) × 100 of the row for the year
  chosen in slicer 7; the what-if card shows 0 while the parameter is 0 and `amount × (1 − factor)` otherwise.
- Page 2 visual 11 shows a blank PDC ratio on every row of the newer program FY and a filled one, equal to the
  same hospital's ratio in visual 2, for the ratio file's year (M7).
- Page 2 visual 16's bars, summed, equal `penalty_uncapped_pct` of that hospital-year in `exports/vw_penalty.csv` within
  rounding (each bar is a four-decimal value, so the sum may differ from the export by up to 0.0001 per bar; the view
  sums before rounding, M12 rule 4).
- Page 2 visual 17 equals visual 8 within `settings.penalty_recompute_tolerance_pct` on every hospital-year (the card
  is the capped value, so this holds when the cap binds too); when the caption shows the cap note, the uncapped sum in
  it equals `penalty_uncapped_pct`; the F22 sentence in `docs/FINDINGS.md` gives how many hospital-years match.
- Page 2 visual 18, for any hospital, states the counts of its visual 2 rows (reported, above 1.0, at or below,
  low-volume) and the lowest and highest ratio shown in visual 2, with the condition that comes first alphabetically
  on a tie; one payment line per row of visual 9, with the percentage visual 8 shows for that year and the condition at
  rank 1 in visual 16 with its share; a critical access hospital's sentence names M8. No word in it is a judgement.
- Page 3 matrix visual 1 equals `exports/vw_data_quality.csv`, and for every source both identities hold with every
  layer present: a missing layer count is "Check unavailable", never a pass; a balanced source with rejects is "Review
  rejected rows" (the preview computes these four states live, D74).
- Visual 17's caption names the tolerance it was judged against, read from `vw_scope_settings.csv`, and "Within
  tolerance" agrees with |recomputed − published| ≤ that tolerance on every recomputable row (half a unit of the
  exported four decimals allowed, D74).
- Page 1, page 2 and page 3 ratio visuals show one program FY (the maximum in `exports/vw_hrrp_scorecard.csv`),
  and the page 3 "Performance period" card shows that year's period, the later of the two in the file; page 3
  visual 9 shows two, and its table (visual 10) has as many rows as the current-FY rows of
  `exports/vw_hrrp_trend.csv`; the M5 marker is absent while both years are on the same side of the break and
  the F21 sentence in `docs/FINDINGS.md` says the same.
- Page 2 visual 13's summary star for any hospital equals its `H_STAR_RATING` row in `exports/vw_hcahps.csv`,
  and visual 14's score its row in `exports/vw_mspb.csv`; a critical access hospital shows "not published" for
  the score.
- Every page shows the footer and the 1.0 reference lines; the colour scale is centred on 1.0.
- Export to PDF and save one PNG per page to `bi/screenshots/` (H4); the README then links the page 1 image.
  Until then `bi/screenshots/page<n>.png` are renders of the preview page (`make screenshots`) and the README says so.
