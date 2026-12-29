# Findings

Every number on this page is written by `make findings` from the SQL in `sql/findings/`; nothing is typed by hand (C4).
Scope: hospitals in WI. Each finding names its measure, performance period and HRRP program fiscal year.
An excess readmission ratio above 1.0 means more readmissions than expected for that hospital's patients; it is a
risk-standardised ratio, not a raw rate (M1). State peers are hospitals in the same state reporting the measure, not
CMS peer groups (M3). Rows with fewer discharges than the low-volume threshold are flagged and left out of peer
statistics (M2); critical access hospitals are outside HRRP by design (M8).

## Coverage: which in-scope hospitals the HRRP file carries

Query: `sql/findings/F01_coverage.sql`

- 143 hospitals are in scope in WI. 64 appear in the HRRP file for program FY 2026 (performance period 2021-07-01 to 2024-06-30) and 63 of them report at least one excess readmission ratio. 58 of the absent hospitals are critical access hospitals, which are outside HRRP by design (M8); 21 other hospitals are absent from the file. The HRRP file also carries 1 CCN(s) that the general-information file does not have.

*Source: CMS Hospital General Information and Hospital Readmissions Reduction Program files (see Data sources). Critical access exemption: M8.*

## Share of reported ratios above 1.0, all six HRRP measures

Query: `sql/findings/F02_share_above_one.sql`

- Across the six HRRP measures, WI hospitals report 245 ratios for program FY 2026 (period 2021-07-01 to 2024-06-30); 82 of them (33.5%) are above 1.0, meaning more readmissions than expected for those hospitals' patients, and 163 are at or below 1.0. Nationally 48.1% of reported ratios are above 1.0.

*Measure: excess readmission ratio (M1). Peer statistics exclude low-volume rows (M2); here every reported ratio counts.*

## Reported ratios by measure: hospitals reporting, share above 1.0, state and national medians

Query: `sql/findings/F03_share_by_measure.sql`

| measure | program_fy | hospitals_with_rows | hospitals_reporting | above_1 | pct_above_1 | state_median | national_median | national_reporting | national_pct_above_1 |
|---|---|---|---|---|---|---|---|---|---|
| AMI | 2026 | 64 | 35 | 12 | 34.3 | 0.9812 | 0.9993 | 1,730 | 49.5 |
| CABG | 2026 | 64 | 19 | 9 | 47.4 | 0.9856 | 1.0000 | 877 | 49.9 |
| COPD | 2026 | 64 | 50 | 12 | 24.0 | 0.9823 | 0.9969 | 2,309 | 47.2 |
| HF | 2026 | 64 | 59 | 18 | 30.5 | 0.9751 | 0.9982 | 2,601 | 48.8 |
| HIPKNEE | 2026 | 64 | 22 | 11 | 50.0 | 1.0026 | 0.9916 | 1,440 | 47.8 |
| PN | 2026 | 64 | 60 | 20 | 33.3 | 0.9833 | 0.9956 | 2,687 | 46.9 |

*Medians are over reporting hospitals not flagged low-volume (M2). State peers are not CMS peer groups (M3).*

## Hospitals by number of measures above 1.0

Query: `sql/findings/F04_hospitals_most_above_one.sql`

- Of the 63 WI hospitals reporting at least one HRRP measure for program FY 2026 (period 2021-07-01 to 2024-06-30), 5 have four or more of their reported ratios above 1.0, 20 have none above 1.0, and 11 report all six measures.

*Counts above 1.0 are out of the measures each hospital reports (a suppressed result is not a zero). See Q04 for the per-hospital pivot.*

## Hospitals with four or more reported ratios above 1.0

Query: `sql/findings/F05_hospital_pivot.sql`

| hospital_id | hospital_name | ami | cabg | copd | hf | hip_knee | pn | reported | above_1 |
|---|---|---|---|---|---|---|---|---|---|
| 520037 | MARSHFIELD MEDICAL CENTER | 0.9989 | 1.0226 | 1.0492 | 1.0475 | 0.8468 | 1.1737 | 6 | 4 |
| 520066 | MERCY HEALTH SYSTEM CORP | 1.0848 | 1.0582 | 0.9389 | 1.0429 | 1.0265 | 0.9597 | 6 | 4 |
| 520207 | AURORA MEDICAL CENTER | 1.0121 | 1.0854 | 0.9585 | 1.0442 | 1.0950 | 0.9934 | 6 | 4 |
| 520021 | FROEDTERT SOUTH INC. | 1.0266 | 1.0140 | 0.9735 | 1.0523 |  | 1.0361 | 5 | 4 |
| 520177 | FROEDTERT MEMORIAL LUTHERAN HOSPITAL | 1.1482 | 1.1628 | 1.0558 | 0.9418 |  | 1.0454 | 5 | 4 |

*One row per hospital, measures across; an empty cell is a suppressed or not-reported result (Q04). Ratios are risk-standardised (M1); this is not a ranking by CMS.*

