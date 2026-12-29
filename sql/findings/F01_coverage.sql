-- title: Coverage: which in-scope hospitals the HRRP file carries
-- template: {hospitals_in_scope} hospitals are in scope in {state}. {hospitals_with_hrrp_rows} appear in the HRRP file for program FY {program_fy} (performance period {period_label}) and {hospitals_reporting_any} of them report at least one excess readmission ratio. {critical_access_hospitals} of the absent hospitals are critical access hospitals, which are outside HRRP by design (M8); {other_absent} other hospitals are absent from the file. The HRRP file also carries {in_file_not_in_hospital_list} CCN(s) that the general-information file does not have.
-- readme: no
-- note: Source: CMS Hospital General Information and Hospital Readmissions Reduction Program files (see Data sources). Current program FY (the coverage dataset `hrrp`; the archive year is `hrrp_fy<nnnn>`, D58). Critical access exemption: M8.
SELECT
    (SELECT TOP 1 state FROM mart.scope_states ORDER BY state)                                          AS state,
    CAST((SELECT current_hrrp_fy FROM mart.scope_settings) AS VARCHAR(4))                                AS program_fy,
    (SELECT TOP 1 period_label FROM mart.vw_hrrp_scorecard WHERE program_fy = (SELECT current_hrrp_fy FROM mart.scope_settings)) AS period_label,
    (SELECT COUNT(*) FROM mart.vw_hospital)                                                              AS hospitals_in_scope,
    (SELECT COUNT(*) FROM mart.vw_coverage WHERE dataset = 'hrrp' AND present_flag = 1 AND reason <> 'not_in_hospital_file') AS hospitals_with_hrrp_rows,
    (SELECT COUNT(*) FROM mart.vw_coverage WHERE dataset = 'hrrp' AND reason = 'reported')               AS hospitals_reporting_any,
    (SELECT COUNT(*) FROM mart.vw_coverage WHERE dataset = 'hrrp' AND reason = 'critical_access_exempt') AS critical_access_hospitals,
    (SELECT COUNT(*) FROM mart.vw_coverage WHERE dataset = 'hrrp' AND reason = 'not_in_file')            AS other_absent,
    (SELECT COUNT(*) FROM mart.vw_coverage WHERE dataset = 'hrrp' AND reason = 'not_in_hospital_file')   AS in_file_not_in_hospital_list;
