# ADR 0006: Penalty attribution by condition as a reconciled derivation

Date: 2026-12-29
Status: Accepted (supersedes in part ADR 0004, which said the factor is never recomputed)

## Context

[ADR 0004](0004-penalty-percent-not-dollars.md) made the payment adjustment factor a stored, published fact: the
penalty is `(1 − factor) × 100`, a percentage, never a dollar figure, and the per-condition inputs that CMS
publishes beside the factor (eligible discharges, the payment file's own ERR, the peer-group median ERR, the
Y/N indicator, the DRG payment ratio) were reproduced but not used. That left the most natural question of the
penalty block, *which condition accounts for this hospital's reduction*, unanswered, although the payment file
carries everything needed to answer it.

[BUILD_SPEC_ADDENDUM.md](../../BUILD_SPEC_ADDENDUM.md) (A5, Phase 10) states the rule as M12: for one hospital and
one program FY, a condition's contribution is `neutrality_modifier × drg_payment_ratio × max(ERR − median, 0) × 100`
where CMS's indicator is Y, the six contributions sum to the uncapped reduction, and the reduction is the smaller of
that sum and the 3-point cap. Profiled on every row of both loaded payment files before the test level was fixed
(`docs/DATA_PROFILE.md`, "Penalty recomputed from its per-condition inputs"), the rule reproduces the published
reduction within one unit of the factor's fourth decimal on every hospital-year whose inputs are all present; the
only rows it cannot reproduce are a handful of indicator rows with a withheld DRG payment ratio (D69).

## Decision

1. **Derive, reconcile, never replace.** The formula is written once, in `mart.penalty_contribution` (per
   condition) and `mart.penalty_recompute` (per hospital-year), both national helpers in
   [sql/40_mart/70_vw_penalty.sql](../../sql/40_mart/70_vw_penalty.sql). `vw_penalty_measure` shows each
   condition's contribution, its share of the uncapped sum and its rank; `vw_penalty` shows the uncapped sum, the
   capped recomputation, the residual against the published `penalty_pct`, whether it matches within
   `settings.penalty_recompute_tolerance_pct`, whether the cap binds, and the top condition. `penalty_pct` and
   the factor stay exactly what CMS published; nothing downstream reads the recomputed value as the penalty.
2. **Unrounded in, rounded out.** The contributions are summed at full precision and cast only in the exported
   columns, so the sum of the displayed contributions can differ from the displayed sum by rounding, never by
   method.
3. **Honest NULLs.** A Y row above the median with a withheld input leaves its contribution and every recomputed
   column of that hospital-year `NULL`, every condition's share and rank included. A partial sum that happens to
   land within the tolerance is not a match, and a partial ranking never names a top condition. A Y row at or
   below the median contributes 0 whatever its ratio: no ratio can change a 0.
4. **The cap is a program constant,** written as 0.97 in the warehouse (`at_cap_flag`) and as 3 in the mart, each
   once and with a comment, and T18 asserts they agree. It is not a setting, because it is not the repository's
   to change.
5. **One hospital at a time.** A contribution is a share of that hospital's own payment base. The views, the DAX
   measures (guarded on one hospital and one program FY), the preview and finding F23 never add or average
   contributions across hospitals; F23 counts hospitals and takes a median.
6. **Tested at three levels.** T18 checks the loaded data in scope (fail), nationally (fail for the residual,
   warn for the withheld-input class, listed), the agreement of the two exported views with the helpers and with
   each other, Q16 standalone, and labelled synthetic edge rows in a rolled-back transaction: a median tie, a
   binding cap, a hospital with no Y indicator, a withheld input and an out-of-tolerance residual.

## Consequences

- The dashboard's penalty block gains the attribution (page 2 visuals 16 and 17) without changing what the
  penalty card reports: visual 8 stays the published value, visual 17 is labelled a recomputation and says
  whether it matches.
- A future payment file whose factor stops reconciling fails T18 loudly, by hospital-year, instead of the
  repository silently showing an attribution that no longer adds up. The tolerance is the one knob, in
  `config/settings.yml`, and the test reads it from the same place the view does.
- The methodology (M12) and the data profile carry the reconciliation; the README's findings blocks are
  unchanged (F22 and F23 are `readme: no`), so the README still has exactly three data sentences.
- ADR 0004's "never recomputed" is narrowed to "never replaced": its percentage-not-dollars decision, the M7
  same-year join and the published-factor-as-fact rule all stand.

## Backed by

- [BUILD_SPEC_ADDENDUM.md](../../BUILD_SPEC_ADDENDUM.md) A5 (M12), Phase 10, A9
- [sql/40_mart/70_vw_penalty.sql](../../sql/40_mart/70_vw_penalty.sql), [sql/40_mart/00_scope.sql](../../sql/40_mart/00_scope.sql)
- [sql/queries/Q16_penalty_contribution.sql](../../sql/queries/Q16_penalty_contribution.sql), [sql/findings/F22_penalty_recompute.sql](../../sql/findings/F22_penalty_recompute.sql), [sql/findings/F23_penalty_top_condition.sql](../../sql/findings/F23_penalty_top_condition.sql)
- [tests/test_t18_penalty_recompute.py](../../tests/test_t18_penalty_recompute.py)
- [docs/METHODOLOGY.md](../METHODOLOGY.md) ("Contribution by condition (M12)", the amended last sentence of M6)
- [docs/DATA_PROFILE.md](../DATA_PROFILE.md) ("Penalty recomputed from its per-condition inputs")
- [docs/DEVIATIONS.md](../DEVIATIONS.md) D68, D69
- [bi/measures.dax](../../bi/measures.dax), [bi/DASHBOARD_BUILD_SHEET.md](../../bi/DASHBOARD_BUILD_SHEET.md) (page 2 visuals 11, 16, 17)
