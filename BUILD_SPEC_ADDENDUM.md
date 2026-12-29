# BUILD_SPEC addendum — phases 9 to 14

| | |
|---|---|
| Addendum version | 1.1 (2026-12-29) |
| Extends | `BUILD_SPEC.md` v1.0 (phases 0 to 8, built) |
| Base commit | `96e25f6` |
| Owner | NorthwoodsCode |
| Executor | Claude Code, working in the existing local clone |
| Place this file at | repo root, as `BUILD_SPEC_ADDENDUM.md` (it is committed) |

---

## A0. How to execute this addendum (read first)

1. Read `BUILD_SPEC.md` and `CLAUDE.md` before this file. Everything in v1.0 §0 and §2 still binds. Only the items listed in A2 change.
2. Build **phase by phase** (A6). Each phase ends at a gate: run the gate commands, confirm every acceptance check, commit, stop and report. Every phase must leave the repo demo-ready.
3. **The data wins over this addendum.** A4 lists what was checked against the base commit and what was not. Where reality differs, follow reality and log it in `docs/DEVIATIONS.md` (continue from D68; the phase column takes the phase number).
4. Decide, don't ask, for anything in A9. Stop only for the HUMAN steps in A8. **H2a and H2 do not block phases 10 to 14.** They block only the release check T9.
5. Do not push or publish unless the human says so (v1.0 §0.6).
6. `settings.pipeline_phase` stays `7`. It governs which datasets are ingested, and no phase here adds a dataset.
7. Add one line to `CLAUDE.md` pointing at this file, and the new commands as they are built.

---

## A1. Purpose

Six additions. Each closes a gap that is visible when the repo is demonstrated.

| # | Gap at the base commit | Addition | Skill it shows | Phase |
|---|---|---|---|---|
| 1 | Every in-scope hospital is `Unreviewed`, so the health-system filter lists one value and the system scorecard has one system. | A review worksheet that makes H2 fast, and a preview that says the review is pending instead of showing a filter that does nothing. | Data stewardship; honest UI state | 9 |
| 2 | The payment reduction is shown, but not which condition produces it. The inputs are already loaded and unused. | Contribution by condition, reconciled to the published factor. | Statistics applied to finance; reconciliation | 10 |
| 3 | The repo shows answers. It never shows a loose request being turned into a defined measure. | `docs/REQUESTS.md`: five illustrative requests, each traced to a query, a view and a visual. | Framing an analytics request | 11 |
| 4 | Page 2 presents tables and charts with no stated reading. | A one-paragraph summary per hospital, computed in SQL, worded neutrally. | Interpretation and presentation | 12 |
| 5 | One language computes every statistic, so nothing checks it independently. | An optional R script that recomputes the peer statistics and the penalty from the exports and compares. | Second-language verification | 13 |
| 6 | The private demo notes predate these additions. | Updated `private/` notes with deep links. Nothing public. | — | 14 |

---

## A2. Amendments to v1.0

| v1.0 location | As built at the base commit | From this addendum |
|---|---|---|
| §8 M6; `docs/METHODOLOGY.md` "Penalty (M6)", last sentence; ADR 0004 | The per-condition inputs are reproduced as published "and the factor itself is never recomputed from them". | The factor is recomputed **only as a reconciliation check and an attribution** (M12, A5). The published factor stays the reported value everywhere. D52 stands: the penalty indicator is CMS's own, is an input to M12, and is never recomputed. |
| §4 Stack | Python and T-SQL only. | Adds **R, optional, verification only** (Phase 13). R writes no file and nothing reads its output. `make all` and CI do not call it. |
| §1.1 Skills table | Six rows. | Two rows added: "Framing an analytics request" → `docs/REQUESTS.md`; "Independent verification" → `r/crosscheck.R`. |
| §8 Method rules | M1 to M11. | M12 added (A5). |
| §9 Query catalog | Q01 to Q15. | Q16 added. |
| §10.1 Semantic views | Eleven exported `vw_*` views. | `vw_penalty` and `vw_penalty_measure` gain columns; `vw_hospital_summary` is new. |
| §11 Tests | T1 to T16. | T17 to T21 added (A7). |
| §14 HUMAN steps | H0 to H6. | H2a added; H2 gets tooling (A8). |

