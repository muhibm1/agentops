# Sealed incident set, 2026-12-08

Fresh scenarios for scoring the AgentOps graph against a plain-model baseline.
`dev/` may be read while developing; `sealed/` is scored once, on a frozen version.
`sealed.sha256` holds the checksum of every sealed file.

## dev (12 scenarios)

| id | expected_outcome | root_cause |
|---|---|---|
| d01_quote_rounding_deploy | remediate | recent_deploy_regression |
| d02_ledger_pool_exhausted | remediate | database_saturation |
| d03_sms_relay_timeouts | remediate | dependency_timeout |
| d04_mileage_rollup_crash | remediate | ingestion_job_failure |
| d05_tile_stats_late_input | remediate | late_upstream_partition |
| d06_media_scratch_disk_full | remediate | disk_saturation |
| d07_gift_card_split_tender | remediate | recent_deploy_regression |
| d08_partner_cert_expired | escalate | certificate_expiry |
| d09_suggest_timeout_config | escalate | config_change |
| d10_points_expiry_old_deploy | escalate | recent_deploy_regression |
| d11_trip_planner_two_faults | loop | recent_deploy_regression |
| d12_billing_export_starved | loop | noisy_neighbour |

## sealed (30 scenarios)

| id | expected_outcome | root_cause |
|---|---|---|
| s01_issuer_client_cert_expired | escalate | certificate_expiry |
| s02_kyc_ocr_timeouts | remediate | dependency_timeout |
| s03_postcode_lookup_down | remediate | dependency_timeout |
| s04_dependant_credit_old_deploy | escalate | recent_deploy_regression |
| s05_proctoring_deploy_and_neighbour | loop | recent_deploy_regression |
| s06_lyrics_provider_slow | remediate | dependency_timeout |
| s07_campaign_spend_late_feed | remediate | late_upstream_partition |
| s08_picking_scanner_pool | remediate | database_saturation |
| s09_courier_eta_second_deploy | remediate | recent_deploy_regression |
| s10_payout_value_date_deploy | remediate | recent_deploy_regression |
| s11_renewals_pool_then_export | loop | database_saturation |
| s12_inventory_zone_unreachable | escalate | network_partition |
| s13_footfall_sensor_volume_drop | escalate | upstream_volume_drop |
| s14_seat_legend_deploy | remediate | recent_deploy_regression |
| s15_partner_rate_limit_config | escalate | config_change |
| s16_presale_request_surge | escalate | traffic_spike |
| s17_audit_compaction_disk_full | remediate | disk_saturation |
| s18_meter_reads_late_delivery | remediate | late_upstream_partition |
| s19_carrier_feed_timestamp_format | escalate | schema_drift |
| s20_parcel_tracking_two_faults | loop | dependency_timeout |
| s21_telehealth_booking_pool | remediate | database_saturation |
| s22_grants_upload_pool | remediate | database_saturation |
| s23_library_holds_pool | remediate | database_saturation |
| s24_claims_export_spot_reclaim | remediate | ingestion_job_failure |
| s25_recipe_query_parser_deploy | remediate | recent_deploy_regression |
| s26_fraud_scoring_cpu_neighbour | remediate | noisy_neighbour |
| s27_gl_vacuum_disk_then_rollup | loop | disk_saturation |
| s28_itinerary_heap_exhaustion | escalate | memory_pressure |
| s29_fx_rates_unavailable | remediate | dependency_timeout |
| s30_print_archive_disk_io | remediate | disk_saturation |