## Results that stand out among state peers (|z| of 2 or more, or outside the Tukey fences)

Query: `sql/findings/F06_state_outliers.sql`

| measure | hospital_id | hospital_name | ratio | discharges | state_z | state_peer_n | outside_tukey_fences | state_lower_fence | state_upper_fence | national_percentile | program_fy |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AMI | 520177 | FROEDTERT MEMORIAL LUTHERAN HOSPITAL | 1.1482 | 152 | 2.55 | 35 | yes | 0.8372 | 1.1268 | 97.7 | 2,026 |
| CABG | 520177 | FROEDTERT MEMORIAL LUTHERAN HOSPITAL | 1.1628 | 72 | 2.02 | 19 | no | 0.7039 | 1.2613 | 94.9 | 2,026 |
| COPD | 520177 | FROEDTERT MEMORIAL LUTHERAN HOSPITAL | 1.0558 | 176 | 2.36 | 50 | yes | 0.9012 | 1.0549 | 88.7 | 2,026 |
| COPD | 520033 | ASPIRUS RIVERVIEW HOSPITAL & CLINICS INC | 1.0553 |  | 2.34 | 50 | yes | 0.9012 | 1.0549 | 88.4 | 2,026 |
| COPD | 520037 | MARSHFIELD MEDICAL CENTER | 1.0492 | 80 | 2.15 | 50 | no | 0.9012 | 1.0549 | 85.4 | 2,026 |
| COPD | 520070 | MAYO CLINIC HEALTH SYSTEM EAU CLAIRE HOSPITAL | 0.9006 | 127 | -2.57 | 50 | yes | 0.9012 | 1.0549 | 1.0 | 2,026 |
| HF | 520113 | AURORA MEDICAL CENTER BAY AREA | 1.1404 | 184 | 2.61 | 59 | yes | 0.8261 | 1.1239 | 98.0 | 2,026 |
| HF | 520103 | COMMUNITY MEMORIAL HOSPITAL | 1.1283 | 380 | 2.42 | 59 | yes | 0.8261 | 1.1239 | 97.4 | 2,026 |
| PN | 520037 | MARSHFIELD MEDICAL CENTER | 1.1737 | 231 | 3.38 | 60 | yes | 0.8420 | 1.1084 | 99.0 | 2,026 |
| PN | 520138 | AURORA ST LUKES MEDICAL CENTER | 1.1373 | 504 | 2.74 | 60 | yes | 0.8420 | 1.1084 | 96.7 | 2,026 |

*z = (ratio - state peer mean) / state peer sample standard deviation, NULL below the minimum peer count; fences = Q1 - k x IQR and Q3 + k x IQR (M4). State peers are not CMS peer groups (M3). A statistical outlier is not a CMS judgement.*

## Where the state's hospitals sit nationally, by measure

Query: `sql/findings/F07_national_quartiles.sql`

| measure | program_fy | hospitals_in_peer_stats | in_quartile_1_lowest | in_quartile_2 | in_quartile_3 | in_quartile_4_highest | at_or_above_90th_percentile | at_or_below_10th_percentile | national_peer_n |
|---|---|---|---|---|---|---|---|---|---|
| AMI | 2026 | 35 | 12 | 11 | 6 | 6 | 4 | 6 | 1,730 |
| CABG | 2026 | 19 | 5 | 5 | 6 | 3 | 1 | 4 | 877 |
| COPD | 2026 | 50 | 19 | 18 | 10 | 3 | 0 | 7 | 2,309 |
| HF | 2026 | 59 | 23 | 16 | 10 | 10 | 2 | 11 | 2,601 |
| HIPKNEE | 2026 | 22 | 8 | 3 | 3 | 8 | 2 | 4 | 1,440 |
| PN | 2026 | 60 | 22 | 18 | 13 | 7 | 2 | 11 | 2,687 |

*Quartiles of all national reporting hospitals for the measure (quartile 1 = lowest ratios, 4 = highest); low-volume rows excluded (M2). National peers are all reporting hospitals, not CMS peer groups (M3). See Q03.*

## Volumes behind the ratios: published, withheld and low-volume discharge counts

Query: `sql/findings/F08_volumes.sql`

| measure | hospital_rows | rows_with_ratio | rows_with_discharges | ratio_with_unknown_volume | rows_low_volume | low_volume_with_ratio | min_discharges | max_discharges | discharges_published |
|---|---|---|---|---|---|---|---|---|---|
| AMI | 64 | 35 | 20 | 15 | 0 | 0 | 72 | 517 | 3,908 |
| CABG | 64 | 19 | 7 | 12 | 0 | 0 | 72 | 316 | 1,078 |
| COPD | 64 | 50 | 21 | 29 | 0 | 0 | 58 | 248 | 2,300 |
| HF | 64 | 59 | 50 | 9 | 0 | 0 | 78 | 1,360 | 13,062 |
| HIPKNEE | 64 | 22 | 3 | 19 | 0 | 0 | 245 | 673 | 1,206 |
| PN | 64 | 60 | 44 | 16 | 0 | 0 | 44 | 512 | 9,233 |