**Unchanged, restated because they bound this work:** §0.5 (never invent data), §1.2 (no patient-level data, no synthetic patients, no dollar estimates), C2 (no organization named in prose), C3 (neutral language), C4 (no hand-typed numbers in README or docs), C8 (demo notes live in `private/`), M6 (dollars only as a user what-if), M7 (a factor meets a ratio only on the same program FY).

---

## A3. Out of scope (do not build)

| # | Idea | Why not |
|---|---|---|
| X1 | A synthetic encounter-level table and a readmission flag computed from it. | Forbidden by §0.5, §1.2 and `CLAUDE.md` rules 1 and 5. If the owner wants to show encounter-level SQL, it is a separate repository with its own spec. |
| X2 | Any dollar figure by condition, or dollars from an assumed payment base. | M6. The what-if on a user-typed amount stays the only dollar figure. |
| X3 | Relaxing T9, or adding an "Other" system bucket. | §6.4. `Unreviewed` stays visible until a human reviews the row. |
| X4 | A generated dashboard file for any BI tool. | §1.2, D67, ADR 0005. |
| X5 | A public link or README text that opens on one chosen hospital. | C2, C3. Deep links go in `private/DEMO_SCRIPT.md` only. |

---

## A4. Verified at the base commit

Observations made on commit `96e25f6` while writing this addendum. They describe the checking, and must not be copied into the README or docs (C4).

| Item | Status |
|---|---|
| Health-system state | Verified: 143 in-scope hospitals, all `Unreviewed` with `mapping_source = none`; the overrides file holds only its header; the map's note says the AHRQ file was not available (D11). |
| Override vocabulary | Verified in `src/hqbi/seedmap.py`: overrides accept `owner_review` or `name_heuristic` only; `owner_review` needs a `verified_date`; `Independent` needs `owner_review`. |
| M12 formula against the published factor | Verified on every row of both committed fixture files (97 rows for FY 2026, 96 for FY 2027, several states): the recomputed factor is within 0.0001 of the published one. Verified on the in-scope exports: 128 hospital-years, largest difference 0.0054 percentage points. |
| M12 inputs | Verified in scope: 177 rows carry the penalty indicator, none has a withheld ERR, median or DRG payment ratio, none sits on a tie at four decimals. The neutrality modifier has one value per program FY in the fixtures. |
| Cap behaviour | Verified in scope: the hospitals at the 3% cap have uncapped sums well above 3, so the cap must be applied before comparing. |
| M12 formula against CMS's description | Consistent with the HRRP payment methodology infographic (v1.0 §3.4) and 42 CFR 412.152 and 412.154. Cite them in `docs/METHODOLOGY.md`; quote neither. |
| National reconciliation | **Unverified** beyond the fixture rows. Phase 10 profiles it before the test level is fixed. |
| Peer statistics from the export alone | Verified: state mean, median and Tukey fences reproduce on all 768 scorecard rows, z and the outlier flag on all 494 peer rows, using linear-interpolation quantiles and the sample standard deviation. |
| Preview deep-link keys | Verified in `src/hqbi/preview_template.html`: `page`, `measure`, `system`, `type`, `hospital`, `fy`, `dataset`, `trend`. |
| R on the build host | **Unverified.** Phase 13 is skipped, and logged, when `Rscript` is absent. |
| A Chrome binary for DOM checks | **Unverified.** DOM checks skip when `find_chrome` finds none, as `make screenshots` does. |

---

## A5. Method rule M12 (write it up in `docs/METHODOLOGY.md`)

**M12. Contribution by condition.** For one hospital and one program FY, using only columns of the payment adjustment file:

```
contribution_pct(c) = neutrality_modifier × drg_payment_ratio(c) × max(ERR(c) − peer_group_median_ERR(c), 0) × 100
                      where the penalty indicator of condition c is Y; otherwise (N or NULL) 0
penalty_uncapped_pct   = Σ contribution_pct(c) over the six conditions
penalty_recomputed_pct = min(3, penalty_uncapped_pct)        -- 3 is the M6 cap (factor 0.97)
```

