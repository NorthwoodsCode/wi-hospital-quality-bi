-- dw: star schema (BUILD_SPEC §7). Full rebuild on every run: facts dropped first, then dimensions.
-- No date dimension: measures are reported over multi-year windows (ADR 0002). No SCD, no incremental load.
DROP TABLE IF EXISTS dw.reject_fact_hrrp;
DROP TABLE IF EXISTS dw.fact_hrrp;
DROP TABLE IF EXISTS dw.reject_fact_hrrp_penalty;
DROP TABLE IF EXISTS dw.fact_hrrp_penalty_measure;
DROP TABLE IF EXISTS dw.fact_hrrp_penalty;
DROP TABLE IF EXISTS dw.reject_fact_unplanned_visit;
DROP TABLE IF EXISTS dw.fact_unplanned_visit;
DROP TABLE IF EXISTS dw.reject_fact_hcahps;
DROP TABLE IF EXISTS dw.fact_hcahps;
DROP TABLE IF EXISTS dw.reject_fact_mspb;
DROP TABLE IF EXISTS dw.fact_mspb;
DROP TABLE IF EXISTS dw.dim_hospital;
DROP TABLE IF EXISTS dw.dim_health_system;
DROP TABLE IF EXISTS dw.dim_measure;
DROP TABLE IF EXISTS dw.dim_period;
DROP TABLE IF EXISTS dw.dim_footnote;

CREATE TABLE dw.dim_health_system (
    health_system_key  INT IDENTITY(1,1) CONSTRAINT pk_dim_health_system PRIMARY KEY,
    health_system_name NVARCHAR(150) NOT NULL CONSTRAINT uq_dim_health_system_name UNIQUE,
    mapping_source     NVARCHAR(40)  NOT NULL,
    verified_date      DATE          NULL
);

CREATE TABLE dw.dim_hospital (
    hospital_key           INT IDENTITY(1,1) CONSTRAINT pk_dim_hospital PRIMARY KEY,
    facility_id            CHAR(6)       NOT NULL CONSTRAINT uq_dim_hospital_facility_id UNIQUE,
    facility_name          NVARCHAR(150) NOT NULL,
    city                   NVARCHAR(60)  NULL,
    state                  CHAR(2)       NOT NULL,
    zip_code               CHAR(5)       NULL,
    county                 NVARCHAR(60)  NULL,
    hospital_type          NVARCHAR(60)  NOT NULL,
    ownership              NVARCHAR(80)  NULL,
    has_emergency_services BIT           NULL,
    overall_rating         TINYINT       NULL,
    is_critical_access     BIT           NOT NULL,
    health_system_key      INT           NOT NULL
        CONSTRAINT fk_dim_hospital_system REFERENCES dw.dim_health_system (health_system_key),
    system_mapping_source  NVARCHAR(40)  NOT NULL     -- how this hospital got its system: ahrq_2023 | owner_review | none ...
);

CREATE TABLE dw.dim_measure (
    measure_key        INT IDENTITY(1,1) CONSTRAINT pk_dim_measure PRIMARY KEY,
    measure_id         NVARCHAR(40)  NOT NULL CONSTRAINT uq_dim_measure_id UNIQUE,
    measure_name       NVARCHAR(250) NOT NULL,   -- as published; HCAHPS: the 'HCAHPS Question' text
    measure_short_name NVARCHAR(150) NOT NULL,   -- HCAHPS: the 'HCAHPS Answer Description'; other families: the measure name
    measure_family     NVARCHAR(20)  NOT NULL,   -- HRRP | UNPLANNED | HCAHPS | MSPB
    condition_code     NVARCHAR(20)  NULL,       -- HRRP: AMI | HF | PN | COPD | CABG | HIPKNEE; unplanned adds HWR | COLONOSCOPY | CHEMO_ADM | CHEMO_ED | OUTPATIENT_SURGERY (D38);
                                                 -- HCAHPS: the question group, the id without its answer suffix (D60); MSPB: MSPB
    measure_type       NVARCHAR(10)  NULL,       -- HCAHPS: star | linear | percent; NULL for the other families
    unit               NVARCHAR(30)  NOT NULL,   -- ratio | rate_pct | days_per_100 | per_1000 | stars | linear_mean | index
    better_direction   VARCHAR(6)    NOT NULL    -- lower | higher | none (an HCAHPS middle answer such as "Usually" has no favourable direction)
);

