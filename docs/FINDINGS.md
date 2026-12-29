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

*Source: CMS Hospital General Information and Hospital Readmissions Reduction Program files (see Data sources). Current program FY (the coverage dataset `hrrp`; the archive year is `hrrp_fy<nnnn>`, D58). Critical access exemption: M8.*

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

*Current program FY. Medians are over reporting hospitals not flagged low-volume (M2). State peers are not CMS peer groups (M3).*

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

*Current program FY. One row per hospital, measures across; an empty cell is a suppressed or not-reported result (Q04). Ratios are risk-standardised (M1); this is not a ranking by CMS.*

## Results with |z| of 2 or more among state peers, or outside the Tukey fences

Query: `sql/findings/F06_state_outliers.sql`

| measure | hospital_id | hospital_name | ratio | discharges | state_z | state_peer_n | outside_tukey_fences | state_lower_fence | state_upper_fence | national_percentile | program_fy |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AMI | 520177 | FROEDTERT MEMORIAL LUTHERAN HOSPITAL | 1.1482 | 152 | 2.55 | 35 | yes | 0.8372 | 1.1268 | 97.7 | 2026 |
| CABG | 520177 | FROEDTERT MEMORIAL LUTHERAN HOSPITAL | 1.1628 | 72 | 2.02 | 19 | no | 0.7039 | 1.2613 | 94.9 | 2026 |
| COPD | 520177 | FROEDTERT MEMORIAL LUTHERAN HOSPITAL | 1.0558 | 176 | 2.36 | 50 | yes | 0.9012 | 1.0549 | 88.7 | 2026 |
| COPD | 520033 | ASPIRUS RIVERVIEW HOSPITAL & CLINICS INC | 1.0553 |  | 2.34 | 50 | yes | 0.9012 | 1.0549 | 88.4 | 2026 |
| COPD | 520037 | MARSHFIELD MEDICAL CENTER | 1.0492 | 80 | 2.15 | 50 | no | 0.9012 | 1.0549 | 85.4 | 2026 |
| COPD | 520070 | MAYO CLINIC HEALTH SYSTEM EAU CLAIRE HOSPITAL | 0.9006 | 127 | -2.57 | 50 | yes | 0.9012 | 1.0549 | 1.0 | 2026 |
| HF | 520113 | AURORA MEDICAL CENTER BAY AREA | 1.1404 | 184 | 2.61 | 59 | yes | 0.8261 | 1.1239 | 98.0 | 2026 |
| HF | 520103 | COMMUNITY MEMORIAL HOSPITAL | 1.1283 | 380 | 2.42 | 59 | yes | 0.8261 | 1.1239 | 97.4 | 2026 |
| PN | 520037 | MARSHFIELD MEDICAL CENTER | 1.1737 | 231 | 3.38 | 60 | yes | 0.8420 | 1.1084 | 99.0 | 2026 |
| PN | 520138 | AURORA ST LUKES MEDICAL CENTER | 1.1373 | 504 | 2.74 | 60 | yes | 0.8420 | 1.1084 | 96.7 | 2026 |

*Current program FY. z = (ratio - state peer mean) / state peer sample standard deviation, NULL below the minimum peer count; fences = Q1 - k x IQR and Q3 + k x IQR (M4). State peers are not CMS peer groups (M3). A statistical outlier is not a CMS judgement.*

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

*Current program FY. Quartiles of all national reporting hospitals for the measure (quartile 1 = lowest ratios, 4 = highest); low-volume rows excluded (M2). National peers are all reporting hospitals, not CMS peer groups (M3). See Q03.*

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

*Current program FY. CMS withholds the discharge count when the readmission count is too few to report, so a NULL count is unknown volume, not low volume. Rows below the low-volume threshold are flagged and left out of peer statistics (M2); see Q06.*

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

*Current program FY. A ratio is not reported when CMS marks it 'Not Available'; the row's footnote says why in CMS's words (see the footnotes finding). Readmission counts are withheld when too few to report.*

## Health systems: discharge-weighted and simple mean ratios

Query: `sql/findings/F10_systems.sql`

