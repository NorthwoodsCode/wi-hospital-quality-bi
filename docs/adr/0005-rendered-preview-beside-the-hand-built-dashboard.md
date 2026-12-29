# ADR 0005: A rendered preview of the dashboard, generated from the exports, beside the hand-built one

Date: 2026-12-29
Status: Accepted

## Context

[BUILD_SPEC.md](../../BUILD_SPEC.md) rules out a generated dashboard file (section 1.2): the dashboard is built by
hand in the BI tool from [bi/DASHBOARD_BUILD_SHEET.md](../../bi/DASHBOARD_BUILD_SHEET.md) (H3), and its screenshots
are committed afterwards (H4). The build host cannot run that tool today, and the work is meant to be shown to
people who will not open a BI file. Without a picture, the repository's most visible deliverable was invisible.

Two options were rejected. Faking the tool's screenshots would break the rule that every number in the README comes
from a query and would misstate what exists. Waiting for the tool leaves the README without its first item for an
unknown time.

## Decision

**A rendered preview, clearly labelled.** `hqbi preview` ([preview.py](../../src/hqbi/preview.py)) reads the
committed CSVs in `exports/`, keeps the columns the sheet's visuals use, types them (identifiers stay text; a blank
is null; numbers are numbers or the build fails), and writes one static page, `bi/preview/index.html`, from a
template. The page lays out the three pages of the build sheet in HTML and SVG and computes every card, rank colour,
reference line and footer in the browser from the embedded rows, the same way the DAX measures in
[measures.dax](../../bi/measures.dax) would. It carries the same filters as the sheet's slicers, tooltips with the
sheet's wording, a table view under every chart, a light and a dark palette, and deep links in the URL hash.

**What it is not.** The page says, at the top and in its footer, that it is a rendered preview of the build sheet
generated from the exports, not the dashboard file. The hand-built dashboard stays H3; its own screenshots stay H4.
The screenshots in `bi/screenshots/` are renders of the preview (`hqbi screenshots`, headless Chrome) and are
captioned as such in the README. The spec's "no generated dashboard file" is read as "no generated BI-tool file".

**Kept honest by construction.** Nothing is typed into the page: no number, no date (the load time shown is the one
`vw_data_quality` carries). The output is deterministic, so the committed page changes only when the exports do, and
[test_preview.py](../../tests/test_preview.py) fails when the committed page differs from a fresh render. The
GitHub Pages workflow rebuilds the page from the exports and refuses to publish if it differs from the committed
one. Data values reach the DOM through `textContent`, never markup, so a CSV cell cannot inject anything.

**Chart rules.** The diverging scale is blue below 1.0, neutral grey at 1.0 and orange above, with a fixed span from
the data so a hospital keeps its colour under every filter; sequential shading is one blue ramp; categorical hues
follow a validated order; every colour cue has a label, a reference line or a table beside it; marks are thin, grids
hairline, and hover and keyboard focus show the same tooltip.

## Consequences

- The README has a real picture of the design and a live link, and both are what the repository actually contains.
- The preview is a reading of the sheet, not a BI model: there are no relationships, no DAX, no refresh, and it
  embeds the exports (about three quarters of a megabyte), so it is not the place to add analytics. Analytics stay
  in SQL; the page only filters, lays out and formats, as the sheet says the BI tool should.
- Python gained a renderer. It still cleans and transforms nothing (ADR 0001); it moves rows from CSV to JSON and
  substitutes them into a template.
- When the owner completes H3 and H4, the tool's screenshots replace or join the preview renders, and the preview
  stays as the no-tool way to read the sheet.

## Amendment (2026-12-29): the preview as the report a viewer opens

The page is what people open, so it now reads as a report rather than as a developer's rendering of a sheet:

- **Two views, one page.** The sheet's names and wording are now the Technical view, and the decision above
  ("tooltips with the sheet's wording") describes that view; Business is a plain-language reading of the same
  visuals. It opens in a Business view (plain labels; identifiers, source files and method
  references out of the way) with a Technical view beside it (CMS measure ids, source files, method references,
  calculation details and layer names inline), switched at the top or by `view=technical` in the URL hash. One
  display dictionary in the template maps each label, condition code, coverage reason, mapping source and layer
  name to its plain reading and falls back to the source's own label for an unknown code. Database names, export
  keys, codes in links and the visual 18 sentence templates (T20) never change.
- **Title and disclosure.** The title names the subject, not the repository. The sentence "a rendered preview of
  the build sheet, not the dashboard file" stays at the top as the subtitle, the full disclosure (what the page
  is, how to read the measures, where the data comes from, the two views) sits under "About this report", and the
  footer keeps the sources and the non-affiliation line. `tests/test_preview.py` still requires the phrases.
- **Beyond the sheet.** The page adds what the sheet has no visual for (findings sentences, the meaning of 1.0,
  Reset filters, four reconciliation states, the thresholds line); the sheet's §6a lists them so the hand-built
  dashboard is not held to them. H3 and H4 stay the owner's steps, deferred.

Still true: nothing is typed, the same data, filters and numbers appear in both views, the exports test and the
Pages diff hold. Recorded as D74 (the extras and the exported settings row) and D75 (the views, title and
disclosure). What a viewer sees in each view is checked in a headless Chrome by `tests/test_preview_dom.py`.