*CMS withholds the discharge count when the readmission count is too few to report, so a NULL count is unknown volume, not low volume. Rows below the low-volume threshold are flagged and left out of peer statistics (M2); see Q06.*

## Suppressed and not-reported results, by measure and reason

Query: `sql/findings/F09_suppression.sql`

| measure | hospital_rows | ratio_reported | ratio_not_available | readmissions_too_few_to_report | discharges_not_available | rows_with_footnote | footnote_codes_seen |
|---|---|---|---|---|---|---|---|
| AMI | 64 | 35 | 29 | 15 | 44 | 33 | 1, 29, 5 |
| CABG | 64 | 19 | 45 | 12 | 57 | 47 | 1, 29, 5 |
| COPD | 64 | 50 | 14 | 29 | 43 | 19 | 1, 29, 5 |
| HF | 64 | 59 | 5 | 9 | 14 | 10 | 1, 29, 5 |
| HIPKNEE | 64 | 22 | 42 | 19 | 61 | 46 | 1, 29, 5 |
| PN | 64 | 60 | 4 | 16 | 20 | 9 | 1, 29, 5 |

*A ratio is not reported when CMS marks it not available (typically too few eligible cases); readmission counts are withheld when too few to report. Footnote codes are the CMS footnotes on the row (crosswalk in Phase 5).*

## Health systems: discharge-weighted and simple mean ratios

Query: `sql/findings/F10_systems.sql`

| health_system | system_mapping_source | measure | program_fy | hospitals_with_rows | hospitals_reporting | hospitals_in_weighted_mean | weighted_ratio | simple_mean_ratio | count_above_1 |
|---|---|---|---|---|---|---|---|---|---|
| Unreviewed | none | AMI | 2,026 | 64 | 35 | 20 | 0.9864 | 0.9851 | 12 |
| Unreviewed | none | CABG | 2,026 | 64 | 19 | 7 | 1.0074 | 0.9854 | 9 |
| Unreviewed | none | COPD | 2,026 | 64 | 50 | 21 | 0.9847 | 0.9815 | 12 |
| Unreviewed | none | HF | 2,026 | 64 | 59 | 50 | 0.9756 | 0.9762 | 18 |
| Unreviewed | none | HIPKNEE | 2,026 | 64 | 22 | 3 | 0.8926 | 0.9956 | 11 |
| Unreviewed | none | PN | 2,026 | 64 | 60 | 44 | 1.0004 | 0.9803 | 20 |

*Descriptive, not a CMS measure (M9). The weighted mean uses only hospitals whose discharge count is published. Until the H2 review is complete, hospitals sit under 'Unreviewed' (DEVIATIONS D28).*

## Data quality: rows by layer and source

Query: `sql/findings/F11_data_quality.sql`

| source | layer | rows | source_file | source_modified |
|---|---|---|---|---|
| hgi | raw | 5,435 | Hospital_General_Information_2.csv | 2026-10-26 |
| hgi | stg | 5,435 | Hospital_General_Information_2.csv | 2026-10-26 |
| hgi | stg_reject | 0 | Hospital_General_Information_2.csv | 2026-10-26 |
| hgi | dw | 5,435 | Hospital_General_Information_2.csv | 2026-10-26 |
| hgi | dw_reject | 0 | Hospital_General_Information_2.csv | 2026-10-26 |
| hrrp | raw | 18,330 | FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv | 2026-01-26 |
| hrrp | stg | 18,330 | FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv | 2026-01-26 |
| hrrp | stg_reject | 0 | FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv | 2026-01-26 |
| hrrp | dw | 18,108 | FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv | 2026-01-26 |
| hrrp | dw_reject | 222 | FY_2026_Hospital_Readmissions_Reduction_Program_Hospital.csv | 2026-01-26 |

*raw = stg + stg rejects and stg = dw + dw rejects hold for every source (Q12, T5). dw rejects on hrrp are rows whose CCN is not in the general-information file (D30).*

## Data sources

| Source | Dataset | Refreshed by CMS | Downloaded | Rows |
|---|---|---|---|---|
| CMS Provider Data Catalog | [Hospital General Information](https://data.cms.gov/provider-data/dataset/xubh-q36u) (`hgi`) | 2026-10-26 | 2026-12-29 | 5,435 |
| CMS Provider Data Catalog | [Hospital Readmissions Reduction Program](https://data.cms.gov/provider-data/dataset/9n3s-kdb3) (`hrrp`) | 2026-01-26 | 2026-12-29 | 18,330 |
| AHRQ | [Compendium of U.S. Health Systems, hospital linkage file](https://www.ahrq.gov/chsp/data-resources/compendium-2023.html) | 2023 compendium | owner download (DEVIATIONS D11) | seed map, see `data/seed/` |