CREATE TABLE dw.dim_period (
    period_key   INT IDENTITY(1,1) CONSTRAINT pk_dim_period PRIMARY KEY,
    start_date   DATE     NOT NULL,
    end_date     DATE     NOT NULL,
    period_label CHAR(24) NOT NULL,            -- 'YYYY-MM-DD to YYYY-MM-DD'
    CONSTRAINT uq_dim_period UNIQUE (start_date, end_date)
);

CREATE TABLE dw.fact_hrrp (
    hospital_key             INT NOT NULL CONSTRAINT fk_fact_hrrp_hospital REFERENCES dw.dim_hospital (hospital_key),
    measure_key              INT NOT NULL CONSTRAINT fk_fact_hrrp_measure  REFERENCES dw.dim_measure (measure_key),
    period_key               INT NOT NULL CONSTRAINT fk_fact_hrrp_period   REFERENCES dw.dim_period (period_key),
    program_fy               SMALLINT NOT NULL,
    discharges               INT NULL,
    readmissions             INT NULL,
    excess_readmission_ratio DECIMAL(6,4) NULL,
    predicted_rate           DECIMAL(7,4) NULL,
    expected_rate            DECIMAL(7,4) NULL,
    footnote_codes           NVARCHAR(40) NULL,
    not_reported_reason      NVARCHAR(40) NULL,   -- NULL when the ratio is present
    discharges_reason        NVARCHAR(40) NULL,   -- why discharges is NULL (not_available)
    readmissions_reason      NVARCHAR(40) NULL,   -- why readmissions is NULL (too_few_to_report | not_available)
    low_volume_flag          BIT NULL,
    excess_flag              BIT NULL,
    CONSTRAINT pk_fact_hrrp PRIMARY KEY (hospital_key, measure_key, program_fy)
);

-- Facts whose hospital is missing from dim_hospital (BUILD_SPEC §7: no placeholder hospitals). stg = dw + these.
CREATE TABLE dw.reject_fact_hrrp (
    program_fy    SMALLINT     NOT NULL,         -- one raw file per program FY, each with its own _row_num range (D58)
    _row_num      INT          NOT NULL,
    facility_id   CHAR(6)      NOT NULL,
    measure_id    NVARCHAR(40) NOT NULL,
    reject_reason NVARCHAR(100) NOT NULL,
    CONSTRAINT pk_reject_fact_hrrp PRIMARY KEY (program_fy, _row_num)
);

CREATE TABLE dw.dim_footnote (
    footnote_key  INT IDENTITY(1,1) CONSTRAINT pk_dim_footnote PRIMARY KEY,
    footnote_code NVARCHAR(5)   NOT NULL CONSTRAINT uq_dim_footnote_code UNIQUE,
    footnote_text NVARCHAR(400) NOT NULL
);

