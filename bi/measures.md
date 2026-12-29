# Measures (tool-neutral)

Definitions for the dashboard, in the order the build sheet uses them. Power BI formulas are in
`measures.dax`; the same definitions apply in any tool. Columns refer to the CSVs in `exports/`.

| Measure | Definition | Source columns | Notes |
|---|---|---|---|
| Hospitals In Scope | Count of rows in `vw_hospital` | `vw_hospital.hospital_id` | Scope is `settings.states` |
| Systems In Scope | Distinct count of health-system labels among hospitals in scope | `vw_hospital.health_system` | 1 while every hospital is `Unreviewed` (H2 pending): the system slicer is then disabled with a caption, and page 3 visual 11 shows the mapping sources |
| Hospitals With HRRP Rows | Hospitals in scope with at least one row in the HRRP file | `vw_hospital.has_hrrp_rows` | Critical access hospitals are expected to have none (M8) |
| Hospitals Reporting | Hospitals with at least one reported ratio in the current filter | `vw_hrrp_scorecard.reported_flag`, `hospital_id` | Distinct count |
| Results Reported | Hospital × measure rows with a reported ratio | `vw_hrrp_scorecard.reported_flag` | Denominator for Share Above 1.0 |
| Results Above 1.0 | Reported rows with `excess_flag = 1` | `vw_hrrp_scorecard.excess_flag` | |
| Share Above 1.0 | Results Above 1.0 / Results Reported | | Shown as a percentage; blank when nothing is reported |
| Median Ratio | Median of reported ratios in the current filter | `vw_hrrp_scorecard.excess_readmission_ratio` | Uses every reported ratio; the precomputed `state_peer_median` excludes low-volume rows (M2) |
| Weighted Ratio | Σ ratio × discharges / Σ discharges over rows with both published | `excess_readmission_ratio`, `discharges` | Descriptive, not a CMS measure (M9) |
| Simple Mean Ratio | Mean of reported ratios | `excess_readmission_ratio` | Shown next to Weighted Ratio |
| Low-Volume Results | Rows with `low_volume_flag = 1` | `vw_hrrp_scorecard.low_volume_flag` | Shown, flagged, out of peer statistics (M2) |
| Unknown-Volume Results | Reported rows with no discharge count | `discharges`, `reported_flag` | CMS withholds the count when readmissions are too few to report |
| Share Low Volume | Low-Volume Results / rows with a published discharge count | | |
| State Outliers (z) | Rows with \|`state_z`\| ≥ 2 | `vw_hrrp_scorecard.state_z` | z is NULL below the minimum peer count (M4) |
| State Outliers (Tukey) | Rows with `state_tukey_outlier = 1` | `vw_hrrp_scorecard.state_tukey_outlier` | Fences from `PERCENTILE_CONT` (M4) |
| Rows Raw / Staged / Rejected / Warehouse | Row counts by layer | `vw_data_quality.rows` filtered on `layer` | raw = stg + stg rejects; stg = dw + dw rejects (Q12) |
| Penalty Factor | The hospital's payment adjustment factor for the selected program FY | `vw_penalty.payment_adjustment_factor` | Blank unless exactly one hospital and one program FY are selected, so factors are never summed or averaged |
| Penalty % | (1 − Penalty Factor) × 100 | `vw_penalty.payment_adjustment_factor` | Hospital-level only; 3.000 at the cap (factor 0.97), 0 for no reduction (M6); the view also carries `penalty_pct` and CMS's `penalty_pct_published`, which agree |
| Penalty At Cap | "at the 3% maximum", "reduction" or "no reduction" from the factor | `vw_penalty.payment_adjustment_factor` | Text companion to the card; the view's `at_cap_flag` and `reduction_flag` say the same |
| What-if Penalty $ | Assumed base operating DRG payments × (1 − Penalty Factor) | what-if parameter × `vw_penalty.payment_adjustment_factor` | Dollars only from the user's own input, never from revenue fields (M6); blank until a hospital and a year are chosen |
| Penalty Title, Footer Text Penalty | Card title naming the selected program FY; the footer for the penalty visuals listing the loaded factor years | `vw_penalty.program_fy` | Nothing in them is typed; the FY 2027 factors are shown apart from the FY 2026 ratios (M7) |
| Penalty Contribution | The condition's M12 contribution to the hospital-year's reduction: neutrality modifier × DRG payment ratio × max(ERR − CMS peer-group median ERR, 0) × 100 where the indicator is Y, else 0 | `vw_penalty_measure.penalty_contribution_pct` | Computed in SQL (`sql/40_mart/70_vw_penalty.sql`), blank unless one hospital and one program FY are in context; percentage points of the hospital's own base operating DRG payments, never added across hospitals (M12 rule 6); blank on a Y row with a withheld input (D69) |
| Penalty Uncapped % | Sum of the six contributions before the cap | `vw_penalty.penalty_uncapped_pct` | Hospital-level only; summed unrounded in SQL, then rounded (M12 rule 4) |
| Penalty Recomputed % | The smaller of the uncapped sum and 3, the M6 cap | `vw_penalty.penalty_recomputed_pct` | Hospital-level only; a check shown beside `Penalty %`, which stays the reported value (M6); `recompute_matches` in the view says whether it is within `settings.penalty_recompute_tolerance_pct` |
| Top Contributing Condition | The condition at contribution rank 1 | `vw_penalty.top_contributing_condition` | Blank when nothing contributes (no reduction) |
| Contribution Title | Title of visual 16, naming the unit and the selected program FY | `vw_penalty.program_fy` | Nothing in it is typed |
| Recompute Tolerance | The tolerance the view used for `recompute_matches` (M12), from the one-row settings table | `vw_scope_settings.penalty_recompute_tolerance_pct` | Read, never typed; `vw_scope_settings` is a disconnected one-row table (build sheet §1) |
| Recompute Note | Caption of visual 17: "Within tolerance" or "Outside tolerance" from the view's flag, then "recomputed minus published = ±0.0000 percentage points" and the tolerance from `[Recompute Tolerance]`; the uncapped sum with "before the 3% cap" appended when the cap binds; "Cannot recompute" with the D69 reason when the recompute is blank | `vw_penalty.recompute_matches`, `cap_binds_flag`, `recompute_residual_pct`, `penalty_uncapped_pct`, `[Recompute Tolerance]` | Text only; the same words as the preview's Technical view (the Business view strips the method references) |
| Hospital Summary | Visual 18's text: the HRRP sentence (measures reported of those with rows, above 1.0 and at or below, lowest and highest ratio with their conditions, the M2 line when low-volume rows exist; or the not-reported reason), then one payment line per program FY, newest first (the reduction, the largest contribution's condition and share, and "; at the 3% maximum." as the last clause when the cap binds; or "no payment reduction."); ratios 4 decimals, the reduction 3, the share 1 | `vw_hospital_summary.*`; `vw_penalty.program_fy`, `penalty_pct`, `at_cap_flag`, `top_contributing_condition`, `top_contribution_share_pct` | Templates fixed in the build sheet (page 2 visual 18): counts and values only, no adjective (C3, T20 greps them); blank unless one hospital is in context; the HRRP line reads the current program FY and each payment line names its own year from its own row (M7) |