Rules that go with it:

1. **The published factor is the reported fact (M6).** The recomputation is shown beside it as a check, never in its place.
2. The unit is **percentage points of base operating DRG payments**. No dollars (M6, X2).
3. `ERR` is the payment file's own ERR. The Provider Data Catalog ratio is never used here (M7).
4. Sum the unrounded contributions, then round the outputs. Summing rounded contributions drifts.
5. When the cap binds, contributions are shown uncapped and labelled; shares are shares of the uncapped sum.
6. A contribution describes one hospital's own payment base. Contributions are **never added or averaged across hospitals**.
7. Tolerance for "matches" is `settings.penalty_recompute_tolerance_pct`, default 0.01: one unit of the factor's fourth published decimal.
8. The cap is a program constant, not a setting. `at_cap_flag` already writes it as the literal `0.97` in `sql/30_dw/80_fact_hrrp_penalty.sql`; the mart view writes it once, with a comment naming M6, and T18 asserts the two agree.

Illustrative arithmetic from one row of `data/fixtures/penalty_fy2027.csv` (not for the docs, C4): modifier 0.9628; one condition with DRG ratio 0.0741, ERR 1.0553, median 1.0027 contributes 0.3753; a second with 0.0276, 0.9988, 0.9976 contributes 0.0032; the sum is 0.3785 against a published reduction of 0.380.

Sources to cite in the methodology file: the HRRP payment methodology infographic already listed in v1.0 §3.4, the supplemental file's variable-description tab, and 42 CFR 412.152 and 412.154.

---

## A6. Phases and gates

### Phase 9 — Health-system review worksheet and the single-system state

**9.1 `hqbi seedmap --worksheet [path]`** (Makefile target `worksheet`). Writes `private/H2_REVIEW.csv` (gitignored, C8), one row per in-scope hospital, sorted by `facility_id`:

`facility_id, facility_name, city, current_system, current_source, ahrq_system, name_group_hint, decision_system, decision_source, source_url, verified_date, note`

- Needs a full load, with the same guard `seedmap` already has.
- `ahrq_system` is filled when the linkage file is present, blank otherwise.
- `name_group_hint` is the longest leading run of words that two or more in-scope hospital names share, ignoring a run made only of generic words (`ST`, `SAINT`, `THE`, `HOSPITAL`, `MEMORIAL`, `COMMUNITY`, `MEDICAL`, `CENTER`). It is computed from the names in the file. No list of organizations is stored anywhere (C2). **It is a hint for the reviewer and is never written to the map by the tool.**
- An existing worksheet is not overwritten: the command merges, keeping every filled decision column.

**9.2 `hqbi seedmap --apply-worksheet [path]`** (Makefile target `seedmap-apply`). For each worksheet row with a `decision_system`:

- Validate with `validate_overrides`, plus one stricter rule for worksheet rows: `owner_review` needs a `source_url` as well as a `verified_date` (H2 asks for both).
- Merge into `data/seed/health_system_overrides.csv`, sorted by `facility_id`. Override rows that are not in the worksheet are kept.
- Then run the normal map build and print its diff. Running it twice changes nothing.

**9.3 Single-system state.** While `vw_hospital[health_system]` has one distinct value:

- Preview: the health-system select on pages 1 and 2 is disabled, with a caption. If the one value is `Unreviewed`: "Health-system review pending (H2): no hospital is assigned to a system yet." Otherwise: "One system in the data."
- Build sheet: the same instruction for the system slicer on pages 1 and 2.

**9.4 Page 3, new visual 11: "How each hospital got its system".** Table of `vw_hospital[system_mapping_source]` with a count of hospitals, and a card for the count of distinct systems. Add the measure `Systems In Scope` to `bi/measures.dax` and `bi/measures.md`. Build sheet and preview both.

**Gate 9**
- `make test` green, including T17.
- On a full load, `make worksheet` writes the file and `git status` shows nothing under `private/`.
- `make preview` regenerated; with today's data the system select is disabled and says why.
- Then **stop and print the H2a and H2 instructions** (A8). Continue with Phase 10 without waiting.

### Phase 10 — Penalty contribution by condition

