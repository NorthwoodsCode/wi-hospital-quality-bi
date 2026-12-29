-- title: The payment reduction recomputed from its per-condition inputs (M12)
-- template: Program FY {program_fy}: {scope_matched} of {scope_hospitals} {state} hospital-years in the payment adjustment file recompute within {tolerance_pct} percentage points of the published reduction ({scope_not_recomputable} with a per-condition input withheld on an indicator row; largest in-scope residual {largest_scope_residual_pct} points; the 3% cap binds for {scope_cap_binds}); nationally {national_matched} of {national_hospitals} hospital-years recompute within the tolerance ({national_not_recomputable} with an input withheld), with a largest residual of {largest_national_residual_pct} points.
-- readme: no
-- note: M12 recomputes the reduction as neutrality modifier x DRG payment ratio x max(ERR - CMS peer-group median ERR, 0) x 100, summed over the conditions CMS marks Y and capped at 3; the published factor stays the reported value and this is a check beside it (M6). The tolerance is settings.penalty_recompute_tolerance_pct, one unit of the factor's fourth published decimal; the residual is the recomputed minus the published percentage, in points, largest absolute value shown. A hospital-year is not recomputable when an indicator row above the median has a withheld input (D69). The two program years are listed, not trended (M5).
SELECT
    (SELECT TOP 1 state FROM mart.scope_states ORDER BY state)                                              AS state,
    CAST(r.program_fy AS VARCHAR(4))                                                                        AS program_fy,
    SUM(CASE WHEN s.state IS NOT NULL THEN 1 ELSE 0 END)                                                    AS scope_hospitals,
    SUM(CASE WHEN s.state IS NOT NULL AND r.recompute_matches = 1 THEN 1 ELSE 0 END)                        AS scope_matched,
    SUM(CASE WHEN s.state IS NOT NULL AND r.recompute_matches IS NULL THEN 1 ELSE 0 END)                    AS scope_not_recomputable,
    CAST(MAX(CASE WHEN s.state IS NOT NULL THEN ABS(r.recompute_residual_pct) END) AS DECIMAL(8,4))         AS largest_scope_residual_pct,
    SUM(CASE WHEN s.state IS NOT NULL AND r.cap_binds_flag = 1 THEN 1 ELSE 0 END)                           AS scope_cap_binds,
    COUNT(*)                                                                                                AS national_hospitals,
    SUM(CASE WHEN r.recompute_matches = 1 THEN 1 ELSE 0 END)                                                AS national_matched,
    SUM(CASE WHEN r.recompute_matches IS NULL THEN 1 ELSE 0 END)                                            AS national_not_recomputable,
    CAST(MAX(ABS(r.recompute_residual_pct)) AS DECIMAL(8,4))                                                AS largest_national_residual_pct,
    FORMAT(MAX(r.tolerance_pct), '0.####')                                                                  AS tolerance_pct   -- the setting at its own scale (no rounding of a tighter value)
FROM mart.penalty_recompute AS r
JOIN dw.dim_hospital        AS h ON h.hospital_key = r.hospital_key
LEFT JOIN mart.scope_states AS s ON s.state = h.state
GROUP BY r.program_fy
ORDER BY r.program_fy DESC;