| health_system | system_mapping_source | measure | program_fy | hospitals_with_rows | hospitals_reporting | hospitals_in_weighted_mean | weighted_ratio | simple_mean_ratio | count_above_1 |
|---|---|---|---|---|---|---|---|---|---|
| Advocate Health | ahrq_2023 | AMI | 2026 | 13 | 6 | 4 | 0.9372 | 0.9663 | 2 |
| Advocate Health | ahrq_2023 | AMI | 2025 | 13 | 6 | 4 | 0.9430 | 0.9690 | 1 |
| Advocate Health | ahrq_2023 | CABG | 2025 | 13 | 3 | 1 | 0.9992 | 1.0174 | 2 |
| Advocate Health | ahrq_2023 | CABG | 2026 | 13 | 3 | 2 | 1.0007 | 1.0371 | 2 |
| Advocate Health | ahrq_2023 | COPD | 2026 | 13 | 13 | 7 | 0.9779 | 0.9858 | 4 |
| Advocate Health | ahrq_2023 | COPD | 2025 | 13 | 12 | 3 | 0.9492 | 0.9677 | 3 |
| Advocate Health | ahrq_2023 | HF | 2025 | 13 | 13 | 12 | 0.9808 | 0.9874 | 2 |
| Advocate Health | ahrq_2023 | HF | 2026 | 13 | 13 | 12 | 1.0060 | 1.0029 | 5 |
| Advocate Health | ahrq_2023 | HIPKNEE | 2025 | 13 | 4 | 0 |  | 1.0270 | 2 |
| Advocate Health | ahrq_2023 | HIPKNEE | 2026 | 13 | 4 | 0 |  | 1.1222 | 4 |
| Advocate Health | ahrq_2023 | PN | 2026 | 13 | 13 | 11 | 1.0186 | 0.9934 | 5 |
| Advocate Health | ahrq_2023 | PN | 2025 | 13 | 13 | 11 | 1.0095 | 0.9871 | 5 |
| Ascension Health | ahrq_2023 | AMI | 2026 | 7 | 4 | 4 | 1.0496 | 1.0585 | 4 |
| Ascension Health | ahrq_2023 | AMI | 2025 | 7 | 4 | 3 | 1.0499 | 1.0334 | 3 |
| Ascension Health | ahrq_2023 | CABG | 2026 | 7 | 2 | 1 | 1.0747 | 1.0242 | 1 |
| Ascension Health | ahrq_2023 | CABG | 2025 | 7 | 2 | 1 | 1.0938 | 1.0211 | 1 |
| Ascension Health | ahrq_2023 | COPD | 2026 | 7 | 5 | 0 |  | 0.9623 | 0 |
| Ascension Health | ahrq_2023 | COPD | 2025 | 7 | 5 | 2 | 1.0323 | 0.9942 | 2 |
| Ascension Health | ahrq_2023 | HF | 2025 | 7 | 5 | 4 | 0.9215 | 0.9249 | 0 |
| Ascension Health | ahrq_2023 | HF | 2026 | 7 | 5 | 4 | 0.9267 | 0.9288 | 0 |
| Ascension Health | ahrq_2023 | HIPKNEE | 2025 | 7 | 5 | 2 | 0.9099 | 0.8968 | 1 |
| Ascension Health | ahrq_2023 | HIPKNEE | 2026 | 7 | 5 | 2 | 0.8917 | 0.9763 | 2 |
| Ascension Health | ahrq_2023 | PN | 2026 | 7 | 5 | 5 | 0.9786 | 0.9830 | 3 |
| Ascension Health | ahrq_2023 | PN | 2025 | 7 | 5 | 5 | 1.0063 | 0.9927 | 3 |
| Aspirus | ahrq_2023 | AMI | 2026 | 6 | 1 | 1 | 0.9345 | 0.9345 | 0 |
| Aspirus | ahrq_2023 | AMI | 2025 | 6 | 1 | 1 | 0.9621 | 0.9621 | 0 |
| Aspirus | ahrq_2023 | CABG | 2026 | 6 | 1 | 0 |  | 0.8696 | 0 |
| Aspirus | ahrq_2023 | CABG | 2025 | 6 | 1 | 0 |  | 0.8811 | 0 |
| Aspirus | ahrq_2023 | COPD | 2026 | 6 | 6 | 1 | 0.9985 | 0.9880 | 1 |
| Aspirus | ahrq_2023 | COPD | 2025 | 6 | 6 | 1 | 1.0117 | 0.9953 | 4 |
| Aspirus | ahrq_2023 | HF | 2026 | 6 | 6 | 5 | 0.9420 | 0.9669 | 0 |
| Aspirus | ahrq_2023 | HF | 2025 | 6 | 6 | 6 | 0.9483 | 0.9860 | 4 |
| Aspirus | ahrq_2023 | HIPKNEE | 2026 | 6 | 1 | 0 |  | 0.8655 | 0 |
| Aspirus | ahrq_2023 | HIPKNEE | 2025 | 6 | 2 | 0 |  | 0.9623 | 0 |
| Aspirus | ahrq_2023 | PN | 2025 | 6 | 6 | 3 | 0.9750 | 0.9527 | 1 |
| Aspirus | ahrq_2023 | PN | 2026 | 6 | 6 | 2 | 0.9706 | 0.9525 | 0 |
| Bellin Health Systems | ahrq_2023 | AMI | 2025 | 1 | 1 | 1 | 0.9627 | 0.9627 | 0 |
| Bellin Health Systems | ahrq_2023 | AMI | 2026 | 1 | 1 | 1 | 0.9857 | 0.9857 | 0 |
| Bellin Health Systems | ahrq_2023 | CABG | 2026 | 1 | 1 | 0 |  | 0.8748 | 0 |
| Bellin Health Systems | ahrq_2023 | CABG | 2025 | 1 | 1 | 0 |  | 0.9112 | 0 |
| Bellin Health Systems | ahrq_2023 | COPD | 2026 | 1 | 1 | 1 | 1.0150 | 1.0150 | 1 |
| Bellin Health Systems | ahrq_2023 | COPD | 2025 | 1 | 1 | 0 |  | 0.9368 | 0 |
| Bellin Health Systems | ahrq_2023 | HF | 2025 | 1 | 1 | 1 | 0.9008 | 0.9008 | 0 |
| Bellin Health Systems | ahrq_2023 | HF | 2026 | 1 | 1 | 1 | 0.8864 | 0.8864 | 0 |
| Bellin Health Systems | ahrq_2023 | HIPKNEE | 2026 | 1 | 0 | 0 |  |  | 0 |
| Bellin Health Systems | ahrq_2023 | HIPKNEE | 2025 | 1 | 0 | 0 |  |  | 0 |
| Bellin Health Systems | ahrq_2023 | PN | 2025 | 1 | 1 | 0 |  | 0.9191 | 0 |
| Bellin Health Systems | ahrq_2023 | PN | 2026 | 1 | 1 | 0 |  | 0.9168 | 0 |
| Beloit Health System | ahrq_2023 | AMI | 2026 | 1 | 1 | 0 |  | 0.9808 | 0 |
| Beloit Health System | ahrq_2023 | AMI | 2025 | 1 | 1 | 1 | 0.9704 | 0.9704 | 0 |
| Beloit Health System | ahrq_2023 | CABG | 2026 | 1 | 0 | 0 |  |  | 0 |
| Beloit Health System | ahrq_2023 | CABG | 2025 | 1 | 0 | 0 |  |  | 0 |
| Beloit Health System | ahrq_2023 | COPD | 2026 | 1 | 1 | 0 |  | 0.9505 | 0 |
| Beloit Health System | ahrq_2023 | COPD | 2025 | 1 | 1 | 0 |  | 0.9174 | 0 |
| Beloit Health System | ahrq_2023 | HF | 2025 | 1 | 1 | 1 | 0.9756 | 0.9756 | 0 |
| Beloit Health System | ahrq_2023 | HF | 2026 | 1 | 1 | 1 | 1.0103 | 1.0103 | 1 |
| Beloit Health System | ahrq_2023 | HIPKNEE | 2025 | 1 | 0 | 0 |  |  | 0 |
| Beloit Health System | ahrq_2023 | HIPKNEE | 2026 | 1 | 0 | 0 |  |  | 0 |
| Beloit Health System | ahrq_2023 | PN | 2026 | 1 | 1 | 1 | 1.0511 | 1.0511 | 1 |
| Beloit Health System | ahrq_2023 | PN | 2025 | 1 | 1 | 1 | 0.9766 | 0.9766 | 0 |
| Froedtert and the Medical College of Wisconsin | ahrq_2023 | AMI | 2025 | 5 | 2 | 1 | 1.2141 | 1.1154 | 2 |
| Froedtert and the Medical College of Wisconsin | ahrq_2023 | AMI | 2026 | 5 | 2 | 1 | 1.1482 | 1.0593 | 1 |
| Froedtert and the Medical College of Wisconsin | ahrq_2023 | CABG | 2026 | 5 | 1 | 1 | 1.1628 | 1.1628 | 1 |
| Froedtert and the Medical College of Wisconsin | ahrq_2023 | CABG | 2025 | 5 | 1 | 1 | 1.1379 | 1.1379 | 1 |
| Froedtert and the Medical College of Wisconsin | ahrq_2023 | COPD | 2026 | 5 | 3 | 2 | 1.0363 | 1.0029 | 2 |
| Froedtert and the Medical College of Wisconsin | ahrq_2023 | COPD | 2025 | 5 | 3 | 2 | 1.0473 | 1.0017 | 1 |
| Froedtert and the Medical College of Wisconsin | ahrq_2023 | HF | 2026 | 5 | 4 | 4 | 0.9987 | 0.9984 | 1 |
| Froedtert and the Medical College of Wisconsin | ahrq_2023 | HF | 2025 | 5 | 4 | 4 | 1.0312 | 1.0359 | 2 |
| Froedtert and the Medical College of Wisconsin | ahrq_2023 | HIPKNEE | 2026 | 5 | 2 | 0 |  | 1.1359 | 2 |
| Froedtert and the Medical College of Wisconsin | ahrq_2023 | HIPKNEE | 2025 | 5 | 3 | 0 |  | 1.1104 | 3 |
| Froedtert and the Medical College of Wisconsin | ahrq_2023 | PN | 2025 | 5 | 5 | 4 | 1.0335 | 1.0134 | 3 |
| Froedtert and the Medical College of Wisconsin | ahrq_2023 | PN | 2026 | 5 | 5 | 4 | 1.0212 | 0.9958 | 2 |
| Gundersen Health System | ahrq_2023 | AMI | 2025 | 1 | 1 | 1 | 0.9174 | 0.9174 | 0 |
| Gundersen Health System | ahrq_2023 | AMI | 2026 | 1 | 1 | 1 | 0.9420 | 0.9420 | 0 |
| Gundersen Health System | ahrq_2023 | CABG | 2025 | 1 | 1 | 0 |  | 0.9183 | 0 |
| Gundersen Health System | ahrq_2023 | CABG | 2026 | 1 | 1 | 0 |  | 0.9499 | 0 |
| Gundersen Health System | ahrq_2023 | COPD | 2025 | 1 | 1 | 1 | 1.0186 | 1.0186 | 1 |
| Gundersen Health System | ahrq_2023 | COPD | 2026 | 1 | 1 | 1 | 0.9694 | 0.9694 | 0 |
| Gundersen Health System | ahrq_2023 | HF | 2025 | 1 | 1 | 1 | 0.9592 | 0.9592 | 0 |
| Gundersen Health System | ahrq_2023 | HF | 2026 | 1 | 1 | 1 | 0.8958 | 0.8958 | 0 |
| Gundersen Health System | ahrq_2023 | HIPKNEE | 2025 | 1 | 1 | 0 |  | 1.0434 | 1 |
| Gundersen Health System | ahrq_2023 | HIPKNEE | 2026 | 1 | 0 | 0 |  |  | 0 |
| Gundersen Health System | ahrq_2023 | PN | 2026 | 1 | 1 | 1 | 0.9078 | 0.9078 | 0 |
| Gundersen Health System | ahrq_2023 | PN | 2025 | 1 | 1 | 1 | 0.8926 | 0.8926 | 0 |
| Hospital Sisters Health System | ahrq_2023 | AMI | 2025 | 3 | 2 | 1 | 0.9810 | 0.9452 | 0 |
| Hospital Sisters Health System | ahrq_2023 | AMI | 2026 | 3 | 2 | 0 |  | 0.9270 | 0 |
| Hospital Sisters Health System | ahrq_2023 | CABG | 2025 | 3 | 1 | 0 |  | 0.9084 | 0 |
| Hospital Sisters Health System | ahrq_2023 | CABG | 2026 | 3 | 1 | 0 |  | 0.8669 | 0 |
| Hospital Sisters Health System | ahrq_2023 | COPD | 2026 | 3 | 2 | 0 |  | 0.9864 | 0 |
| Hospital Sisters Health System | ahrq_2023 | COPD | 2025 | 3 | 2 | 0 |  | 0.9929 | 1 |
| Hospital Sisters Health System | ahrq_2023 | HF | 2025 | 3 | 3 | 1 | 0.8903 | 0.9299 | 0 |
| Hospital Sisters Health System | ahrq_2023 | HF | 2026 | 3 | 3 | 2 | 0.9184 | 0.9408 | 0 |
| Hospital Sisters Health System | ahrq_2023 | HIPKNEE | 2026 | 3 | 0 | 0 |  |  | 0 |
| Hospital Sisters Health System | ahrq_2023 | HIPKNEE | 2025 | 3 | 0 | 0 |  |  | 0 |
| Hospital Sisters Health System | ahrq_2023 | PN | 2025 | 3 | 3 | 1 | 0.9610 | 0.9689 | 0 |
| Hospital Sisters Health System | ahrq_2023 | PN | 2026 | 3 | 3 | 1 | 0.9143 | 0.9541 | 1 |
| Marshfield Clinic Health System | ahrq_2023 | AMI | 2025 | 6 | 3 | 2 | 1.0022 | 0.9717 | 1 |
| Marshfield Clinic Health System | ahrq_2023 | AMI | 2026 | 6 | 3 | 2 | 0.9959 | 0.9641 | 0 |
| Marshfield Clinic Health System | ahrq_2023 | CABG | 2025 | 6 | 1 | 1 | 1.1564 | 1.1564 | 1 |
| Marshfield Clinic Health System | ahrq_2023 | CABG | 2026 | 6 | 1 | 0 |  | 1.0226 | 1 |
| Marshfield Clinic Health System | ahrq_2023 | COPD | 2025 | 6 | 3 | 1 | 0.9698 | 0.9716 | 0 |
| Marshfield Clinic Health System | ahrq_2023 | COPD | 2026 | 6 | 3 | 1 | 1.0492 | 0.9999 | 1 |
| Marshfield Clinic Health System | ahrq_2023 | HF | 2026 | 6 | 6 | 5 | 1.0325 | 1.0241 | 4 |
| Marshfield Clinic Health System | ahrq_2023 | HF | 2025 | 6 | 6 | 5 | 1.0057 | 1.0050 | 3 |
| Marshfield Clinic Health System | ahrq_2023 | HIPKNEE | 2026 | 6 | 1 | 0 |  | 0.8468 | 0 |
| Marshfield Clinic Health System | ahrq_2023 | HIPKNEE | 2025 | 6 | 2 | 0 |  | 0.9291 | 0 |
| Marshfield Clinic Health System | ahrq_2023 | PN | 2025 | 6 | 6 | 4 | 0.9919 | 0.9722 | 2 |
| Marshfield Clinic Health System | ahrq_2023 | PN | 2026 | 6 | 6 | 4 | 1.0830 | 1.0238 | 3 |
| Mayo Clinic Health System | ahrq_2023 | AMI | 2026 | 2 | 2 | 1 | 0.9666 | 0.9320 | 0 |
| Mayo Clinic Health System | ahrq_2023 | AMI | 2025 | 2 | 2 | 1 | 0.9510 | 0.9131 | 0 |
| Mayo Clinic Health System | ahrq_2023 | CABG | 2025 | 2 | 1 | 1 | 1.0366 | 1.0366 | 1 |
| Mayo Clinic Health System | ahrq_2023 | CABG | 2026 | 2 | 1 | 1 | 1.0263 | 1.0263 | 1 |
| Mayo Clinic Health System | ahrq_2023 | COPD | 2026 | 2 | 2 | 2 | 0.9292 | 0.9462 | 0 |
| Mayo Clinic Health System | ahrq_2023 | COPD | 2025 | 2 | 2 | 1 | 0.8803 | 0.9117 | 0 |
| Mayo Clinic Health System | ahrq_2023 | HF | 2026 | 2 | 2 | 2 | 0.8704 | 0.8693 | 0 |
| Mayo Clinic Health System | ahrq_2023 | HF | 2025 | 2 | 2 | 2 | 0.8575 | 0.8517 | 0 |
| Mayo Clinic Health System | ahrq_2023 | HIPKNEE | 2025 | 2 | 1 | 0 |  | 1.0258 | 1 |
| Mayo Clinic Health System | ahrq_2023 | HIPKNEE | 2026 | 2 | 1 | 0 |  | 1.1372 | 1 |
| Mayo Clinic Health System | ahrq_2023 | PN | 2026 | 2 | 2 | 2 | 0.9177 | 0.9114 | 0 |
| Mayo Clinic Health System | ahrq_2023 | PN | 2025 | 2 | 2 | 2 | 0.9588 | 0.9507 | 1 |
| Mercyhealth | ahrq_2023 | AMI | 2025 | 1 | 1 | 1 | 1.0775 | 1.0775 | 1 |
| Mercyhealth | ahrq_2023 | AMI | 2026 | 1 | 1 | 1 | 1.0848 | 1.0848 | 1 |
| Mercyhealth | ahrq_2023 | CABG | 2026 | 1 | 1 | 0 |  | 1.0582 | 1 |
| Mercyhealth | ahrq_2023 | CABG | 2025 | 1 | 1 | 0 |  | 1.0401 | 1 |
| Mercyhealth | ahrq_2023 | COPD | 2026 | 1 | 1 | 1 | 0.9389 | 0.9389 | 0 |
| Mercyhealth | ahrq_2023 | COPD | 2025 | 1 | 1 | 1 | 0.9080 | 0.9080 | 0 |
| Mercyhealth | ahrq_2023 | HF | 2025 | 1 | 1 | 1 | 1.0481 | 1.0481 | 1 |
| Mercyhealth | ahrq_2023 | HF | 2026 | 1 | 1 | 1 | 1.0429 | 1.0429 | 1 |
| Mercyhealth | ahrq_2023 | HIPKNEE | 2025 | 1 | 1 | 0 |  | 0.9215 | 0 |
| Mercyhealth | ahrq_2023 | HIPKNEE | 2026 | 1 | 1 | 0 |  | 1.0265 | 1 |
| Mercyhealth | ahrq_2023 | PN | 2025 | 1 | 1 | 1 | 0.9829 | 0.9829 | 0 |
| Mercyhealth | ahrq_2023 | PN | 2026 | 1 | 1 | 1 | 0.9597 | 0.9597 | 0 |
| Prohealth Care | ahrq_2023 | AMI | 2026 | 2 | 2 | 1 | 1.0298 | 0.9753 | 1 |
| Prohealth Care | ahrq_2023 | AMI | 2025 | 2 | 2 | 1 | 1.0373 | 0.9726 | 1 |
| Prohealth Care | ahrq_2023 | CABG | 2025 | 2 | 1 | 0 |  | 0.9183 | 0 |
| Prohealth Care | ahrq_2023 | CABG | 2026 | 2 | 1 | 0 |  | 0.8517 | 0 |
| Prohealth Care | ahrq_2023 | COPD | 2026 | 2 | 2 | 1 | 1.0226 | 0.9855 | 1 |
| Prohealth Care | ahrq_2023 | COPD | 2025 | 2 | 2 | 1 | 0.9734 | 0.9491 | 0 |
| Prohealth Care | ahrq_2023 | HF | 2025 | 2 | 2 | 2 | 0.9024 | 0.9493 | 1 |
| Prohealth Care | ahrq_2023 | HF | 2026 | 2 | 2 | 2 | 0.9638 | 1.0001 | 1 |
| Prohealth Care | ahrq_2023 | HIPKNEE | 2025 | 2 | 1 | 0 |  | 0.9962 | 0 |
| Prohealth Care | ahrq_2023 | HIPKNEE | 2026 | 2 | 1 | 0 |  | 0.7936 | 0 |
| Prohealth Care | ahrq_2023 | PN | 2025 | 2 | 2 | 2 | 1.0087 | 1.0112 | 2 |
| Prohealth Care | ahrq_2023 | PN | 2026 | 2 | 2 | 2 | 0.9934 | 1.0065 | 1 |
| ScionHealth | ahrq_2023 | AMI | 2025 | 1 | 1 | 0 |  | 1.0430 | 1 |
| ScionHealth | ahrq_2023 | AMI | 2026 | 1 | 1 | 0 |  | 1.0785 | 1 |
| ScionHealth | ahrq_2023 | CABG | 2026 | 1 | 0 | 0 |  |  | 0 |
| ScionHealth | ahrq_2023 | CABG | 2025 | 1 | 0 | 0 |  |  | 0 |
| ScionHealth | ahrq_2023 | COPD | 2026 | 1 | 1 | 0 |  | 1.0098 | 1 |
| ScionHealth | ahrq_2023 | COPD | 2025 | 1 | 1 | 0 |  | 1.0086 | 1 |
| ScionHealth | ahrq_2023 | HF | 2026 | 1 | 1 | 1 | 0.9394 | 0.9394 | 0 |
| ScionHealth | ahrq_2023 | HF | 2025 | 1 | 1 | 1 | 0.9783 | 0.9783 | 0 |
| ScionHealth | ahrq_2023 | HIPKNEE | 2025 | 1 | 1 | 0 |  | 1.1758 | 1 |
| ScionHealth | ahrq_2023 | HIPKNEE | 2026 | 1 | 1 | 0 |  | 1.1927 | 1 |
| ScionHealth | ahrq_2023 | PN | 2025 | 1 | 1 | 0 |  | 0.9550 | 0 |
| ScionHealth | ahrq_2023 | PN | 2026 | 1 | 1 | 1 | 0.9851 | 0.9851 | 0 |
| SSM Health | ahrq_2023 | AMI | 2026 | 5 | 3 | 1 | 0.9919 | 0.9631 | 0 |
| SSM Health | ahrq_2023 | AMI | 2025 | 5 | 3 | 1 | 1.0094 | 0.9259 | 1 |
| SSM Health | ahrq_2023 | CABG | 2025 | 5 | 2 | 1 | 0.8953 | 0.9772 | 1 |
| SSM Health | ahrq_2023 | CABG | 2026 | 5 | 2 | 1 | 0.9856 | 1.0199 | 1 |
| SSM Health | ahrq_2023 | COPD | 2026 | 5 | 4 | 1 | 0.9818 | 0.9898 | 1 |
| SSM Health | ahrq_2023 | COPD | 2025 | 5 | 5 | 1 | 1.0305 | 0.9820 | 1 |
| SSM Health | ahrq_2023 | HF | 2026 | 5 | 5 | 5 | 0.9078 | 0.9473 | 2 |
| SSM Health | ahrq_2023 | HF | 2025 | 5 | 5 | 5 | 0.9265 | 0.9749 | 2 |
| SSM Health | ahrq_2023 | HIPKNEE | 2026 | 5 | 1 | 0 |  | 0.9365 | 0 |
| SSM Health | ahrq_2023 | HIPKNEE | 2025 | 5 | 2 | 0 |  | 0.9284 | 1 |
| SSM Health | ahrq_2023 | PN | 2025 | 5 | 5 | 4 | 0.9669 | 0.9699 | 1 |
| SSM Health | ahrq_2023 | PN | 2026 | 5 | 5 | 5 | 0.9933 | 0.9873 | 2 |
| ThedaCare | ahrq_2023 | AMI | 2025 | 2 | 2 | 0 |  | 0.9194 | 0 |
| ThedaCare | ahrq_2023 | AMI | 2026 | 2 | 2 | 0 |  | 0.9479 | 1 |
| ThedaCare | ahrq_2023 | CABG | 2026 | 2 | 1 | 0 |  | 0.8863 | 0 |
| ThedaCare | ahrq_2023 | CABG | 2025 | 2 | 1 | 0 |  | 0.9050 | 0 |
| ThedaCare | ahrq_2023 | COPD | 2025 | 2 | 1 | 0 |  | 0.9563 | 0 |
| ThedaCare | ahrq_2023 | COPD | 2026 | 2 | 1 | 0 |  | 0.9856 | 0 |
| ThedaCare | ahrq_2023 | HF | 2026 | 2 | 2 | 1 | 0.9127 | 0.9219 | 0 |
| ThedaCare | ahrq_2023 | HF | 2025 | 2 | 2 | 2 | 0.9258 | 0.9390 | 0 |
| ThedaCare | ahrq_2023 | HIPKNEE | 2025 | 2 | 1 | 0 |  | 0.8905 | 0 |
| ThedaCare | ahrq_2023 | HIPKNEE | 2026 | 2 | 1 | 0 |  | 0.8588 | 0 |
| ThedaCare | ahrq_2023 | PN | 2026 | 2 | 2 | 1 | 0.8758 | 0.8848 | 0 |
| ThedaCare | ahrq_2023 | PN | 2025 | 2 | 2 | 1 | 0.9110 | 0.9206 | 0 |
| Unitypoint Health | ahrq_2023 | AMI | 2025 | 1 | 1 | 1 | 0.9713 | 0.9713 | 0 |
| Unitypoint Health | ahrq_2023 | AMI | 2026 | 1 | 1 | 0 |  | 0.9610 | 0 |
| Unitypoint Health | ahrq_2023 | CABG | 2025 | 1 | 0 | 0 |  |  | 0 |
| Unitypoint Health | ahrq_2023 | CABG | 2026 | 1 | 0 | 0 |  |  | 0 |
| Unitypoint Health | ahrq_2023 | COPD | 2025 | 1 | 1 | 1 | 0.9604 | 0.9604 | 0 |
| Unitypoint Health | ahrq_2023 | COPD | 2026 | 1 | 1 | 1 | 0.9439 | 0.9439 | 0 |
| Unitypoint Health | ahrq_2023 | HF | 2026 | 1 | 1 | 1 | 1.0138 | 1.0138 | 1 |
| Unitypoint Health | ahrq_2023 | HF | 2025 | 1 | 1 | 1 | 1.0108 | 1.0108 | 1 |
| Unitypoint Health | ahrq_2023 | HIPKNEE | 2026 | 1 | 0 | 0 |  |  | 0 |
| Unitypoint Health | ahrq_2023 | HIPKNEE | 2025 | 1 | 0 | 0 |  |  | 0 |
| Unitypoint Health | ahrq_2023 | PN | 2026 | 1 | 1 | 1 | 1.0463 | 1.0463 | 1 |
| Unitypoint Health | ahrq_2023 | PN | 2025 | 1 | 1 | 1 | 1.0428 | 1.0428 | 1 |
| Unreviewed | none | AMI | 2026 | 6 | 1 | 1 | 1.0266 | 1.0266 | 1 |
| Unreviewed | none | AMI | 2025 | 6 | 1 | 1 | 1.0524 | 1.0524 | 1 |
| Unreviewed | none | CABG | 2025 | 6 | 1 | 0 |  | 0.9909 | 0 |
| Unreviewed | none | CABG | 2026 | 6 | 1 | 0 |  | 1.0140 | 1 |
| Unreviewed | none | COPD | 2026 | 6 | 2 | 1 | 0.9735 | 0.9625 | 0 |
| Unreviewed | none | COPD | 2025 | 6 | 1 | 1 | 0.9695 | 0.9695 | 0 |
| Unreviewed | none | HF | 2026 | 6 | 4 | 1 | 1.0523 | 0.9932 | 1 |
| Unreviewed | none | HF | 2025 | 6 | 4 | 2 | 1.0308 | 0.9953 | 3 |
| Unreviewed | none | HIPKNEE | 2025 | 6 | 2 | 1 | 0.8303 | 0.8583 | 0 |
| Unreviewed | none | HIPKNEE | 2026 | 6 | 2 | 0 |  | 0.8546 | 0 |
| Unreviewed | none | PN | 2025 | 6 | 4 | 2 | 1.0271 | 0.9744 | 1 |
| Unreviewed | none | PN | 2026 | 6 | 4 | 1 | 1.0361 | 0.9721 | 1 |
| UW Health | ahrq_2023 | AMI | 2026 | 1 | 1 | 1 | 0.9906 | 0.9906 | 0 |
| UW Health | ahrq_2023 | AMI | 2025 | 1 | 1 | 1 | 1.0390 | 1.0390 | 1 |
| UW Health | ahrq_2023 | CABG | 2025 | 1 | 1 | 1 | 0.9700 | 0.9700 | 0 |
| UW Health | ahrq_2023 | CABG | 2026 | 1 | 1 | 1 | 0.9396 | 0.9396 | 0 |
| UW Health | ahrq_2023 | COPD | 2025 | 1 | 1 | 1 | 0.9518 | 0.9518 | 0 |
| UW Health | ahrq_2023 | COPD | 2026 | 1 | 1 | 1 | 0.9798 | 0.9798 | 0 |
| UW Health | ahrq_2023 | HF | 2025 | 1 | 1 | 1 | 1.1075 | 1.1075 | 1 |
| UW Health | ahrq_2023 | HF | 2026 | 1 | 1 | 1 | 1.0741 | 1.0741 | 1 |
| UW Health | ahrq_2023 | HIPKNEE | 2026 | 1 | 1 | 1 | 0.8953 | 0.8953 | 0 |
| UW Health | ahrq_2023 | HIPKNEE | 2025 | 1 | 1 | 0 |  | 0.8235 | 0 |
| UW Health | ahrq_2023 | PN | 2026 | 1 | 1 | 1 | 0.9951 | 0.9951 | 0 |
| UW Health | ahrq_2023 | PN | 2025 | 1 | 1 | 1 | 0.9660 | 0.9660 | 0 |

