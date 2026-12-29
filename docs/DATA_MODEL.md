# Data model

The warehouse is a small star schema in schema `dw`, rebuilt in full on every `make transform`
(no incremental loads, no slowly changing dimensions). Everything upstream is national; the
`mart` views and the exports apply the state scope from `config/settings.yml`.

## Grain statements

| Table | Grain | Built from |
|---|---|---|
| `dw.dim_hospital` | One row per CCN (`facility_id`), national | `stg.hgi` + the health-system seed map |
| `dw.dim_health_system` | One row per health-system name, including the fixed rows `Independent` and `Unreviewed` | `raw.seed_health_system_map` |
| `dw.dim_measure` | One row per normalised measure (`measure_id`), across families | `stg.hrrp` (family `HRRP`, name from the newest program FY), `stg.unplanned` (`UNPLANNED`, D38), `stg.hcahps` (`HCAHPS`, D60) and `stg.mspb` (`MSPB`, D61) |
| `dw.dim_period` | One row per distinct (`start_date`, `end_date`) reporting window | `stg.hrrp` (one window per program FY), `stg.unplanned` (several windows), `stg.hcahps` and `stg.mspb` (one calendar year each) |
| `dw.dim_footnote` | One row per footnote code, with CMS's text | `stg.footnotes` (the footnote crosswalk) |
| `dw.fact_hrrp` | Hospital × HRRP measure × program fiscal year (two years loaded, D58) | `stg.hrrp`, fed by `raw.hrrp` (the current catalog file) and `raw.hrrp_fy2025` (the Provider Data Catalog archive) |
| `dw.fact_unplanned_visit` | Hospital × unplanned-visit measure × period | `stg.unplanned` |
| `dw.fact_hrrp_penalty` | Hospital × program fiscal year (two years loaded, D45) | `stg.penalty`, one raw table per program FY (`raw.penalty_fy<nnnn>`) |
| `dw.fact_hrrp_penalty_measure` | Hospital × HRRP condition × program fiscal year | `stg.penalty_measure`, the per-condition blocks of the same rows unpivoted with `CROSS APPLY (VALUES …)` (D47) |
| `dw.fact_hcahps` | Hospital × HCAHPS measure × period (every measure in the file, for every hospital in it) | `stg.hcahps` (D60) |
| `dw.fact_mspb` | Hospital × MSPB measure × period (one measure, `MSPB-1`) | `stg.mspb` (D61) |

There is no date dimension: every measure is reported over a multi-year window, so the window
itself is the dimension (`dim_period`). See ADR 0002.

## Diagram