| Program FY, Period Label, Footer Text | Program FY and performance period read from the scorecard; the footer sentence built from them | `vw_hrrp_scorecard.program_fy`, `period_label` | Nothing in the footer is typed |
| Footer Text Unplanned | Source line for the unplanned-visits visuals on page 2 | constant text; periods are per row in `vw_unplanned_visits.period_label` | The file has one period per measure, so no single period is named |
| Summary Star | The selected hospital's HCAHPS summary star rating (1 to 5) | `vw_hcahps.value` where `measure_id = H_STAR_RATING` | Blank unless one hospital is selected; a blank star is a withheld rating, not a low one (D60) |
| HCAHPS Period, HCAHPS Title, MSPB Period, Footer Text Experience | Survey and spending periods read from the views; the titles and footer built from them | `vw_hcahps.period_label`, `vw_mspb.period_label` | Nothing typed; both periods differ from the HRRP performance period (M11) |
| MSPB Score | The selected hospital's Medicare spending per beneficiary score | `vw_mspb.score` | Blank unless one hospital is selected; 1.0 = the national median by CMS's construction (`national_median` in the view is the median of the published scores), lower is less spending (D61) |
| Prior Program FY | The earlier program FY loaded beside the current one | `vw_hrrp_trend.prior_fy` | From the Provider Data Catalog archive (D58) |
| Last FY Before Break, First FY After Break, Years Straddle Break | The M5 break as the data reports it: the year pair flagged in the trend view | `vw_hrrp_trend.method_break_flag`, `break_note`, `prior_fy` | Blank / 0 while no loaded pair straddles the break; the marker on page 3 visual 9 is drawn only then (D59) |
| Results Rose, Results Fell | Hospital × measure results whose ratio rose / fell from the prior year, both years reported | `vw_hrrp_trend.change_status` | A result reported in one year only is neither (change in reporting, not in readmissions) |
| Trend Title | Title of the year-over-year chart naming both years and, when flagged, the break | `vw_hrrp_trend.program_fy`, `method_break_flag` | Nothing typed |

Reference values that are columns, not measures: `state_rank`, `state_peer_n`, `national_percentile`,
`national_quartile`, `state_peer_median`, `national_median`, `state_lower_fence`, `state_upper_fence`, all
precomputed in `vw_hrrp_scorecard` so the dashboard needs no database.