**10.1 Profile first.** Compute M12 for every row of `dw.fact_hrrp_penalty` (national) and write the residual distribution to `docs/DATA_PROFILE.md`: rows, rows within tolerance, largest residual, and any class of rows outside it. If a class of hospitals does not reconcile, log a deviation naming the class and set T18's national half to Warn with the list. In scope it stays Fail.

**10.2 Setting.** Add `penalty_recompute_tolerance_pct: 0.01` to `config/settings.yml` and to `mart.scope_settings`.

**10.3 Views** (`sql/40_mart/70_vw_penalty.sql`; `dw` is unchanged).

| View | New column | Definition |
|---|---|---|
| `vw_penalty_measure` | `neutrality_modifier` | From `fact_hrrp_penalty`, same hospital and program FY |
| | `penalty_contribution_pct` | M12. `0` where the indicator is N or `NULL`. `NULL` only if an input is withheld on a Y row (T18 asserts none) |
| | `contribution_share_pct` | 100 × contribution ÷ the hospital-year's uncapped sum; `NULL` when the sum is 0 |
| | `contribution_rank` | `ROW_NUMBER()` by contribution descending, then `condition_code`; `NULL` where the contribution is 0 |
| `vw_penalty` | `penalty_uncapped_pct` | Σ contributions |
| | `penalty_recomputed_pct` | The smaller of the uncapped sum and 3 (M12 rule 8) |
| | `recompute_residual_pct` | `penalty_recomputed_pct − penalty_pct` |
| | `recompute_matches` | `1` when the absolute residual is within the tolerance |
| | `cap_binds_flag` | `1` when the uncapped sum exceeds the cap |
| | `conditions_contributing` | Count of conditions with a contribution above 0 |
| | `top_contributing_condition` | `condition_code` at rank 1; `NULL` when there is no reduction |

The existing comment on `penalty_indicator` ("as published, not recomputed") stays: it is about the indicator (D52).

**10.4 Query Q16** — `sql/queries/Q16_penalty_contribution.sql`. Question: "Which condition accounts for a hospital's payment reduction?" Technique: attribution with a windowed share (`SUM() OVER`), `ROW_NUMBER` tie-break, reconciliation residual. Grain: hospital × condition for one program FY, then a second result set with the reconciliation summary. Defaults come from the scope views and the data, never literals (D32).

**10.5 Findings** (both `-- readme: no`; the README keeps exactly three sentences).
- `sql/findings/F22_penalty_recompute.sql`: one sentence per program FY. How many in-scope hospitals, and how many nationally, recompute within the tolerance, and the largest in-scope residual.
- `sql/findings/F23_penalty_top_condition.sql`: a table by program FY × condition. Hospitals where it is the top contributing condition, hospitals with any contribution, median contribution among those. The note says contributions are not added across hospitals (M12 rule 6). Do not end a count column in `_fy`, `_id`, `_code`, `_key`, `_year` or `zip`.

**10.6 Build sheet, measures and preview — page 2.**
- §1 typing step: add the new decimal and whole-number columns.
- Visual 11 (conditions table): append `drg_payment_ratio`, `penalty_contribution_pct`, `contribution_share_pct`.
- New visual 16, bar chart "Contribution to the payment reduction by condition": axis `condition_code`, value `[Penalty Contribution]`, sorted descending, one colour (a magnitude, not the diverging ratio scale), title bound to `[Contribution Title]`, which names the unit and the program FY.
- New visual 17, card `[Penalty Recomputed %]` with the caption `[Recompute Note]`: either "recomputed from the per-condition inputs; matches the published factor", or the residual, or, when the cap binds, the uncapped sum and the words "before the 3% cap".
- New measures, each blank unless one hospital and one program FY are in context (the guard the penalty measures already use): `Penalty Contribution`, `Penalty Uncapped %`, `Penalty Recomputed %`, `Top Contributing Condition`, `Contribution Title`, `Recompute Note`.
- §7 checks: visual 16's bars sum to the uncapped value in visual 17; visual 17 equals visual 8 within the tolerance unless the cap note shows.
- Preview: the same two visuals, and one more line in page 3's live checks giving matched hospital-years over total.
- Update `VIEWPORTS` for page 2 and the test that pins it, then `make screenshots`.