```mermaid
erDiagram
    dim_health_system ||--o{ dim_hospital : "health_system_key"
    dim_hospital ||--o{ fact_hrrp : "hospital_key"
    dim_measure  ||--o{ fact_hrrp : "measure_key"
    dim_period   ||--o{ fact_hrrp : "period_key"
    dim_hospital ||--o{ fact_unplanned_visit : "hospital_key"
    dim_measure  ||--o{ fact_unplanned_visit : "measure_key"
    dim_period   ||--o{ fact_unplanned_visit : "period_key"
    dim_hospital ||--o{ fact_hrrp_penalty : "hospital_key"
    dim_hospital ||--o{ fact_hrrp_penalty_measure : "hospital_key"
    dim_measure  ||--o{ fact_hrrp_penalty_measure : "measure_key"
    dim_hospital ||--o{ fact_hcahps : "hospital_key"
    dim_measure  ||--o{ fact_hcahps : "measure_key"
    dim_period   ||--o{ fact_hcahps : "period_key"
    dim_hospital ||--o{ fact_mspb : "hospital_key"
    dim_measure  ||--o{ fact_mspb : "measure_key"
    dim_period   ||--o{ fact_mspb : "period_key"

    dim_health_system {
        int health_system_key PK
        nvarchar health_system_name UK
        nvarchar mapping_source
        date verified_date
    }
    dim_hospital {
        int hospital_key PK
        char6 facility_id UK
        nvarchar facility_name
        nvarchar city
        char2 state
        char5 zip_code
        nvarchar county
        nvarchar hospital_type
        nvarchar ownership
        bit has_emergency_services
        tinyint overall_rating
        bit is_critical_access
        int health_system_key FK
        nvarchar system_mapping_source
    }
    dim_measure {
        int measure_key PK
        nvarchar measure_id UK
        nvarchar measure_name
        nvarchar measure_short_name
        nvarchar measure_family
        nvarchar condition_code
        nvarchar measure_type
        nvarchar unit
        varchar6 better_direction
    }
    dim_period {
        int period_key PK
        date start_date
        date end_date
        char24 period_label
    }
    fact_hrrp {
        int hospital_key PK, FK
        int measure_key PK, FK
        smallint program_fy PK
        int period_key FK
        int discharges
        int readmissions
        decimal excess_readmission_ratio
        decimal predicted_rate
        decimal expected_rate
        nvarchar footnote_codes
        nvarchar not_reported_reason
        nvarchar discharges_reason
        nvarchar readmissions_reason
        bit low_volume_flag
        bit excess_flag
    }
    fact_unplanned_visit {
        int hospital_key PK, FK
        int measure_key PK, FK
        int period_key PK, FK
        int denominator
        decimal score
        decimal lower_estimate
        decimal higher_estimate
        nvarchar comparison_category
        nvarchar comparison_label
        int patients
        int patients_returned
        nvarchar footnote_codes
        nvarchar not_reported_reason
    }
    fact_hrrp_penalty {
        int hospital_key PK, FK
        smallint program_fy PK
        decimal payment_adjustment_factor
        decimal penalty_pct
        decimal penalty_pct_published
        bit at_cap_flag
        bit reduction_flag
        decimal dual_proportion
        tinyint cms_peer_group
        decimal neutrality_modifier
        tinyint measures_eligible
        tinyint measures_with_penalty_indicator
    }
    fact_hrrp_penalty_measure {
        int hospital_key PK, FK
        int measure_key PK, FK
        smallint program_fy PK
        int eligible_discharges
        decimal err
        decimal peer_group_median_err
        decimal excess_vs_peer_median
        bit penalty_indicator
        decimal drg_payment_ratio
    }
    fact_hcahps {
        int hospital_key PK, FK
        int measure_key PK, FK
        int period_key PK, FK
        decimal value
        nvarchar not_reported_reason
        int completed_surveys
        nvarchar completed_surveys_reason
        decimal response_rate_pct
        nvarchar response_rate_reason
        nvarchar footnote_codes
        nvarchar surveys_footnote_codes
    }
    fact_mspb {
        int hospital_key PK, FK
        int measure_key PK, FK
        int period_key PK, FK
        decimal score
        nvarchar not_reported_reason
        nvarchar footnote_codes
    }
    dim_footnote {
        int footnote_key PK
        nvarchar footnote_code UK
        nvarchar footnote_text
    }
```

`dim_footnote` has no foreign key from the facts: a fact row carries CMS's footnote string as published
(`footnote_codes`, for example `1, 29`), and the codes are split with `STRING_SPLIT` where they are needed
(`vw_unplanned_visits`, Q10; R7).

## Keys and rules

