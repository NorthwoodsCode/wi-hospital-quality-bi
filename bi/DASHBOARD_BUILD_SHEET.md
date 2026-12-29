# Dashboard build sheet

A person builds the dashboard by hand from this sheet in **Power BI Desktop** (the BUILD_SPEC §13 default; H1
may change the tool, in which case the same steps apply to the tool's equivalents). Nothing here is generated
and no dashboard file is committed (BUILD_SPEC §1.2). Pages 1, 2 and 3 are specified; the penalty card and the
what-if parameter on page 2 follow Phase 6, when `vw_penalty` exists.

Every number the dashboard shows comes from the CSVs in `exports/`, written by `make export` from the `mart`
views. The dashboard needs no database.

## 1. Data source

1. **Get data > Text/CSV** for each file in `exports/`, in this order, keeping the file name as the table name:
   `vw_hospital.csv`, `vw_hrrp_scorecard.csv`, `vw_system_scorecard.csv`, `vw_unplanned_visits.csv`,
   `vw_coverage.csv`, `vw_data_quality.csv`. Text columns are quoted in the files, numbers are not.
2. In Power Query, for every table: first row as headers (default); set types explicitly:
   - every `*_id` column and `zip_code` → **Text** (CCNs keep leading zeros);
   - `*_flag`, `is_critical_access`, `has_emergency_services`, `has_hrrp_rows`, `has_unplanned_rows`, `excess_flag`,
     `low_volume_flag`, `reported_flag`, `state_tukey_outlier` → **Whole number** (0/1; blank stays blank);
   - `excess_readmission_ratio`, `predicted_rate`, `expected_rate`, `state_z`, `state_peer_mean`,
     `state_peer_median`, `state_lower_fence`, `state_upper_fence`, `national_percentile`, `national_median`,
     `weighted_ratio`, `simple_mean_ratio`, `score`, `lower_estimate`, `higher_estimate` → **Decimal number**;
   - `discharges`, `readmissions`, `state_rank`, `state_peer_n`, `national_quartile`, `national_peer_n`,
     `program_fy`, `rows`, `layer_order`, `measures_present`, `measures_reported`, `denominator`, `patients`,
     `patients_returned`, counts → **Whole number**;
   - `period_start`, `period_end`, `source_modified` → **Date**; `loaded_at` → **Date/Time** (UTC).
3. Add a table **Measures** (Home > Enter data, one empty column, rename) and paste every measure from
   `bi/measures.dax`. Tool-neutral definitions are in `bi/measures.md`.
4. Add a table **Measure List** = `DISTINCT ( SELECTCOLUMNS ( vw_hrrp_scorecard, "measure_id", [measure_id], "condition_code", [condition_code], "measure_name", [measure_name] ) )`
   (Modeling > New table). It drives the measure slicer.
5. Add a calculated column on `vw_hrrp_scorecard` (Modeling > New column):
   `Reporting Status = IF ( ISBLANK ( vw_hrrp_scorecard[not_reported_reason] ), "reported", vw_hrrp_scorecard[not_reported_reason] )`.
   Page 3 visual 5 uses it as its legend.
6. Refresh after every `make export`. The file `vw_data_quality.csv` carries the load time, which page 3 shows.

## 2. Relationships (Model view)

| From (many) | To (one) | Cardinality | Filter direction |
|---|---|---|---|
| `vw_hrrp_scorecard[hospital_id]` | `vw_hospital[hospital_id]` | many-to-one | single (hospital → scorecard) |
| `vw_coverage[hospital_id]` | `vw_hospital[hospital_id]` | many-to-one | single |
| `vw_unplanned_visits[hospital_id]` | `vw_hospital[hospital_id]` | many-to-one | single (hospital → unplanned visits) |
| `vw_hrrp_scorecard[measure_id]` | `Measure List[measure_id]` | many-to-one | single |
| `vw_system_scorecard[measure_id]` | `Measure List[measure_id]` | many-to-one | single |
| `vw_system_scorecard[health_system]` | `vw_hospital[health_system]` | many-to-many | single (hospital → system scorecard) |

Keep `vw_data_quality` unrelated: it is a standalone table for page 3. The coverage row with reason
`not_in_hospital_file` has no match in `vw_hospital`; Power BI shows it under the blank hospital, which is the
correct reading (that CCN is not in the hospital list).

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
`vw_hospital[health_system]`, `vw_hospital[hospital_type]`.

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
"choose a hospital" until one is picked), `vw_hospital[health_system]` (narrows the hospital list).