**10.7 Docs.** `docs/METHODOLOGY.md`: new section M12, and the amended last sentence of M6. `docs/adr/0006-penalty-attribution-as-a-reconciled-derivation.md`. `docs/DATA_MODEL.md`, `docs/WALKTHROUGH.md` (Q16 and the view columns). One `docs/DEVIATIONS.md` entry for the M6 amendment.

At the base commit the statement that the **factor** is never recomputed is in two places: `docs/METHODOLOGY.md` (M6, last sentence), which is rewritten, and ADR 0004, which is a record and is not rewritten: add one line, "Superseded in part by ADR 0006". Every other "not recomputed" statement in the repo is about the penalty indicator (D52) or CMS's peer grouping (D51), and stays.

**Gate 10**
- `make all` green; T10 runs Q16 on fixtures; T14 still green; T18 green.
- `make findings` renders F22 and F23; the README blocks are unchanged.
- `make preview` and `make screenshots` regenerated; `tests/test_preview.py` green.

### Phase 11 — Request log

Write `docs/REQUESTS.md`. First line under the title, verbatim: "Illustrative requests, written for this repository. They are not from any organization." Roles only, never names (C2). Each entry has the same six parts: **Request as asked · Questions back · Agreed definition · Answered by · Caveats · What this data cannot answer.**

| # | Request as asked (role) | Answered by | Caveats | Cannot answer |
|---|---|---|---|---|
| RQ1 | "Are our heart failure readmissions getting worse?" (quality director) | Q15; `mart.vw_hrrp_trend`; page 3 visuals 9 and 10 | M5, M2 | Causes; anything more recent than the published multi-year window |
| RQ2 | "Which of our hospitals lose Medicare payment next year, and why?" (finance analyst) | Q11, Q16; `mart.vw_penalty`, `mart.vw_penalty_measure`; page 2 visuals 8 to 11, 16, 17 | M6, M7, M12 | A dollar amount: the files carry no payments |
| RQ3 | "How do we compare with the other systems in the state?" (system executive) | Q05; `mart.vw_system_scorecard`; the system slicer | M9, M3, the mapping source of each hospital | CMS peer-group standing; anything while systems are `Unreviewed` |
| RQ4 | "Why is this hospital missing from the readmissions report?" (hospital administrator) | Q07, Q10; `mart.vw_coverage`; page 3 visual 4 | M8, ADR 0003 | Performance of a hospital outside the program |
| RQ5 | "Do patients rate us lower where readmissions are higher?" (patient-experience lead) | Q13, Q14; `mart.vw_hcahps`, `mart.vw_mspb`; page 2 visuals 13 to 15 | M11 | A link between the two: different periods and populations, shown side by side only |

Rules for the file:
- "Questions back" holds two to four clarifying questions per entry: which hospitals, compared with whom, which period, rate or ratio.
- **No data-derived number appears in the file (C4).** It points at the query; the query holds the number. Refer to "the current program FY", not a literal year.
- RQ5 is the example of declining part of a request. Keep it.
- Link the file from the README skills table and from `docs/WALKTHROUGH.md`.

**Gate 11:** T19 green; the README link resolves.

### Phase 12 — Hospital summary

**12.1 View** — `sql/40_mart/95_vw_hospital_summary.sql`, exported as `exports/vw_hospital_summary.csv`. Grain: one row per in-scope hospital in `vw_hospital`, for the current HRRP program FY (`mart.scope_settings.current_hrrp_fy`).

Columns: `hospital_id`, `hospital_name`, `program_fy`, `period_label`, `hrrp_status` (the `hrrp` reason from `vw_coverage`), `measures_with_rows`, `measures_reported`, `measures_above_one`, `measures_at_or_below_one`, `measures_low_volume`, `measures_unknown_volume`, `measures_state_tukey_outlier`, `lowest_ratio_condition`, `lowest_ratio`, `highest_ratio_condition`, `highest_ratio`. Ties break on `condition_code`.

**The view carries no penalty column (M7, T14).** The penalty lines of the summary are formatted from `vw_penalty` rows, one line per program FY, each naming its year.

