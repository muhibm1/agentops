# Sealed incident set, 2026-12-08b

A fresh, unseen set for scoring the AgentOps graph once, on a frozen version.
`sealed.sha256` holds the checksum of every sealed file (check with `sha256sum -c sealed.sha256` from this folder).

## sealed (30 scenarios)

| id | expected_outcome | root_cause |
|---|---|---|
| s01_turbine_weather_feed | remediate | dependency_timeout |
| s02_seed_catalogue_pdf_render | remediate | disk_saturation |
| s03_carbon_registry_pool_and_notary | loop | database_saturation |
| s04_dispense_cabinet_override | remediate | recent_deploy_regression |
| s05_tm_cms_field_rename | escalate | schema_drift |
| s06_registry_resize_and_emoji | loop | noisy_neighbour |
| s07_livestock_auction_thumbnail_job | remediate | noisy_neighbour |
| s08_mro_taskcard_effectivity | escalate | recent_deploy_regression |
| s09_lab_results_pool_creep | remediate | database_saturation |
| s10_bike_dock_unlock_shadowed | escalate | recent_deploy_regression |
| s11_orchard_yield_partial | escalate | late_upstream_partition |
| s12_herd_robot_readings_pool | remediate | database_saturation |
| s13_meter_reads_late_file | remediate | late_upstream_partition |
| s14_charter_deposit_config | escalate | config_change |
| s15_podcast_ad_insertion_and_backfill | loop | dependency_timeout |
| s16_greenhouse_vision_reprocess | remediate | noisy_neighbour |
| s17_berth_plan_tide_window | remediate | recent_deploy_regression |
| s18_vet_records_cache_failover | remediate | cache_eviction |
| s19_brewery_curve_cache_leak | escalate | memory_pressure |
| s20_tide_grid_volume_full | escalate | disk_saturation |
| s21_coldchain_report_and_optimiser | loop | late_upstream_partition |
| s22_lift_pass_acquirer | remediate | dependency_timeout |
| s23_inverter_output_late_vendor | remediate | late_upstream_partition |
| s24_efiling_large_exhibits | remediate | recent_deploy_regression |
| s25_matchmaking_rating_lookup | remediate | dependency_timeout |
| s26_tuition_reference_and_pool | loop | recent_deploy_regression |
| s27_crane_dispatch_geofence_backfill | remediate | noisy_neighbour |
| s28_harvest_tickets_export_preempted | remediate | ingestion_job_failure |
| s29_ferry_festival_surge | escalate | traffic_spike |
| s30_dental_pacs_client_cert | escalate | certificate_expiry |