*Descriptive, not a CMS measure (M9). The weighted mean uses only hospitals whose discharge count is published. Hospitals the AHRQ 2023 linkage file does not place in a system sit under 'Unreviewed' until the H2 review records them (DEVIATIONS D28).*

## Data quality: rows by layer and source

Query: `sql/findings/F11_data_quality.sql`

| source | layer | rows | source_file | source_modified |
|---|---|---|---|---|
| footnotes | raw | 32 | Footnote_Crosswalk.csv | 2025-09-18 |
| footnotes | stg | 32 | Footnote_Crosswalk.csv | 2025-09-18 |
| footnotes | stg_reject | 0 | Footnote_Crosswalk.csv | 2025-09-18 |
| footnotes | dw | 32 | Footnote_Crosswalk.csv | 2025-09-18 |
| footnotes | dw_reject | 0 | Footnote_Crosswalk.csv | 2025-09-18 |
| hcahps | raw | 512,209 | HCAHPS-Hospital.csv | 2026-10-19 |
| hcahps | stg | 512,209 | HCAHPS-Hospital.csv | 2026-10-19 |
| hcahps | stg_reject | 0 | HCAHPS-Hospital.csv | 2026-10-19 |
| hcahps | dw | 512,209 | HCAHPS-Hospital.csv | 2026-10-19 |
| hcahps | dw_reject | 0 | HCAHPS-Hospital.csv | 2026-10-19 |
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
| hrrp_fy2025 | raw | 18,510 | FY_2025_Hospital_Readmissions_Reduction_Program_Hospital.csv | 2025-08-14 |
| hrrp_fy2025 | stg | 18,510 | FY_2025_Hospital_Readmissions_Reduction_Program_Hospital.csv | 2025-08-14 |
| hrrp_fy2025 | stg_reject | 0 | FY_2025_Hospital_Readmissions_Reduction_Program_Hospital.csv | 2025-08-14 |
| hrrp_fy2025 | dw | 18,000 | FY_2025_Hospital_Readmissions_Reduction_Program_Hospital.csv | 2025-08-14 |
| hrrp_fy2025 | dw_reject | 510 | FY_2025_Hospital_Readmissions_Reduction_Program_Hospital.csv | 2025-08-14 |
| mspb | raw | 4,623 | Medicare_Hospital_Spending_Per_Patient-Hospital.csv | 2026-10-19 |
| mspb | stg | 4,623 | Medicare_Hospital_Spending_Per_Patient-Hospital.csv | 2026-10-19 |
| mspb | stg_reject | 0 | Medicare_Hospital_Spending_Per_Patient-Hospital.csv | 2026-10-19 |
| mspb | dw | 4,623 | Medicare_Hospital_Spending_Per_Patient-Hospital.csv | 2026-10-19 |
| mspb | dw_reject | 0 | Medicare_Hospital_Spending_Per_Patient-Hospital.csv | 2026-10-19 |
| penalty_fy2026 | raw | 2,945 | FR FY 2026.txt | 2025-09-19 |
| penalty_fy2026 | stg | 2,945 | FR FY 2026.txt | 2025-09-19 |
| penalty_fy2026 | stg_reject | 0 | FR FY 2026.txt | 2025-09-19 |
| penalty_fy2026 | dw | 2,903 | FR FY 2026.txt | 2025-09-19 |
| penalty_fy2026 | dw_reject | 42 | FR FY 2026.txt | 2025-09-19 |
| penalty_fy2027 | raw | 2,912 | FY2027_HRRP_Supplemental_File - FR FY 2027 Tab.txt | 2026-10-07 |
| penalty_fy2027 | stg | 2,912 | FY2027_HRRP_Supplemental_File - FR FY 2027 Tab.txt | 2026-10-07 |
| penalty_fy2027 | stg_reject | 0 | FY2027_HRRP_Supplemental_File - FR FY 2027 Tab.txt | 2026-10-07 |
| penalty_fy2027 | dw | 2,911 | FY2027_HRRP_Supplemental_File - FR FY 2027 Tab.txt | 2026-10-07 |
| penalty_fy2027 | dw_reject | 1 | FY2027_HRRP_Supplemental_File - FR FY 2027 Tab.txt | 2026-10-07 |
| unplanned | raw | 67,018 | Unplanned_Hospital_Visits-Hospital.csv | 2026-10-20 |
| unplanned | stg | 67,018 | Unplanned_Hospital_Visits-Hospital.csv | 2026-10-20 |
| unplanned | stg_reject | 0 | Unplanned_Hospital_Visits-Hospital.csv | 2026-10-20 |
| unplanned | dw | 67,018 | Unplanned_Hospital_Visits-Hospital.csv | 2026-10-20 |
| unplanned | dw_reject | 0 | Unplanned_Hospital_Visits-Hospital.csv | 2026-10-20 |

