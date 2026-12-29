# Data model

The warehouse is a small star schema in schema `dw`, rebuilt in full on every `make transform`
(no incremental loads, no slowly changing dimensions). Everything upstream is national; the
`mart` views and the exports apply the state scope from `config/settings.yml`.

## Grain statements

| Table | Grain | Built from |
|---|---|---|
| `dw.dim_hospital` | One row per CCN (`facility_id`), national | `stg.hgi` + the health-system seed map |
| `dw.dim_health_system` | One row per health-system name, including the fixed rows `Independent` and `Unreviewed` | `raw.seed_health_system_map` |
| `dw.dim_measure` | One row per normalised measure (`measure_id`), across families | `stg.hrrp` (family `HRRP`) and `stg.unplanned` (family `UNPLANNED`, D38) |
| `dw.dim_period` | One row per distinct (`start_date`, `end_date`) reporting window | `stg.hrrp` and `stg.unplanned` (the unplanned file has several windows) |
| `dw.dim_footnote` | One row per footnote code, with CMS's text | `stg.footnotes` (the footnote crosswalk) |
| `dw.fact_hrrp` | Hospital × HRRP measure × program fiscal year | `stg.hrrp` |
| `dw.fact_unplanned_visit` | Hospital × unplanned-visit measure × period | `stg.unplanned` |
| `dw.fact_hrrp_penalty` | Hospital × program fiscal year | Phase 6 |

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
        nvarchar measure_family
        nvarchar condition_code
        nvarchar unit
        char6 better_direction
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
- Critical access hospitals are in `dim_hospital` and absent from `fact_hrrp` by design (M8); the coverage view shows this by hospital type.
- `fact_unplanned_visit.comparison_category` is CMS's 'Compared to National' label normalised to `better`, `no_different`, `worse`, `too_few`, `not_available` through `stg.comparison_map` (R11, built from the profiled labels; an unmapped label fails the transform). `comparison_label` keeps the published text. `not_reported_reason` is `NULL` whenever `score` is present. The same `hospital_not_in_dim` reject path applies (`dw.reject_fact_unplanned_visit`).
- `dim_measure.condition_code` and `unit` for the unplanned-visit measures are derived in staging from the published measure id (D38); every measure in the warehouse is better when lower. `condition_code` is not unique across families: AMI, HF and PN each appear on an HRRP ratio, an `EDAC_30_*` measure and a `READM_30_*` measure. Join HRRP to the unplanned file on `condition_code` only after filtering the unplanned side to one measure family or id (Q09 filters to `READM_30_*`); a bare condition join triples the rows.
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
| `mart.vw_hospital` | in-scope hospital | type, critical access flag, system and its mapping source, `has_hrrp_rows`, `has_unplanned_rows` |
| `mart.vw_hrrp_scorecard` | in-scope hospital × HRRP measure × program FY | ratio, counts, flags, `state_rank`, `state_z`, state median and Tukey fences, `national_percentile`, `national_quartile`, peer counts, `rank_basis` (M3) |
| `mart.vw_system_scorecard` | health system × HRRP measure × program FY | discharge-weighted and simple mean ratios, hospitals reporting, count above 1.0 (M9) |
| `mart.vw_coverage` | in-scope hospital × dataset (`hrrp`, `unplanned`) | `present_flag` and `reason`: `reported`, `present_all_suppressed`, `critical_access_exempt` (HRRP only), `not_in_file`, `not_in_hospital_file` (M8, D30) |
| `mart.vw_data_quality` | source × layer | row counts, source file, CMS modified date, load time (Q12 identities) |
| `mart.vw_unplanned_visits` | in-scope hospital × unplanned-visit measure × period | score, interval, denominator and patient counts as published, `comparison_category` and `comparison_label` (M10, D39), `reported_flag`, `not_reported_reason`, `footnote_codes` and the matching `footnote_texts` from `dim_footnote` |
| `mart.vw_penalty` | | Phase 6 |

Peer statistics in the scorecard use one peer set: hospitals that report the measure and are not flagged
low-volume (M2). State statistics partition by state, measure and program FY; national statistics by measure
and program FY over every state in `dw`. A z-score or fence is `NULL` below `min_peers_for_z`.