**12.2 Wording** (C3: counts and values only, no adjectives). The presentation layer only fills these templates:

- Reported: "Program FY {fy} ({period}): {reported} of {with_rows} HRRP measures reported; {above} above 1.0, {at_or_below} at or below. Lowest ratio: {condition} {ratio}. Highest: {condition} {ratio}."
- Appended when `measures_low_volume` > 0: "{n} rest on fewer than {threshold} discharges (M2)."
- Not reported: "No HRRP measure is reported for this hospital for program FY {fy}: {reason}." Reasons: `critical_access_exempt` → "critical access hospitals are outside HRRP (M8)"; `not_in_file` → "it is not in the HRRP file"; `present_all_suppressed` → "every result is withheld".
- One line per program FY in `vw_penalty`, newest first: "Program FY {fy}: payment reduction {penalty_pct}% of base operating DRG payments; largest contribution: {condition} ({share}%)." With no reduction, end at "no payment reduction." At the cap, append "at the 3% maximum."

**12.3 Build sheet, measures and preview.** Page 2, new visual 18, a text card directly under visual 1, bound to the new measure `Hospital Summary` (blank unless one hospital is in context). Preview: the same block, written through `textContent`, built from the embedded `vw_hospital_summary` and `vw_penalty` tables.

**Gate 12:** `make all` green; T20 green; T14 still green; preview and screenshots regenerated.

### Phase 13 — R cross-check (optional)

If `Rscript` is not on the PATH, log one deviation, skip this phase and go to Phase 14.

- `r/crosscheck.R`, base R only (no packages). Reads `exports/vw_hrrp_scorecard.csv`, `exports/vw_penalty.csv` and `exports/vw_penalty_measure.csv` as text, then converts.
- `hqbi rcheck` (Makefile target `rcheck`) reads `config/settings.yml` and passes the thresholds as arguments: minimum peers, fence multiplier and penalty tolerance. The exit code is R's.
- National percentiles and quartiles are not checked: the exports are scoped to the settings states, so the national peer set is not in them.
- **Check 1, peer statistics.** For each state × measure × program FY, over rows that are reported and not flagged low-volume: peer count, mean, median, lower and upper Tukey fence, z and the outlier flag, compared column to column with the export. Quantiles are `quantile(type = 7)`; the spread is `sd`.
- **Check 2, penalty.** M12 recomputed from `vw_penalty_measure`, compared with `penalty_recomputed_pct` and, within the tolerance, with `penalty_pct`.
- "Equal" means within half a unit of the exported column's last decimal. Compare with a tolerance, never by rounding in R.
- Output: one table on stdout with check, rows compared, rows equal and largest difference. **R writes no file** and no number from it goes into the docs (C4).
- Add `.r` to the text suffixes scanned by T16. Describe the script in `docs/WALKTHROUGH.md` and add the skills-table row.

**Gate 13:** `make rcheck` exits 0; T21 green where `Rscript` exists and skipped where it does not.

### Phase 14 — Finish

- README: the two skills-table rows, a line for `docs/REQUESTS.md` in "Demo in five minutes", and the limitations list brought up to date (system review status, the recomputation, the optional R check).
- `docs/WALKTHROUGH.md` covers Q16, the three changed or new views, T17 to T21.
- `private/DEMO_SCRIPT.md` and `private/QUESTIONS.md` updated for the additions, with deep links built from the keys in A4. Neither file is tracked.
- `make all`, then `RELEASE=1 make test`.

**Gate 14:** everything green with `RELEASE=1`. If H2 is still open, T9 is the only release failure and the README limitation says the review is pending. `git status` clean; nothing under `private/` tracked.

---

## A7. Tests

