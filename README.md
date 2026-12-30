# wi-hospital-quality-bi

> **Which Wisconsin hospitals have more Medicare readmissions than expected, how do they compare with state and national peers, and what does that mean for payment?**

A small, reproducible healthcare BI project built spec-first from [`BUILD_SPEC.md`](BUILD_SPEC.md): CMS public data lands in SQL Server, T-SQL builds a star schema and the analytics, flat semantic views feed a hand-built dashboard.

[![Page 1 of the rendered dashboard preview: which hospitals have more readmissions than expected](bi/screenshots/page1.png)](https://northwoodscode.github.io/wi-hospital-quality-bi/)

*Page 1 of the dashboard as a **rendered preview**: one static HTML page in [`bi/preview/`](bi/preview/), written by `make preview` from the committed [`exports/`](exports/) and laid out from the build sheet (HTML and SVG, not a Power BI file). It is live at **https://northwoodscode.github.io/wi-hospital-quality-bi/** with every filter, tooltip (tap or focus a mark to pin it) and table view, a Business view (plain labels, the default) and a Technical view (ids, source files, method references), and it is laid out for a tablet as well as a desktop; the other pages are [page 2](bi/screenshots/page2.png) (one hospital: how it changed and how it compares, with its sections opened) and [page 3](bi/screenshots/page3.png) (why a hospital is missing, and whether any records disappeared during processing, with "How was this checked?" opened). The Power BI Desktop build is the owner's step and is not done yet; it follows the same sheet by hand (BUILD_SPEC H3, H4; `docs/DEVIATIONS.md` D67).*

<!-- hqbi:status:start -->
HRRP program FY 2025 (performance period 2020-07-01 to 2023-06-30), FY 2026 (performance period 2021-07-01 to 2024-06-30).

| Source | Layer | Rows |
|---|---|---|
| footnotes | raw | 32 |
| footnotes | stg | 32 |
| footnotes | stg_reject | 0 |
| footnotes | dw | 32 |
| footnotes | dw_reject | 0 |
| hcahps | raw | 512,209 |
| hcahps | stg | 512,209 |
| hcahps | stg_reject | 0 |
| hcahps | dw | 512,209 |
| hcahps | dw_reject | 0 |
| hgi | raw | 5,435 |
| hgi | stg | 5,435 |
| hgi | stg_reject | 0 |
| hgi | dw | 5,435 |
| hgi | dw_reject | 0 |
| hrrp | raw | 18,330 |
| hrrp | stg | 18,330 |
| hrrp | stg_reject | 0 |
| hrrp | dw | 18,108 |
| hrrp | dw_reject | 222 |
| hrrp_fy2025 | raw | 18,510 |
| hrrp_fy2025 | stg | 18,510 |
| hrrp_fy2025 | stg_reject | 0 |
| hrrp_fy2025 | dw | 18,000 |
| hrrp_fy2025 | dw_reject | 510 |
| mspb | raw | 4,623 |
| mspb | stg | 4,623 |
| mspb | stg_reject | 0 |
| mspb | dw | 4,623 |
| mspb | dw_reject | 0 |
| penalty_fy2026 | raw | 2,945 |
| penalty_fy2026 | stg | 2,945 |
| penalty_fy2026 | stg_reject | 0 |
| penalty_fy2026 | dw | 2,903 |
| penalty_fy2026 | dw_reject | 42 |
| penalty_fy2027 | raw | 2,912 |
| penalty_fy2027 | stg | 2,912 |
| penalty_fy2027 | stg_reject | 0 |
| penalty_fy2027 | dw | 2,911 |
| penalty_fy2027 | dw_reject | 1 |
| unplanned | raw | 67,018 |
| unplanned | stg | 67,018 |
| unplanned | stg_reject | 0 |
| unplanned | dw | 67,018 |
| unplanned | dw_reject | 0 |
<!-- hqbi:status:end -->

## Demo in five minutes

1. **Open the [live preview](https://northwoodscode.github.io/wi-hospital-quality-bi/).** It opens in the Business view (plain labels, identifiers out of the way); the Technical switch shows CMS measure ids, source files and method references inline, and "About this report" says what the page is and how to read the measures. Page 1: three findings sentences for the selection, then pick a condition; every bar is one hospital's excess readmission ratio against the line at 1.0, coloured on a diverging scale centred there, and "Why these counts?" names every hospital left out at each step with its reason. Page 2: choose a hospital, or open one from a name on page 1; how it changed against the prior program year (both windows, the signed change only where the method allows it); six measures with state rank, national percentile and the state median beside them, the unplanned-visit rows exactly as CMS publishes them, the payment adjustment by program year with a what-if on an amount you type, the condition behind each reduction with the reduction recomputed from its per-condition inputs beside the published factor (M12), the survey stars and the spending score on their own periods, and the hospital's own summary in fixed sentences. Page 3: why a hospital is missing (its coverage reason per file, with a way back), coverage by hospital type (why critical access hospitals are absent), the source ids with no hospital row under the documented rule, rows by layer with both reconciliation equations behind a "Show calculation" control and a scope chip on every card, the year-over-year chart, the build sheet's own checks computed live, and "How was this checked?".
2. **Read the three findings** below, then the rest in [`docs/FINDINGS.md`](docs/FINDINGS.md): every sentence is rendered from a query by `make findings`.
3. **Run one query** against the warehouse: `make query Q=Q04 LIMIT=12` (one row per hospital, six measures across). The catalog is [`sql/queries/`](sql/queries/), one business question per file.
4. **Read the reasoning**: [`docs/WALKTHROUGH.md`](docs/WALKTHROUGH.md) explains every model decision and query in plain language; [`docs/DEVIATIONS.md`](docs/DEVIATIONS.md) is where the data overrode the spec.
5. **See how a request became a question the data can answer**: [`docs/REQUESTS.md`](docs/REQUESTS.md) takes five illustrative requests, each from a different role, through the questions back, the agreed definition, the query and visual that answer it, the caveats and what the data cannot answer. The file holds no number from the data, by test (T19).

The preview is a rendering of [`bi/DASHBOARD_BUILD_SHEET.md`](bi/DASHBOARD_BUILD_SHEET.md), not the dashboard file: the sheet and [`bi/measures.dax`](bi/measures.dax) are what a person follows in the BI tool, and the preview computes the same cards, colours and footers in the browser from the exports so the design can be read without the tool. Every number on it comes from `exports/`; nothing is typed in. It is regenerated by `make preview` after every `make export`, and a test fails when the committed page differs from the exports. It also goes beyond the sheet (findings sentences, four reconciliation states, the two views, "About this report"); the sheet's §6a lists these extras so the hand-built dashboard, the owner's deferred step H3, is not held to them (D74, D75).

## What this shows

| Skill | Where it shows |
|---|---|
| Relational database and query design | Star schema and ERD in [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md); DDL in [`sql/30_dw/00_dw_tables.sql`](sql/30_dw/00_dw_tables.sql) |
| SQL depth | Query catalog in [`sql/queries/`](sql/queries/): windows ([Q01](sql/queries/Q01_state_rank.sql), [Q02](sql/queries/Q02_state_outliers.sql), [Q03](sql/queries/Q03_national_position.sql)), conditional pivot ([Q04](sql/queries/Q04_hospital_pivot.sql), [Q13](sql/queries/Q13_hcahps_stars.sql)), anti-join ([Q07](sql/queries/Q07_coverage_gaps.sql)), `PERCENTILE_CONT` ([Q08](sql/queries/Q08_robust_outliers.sql)), cross-fact `FULL OUTER JOIN` with a correlation from plain aggregates ([Q09](sql/queries/Q09_hrrp_vs_unplanned.sql)), `CROSS APPLY STRING_SPLIT` against a footnote crosswalk ([Q10](sql/queries/Q10_footnotes.sql)), an unpivot with `CROSS APPLY (VALUES …)` ([`sql/20_stg/50_stg_penalty.sql`](sql/20_stg/50_stg_penalty.sql)), rank and cap check on the payment factors ([Q11](sql/queries/Q11_penalty.sql)), measure typing by id suffix with an `OUTER APPLY … TOP 1` longest-match ([`sql/20_stg/60_stg_hcahps.sql`](sql/20_stg/60_stg_hcahps.sql)), `LAG` over program years with a settings-driven break flag ([Q15](sql/queries/Q15_year_over_year.sql), [`sql/40_mart/90_vw_hrrp_trend.sql`](sql/40_mart/90_vw_hrrp_trend.sql)) |
| Statistics applied to finance and anomaly detection | z-scores with a peer-count guard, national percentiles and quartiles, Tukey fences ([`sql/40_mart/20_vw_hrrp_scorecard.sql`](sql/40_mart/20_vw_hrrp_scorecard.sql)); penalty percentage from the payment adjustment factor, cap check and a same-year join guard ([`sql/40_mart/70_vw_penalty.sql`](sql/40_mart/70_vw_penalty.sql), M6, M7); the reduction recomputed from its per-condition inputs and reconciled with the published factor, with the condition behind each reduction ([Q16](sql/queries/Q16_penalty_contribution.sql), [ADR 0006](docs/adr/0006-penalty-attribution-as-a-reconciled-derivation.md), M12) |
| Report and dashboard design | Semantic views in [`sql/40_mart/`](sql/40_mart/), exported to [`exports/`](exports/); build sheet in [`bi/DASHBOARD_BUILD_SHEET.md`](bi/DASHBOARD_BUILD_SHEET.md) with measures in [`bi/measures.md`](bi/measures.md); one row per hospital rendered as fixed sentence templates kept identical in the sheet, the DAX and the preview ([`sql/40_mart/95_vw_hospital_summary.sql`](sql/40_mart/95_vw_hospital_summary.sql), T20) |
| Data quality discipline | Suppression as `NULL` plus a reason, reject tables, reconciliation ([Q12](sql/queries/Q12_reconciliation.sql)), tests T1 to T20 in [`tests/`](tests/), deviations log [`docs/DEVIATIONS.md`](docs/DEVIATIONS.md) |
| Framing an analytics request | Five illustrative requests, each turned into an agreed definition with questions back, the query and visual that answer it, caveats and what the data cannot answer, in [`docs/REQUESTS.md`](docs/REQUESTS.md) (no number in the file: it points at the queries, T19) |
| Healthcare domain literacy | HRRP mechanics, the payment adjustment factor, its per-condition formula and its 3% cap, critical access exemption, method-change caveat, HCAHPS star ratings and the MSPB spending index in [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) |

The build on one slide: [`docs/media/architecture.png`](docs/media/architecture.png), rendered by `make media` from [`docs/media/architecture.html`](docs/media/architecture.html).

## Three findings

Generated by `make findings` from [`sql/findings/`](sql/findings/); the full set with tables is in [`docs/FINDINGS.md`](docs/FINDINGS.md).

<!-- hqbi:findings:start -->
- Across the six HRRP measures, WI hospitals report 245 ratios for program FY 2026 (period 2021-07-01 to 2024-06-30); 82 of them (33.5%) are above 1.0, meaning more readmissions than expected for those hospitals' patients, and 163 are at or below 1.0. Nationally 48.1% of reported ratios are above 1.0.
- For PN, 60 WI hospitals have both an HRRP excess readmission ratio (program FY 2026, period 2021-07-01 to 2024-06-30) and a published 30-day readmission rate (period 2023-07-01 to 2025-06-30); the correlation between the two is 0.398, and the mean rate is 17.22% where the ratio is above 1.0 against 16.79% where it is at or below 1.0. No hospital has a ratio but no rate, 47 have a rate but no ratio.
- For program FY 2027, 64 WI hospitals in the CMS payment adjustment file are matched to the hospital list; 45 of them carry a payment reduction (factor below 1.0), 1 at the 3% maximum, and the median reduction is 0.08% of base operating DRG payments (mean 0.23%). Nationally 80.1% of the 2,911 matched hospitals carry a reduction. No hospital-level ratio file for FY 2027 is loaded, so these factors are shown apart from the FY 2026 ratios and never joined to them (M7); the two years differ in data period and population (M5) and are listed, not trended.
<!-- hqbi:findings:end -->

## Data

Public aggregate data only. **This repository contains no protected health information and no patient-level data.** It is not affiliated with or endorsed by CMS, AHRQ, or any health system. Health systems and hospitals appear only as data values.

<!-- hqbi:sources:start -->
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
<!-- hqbi:sources:end -->

Refresh dates come from [`data/manifest.json`](data/manifest.json), written by `make ingest`; the profile of every file is in [`docs/DATA_PROFILE.md`](docs/DATA_PROFILE.md).

## Read this before trusting a number

- **Small volumes are noisy (M2).** Rows under the low-volume threshold in [`config/settings.yml`](config/settings.yml) are flagged and left out of peer statistics. A withheld discharge count is unknown volume, not low volume.
- **Peer groups here are not CMS's peer groups (M3).** State peers are hospitals in the same state reporting the measure; national peers are all reporting hospitals. CMS groups hospitals by their share of dual-eligible patients; the ratio files do not carry that grouping, the payment adjustment file does, and `vw_penalty` shows it as published. Every rank and z-score on a ratio in this repo says which peers it used.
- **Do not trend across the FY 2027 method change (M5).** From FY 2027 CMS computes the ratios from Medicare Advantage plus fee-for-service data over a shorter period; earlier years used fee-for-service only. The year-over-year view (`vw_hrrp_trend`, two program years of ratios) flags any pair of years that straddles the break from a setting, not a literal; both loaded years are before it today. The FY 2027 payment factors are shown apart from the FY 2026 ratios, never joined to them (M7).
- **Critical access hospitals are outside HRRP (M8).** Their absence from the fact table is expected, not missing data; the coverage view shows this by hospital type. The survey and spending files do carry them, the spending file with every score withheld.
- **Stars and spending are not readmissions (M11).** HCAHPS star ratings are patient-reported experience and the MSPB score is Medicare spending over the national median; each sits beside the ratios on its own period and is never combined with them by value. A hospital without a star rating is one whose rating CMS withheld, not a low one.

## Quick start

Prerequisites: Docker with Compose v2 on an x86-64 host, Python 3.11+, GNU make.

```bash
cp .env.example .env     # set MSSQL_SA_PASSWORD; setting ACCEPT_EULA=Y accepts Microsoft's licence terms
make all                 # up -> ingest -> load -> transform -> test -> export -> preview -> findings
RELEASE=1 make test      # adds the release-only checks: the health-system review (T9), current exports, the owner's term list (T16)
make query Q=Q04         # run one catalog query standalone (any Qnn from sql/queries/)
make preview             # rebuild bi/preview/index.html, the rendered dashboard preview, from exports/ (no database needed)
make screenshots         # render its three pages to bi/screenshots/ with a headless Chrome
```

If `make up` reports the container healthy but then times out waiting for a connection, the host firewall is dropping traffic to Docker's bridge network. Copy `docker-compose.override.example.yml` to `docker-compose.override.yml` (gitignored) to run SQL Server on host networking instead, then run `make up` again.

To see the dashboard without the BI tool: open [`bi/preview/index.html`](bi/preview/index.html) in a browser, or the [live copy](https://northwoodscode.github.io/wi-hospital-quality-bi/). To build it: follow [`bi/DASHBOARD_BUILD_SHEET.md`](bi/DASHBOARD_BUILD_SHEET.md) in Power BI Desktop (the owner's H1 choice). Both read the CSVs in `exports/`, so neither needs the database. `make help` lists every target.

## Model

Every number is computed along one path, and a test sits on every hop the build automates. The one human input is the health-system review (H2), and it has its own release gate.

```mermaid
flowchart LR
    cms["CMS files<br/>as published, footnotes and all"] --> raw
    cfg["config/settings.yml<br/>scope, thresholds, tolerance"] --> stg
    seed["seed map: the AHRQ linkage file<br/>+ the human-reviewed overrides (H2)"] --> dw
    raw["raw<br/>every column NVARCHAR,<br/>nothing changed"] --> stg
    stg["stg<br/>typed; sentinel text becomes<br/>NULL plus a reason; a row that<br/>fails a rule goes to a reject table"] --> dw
    dw["dw<br/>star schema, surrogate keys over<br/>unique natural keys, national"] --> mart
    mart["mart<br/>vw_* views scoped to the state;<br/>peer statistics; thresholds<br/>read from stg.settings"] --> exp
    exp["exports/*.csv"] --> prev["bi/preview<br/>every card computed<br/>in the browser"]
    exp --> pbi["Power BI<br/>build sheet + measures.dax,<br/>built by hand (H3)"]
    mart --> find["docs/FINDINGS.md and the<br/>README sentences, rendered by SQL<br/>(a few read dw directly)"]
    tRaw["T1 headers match config"] -.- raw
    tStg["T2 CCN shape · T3 no sentinel text<br/>T4 natural keys unique<br/>T5 raw = stg + rejects"] -.- stg
    tDw["T4 natural keys unique · T7 no orphans<br/>T5 stg = dw + rejects<br/>T9 no Unreviewed hospital in scope<br/>(release gate)"] -.- dw
    tMart["T12 transform and export twice give<br/>identical counts and export hashes<br/>T14 same-year join · T18 recomputation<br/>equals the published factor<br/>T20 summary equals the scorecard"] -.- mart
    tExp["exports equal a fresh export<br/>(release gate)"] -.- exp
    tPrev["committed preview equals<br/>a fresh render of the exports"] -.- prev
    tDoc["findings render test; doc tests check<br/>the hand-written claims beside<br/>them against the data"] -.- find
    classDef guard stroke-dasharray: 4 4,font-size:12px
    class tRaw,tStg,tDw,tMart,tExp,tPrev,tDoc guard
```

The star schema behind the dw layer:

```mermaid
erDiagram
    dim_health_system ||--o{ dim_hospital : has
    dim_hospital ||--o{ fact_hrrp : measures
    dim_measure  ||--o{ fact_hrrp : defines
    dim_period   ||--o{ fact_hrrp : covers
    dim_hospital ||--o{ fact_unplanned_visit : measures
    dim_measure  ||--o{ fact_unplanned_visit : defines
    dim_period   ||--o{ fact_unplanned_visit : covers
    dim_hospital ||--o{ fact_hrrp_penalty : "adjusts payment of"
    dim_hospital ||--o{ fact_hrrp_penalty_measure : measures
    dim_measure  ||--o{ fact_hrrp_penalty_measure : defines
    dim_hospital ||--o{ fact_hcahps : surveys
    dim_measure  ||--o{ fact_hcahps : defines
    dim_period   ||--o{ fact_hcahps : covers
    dim_hospital ||--o{ fact_mspb : "spends for"
    dim_measure  ||--o{ fact_mspb : defines
    dim_period   ||--o{ fact_mspb : covers
```

Grain statements, every column and the reject rules are in [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md). The analytics are in the query catalog, [`sql/queries/`](sql/queries/), one business question per file; the method rules they follow are in [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md). Every query and every modelling choice is explained in plain language in [`docs/WALKTHROUGH.md`](docs/WALKTHROUGH.md); the standing decisions (SQL-first transforms and full rebuilds, the star schema with no date dimension, suppression as `NULL` plus a reason, the penalty as a percentage) are recorded in [`docs/adr/`](docs/adr/).

## Limitations and next steps

- The health-system map is built from the AHRQ Compendium 2023 linkage file and a human review (BUILD_SPEC H2). The linkage file is loaded and the map carries the systems it lists, with `ahrq_2023` as the mapping source; a hospital the file does not place in a system sits under `Unreviewed` until the review records a decision, and that review is pending: the worksheet under `private/` (`make worksheet`) has no decision applied yet (`make seedmap-apply`). The system scorecard shows the `Unreviewed` row with its own `system_mapping_source`, and a release build fails while any in-scope hospital is `Unreviewed` (T9).
- Two program years of the HRRP readmission file (the current catalog file and the prior year from the Provider Data Catalog archive), the unplanned-visits file, the footnote crosswalk, two program years of payment adjustment factors (the ratio file's year and the newest, from the IPPS final rule supplemental files), the HCAHPS survey file and the Medicare Spending Per Beneficiary file are modelled (every phase of the spec). The archive is a dated snapshot of the whole hospitals theme, so a prior year is pinned by snapshot date (`docs/DEVIATIONS.md`, D58).
- The year-over-year view holds FY 2025 and FY 2026, both before the FY 2027 method change, so no loaded pair of years crosses the break; the flag that will mark it is in place and tested (D59).
- The HCAHPS file has no footnote column for a withheld linear mean score; the star row of the same question group carries the footnote (D60). The MSPB file lists critical access hospitals with every score withheld (D61).
- The payment adjustment factors come from CMS's final-rule files, not the Provider Data Catalog; they are dated by the file's HTTP Last-Modified header, and a hospital that has closed since the rule may appear in the factor file but not in the hospital list (`docs/DEVIATIONS.md`, D45, D50).
- The payment reduction is also recomputed from its per-condition inputs (M12, [ADR 0006](docs/adr/0006-penalty-attribution-as-a-reconciled-derivation.md)) and shown beside the published factor, which stays the value on every page. The contribution shares and the condition behind each reduction are this repository's derivation from CMS's inputs, not a CMS publication; a hospital-year with a withheld input on a penalised condition is marked not recomputable rather than estimated (`docs/DEVIATIONS.md`, D69).
- In the current unplanned-visits release CMS publishes the 'Compared to National' category, and the interval around the score, for the four outpatient measures only; the readmission rows carry the rate and the counts with no category and no interval, so the readmission comparison here is the HRRP ratio, and Q09 describes how alike the two statistics rank hospitals (`docs/DEVIATIONS.md`, D39; a test fails if a later release changes this).
- One hospital in scope appears in the HRRP file but not in the general-information file; its rows are kept in a reject table and shown in the coverage view, never given a placeholder (see `docs/DEVIATIONS.md`, D30).
- The dashboard is built by hand in the BI tool (H3) and its own screenshots are added at H4; until then the images in `bi/screenshots/` are renders of the preview page, and say so. The build sheet covers pages 1, 2 and 3, including, on page 2, the penalty card and the what-if parameter, the recomputed reduction beside the published factor with the condition behind it, and the hospital summary in fixed sentences, and, on page 3, the year-over-year chart with the method-break marker; HCAHPS stars and the MSPB score are on page 2. The preview is one static page with the data embedded, so it is a reading of the sheet, not a BI model: no relationships, no DAX, no refresh.
- No incremental loads, no slowly changing dimensions, no dollars: full rebuild every run, and the penalty is a percentage of base operating DRG payments; the only dollar figure anywhere is the dashboard's what-if on an amount the user types (M6).
- The addendum's optional R cross-check (Phase 13) was not built: R is not on the build host, and the recomputation is already checked against the factor CMS published for every in-scope hospital-year (T18), which a rerun of the same arithmetic in a second language would not strengthen (`docs/DEVIATIONS.md`, D73).

## Licence

MIT for the code. The data is United States government public data.

Built spec-first with AI pair-programming; the spec, data decisions, and validation are the author's.