| # | Visual | Fields | Settings |
|---|---|---|---|
| 1 | Multi-row card | `vw_hospital[hospital_name]`, `hospital_type`, `health_system`, `system_mapping_source`, `is_critical_access`, `overall_rating` | Title "Hospital"; `system_mapping_source` stays visible so an `Unreviewed` system is read as unreviewed, not as independent |
| 2 | Matrix | Rows `vw_hrrp_scorecard[condition_code]`; values `MAX(excess_readmission_ratio)`, `MAX(state_rank)`, `MAX(state_peer_n)`, `MAX(national_percentile)`, `MAX(national_quartile)`, `MAX(state_z)`, `FIRSTNONBLANK(rank_basis, 1)` | Title "Six HRRP measures, program FY {program_fy}" (bind the title to `[Program FY]`); conditional background on the ratio with the diverging scale centred 1.0; blank ratio shows `not_reported_reason` in the tooltip; a `low_volume_flag` of 1 shows the ratio in grey text (M2) |
| 3 | Clustered bar | Axis `condition_code`; values `MAX(excess_readmission_ratio)` and `MAX(state_peer_median)` | Title "This hospital against the state median"; constant line at 1.0; legend labels "hospital", "state median (reporting, not low-volume)" |
| 4 | Table | `vw_unplanned_visits[measure_name]`, `unit`, `score`, `lower_estimate`, `higher_estimate`, `denominator`, `comparison_label`, `comparison_category`, `period_label` | Title "Unplanned visits, as published by CMS"; sort by `measure_id`; conditional font colour on `comparison_label` driven by the `comparison_category` column (rules: `better` blue, `no_different` grey, `worse` orange; `too_few` and `not_available` keep the default colour), so the published label text is shown and the colour rule never parses it; `lower_estimate` and `higher_estimate` are blank on every inpatient row (D39); blank `score` rows keep `not_reported_reason` in the tooltip |
| 5 | Table (narrow) | `vw_unplanned_visits[measure_id]`, `footnote_texts` | Title "Footnotes on this hospital's rows (CMS wording)"; filter `footnote_codes` is not blank; word wrap on |
| 6 | Text box | Comparison note | "CMS publishes the 'Compared to National' category and the interval for the four outpatient measures only in this release; readmission rows show the rate and the counts, with no interval and 'Not Available' as the category. The comparison to expected for readmissions is the HRRP ratio above (M10, D39)." |
| 7 | Card + what-if | Penalty percentage and assumed base operating DRG payments (M6) | **Phase 6**: bound to `vw_penalty` when it exists; until then leave a placeholder text box "Payment adjustment: Phase 6" |

Footer as in §3, plus a second card bound to `[Footer Text Unplanned]` under visuals 4 and 5, because that
source has its own periods (one per measure, shown per row in `period_label`). Interactions: slicer 1 filters
visuals 1 to 5; visual 2 and 3 do not cross-filter visual 4 (Edit interactions: none), because the two sources
have different measure lists.

## 6. Page 3 — Data quality and coverage

**Title (text box):** *What is in this data, and what is not?*

| # | Visual | Fields | Settings |
|---|---|---|---|
| 1 | Matrix | Rows `vw_data_quality[source]`; columns `vw_data_quality[layer]` (sort by `layer_order`); values `SUM(rows)` | Title "Rows by layer: raw = stg + stg rejects, stg = dw + dw rejects (Q12)" |
| 2 | Table | `vw_data_quality[source]`, `source_file`, `source_modified`, `loaded_at` | Distinct rows; title "Source files, CMS refresh date, load time (UTC)" |
| 3 | Cards (two) | `MAX(vw_hrrp_scorecard[program_fy])`, `FIRSTNONBLANK(vw_hrrp_scorecard[period_label], 1)` | Titles "HRRP program FY", "Performance period" |
| 4 | Matrix | Rows `vw_coverage[hospital_type]`; columns `vw_coverage[reason]`; values `COUNT(hospital_id)` | Title "Coverage by hospital type"; the `critical_access_exempt` column is the M8 story; conditional background by count |
| 5 | Stacked bar | Axis `vw_hrrp_scorecard[condition_code]`; values count of rows; legend `vw_hrrp_scorecard[Reporting Status]` (calculated column from §1 step 5) | Title "Results by reporting status"; add `readmissions_reason` as a second visual if space allows |
| 6 | Table | `condition_code`, `[Results Reported]`, `[Low-Volume Results]`, `[Unknown-Volume Results]`, `[Share Low Volume]` | Title "Volumes behind the ratios (M2)" |
| 7 | Text box | Method-change note | "From program FY 2027 CMS computes these ratios from Medicare Advantage plus fee-for-service data; earlier years are fee-for-service only. Do not trend across FY 2026 → FY 2027 without this break (M5)." |
| 8 | Text box | Peer-group note | Same text as page 1 visual 8 (M3), plus: "Critical access hospitals are paid outside the inpatient prospective payment system and are not in HRRP; their absence is expected (M8)." |

Footer as in §3.

## 7. Checks before saving (H3)

- Page 1 card "Hospitals in scope" equals the row count of `exports/vw_hospital.csv`.
- Page 1 table visual 7, summed over measures, equals the F02 finding in `docs/FINDINGS.md`.
- Page 2 visual 4, for any hospital with unplanned-visit rows, lists as many rows as that hospital has in
  `exports/vw_unplanned_visits.csv`; its `comparison_label` values are CMS's text, not a recoloured scale.
- Page 3 matrix visual 1 equals `exports/vw_data_quality.csv`.
- Every page shows the footer and the 1.0 reference lines; the colour scale is centred on 1.0.
- Export to PDF and save one PNG per page to `bi/screenshots/` (H4); the README then links the page 1 image.