*raw = stg + stg rejects and stg = dw + dw rejects hold for every source (Q12, T5). dw rejects on hrrp are rows whose CCN is not in the general-information file (D30).*

## Unplanned hospital visits: CMS comparison categories by measure

Query: `sql/findings/F12_unplanned_categories.sql`

| measure_id | condition_code | unit | period | hospital_rows | score_reported | interval_reported | better | no_different | worse | too_few | not_available |
|---|---|---|---|---|---|---|---|---|---|---|---|
| EDAC_30_AMI | AMI | days_per_100 | 2022-07-01 to 2025-06-30 | 127 | 32 | 0 | 0 | 0 | 0 | 0 | 127 |
| EDAC_30_HF | HF | days_per_100 | 2022-07-01 to 2025-06-30 | 127 | 90 | 0 | 0 | 0 | 0 | 0 | 127 |
| EDAC_30_PN | PN | days_per_100 | 2022-07-01 to 2025-06-30 | 127 | 98 | 0 | 0 | 0 | 0 | 0 | 127 |
| Hybrid_HWR | HWR | rate_pct | 2024-07-01 to 2025-06-30 | 127 | 123 | 0 | 0 | 0 | 0 | 0 | 127 |
| OP_32 | COLONOSCOPY | per_1000 | 2022-01-01 to 2024-12-31 | 127 | 82 | 82 | 0 | 82 | 0 | 11 | 34 |
| OP_35_ADM | CHEMO_ADM | rate_pct | 2024-01-01 to 2024-12-31 | 127 | 55 | 55 | 0 | 53 | 2 | 53 | 19 |
| OP_35_ED | CHEMO_ED | rate_pct | 2024-01-01 to 2024-12-31 | 127 | 55 | 55 | 0 | 53 | 2 | 53 | 19 |
| OP_36 | OUTPATIENT_SURGERY | ratio | 2024-01-01 to 2024-12-31 | 127 | 67 | 67 | 0 | 65 | 2 | 32 | 28 |
| READM_30_AMI | AMI | rate_pct | 2023-07-01 to 2025-06-30 | 127 | 39 | 0 | 0 | 0 | 0 | 0 | 127 |
| READM_30_CABG | CABG | rate_pct | 2023-07-01 to 2025-06-30 | 127 | 21 | 0 | 0 | 0 | 0 | 0 | 127 |
| READM_30_COPD | COPD | rate_pct | 2023-07-01 to 2025-06-30 | 127 | 89 | 0 | 0 | 0 | 0 | 0 | 127 |
| READM_30_HF | HF | rate_pct | 2023-07-01 to 2025-06-30 | 127 | 100 | 0 | 0 | 0 | 0 | 0 | 127 |
| READM_30_HIP_KNEE | HIPKNEE | rate_pct | 2023-07-01 to 2025-06-30 | 127 | 27 | 0 | 0 | 0 | 0 | 0 | 127 |
| READM_30_PN | PN | rate_pct | 2023-07-01 to 2025-06-30 | 127 | 107 | 0 | 0 | 0 | 0 | 0 | 127 |