-- Hospital x unplanned-visit measure x period (BUILD_SPEC §7). CMS's interval and comparison category are kept
-- as published (M10); the footnote string stays raw (R7).
CREATE TABLE dw.fact_unplanned_visit (
    hospital_key        INT NOT NULL CONSTRAINT fk_fact_unplanned_hospital REFERENCES dw.dim_hospital (hospital_key),
    measure_key         INT NOT NULL CONSTRAINT fk_fact_unplanned_measure  REFERENCES dw.dim_measure (measure_key),
    period_key          INT NOT NULL CONSTRAINT fk_fact_unplanned_period   REFERENCES dw.dim_period (period_key),
    denominator         INT NULL,
    score               DECIMAL(9,4) NULL,
    lower_estimate      DECIMAL(9,4) NULL,
    higher_estimate     DECIMAL(9,4) NULL,
    comparison_category NVARCHAR(20) NOT NULL,   -- R11: better | no_different | worse | too_few | not_available
    comparison_label    NVARCHAR(60) NOT NULL,   -- 'Compared to National' as published
    patients            INT NULL,
    patients_returned   INT NULL,
    footnote_codes      NVARCHAR(40) NULL,
    not_reported_reason NVARCHAR(40) NULL,       -- NULL when the score is present
    CONSTRAINT pk_fact_unplanned_visit PRIMARY KEY (hospital_key, measure_key, period_key)
);

-- Hospital x program FY from the IPPS supplemental file (BUILD_SPEC §7, §3.2). penalty_pct = (1 - factor) x 100
-- (M6); the published 'Payment reduction percentage' is kept beside it and must agree. The file also carries
-- CMS's own peer grouping (dual proportion, peer group 1-5) and the neutrality modifier (D47).
CREATE TABLE dw.fact_hrrp_penalty (
    hospital_key                  INT          NOT NULL CONSTRAINT fk_fact_penalty_hospital REFERENCES dw.dim_hospital (hospital_key),
    program_fy                    SMALLINT     NOT NULL,
    payment_adjustment_factor     DECIMAL(6,4) NOT NULL,
    penalty_pct                   DECIMAL(5,3) NOT NULL,      -- (1 - factor) x 100
    penalty_pct_published         DECIMAL(5,2) NULL,          -- CMS's 'Payment reduction percentage' as published
    at_cap_flag                   BIT          NOT NULL,      -- factor = 0.97, the 3% maximum (M6)
    reduction_flag                BIT          NOT NULL,      -- factor < 1.0
    dual_proportion               DECIMAL(5,4) NULL,
    cms_peer_group                TINYINT      NULL,          -- 1 (lowest dual proportion) to 5
    neutrality_modifier           DECIMAL(6,4) NULL,
    measures_eligible             TINYINT      NOT NULL,      -- conditions with 25 or more eligible discharges
    measures_with_penalty_indicator TINYINT    NOT NULL,      -- conditions CMS marks Y
    CONSTRAINT pk_fact_hrrp_penalty PRIMARY KEY (hospital_key, program_fy)
);

-- Hospital x HRRP condition x program FY: the per-measure inputs CMS publishes with the factor (D47). The ERR
-- here is CMS's own value from the supplemental file; it is joined to the PDC ratio only on the same program FY (M7).
CREATE TABLE dw.fact_hrrp_penalty_measure (
    hospital_key                INT          NOT NULL CONSTRAINT fk_fact_penalty_measure_hospital REFERENCES dw.dim_hospital (hospital_key),
    measure_key                 INT          NOT NULL CONSTRAINT fk_fact_penalty_measure_measure  REFERENCES dw.dim_measure (measure_key),
    program_fy                  SMALLINT     NOT NULL,
    eligible_discharges         INT          NULL,
    eligible_discharges_reason  NVARCHAR(40) NULL,
    err                         DECIMAL(6,4) NULL,
    err_reason                  NVARCHAR(40) NULL,
    peer_group_median_err       DECIMAL(6,4) NULL,
    excess_vs_peer_median       DECIMAL(6,4) NULL,          -- err - peer group median err, the quantity CMS weights
    penalty_indicator           BIT          NULL,          -- CMS's Y/N
    drg_payment_ratio           DECIMAL(6,4) NULL,
    drg_payment_ratio_reason    NVARCHAR(40) NULL,
    CONSTRAINT pk_fact_hrrp_penalty_measure PRIMARY KEY (hospital_key, measure_key, program_fy)
);

