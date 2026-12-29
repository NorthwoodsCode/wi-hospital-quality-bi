# Requests, and how each became a question the data can answer

Illustrative requests, written for this repository. They are not from any organization.

A request arrives as a sentence from a role. Before any query is written, it is turned into a definition the
requester agrees to: which hospitals, compared with whom, over which period, as a rate or a ratio. The entries
below show that step for five requests, each with the same six parts: **Request as asked · Questions back ·
Agreed definition · Answered by · Caveats · What this data cannot answer.** The fifth entry is the example of
declining part of a request.

No number from the data appears in this file (C4). Each entry points at the query, the view and the dashboard
visual that hold the numbers; `make query Q=Q15` runs a query on its own, and the queries' headers in
[`sql/queries/`](../sql/queries/) state their grain and caveats. Rule codes (M, D, ADR, T) are the headings of
[METHODOLOGY.md](METHODOLOGY.md), the rows of [DEVIATIONS.md](DEVIATIONS.md), the files in [`adr/`](adr/) and the
test table in [WALKTHROUGH.md](WALKTHROUGH.md). Visual numbers are the rows of
[`bi/DASHBOARD_BUILD_SHEET.md`](../bi/DASHBOARD_BUILD_SHEET.md); the rendered preview shows the same visuals.
"The current program FY" is `mart.scope_settings.current_hrrp_fy`, the maximum program year in the ratio file,
never a typed year.

---


The six parts, as the path every request takes:

```mermaid
flowchart LR
    ask["Request as asked<br/>a sentence from a role"] --> qb["Questions back<br/>which hospitals, compared with whom,<br/>over which period, a rate or a ratio"]
    qb --> def["Agreed definition<br/>the requester agrees to it<br/>before any query is written"]
    def --> by["Answered by<br/>a query, a view,<br/>a dashboard visual"]
    by --> cav["Caveats<br/>the method rules that apply"]
    cav --> no["What this data cannot answer<br/>said plainly, with the reason"]
    def -. "part of the ask has no data behind it" .-> dec["Declined in part<br/>with what can be answered instead"]
```

## RQ1 "Are our heart failure readmissions getting worse?" (quality director)

**Request as asked.** "Are our heart failure readmissions getting worse?"

**Questions back.**

1. Which hospitals: one hospital, every hospital in the system, or the state?
2. Compared with what: the hospital's own prior program year, the state median, or the national median?
3. "Readmissions" as the excess readmission ratio (risk-adjusted, observed against expected) or as a raw
   readmission rate? The HRRP file carries the ratio and the predicted and expected rates, not a count of patients.
4. Which years: the two program years loaded, and does the pair cross the FY method change?

**Agreed definition.** For each hospital in the selection, the heart-failure excess readmission ratio in the
current program FY beside the same hospital's ratio in the prior program FY. The change is their difference,
computed only when both years report; a ratio that appears or disappears is a change in reporting, not in
readmissions, and the row says so (`change_status`). The state and national medians of both years are the
backdrop. Rose or fell is a direction, not a judgement.