*Categories are CMS's own 'Compared to National' labels normalised (R11); where CMS publishes a category it is preferred over a home-made statistic (M10). The `interval_reported` column counts rows with a published lower and higher estimate: in this release the interval and the category are published for the outpatient measures (OP_*) only, and the inpatient rows carry the score and the counts with 'Not Available' as the category (D39). 'too_few' and 'not_available' are not results.*

## HRRP ratios against the published 30-day readmission rates, by condition

Query: `sql/findings/F13_hrrp_vs_unplanned.sql`

- For PN, 60 WI hospitals have both an HRRP excess readmission ratio (program FY 2026, period 2021-07-01 to 2024-06-30) and a published 30-day readmission rate (period 2023-07-01 to 2025-06-30); the correlation between the two is 0.398, and the mean rate is 17.22% where the ratio is above 1.0 against 16.79% where it is at or below 1.0. No hospital has a ratio but no rate, 47 have a rate but no ratio.
- For HF, 59 WI hospitals have both an HRRP excess readmission ratio (program FY 2026, period 2021-07-01 to 2024-06-30) and a published 30-day readmission rate (period 2023-07-01 to 2025-06-30); the correlation between the two is 0.392, and the mean rate is 21.95% where the ratio is above 1.0 against 20.84% where it is at or below 1.0. No hospital has a ratio but no rate, 41 have a rate but no ratio.
- For COPD, 50 WI hospitals have both an HRRP excess readmission ratio (program FY 2026, period 2021-07-01 to 2024-06-30) and a published 30-day readmission rate (period 2023-07-01 to 2025-06-30); the correlation between the two is 0.339, and the mean rate is 20.15% where the ratio is above 1.0 against 19.66% where it is at or below 1.0. No hospital has a ratio but no rate, 39 have a rate but no ratio.
- For AMI, 35 WI hospitals have both an HRRP excess readmission ratio (program FY 2026, period 2021-07-01 to 2024-06-30) and a published 30-day readmission rate (period 2023-07-01 to 2025-06-30); the correlation between the two is 0.480, and the mean rate is 14.48% where the ratio is above 1.0 against 13.77% where it is at or below 1.0. No hospital has a ratio but no rate, 4 have a rate but no ratio.
- For CABG, 19 WI hospitals have both an HRRP excess readmission ratio (program FY 2026, period 2021-07-01 to 2024-06-30) and a published 30-day readmission rate (period 2023-07-01 to 2025-06-30); the correlation between the two is 0.339, and the mean rate is 10.93% where the ratio is above 1.0 against 10.26% where it is at or below 1.0. No hospital has a ratio but no rate, 2 have a rate but no ratio.
- For HIPKNEE, 19 WI hospitals have both an HRRP excess readmission ratio (program FY 2026, period 2021-07-01 to 2024-06-30) and a published 30-day readmission rate (period 2023-07-01 to 2025-06-30); the correlation between the two is 0.449, and the mean rate is 5.91% where the ratio is above 1.0 against 5.53% where it is at or below 1.0. 3 hospitals have a ratio but no rate, 8 have a rate but no ratio.