- Surrogate keys are `IDENTITY` values assigned at build time and are not stable across runs; nothing downstream exposes them. Natural keys (`facility_id`, `measure_id`, `health_system_name`, the period pair) are unique constraints and are what the `mart` views and exports carry.
- `fact_hrrp.not_reported_reason` is `NULL` whenever the ratio is present; `discharges_reason` and `readmissions_reason` carry the sentinel behind a `NULL` count (`not_available`, `too_few_to_report`), because a suppressed readmission count is not the same thing as a missing ratio.
- `low_volume_flag` is `NULL` when discharges are unknown, `1` when below `settings.low_volume_threshold`, else `0`. `excess_flag` is `1` when the ratio is above 1.0 (M1, M2).
- A staged HRRP row whose hospital is not in `dim_hospital` goes to `dw.reject_fact_hrrp` with reason `hospital_not_in_dim`; no placeholder hospitals are created. Reconciliation (Q12, T5): `raw = stg + stg rejects` and `stg = dw + dw rejects`; dimensions have no reject path, so `stg.hgi` and `dim_hospital` have the same row count.
- `stg.hrrp` is fed by two raw tables, one per program FY (`raw.hrrp`, the current catalog file, and `raw.hrrp_fy2025` from the catalog archive, D58); every staged row carries `_source_file`, staging rejects are keyed (`_source_file`, `_row_num`) and `dw.reject_fact_hrrp` (`program_fy`, `_row_num`), because each file numbers its rows from 1. `mart.scope_settings.current_hrrp_fy` is the newest program FY in `fact_hrrp`; single-year findings and queries read that year only, and `vw_hrrp_trend` is the one place two years meet (D59).
- Critical access hospitals are in `dim_hospital` and absent from `fact_hrrp` by design (M8); the coverage view shows this by hospital type.
- `fact_unplanned_visit.comparison_category` is CMS's 'Compared to National' label normalised to `better`, `no_different`, `worse`, `too_few`, `not_available` through `stg.comparison_map` (R11, built from the profiled labels; an unmapped label fails the transform). `comparison_label` keeps the published text. `not_reported_reason` is `NULL` whenever `score` is present. The same `hospital_not_in_dim` reject path applies (`dw.reject_fact_unplanned_visit`).
- `dim_measure.condition_code` and `unit` for the unplanned-visit measures are derived in staging from the published measure id (D38). Every HRRP, unplanned-visit and MSPB measure is better when lower; an HCAHPS measure is better when higher (stars, linear scores, favourable answers), lower (unfavourable answers) or has no direction (`none`, a middle answer) (D60), so a rank or a colour scale must read `better_direction` rather than assume one. `condition_code` is not unique across families: AMI, HF and PN each appear on an HRRP ratio, an `EDAC_30_*` measure and a `READM_30_*` measure. Join HRRP to the unplanned file on `condition_code` only after filtering the unplanned side to one measure family or id (Q09 filters to `READM_30_*`); a bare condition join triples the rows.
- `fact_hrrp_penalty.penalty_pct` = (1 − `payment_adjustment_factor`) × 100 (M6); `at_cap_flag` is a factor of 0.97 (the 3% maximum), `reduction_flag` a factor below 1.0; `penalty_pct_published` is CMS's own 'Payment reduction percentage' and must agree with the computed value (a staging reject otherwise, D47). The same `hospital_not_in_dim` reject path applies (`dw.reject_fact_hrrp_penalty`, keyed by program FY and row, D50). Neither penalty fact has a `period_key`: a factor belongs to a program fiscal year, whose performance period is the ratio file's (`fact_hrrp.period_key`) for the same `program_fy` only.
- `fact_hrrp_penalty_measure` joins `dim_measure` on the HRRP condition code (`measure_family = 'HRRP'`); `penalty_indicator` is CMS's Y/N as published and is never recomputed (D52); `err` is the payment file's own ERR, which the PDC ratio file withholds below 25 discharges (D53). Per-condition `*_reason` columns carry `no_eligible_discharges`, `blank` or `not_available` (D46).
- A payment adjustment factor and an excess readmission ratio meet in one place only, `mart.vw_penalty_measure`, and only on equal `program_fy` (M7); T14 checks the join and guards every mart view structurally.
- The M12 recomputation (Phase 10) reads only `fact_hrrp_penalty` and `fact_hrrp_penalty_measure`: `dw` is unchanged, and the helper views carry no ratio column. The published factor and `penalty_pct` stay what CMS published; the recomputed value sits beside them (ADR 0006).
- `fact_hcahps.value` is the row's own measure, as `dim_measure.measure_type` says: a star (1 to 5), an answer percentage or a linear mean score, all 0 to 100 at one decimal; `not_reported_reason` is `NULL` whenever the value is present. `dim_measure.measure_name` is the survey question, `measure_short_name` the answer description, `condition_code` the question group (the id without its answer suffix; the summary star `H_STAR_RATING` is its own group). `completed_surveys` and `response_rate_pct` are hospital-level and repeat on every row of the hospital; `surveys_footnote_codes` is their footnote. The same `hospital_not_in_dim` reject path applies (`dw.reject_fact_hcahps`).
- `fact_mspb.score` is spending over the national median (1.0 = the median, D61), `DECIMAL(6,3)`; `not_reported_reason` is `NULL` whenever the score is present. The same reject path applies (`dw.reject_fact_mspb`).
- `fact_unplanned_visit.not_reported_reason` is read from the row CMS published (D42): `too_few_to_report` when the category is `too_few` or footnote 1 is on the row, `no_cases` when footnote 7 is, otherwise the sentinel's `not_available`. `vw_unplanned_visits.footnote_texts` lists every code on the row in numeric order with CMS's text, and names a code the crosswalk does not know rather than dropping it.

## Health-system map (§6.4)

`data/seed/health_system_map.csv` is committed and built by `make seedmap` in this order:

1. In-scope hospitals from `stg.hgi` joined to the AHRQ Compendium 2023 hospital linkage file on CCN → `mapping_source = ahrq_2023`.
2. Unmatched hospitals → `health_system_name = Unreviewed`, `mapping_source = none`.
3. `data/seed/health_system_overrides.csv` (hand-maintained, same columns) is applied last and wins; `Independent` is only ever assigned there, by a human.

`mapping_source` takes one of four values: `ahrq_2023` (matched on CCN in the AHRQ file), `none`
(`Unreviewed`, nothing found), `owner_review` (a human confirmed the row during H2; the only source that
may say `Independent`, and it needs a `verified_date`) and `name_heuristic` (guessed from the hospital's
name and marked for review, as §6.4 requires). Rows in the overrides file must use one of the last two.

`make load` lands both files as `raw.seed_health_system_map` and `raw.seed_health_system_overrides`;
`dim_hospital` takes its system from the map and any hospital without a map row (out of scope, or not
yet reviewed) is `Unreviewed` with source `none`. `dim_hospital.system_mapping_source` records how each
hospital got its system. `RELEASE=1 make test` fails while any in-scope hospital is still `Unreviewed` (T9).

Because the map is committed and reviewed, `make seedmap` protects it: it refuses to run against a
fixtures load, refuses to replace AHRQ matches with `Unreviewed` when the linkage file is missing (unless
`--force`), prints every row it would add, remove or change, and with `--check` writes nothing and exits 1
when the file would change. The transform refuses a map that does not reflect every override row, so an
edited overrides file without a `make seedmap` rerun fails loudly instead of being ignored.

## Settings in SQL

`hqbi transform` writes the scalar values of `config/settings.yml` to `stg.settings` (`key`, `value`)
before running the SQL, so thresholds such as `low_volume_threshold` live in one place and the SQL
reads them with a lookup instead of a literal.

## Semantic layer (`mart`)

Flat views over `dw`, scoped to `settings.states` through `mart.scope_states` (a view over `stg.settings`), so
the scope and thresholds are never typed into SQL. `make export` writes each `vw_*` view to `exports/<view>.csv`,
ordered by every column so the files are byte-identical across runs over the same data.