| # | Test | Level |
|---|---|---|
| T17 | Worksheet round trip, no database: `--apply-worksheet` rejects `owner_review` without a date or a source URL and rejects `Unreviewed` as a decision; keeps override rows that are not in the worksheet; a second run changes nothing; `name_group_hint` never reaches the map. Where a Chrome binary exists: with one system in the data the system select is disabled. | Fail |
| T18 | M12 on the data: the recomputed reduction is within the tolerance of the published one for every in-scope hospital-year (and nationally, at the level 10.1 sets); no Y row has a withheld input; contribution is 0 where the indicator is N and never negative; shares sum to 100 ± 0.1 where the uncapped sum is above 0; `cap_binds_flag` implies `at_cap_flag`; the top condition holds rank 1. Structural: the new columns read no column of `dw.fact_hrrp` (M7). Labelled synthetic edge rows in `tests/` cover a tie at the median, a binding cap and a hospital with no Y. | Fail |
| T19 | `docs/REQUESTS.md` carries its label line; every query file, view and rule code it names exists; it holds no percentage and no decimal number. | Fail |
| T20 | `vw_hospital_summary` has one row per hospital in `vw_hospital`; its counts equal the aggregates of `vw_hrrp_scorecard` for the current program FY; lowest ≤ highest; the view has no penalty column. The summary templates and the `Hospital Summary` measure contain none of these as whole words: worst, bad, failing, best, strong, weak, poor, good. | Fail |
| T21 | `hqbi rcheck` exits 0. Skipped when `Rscript` is absent; under `RELEASE=1` the skip is a warning. | Fail / skip |

T9, T10, T12, T14 and T16 are unchanged and must stay green, except T9 while H2 is open.

---

## A8. HUMAN steps (stop and hand over)

| # | Step | When |
|---|---|---|
| H2a | Download the AHRQ Compendium 2023 hospital linkage file and save it under `data/raw/ahrq/2023/` (the build cannot fetch it, D11). Then `make seedmap`, `make load`, `make transform`. | After the Phase 9 gate; any time before the release gate |
| H2 | `make worksheet`. For every in-scope hospital, fill `decision_system`, `decision_source`, `source_url` and `verified_date` in `private/H2_REVIEW.csv`. Check mergers, sales and closures since 2023. A hospital with no system is `Independent`, and only as `owner_review`. Then `make seedmap-apply`, `make load`, `make transform`, `make export`, `make preview`, `make findings`. | After H2a |

---

## A9. Defaults (decide, don't ask)

| Setting | Default | Where |
|---|---|---|
| Recompute tolerance | 0.01 percentage points | `settings.penalty_recompute_tolerance_pct` |
| Worksheet path | `private/H2_REVIEW.csv` | CLI default |
| T18 national level | Fail, unless the 10.1 profile finds a class that does not reconcile | test + deviation |
| R absent | Skip Phase 13, log a deviation | — |
| Chrome absent | DOM checks skip | tests |
| New findings in the README | No | `-- readme: no` |

---

## A10. Layout additions

```
BUILD_SPEC_ADDENDUM.md
config/settings.yml                         # + penalty_recompute_tolerance_pct
docs/REQUESTS.md
docs/adr/0006-penalty-attribution-as-a-reconciled-derivation.md
exports/vw_hospital_summary.csv
r/crosscheck.R                              # optional (Phase 13)
sql/40_mart/70_vw_penalty.sql               # changed
sql/40_mart/95_vw_hospital_summary.sql
sql/queries/Q16_penalty_contribution.sql
sql/findings/F22_penalty_recompute.sql
sql/findings/F23_penalty_top_condition.sql
src/hqbi/seedmap.py                         # + --worksheet, --apply-worksheet
src/hqbi/cli.py                             # + rcheck, seedmap flags
tests/test_t17_worksheet.py … test_t21_rcheck.py
private/H2_REVIEW.csv                       # gitignored
```

---

## A11. Definition of done

- [ ] Phases 9 to 12 and 14 built, each gate green and committed; Phase 13 built or skipped with a logged reason.
- [ ] `make all` is idempotent and green; CI is green on fixtures.
- [ ] The published factor is still the reported value on every page; the recomputation appears beside it and T18 is green.
- [ ] No view puts a factor and a ratio of different program FYs in one row (T14).
- [ ] No synthetic data outside labelled test edge cases; no dollars beyond the what-if; no organization named in prose.
- [ ] `docs/REQUESTS.md` holds no number; every reference in it resolves (T19).
- [ ] `RELEASE=1 make test` is green, or T9 is the only failure and H2 is recorded as pending in the README.
- [ ] Every difference between the data and this addendum is in `docs/DEVIATIONS.md`.
