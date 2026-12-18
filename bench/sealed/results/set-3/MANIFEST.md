# Sealed incident set, 2026-12-08c

Fresh scenarios for scoring the AgentOps graph. `sealed/` is scored once, on a frozen version.
`sealed.sha256` holds the checksum of every sealed file.

## sealed (30 scenarios)

| id | expected_outcome | root_cause |
|---|---|---|
| s01_attachments_volume_full | escalate | disk_saturation |
| s02_rental_counter_two_faults | loop | database_saturation |
| s03_lobby_session_leak | escalate | memory_pressure |
| s04_identity_verify_region | escalate | dependency_timeout |
| s05_listing_price_and_dedupe | loop | recent_deploy_regression |
| s06_exotic_species_slots | remediate | recent_deploy_regression |
| s07_timed_entry_clock_change | escalate | recent_deploy_regression |
| s08_efiling_deadline_pool | remediate | database_saturation |
| s09_hailstorm_claims_pool | remediate | database_saturation |
| s10_roaming_hub_timeouts | remediate | dependency_timeout |
| s11_store_stock_slow | remediate | dependency_timeout |
| s12_gift_aid_credential_rotation | remediate | ingestion_job_failure |
| s13_soil_sensor_partial_feed | escalate | upstream_volume_drop |
| s14_east_district_route_loss | escalate | network_partition |
| s15_refill_reminders_empty | remediate | late_upstream_partition |
| s16_archive_client_cert | escalate | certificate_expiry |
| s17_roster_swap_pool | remediate | database_saturation |
| s18_locker_occupancy_two_faults | loop | ingestion_job_failure |
| s19_season_pass_photo_field | remediate | recent_deploy_regression |
| s20_customs_archive_cpu | remediate | noisy_neighbour |
| s21_exam_seating_and_rooms | loop | noisy_neighbour |
| s22_lesion_classifier_backlog | remediate | dependency_timeout |
| s23_catalogue_reindex_io | remediate | noisy_neighbour |
| s24_scada_late_yield | remediate | late_upstream_partition |
| s25_inverter_power_units | escalate | schema_drift |
| s26_sleep_scoring_outage | loop | dependency_timeout |
| s27_rooms_per_attendant_cap | escalate | config_change |
| s28_rss_double_escape | remediate | recent_deploy_regression |
| s29_meter_reads_evicted | remediate | ingestion_job_failure |
| s30_wagon_position_decoder | remediate | recent_deploy_regression |