| View | Grain | Notes |
|---|---|---|
| `mart.vw_hospital` | in-scope hospital | type, critical access flag, system and its mapping source, `has_hrrp_rows`, `has_unplanned_rows`, `has_penalty_rows`, `has_hcahps_rows`, `has_mspb_rows` |
| `mart.vw_hrrp_scorecard` | in-scope hospital × HRRP measure × program FY | ratio, counts, flags, `state_rank`, `state_z`, state median and Tukey fences, `national_percentile`, `national_quartile`, peer counts, `rank_basis` (M3) |
| `mart.vw_system_scorecard` | health system × HRRP measure × program FY | discharge-weighted and simple mean ratios, hospitals reporting, count above 1.0 (M9) |
| `mart.vw_coverage` | in-scope hospital × dataset (`hrrp` = the current program FY, `hrrp_fy<nnnn>` for an earlier one, `unplanned`, `hcahps`, `mspb`, `penalty_fy<nnnn>` per program FY) | `present_flag` and `reason`: `reported`, `present_all_suppressed`, `critical_access_exempt` (HRRP and penalty only), `not_in_file`, `not_in_hospital_file` (M8, D30, D50, D58, D61) |
| `mart.vw_data_quality` | source × layer (one source per raw table: `hrrp` and `hrrp_fy2025` split `stg.hrrp` and `fact_hrrp` by file and program FY, D63) | row counts, source file, CMS modified date, load time (Q12 identities) |
| `mart.vw_unplanned_visits` | in-scope hospital × unplanned-visit measure × period | score, interval, denominator and patient counts as published, `comparison_category` and `comparison_label` (M10, D39), `reported_flag`, `not_reported_reason`, `footnote_codes` and the matching `footnote_texts` from `dim_footnote` |
| `mart.vw_penalty` | in-scope hospital × program FY | `payment_adjustment_factor`, `penalty_pct` and `penalty_pct_published`, `at_cap_flag`, `reduction_flag`, CMS `dual_proportion` and `cms_peer_group` (D51), `measures_eligible`, `measures_with_penalty_indicator`, `state_rank` (1 = largest reduction), `state_peer_n`, state and national median percentage, `national_percentile`, `fy_label` and `ratio_file_fy_matches` (M7), `penalty_basis` (M6); no ratio column; Phase 10 (M12): `penalty_uncapped_pct`, `penalty_recomputed_pct`, `recompute_residual_pct`, `recompute_matches`, `cap_binds_flag`, `conditions_contributing`, `top_contributing_condition`, read from `mart.penalty_recompute`; `penalty_pct` stays the published value; `top_contribution_share_pct`, that condition's share of the uncapped sum (Phase 12, D71) |
| `mart.vw_hcahps` | in-scope hospital × HCAHPS measure × period | `value` with `measure_type`, `unit`, `better_direction`, `question_group`, `measure_short_name`; `reported_flag`, `not_reported_reason`; survey count and response rate with reasons; `footnote_codes`, `surveys_footnote_codes`, `footnote_texts`; `state_rank` in the favourable direction (NULL for a middle answer), `state_peer_n`, `state_median`, `national_peer_n`, `national_median`, `national_percentile` (share with a lower value), `rank_basis` (D60) |
| `mart.vw_mspb` | in-scope hospital × MSPB measure × period | `score`, `reported_flag`, `not_reported_reason`, `score_above_one_flag` (1.0 = the national median by CMS's construction), footnotes and texts, `state_rank` (1 = lowest), `state_peer_n`, `state_median` and `national_median` (medians of the published scores, which need not equal 1.0), `national_peer_n`, `national_percentile`, `national_quartile`, `rank_basis` (D61) |
| `mart.vw_hrrp_trend` | in-scope hospital × HRRP measure × program FY, with the prior year beside it | ratio, discharges and flags for the year; `prior_fy`, `prior_period_label`, `prior_ratio`, `prior_discharges`, `prior_excess_flag`; `ratio_change` (both years reported only), `change_status`, `years_between`; state and national medians of both years; `method_break_flag` and `break_note` from `mart.method_breaks` (M5, D59) |
| `mart.vw_penalty_measure` | in-scope hospital × HRRP condition × program FY | eligible discharges, the payment file's own ERR (`supplemental_err`), `cms_peer_group_median_err`, `excess_vs_peer_median`, `penalty_indicator`, `drg_payment_ratio`, each with its reason; `pdc_excess_readmission_ratio` for the same program FY only, `pdc_ratio_file_loaded`, `pdc_ratio_matches` (M7, T14); Phase 10 (M12): `neutrality_modifier`, `penalty_contribution_pct`, `contribution_share_pct`, `contribution_rank`, read from `mart.penalty_contribution` |
| `mart.vw_scope_settings` | one row | the thresholds the mart read, from the same run as the other exports: `states`, `low_volume_threshold` (M2), `min_peers_for_z` and `outlier_fence_multiplier` (M4), `method_break_after_fy` (M5), `penalty_recompute_tolerance_pct` (M12) and `current_hrrp_fy` (D58); the rendered preview and the build sheet show the recompute tolerance beside the M12 check from this file, never from a typed constant |
| `mart.vw_hospital_summary` | in-scope hospital, one row each, for the current HRRP program FY (`mart.scope_settings.current_hrrp_fy`) | `program_fy`, `period_label`, `hrrp_status` (the `hrrp` reason of `vw_coverage`), `measures_with_rows`, `measures_reported`, `measures_above_one`, `measures_at_or_below_one`, `measures_low_volume`, `measures_unknown_volume`, `measures_state_tukey_outlier`, `lowest_ratio_condition` and `lowest_ratio`, `highest_ratio_condition` and `highest_ratio` (ties break on `condition_code`), `low_volume_threshold` (D70); no penalty column (M7, T14): the summary's payment lines are formatted from `vw_penalty` rows, one per program FY (ADDENDUM Phase 12, T20) |

Peer statistics in the scorecard use one peer set: hospitals that report the measure and are not flagged
low-volume (M2). State statistics partition by state, measure and program FY; national statistics by measure
and program FY over every state in `dw`. A z-score or fence is `NULL` below `min_peers_for_z`. The survey and
spending views partition by state, measure and period over hospitals reporting the measure (there is no volume
flag in those files). `mart.scope_settings` also exposes `current_hrrp_fy` and `method_break_after_fy`, and
`mart.method_breaks` the M5 break as one row (not exported: it is not a `vw_*` view). Phase 10 adds two more
helpers of the same kind, `mart.penalty_contribution` and `mart.penalty_recompute` (M12, national, not exported):
the one definition of the per-condition contribution and of the recomputed reduction, read by `vw_penalty`,
`vw_penalty_measure`, Q16, F22, the profile and T18; `mart.scope_settings` also exposes
`penalty_recompute_tolerance_pct`.
