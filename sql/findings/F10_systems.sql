-- title: Health systems: discharge-weighted and simple mean ratios
-- note: Descriptive, not a CMS measure (M9). The weighted mean uses only hospitals whose discharge count is published. Hospitals the AHRQ 2023 linkage file does not place in a system sit under 'Unreviewed' until the H2 review records them (DEVIATIONS D28).
SELECT health_system, system_mapping_source, condition_code AS measure, CAST(program_fy AS VARCHAR(4)) AS program_fy,
       hospitals_with_rows, hospitals_reporting, hospitals_in_weighted_mean, weighted_ratio, simple_mean_ratio, count_above_1
FROM mart.vw_system_scorecard
ORDER BY health_system, condition_code;