**Answered by.** Q15; `mart.vw_hrrp_trend`; page 3 visuals 9 and 10 (the year-over-year chart and table; the
preview's trend filter picks the condition).

**Caveats.** M5: a pair of years that straddles the method change is flagged (`method_break_flag`) and the chart
draws the marker from the flag, never from a typed year. M2: a ratio that rests on few discharges moves a lot
between years (`low_volume_flag`). Each program FY's ratio is computed over a multi-year performance period, so
consecutive program years overlap in the stays they count.

**What this data cannot answer.** Causes: the files carry no case mix, staffing, discharge process or follow-up
care. Anything more recent than the published performance period. Whether a change between two years is beyond
chance: the HRRP file publishes no interval for the ratio.

---

## RQ2 "Which of our hospitals lose Medicare payment next year, and why?" (finance analyst)

**Request as asked.** "Which of our hospitals lose Medicare payment next year, and why?"

**Questions back.**

1. Which year is "next year": the newest payment adjustment file loaded, labelled by its program FY?
2. Which hospitals: every in-scope hospital in the file, or one system's?
3. "Why" as which condition drives the reduction, read from the per-condition inputs CMS publishes, or why the
   program is designed as it is? The first is answerable here; the second is a policy question.
4. Is an amount needed? The files carry no payments, so the answer is a percentage of a base the requester holds.

**Agreed definition.** Every in-scope hospital in the payment adjustment file for the newest program FY loaded:
its payment adjustment factor as published, the reduction as (one minus the factor) times one hundred, whether
the reduction sits at the program's maximum (`at_cap_flag`), and its state rank and national percentile among
hospitals in the file. For "why": per condition, the contribution recomputed from the published inputs (M12),
its share of the uncapped sum and its rank, with the recomputed reduction reconciled against the published one
within the tolerance in `config/settings.yml` (`penalty_recompute_tolerance_pct`).

**Answered by.** Q11, Q16; `mart.vw_penalty`, `mart.vw_penalty_measure`; page 2 visuals 8 to 11, 16 and 17
(the reduction card, the two-year table, the what-if card, the condition table, the contribution bars and the
recomputed card).

**Caveats.** M6: the published factor is the fact and the reduction is a percentage of base operating DRG
payments. M7: a factor and a ratio of different program years are never put in one row. M12: the recomputation
is a check beside the factor, not a replacement; a hospital-year with a withheld input is not recomputable and
says so rather than showing a partial sum (D69); when the cap binds, the per-condition bars are shown uncapped
and the card says so (D68).

**What this data cannot answer.** A dollar amount: the files carry no payments, so the what-if card only
multiplies an amount the user types. Whether a factor will be revised or appealed. Next year's factor before CMS
publishes the file.

---

## RQ3 "How do we compare with the other systems in the state?" (system executive)

**Request as asked.** "How do we compare with the other systems in the state?"

**Questions back.**

1. Compared on which measure: one condition, or each of the six?
2. As a discharge-weighted mean of hospital ratios, or a simple mean? They answer different questions: the
   weighted mean leans toward the large hospitals, the simple mean treats each hospital as one.
3. Which hospitals count as "ours": the AHRQ compendium's linkage, the owner's review, or a list the requester
   supplies? Mergers since the compendium year change the answer.
4. Which program FY?

**Agreed definition.** Per health system, for one condition and the current program FY: the discharge-weighted
mean of the member hospitals' ratios beside the simple mean, the number of hospitals reporting, the number in the
weighted mean (those whose discharge count is published) and the count above one. A hospital's system is the
value in the seed map, and the row shows the mapping source beside it (`system_mapping_source`).

**Answered by.** Q05; `mart.vw_system_scorecard`; the health-system slicer on pages 1 and 2; page 3 visual 11
(how each hospital got its system).

**Caveats.** M9: system figures are descriptive, not a CMS measure, and the program penalises hospitals, not
systems. M3: ranks compare same-state hospitals, not CMS peer groups. The mapping source of each hospital: an
`ahrq_2023` row comes from the compendium's linkage file, an `owner_review` row from the H2 review, and a
hospital the file does not place sits under `Unreviewed` in its own row until the review records it (D28).

**What this data cannot answer.** CMS peer-group standing: the dual-proportion peer group of a hospital is in the
payment file as a group number only, without the other members. Anything for a hospital whose system is still
`Unreviewed`. Mergers, sales and closures after the compendium year, until the H2 review records them.

---

## RQ4 "Why is this hospital missing from the readmissions report?" (hospital administrator)

**Request as asked.** "Why is this hospital missing from the readmissions report?"

**Questions back.**

1. Missing from which view: the HRRP scorecard, the payment table, the survey, the spending index, or all of
   them?
2. Missing entirely, or present with every value withheld? The two look alike on a chart and mean different
   things.
3. Which program FY?
4. Is it a critical access hospital?

**Agreed definition.** For the hospital, per dataset: whether it is present in the file at all and, where it is
not reported, the reason (`critical_access_exempt`, `not_in_file`, `present_all_suppressed`) read from the
hospital's own coverage rows, with the footnote CMS attached to each withheld value in its own words; and, for
the state, how many hospitals of each type are absent for each reason, so the administrator can see whether the
hospital's case is the usual one.

**Answered by.** `mart.vw_coverage` (one row per hospital and dataset, with the reason: the hospital's own
answer); Q07 (the count by hospital type and reason for the HRRP file) and Q10 (what is withheld, under which
footnote); page 2 visual 18 (the hospital's sentence names the reason when nothing is reported) and page 2
visual 5 (the footnotes on its rows); page 3 visual 4 (the counts by hospital type and reason, one dataset at a
time).

**Caveats.** M8: critical access hospitals are paid outside the inpatient prospective payment system and are
outside HRRP, so their absence is expected and is not a data gap. ADR 0003: a withheld value is `NULL` plus a
reason, never a zero. D30: a hospital in the HRRP file but absent from the general-information file is a reject
row, not a placeholder hospital.

**What this data cannot answer.** The performance of a hospital outside the program. Why CMS withheld a value,
beyond the footnote text it published. Whether the hospital will appear in a later file.

---

## RQ5 "Do patients rate us lower where readmissions are higher?" (patient-experience lead)

**Request as asked.** "Do patients rate us lower where readmissions are higher?"

**Questions back.**

1. "Rate" as the HCAHPS summary star, a single domain star, or an answer percentage?
2. "Where" across hospitals in the state, or over time within one hospital?
3. Is the ask for an association, or for a cause? Neither is in these files; a side-by-side reading is.
4. Which periods? The survey year, the HRRP performance period and the spending calendar year all differ.

**Agreed definition.** Per in-scope hospital, one row: the summary star and the spending score with their own
periods, beside the count of HRRP measures reported and the count above one for the current program FY. The
columns sit side by side; no coefficient is computed from them and no column is sorted by another and presented
as a relation. The association part of the request is declined, as the last part says.

**Answered by.** Q14 (the joined row, one per hospital) and Q13 (the star pivot); `mart.vw_hcahps`,
`mart.vw_mspb`, `mart.vw_hrrp_scorecard`; on the dashboard the pieces sit on one page and are not joined: page
2 visuals 13 to 15 (the star card and matrix, the spending card and table, and the note that keeps them apart)
beside page 2 visuals 2 and 18 (the ratios and their counts).

**Caveats.** M11: experience and spending are read beside the ratios and never combined with them. Different
periods, populations and denominators: survey respondents against Medicare fee-for-service stays. Stars are
CMS's own summary and are published only for hospitals with enough completed surveys; a blank star is withheld,
not low.

**What this data cannot answer.** A link between the two: different periods and populations, shown side by side
only. A correlation across hospitals would mix survey years with performance periods and would say nothing about
any one hospital, so that part of the request is declined in this form and answered as the side-by-side row.