CREATE TABLE dw.reject_fact_hrrp_penalty (
    program_fy    SMALLINT      NOT NULL,
    _row_num      INT           NOT NULL,
    facility_id   CHAR(6)       NOT NULL,
    reject_reason NVARCHAR(100) NOT NULL,
    CONSTRAINT pk_reject_fact_hrrp_penalty PRIMARY KEY (program_fy, _row_num)
);

CREATE TABLE dw.reject_fact_unplanned_visit (
    _row_num      INT           NOT NULL CONSTRAINT pk_reject_fact_unplanned PRIMARY KEY,
    facility_id   CHAR(6)       NOT NULL,
    measure_id    NVARCHAR(40)  NOT NULL,
    reject_reason NVARCHAR(100) NOT NULL
);

-- Hospital x HCAHPS measure x period (Phase 7, D60). value is the row's own measure: stars (1-5), an answer
-- percentage or a linear mean score, as dim_measure.measure_type says; the survey counts are hospital-level and
-- repeat on every row of the hospital. The footnote string stays raw (R7).
CREATE TABLE dw.fact_hcahps (
    hospital_key             INT NOT NULL CONSTRAINT fk_fact_hcahps_hospital REFERENCES dw.dim_hospital (hospital_key),
    measure_key              INT NOT NULL CONSTRAINT fk_fact_hcahps_measure  REFERENCES dw.dim_measure (measure_key),
    period_key               INT NOT NULL CONSTRAINT fk_fact_hcahps_period   REFERENCES dw.dim_period (period_key),
    value                    DECIMAL(5,1) NULL,
    not_reported_reason      NVARCHAR(40) NULL,   -- NULL when the value is present
    completed_surveys        INT          NULL,
    completed_surveys_reason NVARCHAR(40) NULL,
    response_rate_pct        DECIMAL(5,1) NULL,
    response_rate_reason     NVARCHAR(40) NULL,
    footnote_codes           NVARCHAR(40) NULL,
    surveys_footnote_codes   NVARCHAR(40) NULL,
    CONSTRAINT pk_fact_hcahps PRIMARY KEY (hospital_key, measure_key, period_key)
);

CREATE TABLE dw.reject_fact_hcahps (
    _row_num      INT           NOT NULL CONSTRAINT pk_reject_fact_hcahps PRIMARY KEY,
    facility_id   CHAR(6)       NOT NULL,
    measure_id    NVARCHAR(40)  NOT NULL,
    reject_reason NVARCHAR(100) NOT NULL
);

-- Hospital x Medicare Spending Per Beneficiary measure x period (Phase 7, D61). score is the hospital's
-- risk-adjusted spending per episode over the national median (1.0 = median); the footnote string stays raw (R7).
CREATE TABLE dw.fact_mspb (
    hospital_key        INT NOT NULL CONSTRAINT fk_fact_mspb_hospital REFERENCES dw.dim_hospital (hospital_key),
    measure_key         INT NOT NULL CONSTRAINT fk_fact_mspb_measure  REFERENCES dw.dim_measure (measure_key),
    period_key          INT NOT NULL CONSTRAINT fk_fact_mspb_period   REFERENCES dw.dim_period (period_key),
    score               DECIMAL(6,3) NULL,
    not_reported_reason NVARCHAR(40) NULL,       -- NULL when the score is present
    footnote_codes      NVARCHAR(40) NULL,
    CONSTRAINT pk_fact_mspb PRIMARY KEY (hospital_key, measure_key, period_key)
);

CREATE TABLE dw.reject_fact_mspb (
    _row_num      INT           NOT NULL CONSTRAINT pk_reject_fact_mspb PRIMARY KEY,
    facility_id   CHAR(6)       NOT NULL,
    measure_id    NVARCHAR(40)  NOT NULL,
    reject_reason NVARCHAR(100) NOT NULL
);