*One sentence per HRRP condition, most hospitals with both statistics first. CMS publishes a 'Compared to National' category for the four outpatient measures only in this release, so the comparison the spec asked for (ratio against category) is not possible for readmissions (D39); the correlation describes how alike the two statistics rank hospitals and labels no hospital (M10). Different statistics over different windows, see Q09.*

## Footnotes behind the results, in CMS's words

Query: `sql/findings/F14_footnotes.sql`

| dataset | footnote_code | footnote_text | rows_with_footnote | rows_not_reported | rows_reported |
|---|---|---|---|---|---|
| hcahps | (none) | no footnote on the row | 10,613 | 341 | 10,272 |
| hcahps | 6 | Fewer than 100 patients completed the CAHPS survey. Use these scores with caution, as the number of surveys may be too low to reliably assess facility performance. | 1,512 | 0 | 1,512 |
| hcahps | 10 | Very few patients were eligible for the CAHPS survey. The scores shown reflect fewer than 50 completed surveys. Use these scores with caution, as the number of surveys may be too low to reliably assess facility performance. | 496 | 240 | 256 |
| hcahps | 15 | The number of cases/patients is too few to report a star rating. | 312 | 312 | 0 |
| hcahps | 5 | Results are not available for this reporting period. | 288 | 288 | 0 |
| hcahps | 19 | Data are shown only for hospitals that participate in the Inpatient Quality Reporting (IQR) and Outpatient Quality Reporting (OQR) programs. | 192 | 192 | 0 |
| hcahps | 1 | The number of cases/patients is too few to report. | 176 | 176 | 0 |
| hrrp | (none) | no footnote on the row | 220 | 0 | 220 |
| hrrp | 1 | The number of cases/patients is too few to report. | 79 | 79 | 0 |
| hrrp | 5 | Results are not available for this reporting period. | 60 | 60 | 0 |
| hrrp | 29 | This measure was calculated using partial performance period data due to a CMS-approved exception. | 25 | 0 | 25 |
| mspb | 5 | Results are not available for this reporting period. | 59 | 59 | 0 |
| mspb | (none) | no footnote on the row | 57 | 0 | 57 |
| mspb | 1 | The number of cases/patients is too few to report. | 4 | 4 | 0 |
| mspb | 19 | Data are shown only for hospitals that participate in the Inpatient Quality Reporting (IQR) and Outpatient Quality Reporting (OQR) programs. | 2 | 2 | 0 |
| mspb | 29 | This measure was calculated using partial performance period data due to a CMS-approved exception. | 2 | 0 | 2 |
| unplanned | (none) | no footnote on the row | 920 | 0 | 920 |
| unplanned | 1 | The number of cases/patients is too few to report. | 473 | 473 | 0 |
| unplanned | 5 | Results are not available for this reporting period. | 267 | 267 | 0 |
| unplanned | 29 | This measure was calculated using partial performance period data due to a CMS-approved exception. | 70 | 5 | 65 |
| unplanned | 19 | Data are shown only for hospitals that participate in the Inpatient Quality Reporting (IQR) and Outpatient Quality Reporting (OQR) programs. | 28 | 28 | 0 |
| unplanned | 7 | No cases met the criteria for this measure. | 25 | 25 | 0 |

*One row per dataset x footnote code over the in-scope hospitals' fact rows; a row with several codes counts once per code (R7, Q10). 'Not reported' means the ratio (HRRP, current program FY), score (unplanned visits, MSPB) or value (HCAHPS) is NULL. The HCAHPS survey-count footnote is not counted here.*

## Payment reductions under HRRP, by program fiscal year

Query: `sql/findings/F15_penalty_by_fy.sql`

