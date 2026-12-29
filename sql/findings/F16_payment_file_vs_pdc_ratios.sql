-- title: The payment file's excess readmission ratios against the PDC ratio file, same program FY
-- template: {scope_label}, {both_reported} hospital x condition rows carry an excess readmission ratio in both the program FY {program_fy} payment adjustment file and the FY {program_fy} PDC file; {equal_rows} are identical to four decimals and {differ_rows} differ. {supplemental_only} rows have a ratio only in the payment file, which reports it from the first eligible discharge while the PDC file withholds it below 25 discharges; {pdc_only} have one only in the PDC file. {hospitals_pdc_only} hospitals with FY {program_fy} rows in the PDC file are absent from the payment file{top_absent_state_phrase}.
-- note: Only the program FY the two files share is compared (M7); the newer payment file has no ratio file to compare with. The payment file's ERR is CMS's input to the factor and the PDC file's ERR is the published hospital-level ratio; agreement is a consistency check, not a finding about hospitals. State first, then all states.
WITH shared AS (
    SELECT DISTINCT p.program_fy
    FROM dw.fact_hrrp_penalty AS p
    WHERE EXISTS (SELECT 1 FROM dw.fact_hrrp AS f WHERE f.program_fy = p.program_fy)
),
pairs AS (
    SELECT h.state, pm.program_fy, pm.err AS supp_err, f.excess_readmission_ratio AS pdc_err
    FROM dw.fact_hrrp_penalty_measure AS pm
    JOIN shared AS s ON s.program_fy = pm.program_fy
    JOIN dw.dim_hospital AS h ON h.hospital_key = pm.hospital_key
    LEFT JOIN dw.fact_hrrp AS f ON f.hospital_key = pm.hospital_key AND f.measure_key = pm.measure_key AND f.program_fy = pm.program_fy
),
pdc_only_rows AS (                      -- PDC rows whose hospital x measure x FY is not in the payment file at all
    SELECT h.state, f.program_fy, f.hospital_key
    FROM dw.fact_hrrp AS f
    JOIN shared AS s ON s.program_fy = f.program_fy
    JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key
    WHERE f.excess_readmission_ratio IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM dw.fact_hrrp_penalty_measure AS pm WHERE pm.hospital_key = f.hospital_key AND pm.measure_key = f.measure_key AND pm.program_fy = f.program_fy)
),
absent_hosp AS (                        -- hospitals with PDC rows for the shared FY but no row in the payment file
    SELECT h.state, f.program_fy, f.hospital_key
    FROM (SELECT DISTINCT hospital_key, program_fy FROM dw.fact_hrrp) AS f
    JOIN shared AS s ON s.program_fy = f.program_fy
    JOIN dw.dim_hospital AS h ON h.hospital_key = f.hospital_key
    WHERE NOT EXISTS (SELECT 1 FROM dw.fact_hrrp_penalty AS p WHERE p.hospital_key = f.hospital_key AND p.program_fy = f.program_fy)
),
scopes AS (
    SELECT 1 AS scope_order, CONCAT('In ', (SELECT TOP 1 state FROM mart.scope_states ORDER BY state)) AS scope_label, 1 AS in_scope_only
    UNION ALL
    SELECT 2, 'Nationally', 0
),
agg AS (
    SELECT sc.scope_order, sc.scope_label, p.program_fy,
           SUM(CASE WHEN p.supp_err IS NOT NULL AND p.pdc_err IS NOT NULL THEN 1 ELSE 0 END)               AS both_reported,
           SUM(CASE WHEN p.supp_err IS NOT NULL AND p.pdc_err IS NOT NULL AND p.supp_err = p.pdc_err THEN 1 ELSE 0 END)  AS equal_rows,
           SUM(CASE WHEN p.supp_err IS NOT NULL AND p.pdc_err IS NOT NULL AND p.supp_err <> p.pdc_err THEN 1 ELSE 0 END) AS differ_rows,
           SUM(CASE WHEN p.supp_err IS NOT NULL AND p.pdc_err IS NULL THEN 1 ELSE 0 END)                   AS supplemental_only,
           SUM(CASE WHEN p.supp_err IS NULL AND p.pdc_err IS NOT NULL THEN 1 ELSE 0 END)                   AS pdc_only_in_pairs
    FROM scopes AS sc
    JOIN pairs AS p ON sc.in_scope_only = 0 OR p.state IN (SELECT state FROM mart.scope_states)
    GROUP BY sc.scope_order, sc.scope_label, p.program_fy
),
absent AS (
    SELECT sc.scope_order, a.program_fy, COUNT(*) AS hospitals_pdc_only
    FROM scopes AS sc
    JOIN absent_hosp AS a ON sc.in_scope_only = 0 OR a.state IN (SELECT state FROM mart.scope_states)
    GROUP BY sc.scope_order, a.program_fy
),
absent_top AS (
    SELECT program_fy, state, COUNT(*) AS n, ROW_NUMBER() OVER (PARTITION BY program_fy ORDER BY COUNT(*) DESC, state) AS rn
    FROM absent_hosp
    GROUP BY program_fy, state
),
pdc_only_cnt AS (
    SELECT sc.scope_order, r.program_fy, COUNT(*) AS pdc_only_rows
    FROM scopes AS sc
    JOIN pdc_only_rows AS r ON sc.in_scope_only = 0 OR r.state IN (SELECT state FROM mart.scope_states)
    GROUP BY sc.scope_order, r.program_fy
)
SELECT
    a.scope_label,
    CAST(a.program_fy AS VARCHAR(4))                         AS program_fy,
    a.both_reported, a.equal_rows, a.differ_rows, a.supplemental_only,
    a.pdc_only_in_pairs + ISNULL(po.pdc_only_rows, 0)         AS pdc_only,
    ISNULL(ab.hospitals_pdc_only, 0)                          AS hospitals_pdc_only,
    CASE WHEN a.scope_order = 2 AND t.state IS NOT NULL THEN CONCAT(' (', t.n, ' of them in ', t.state, ')') ELSE '' END AS top_absent_state_phrase
FROM agg AS a
LEFT JOIN absent       AS ab ON ab.scope_order = a.scope_order AND ab.program_fy = a.program_fy
LEFT JOIN pdc_only_cnt AS po ON po.scope_order = a.scope_order AND po.program_fy = a.program_fy
LEFT JOIN absent_top   AS t  ON t.program_fy = a.program_fy AND t.rn = 1
ORDER BY a.scope_order, a.program_fy DESC;
