-- title: Data quality: rows by layer and source
-- note: raw = stg + stg rejects and stg = dw + dw rejects hold for every source (Q12, T5). dw rejects on hrrp are rows whose CCN is not in the general-information file (D30).
SELECT source, layer, [rows], source_file, source_modified
FROM mart.vw_data_quality
ORDER BY source, layer_order;