- For program FY 2027, 64 WI hospitals in the CMS payment adjustment file are matched to the hospital list; 45 of them carry a payment reduction (factor below 1.0), 1 at the 3% maximum, and the median reduction is 0.08% of base operating DRG payments (mean 0.23%). Nationally 80.1% of the 2,911 matched hospitals carry a reduction. No hospital-level ratio file for FY 2027 is loaded, so these factors are shown apart from the FY 2026 ratios and never joined to them (M7); the two years differ in data period and population (M5) and are listed, not trended.
- For program FY 2026, 64 WI hospitals in the CMS payment adjustment file are matched to the hospital list; 43 of them carry a payment reduction (factor below 1.0), 1 at the 3% maximum, and the median reduction is 0.09% of base operating DRG payments (mean 0.23%). Nationally 78.5% of the 2,903 matched hospitals carry a reduction. This is the program FY of the loaded hospital-level ratio file.

*Penalty percentage = (1 - payment adjustment factor) x 100 (M6); the files carry no payments, so no dollar figure is computed. Hospitals are counted once matched to the hospital list; unmatched rows are in Q12 and vw_data_quality. One sentence per program FY, newest first; the newer year's factors are shown apart from the ratio file's year, never joined to it (M7), and the two years differ in data period and population (M5), so they are listed, not trended. Source: CMS IPPS final rule, HRRP supplemental data files (see Data sources).*

## The payment file's excess readmission ratios against the PDC ratio file, same program FY

Query: `sql/findings/F16_payment_file_vs_pdc_ratios.sql`

- In WI, 245 hospital x condition rows carry an excess readmission ratio in both the program FY 2026 payment adjustment file and the FY 2026 PDC file; 245 are identical to four decimals and 0 differ. 79 rows have a ratio only in the payment file, which reports it from the first eligible discharge while the PDC file withholds it below 25 discharges; 0 have one only in the PDC file. 0 hospitals with FY 2026 rows in the PDC file are absent from the payment file.
- Nationally, 11,447 hospital x condition rows carry an excess readmission ratio in both the program FY 2026 payment adjustment file and the FY 2026 PDC file; 11,447 are identical to four decimals and 0 differ. 3,056 rows have a ratio only in the payment file, which reports it from the first eligible discharge while the PDC file withholds it below 25 discharges; 197 have one only in the PDC file. 115 hospitals with FY 2026 rows in the PDC file are absent from the payment file (43 of them in MD).

*Only the program FY the two files share is compared (M7); the newer payment file has no ratio file to compare with. The payment file's ERR is CMS's input to the factor and the PDC file's ERR is the published hospital-level ratio; agreement is a consistency check, not a finding about hospitals. State first, then all states.*

## Conditions behind the payment reductions: eligible discharges and CMS's penalty indicator

Query: `sql/findings/F17_penalty_indicators.sql`

| state | program_fy | condition_code | hospitals_in_file | hospitals_with_discharges | hospitals_eligible | hospitals_with_penalty_indicator | pct_of_eligible_with_indicator | mean_excess_vs_cms_peer_median | cms_peer_group_median_spread |
|---|---|---|---|---|---|---|---|---|---|
| WI | 2027 | COPD | 64 | 61 | 57 | 24 | 42.1 | -0.0062 | 0.0084 |
| WI | 2027 | PN | 64 | 61 | 60 | 19 | 31.7 | -0.0223 | 0.0184 |
| WI | 2027 | HF | 64 | 61 | 60 | 17 | 28.3 | -0.0136 | 0.0215 |
| WI | 2027 | AMI | 64 | 59 | 37 | 12 | 32.4 | -0.0163 | 0.0087 |
| WI | 2027 | HIPKNEE | 64 | 58 | 23 | 10 | 43.5 | 0.0023 | 0.0074 |
| WI | 2027 | CABG | 64 | 21 | 21 | 7 | 33.3 | -0.0380 | 0.0219 |
| WI | 2026 | PN | 64 | 61 | 60 | 24 | 40.0 | -0.0147 | 0.0209 |
| WI | 2026 | HF | 64 | 61 | 59 | 19 | 32.2 | -0.0226 | 0.0242 |
| WI | 2026 | COPD | 64 | 61 | 50 | 13 | 26.0 | -0.0143 | 0.0085 |
| WI | 2026 | AMI | 64 | 59 | 35 | 12 | 34.3 | -0.0091 | 0.0065 |
| WI | 2026 | HIPKNEE | 64 | 59 | 22 | 11 | 50.0 | 0.0152 | 0.0049 |
| WI | 2026 | CABG | 64 | 23 | 19 | 9 | 47.4 | -0.0151 | 0.0157 |

*One row per program FY x HRRP condition over in-scope hospitals in the payment adjustment file. 'Eligible' = 25 or more eligible discharges, CMS's minimum for a condition to count; the penalty indicator is CMS's own Y/N for an ERR above the peer-group median ERR, reproduced as published, not recomputed (D52: a few indicators sit on a tie at four decimals). The ERRs are the payment file's own values (M7); mean_excess_vs_cms_peer_median averages ERR minus the CMS peer-group median ERR over hospitals with an ERR. The two program years differ in data period and population (M5): rows are listed per FY, not trended.*

## HCAHPS summary star rating: how the state's hospitals are distributed

Query: `sql/findings/F18_hcahps_summary_star.sql`

- 96 of the 127 WI hospitals in the HCAHPS survey file have a summary star rating for 2025-01-01 to 2025-12-31: 22 have five stars, 49 four, 24 three, 1 two and 0 one; 31 have no rating published. Nationally 35.7% of the 3,181 rated hospitals have four or five stars, against 74.0% in WI.

*Source: CMS Patient survey (HCAHPS) - Hospital file (see Data sources). The summary star is CMS's own 1-5 summary of the survey's linear scores, published only for hospitals with enough completed surveys; a hospital without a rating is not a low one (D60). Patient experience, not clinical outcome.*

## HCAHPS star measures: hospitals rated and the spread of stars, by measure

Query: `sql/findings/F19_hcahps_star_measures.sql`

| measure | measure_id | period | hospitals_in_file | hospitals_rated | five_stars | four_stars | three_stars | two_stars | one_star | state_median | national_median | national_rated |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Summary star rating | H_STAR_RATING | 2025-01-01 to 2025-12-31 | 127 | 96 | 22 | 49 | 24 | 1 | 0 | 4.0 | 3.0 | 3,181 |
| Care Coordination - star rating | H_COMP_9_STAR_RATING | 2025-01-01 to 2025-12-31 | 127 | 96 | 18 | 44 | 29 | 5 | 0 | 4.0 | 3.0 | 3,181 |
| Cleanliness - star rating | H_CLEAN_STAR_RATING | 2025-01-01 to 2025-12-31 | 127 | 96 | 37 | 41 | 17 | 1 | 0 | 4.0 | 4.0 | 3,181 |
| Communication about medicines - star rating | H_COMP_5_STAR_RATING | 2025-01-01 to 2025-12-31 | 127 | 96 | 24 | 26 | 37 | 9 | 0 | 4.0 | 3.0 | 3,181 |
| Discharge information - star rating | H_COMP_6_STAR_RATING | 2025-01-01 to 2025-12-31 | 127 | 96 | 18 | 60 | 17 | 1 | 0 | 4.0 | 3.0 | 3,181 |
| Doctor communication - star rating | H_COMP_2_STAR_RATING | 2025-01-01 to 2025-12-31 | 127 | 96 | 17 | 39 | 37 | 3 | 0 | 4.0 | 3.0 | 3,181 |
| Nurse communication - star rating | H_COMP_1_STAR_RATING | 2025-01-01 to 2025-12-31 | 127 | 96 | 42 | 40 | 12 | 2 | 0 | 4.0 | 3.0 | 3,181 |
| Overall hospital rating - star rating | H_HSP_RATING_STAR_RATING | 2025-01-01 to 2025-12-31 | 127 | 96 | 18 | 52 | 21 | 5 | 0 | 4.0 | 3.0 | 3,181 |
| Recommend hospital - star rating | H_RECMND_STAR_RATING | 2025-01-01 to 2025-12-31 | 127 | 96 | 42 | 32 | 18 | 4 | 0 | 4.0 | 4.0 | 3,181 |
| Restfulness of Environment - star rating | H_COMP_8_STAR_RATING | 2025-01-01 to 2025-12-31 | 127 | 96 | 24 | 34 | 31 | 6 | 1 | 4.0 | 3.0 | 3,181 |
| Staff responsiveness - star rating | H_COMP_3_STAR_RATING | 2025-01-01 to 2025-12-31 | 127 | 96 | 29 | 41 | 20 | 5 | 1 | 4.0 | 3.0 | 3,181 |
| Symptoms After Stay - star rating | H_SYMP_STAR_RATING | 2025-01-01 to 2025-12-31 | 127 | 96 | 20 | 50 | 21 | 4 | 1 | 4.0 | 3.0 | 3,181 |

*One row per star measure over the in-scope hospitals in the survey file; stars are CMS's 1-5 summary of each domain's linear score (D60). State and national medians are over rated hospitals. See Q13 for the per-hospital pivot.*

## Medicare spending per beneficiary: where the state's hospitals sit against the national median of 1.0

Query: `sql/findings/F20_mspb.sql`

- 59 of the 124 WI hospitals in the Medicare Spending Per Beneficiary file have a score for 2024-01-01 to 2024-12-31. CMS divides each hospital's episode spending by the national median, so 1.0 is that median by construction: 54 WI hospitals score below 1.0, 5 above it and 0 at it, and the scores run from 0.710 to 1.080. The median of the published scores is 0.920 in WI and 0.990 over the 2,856 hospitals nationally with a score.

*Source: CMS Medicare Spending Per Beneficiary - Hospital file (see Data sources). The score is risk-adjusted, price-standardised Medicare spending for an episode around an inpatient stay divided by the national median CMS computes, so 1.0 is that median (D61); the median of the published scores is a different statistic, taken over the hospitals whose score the file reports, and need not equal 1.0. Spending is not quality. The file lists critical access hospitals with the score withheld and a footnote, so they count among the hospitals in the file but not among those with a score. See Q14 for the hospital rows.*

## Excess readmission ratios against the prior program year

Query: `sql/findings/F21_year_over_year.sql`

- 243 WI hospital-measure results carry a ratio in both program FY 2025 and FY 2026: the ratio rose in 130, fell in 113 and was unchanged in 0; the mean change is 0.0051 and 27 results moved from at or below 1.0 to above it while 29 moved the other way. 6 results reported in FY 2025 only and 2 in FY 2026 only. No M5 method break falls between these two years (the first program FY after it is 2027).

*The prior year's file comes from the Provider Data Catalog archive (D58); both years are the PDC ratio files, not the payment file. A change in reporting is not a change in readmissions. The M5 method break (a shorter performance period and a different population from the first program FY after settings.method_break_after_fy) is flagged on any pair of years that straddles it; see Q15 and vw_hrrp_trend.*

## The payment reduction recomputed from its per-condition inputs (M12)

Query: `sql/findings/F22_penalty_recompute.sql`

- Program FY 2027: 64 of 64 WI hospital-years in the payment adjustment file recompute within 0.01 percentage points of the published reduction (0 with a per-condition input withheld on an indicator row; largest in-scope residual 0.0054 points; the 3% cap binds for 1); nationally 2,907 of 2,911 hospital-years recompute within the tolerance (4 with an input withheld), with a largest residual of 0.0061 points.
- Program FY 2026: 64 of 64 WI hospital-years in the payment adjustment file recompute within 0.01 percentage points of the published reduction (0 with a per-condition input withheld on an indicator row; largest in-scope residual 0.0051 points; the 3% cap binds for 1); nationally 2,903 of 2,903 hospital-years recompute within the tolerance (0 with an input withheld), with a largest residual of 0.0063 points.

*M12 recomputes the reduction as neutrality modifier x DRG payment ratio x max(ERR - CMS peer-group median ERR, 0) x 100, summed over the conditions CMS marks Y and capped at 3; the published factor stays the reported value and this is a check beside it (M6). The tolerance is settings.penalty_recompute_tolerance_pct, one unit of the factor's fourth published decimal; the residual is the recomputed minus the published percentage, in points, largest absolute value shown. A hospital-year is not recomputable when an indicator row above the median has a withheld input (D69). The two program years are listed, not trended (M5).*

## The condition behind each hospital's payment reduction (M12)

Query: `sql/findings/F23_penalty_top_condition.sql`

| state | program_fy | condition_code | hospitals_top_condition | hospitals_with_contribution | median_contribution_pct |
|---|---|---|---|---|---|
| WI | 2027 | PN | 13 | 19 | 0.1151 |
| WI | 2027 | HF | 12 | 17 | 0.2137 |
| WI | 2027 | COPD | 9 | 24 | 0.0307 |
| WI | 2027 | HIPKNEE | 7 | 10 | 0.0488 |
| WI | 2027 | AMI | 4 | 12 | 0.0546 |
| WI | 2027 | CABG | 3 | 7 | 0.1516 |
| WI | 2026 | PN | 12 | 24 | 0.1152 |
| WI | 2026 | HF | 11 | 19 | 0.1283 |
| WI | 2026 | AMI | 7 | 12 | 0.0964 |
| WI | 2026 | COPD | 6 | 13 | 0.0212 |
| WI | 2026 | HIPKNEE | 6 | 11 | 0.1635 |
| WI | 2026 | CABG | 3 | 9 | 0.1001 |

*One row per program FY x HRRP condition over in-scope hospitals in the payment adjustment file. 'Top' = the condition ranked first by its M12 contribution for that hospital-year (ties broken by condition code); 'with a contribution' = a contribution above 0, which needs CMS's Y indicator and an ERR above the peer-group median. The median is over the hospitals with a contribution, each a percentage of that hospital's own base operating DRG payments: contributions are never added or averaged across hospitals (M12 rule 6), so there is no column total. The two program years are listed, not trended (M5).*

## Data sources

| Source | Dataset | Refreshed by CMS | Downloaded | Rows |
|---|---|---|---|---|
| CMS Provider Data Catalog | [Footnote Crosswalk](https://data.cms.gov/provider-data/dataset/y9us-9xdf) (`footnotes`) | 2025-09-18 | 2026-12-29 | 32 |
| CMS Provider Data Catalog | [Patient survey (HCAHPS) - Hospital](https://data.cms.gov/provider-data/dataset/dgck-syfz) (`hcahps`) | 2026-10-19 | 2026-12-29 | 512,209 |
| CMS Provider Data Catalog | [Hospital General Information](https://data.cms.gov/provider-data/dataset/xubh-q36u) (`hgi`) | 2026-10-26 | 2026-12-29 | 5,435 |
| CMS Provider Data Catalog | [Hospital Readmissions Reduction Program](https://data.cms.gov/provider-data/dataset/9n3s-kdb3) (`hrrp`) | 2026-01-26 | 2026-12-29 | 18,330 |
| CMS Provider Data Catalog archive | [Theme: hospitals (2025-08-14) Snapshot](https://data.cms.gov/provider-data/archived-data/hospitals) (`hrrp_fy2025`) | 2025-08-14 | 2026-12-29 | 18,510 |
| CMS Provider Data Catalog | [Medicare Spending Per Beneficiary - Hospital](https://data.cms.gov/provider-data/dataset/rrqw-56er) (`mspb`) | 2026-10-19 | 2026-12-29 | 4,623 |
| CMS.gov, IPPS final rule | [FY 2026 IPPS Final Rule: Hospital Readmissions Reduction Program Supplemental Data File](https://www.cms.gov/medicare/payment/prospective-payment-systems/acute-inpatient-pps/fy-2026-ipps-final-rule-home-page) (`penalty_fy2026`) | 2025-09-19 | 2026-12-29 | 2,945 |
| CMS.gov, IPPS final rule | [FY 2027 IPPS Final Rule: Hospital Readmissions Reduction Program Supplemental Data File](https://www.cms.gov/medicare/payment/prospective-payment-systems/acute-inpatient-pps/fy-2027-ipps-final-rule-home-page) (`penalty_fy2027`) | 2026-10-07 | 2026-12-29 | 2,912 |
| CMS Provider Data Catalog | [Unplanned Hospital Visits - Hospital](https://data.cms.gov/provider-data/dataset/632h-zaca) (`unplanned`) | 2026-10-20 | 2026-12-29 | 67,018 |
| AHRQ | [Compendium of U.S. Health Systems, hospital linkage file](https://www.ahrq.gov/chsp/data-resources/compendium-2023.html) | 2023 compendium | owner download (DEVIATIONS D11) | seed map, see `data/seed/` |
