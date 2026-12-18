# Sealed incident set, 2026-12-18

Fresh scenarios for scoring the AgentOps graph once, on a frozen version. Written without reading
the agent's logic.

## sealed (30 scenarios)

| id | expected_outcome | root_cause |
|---|---|---|
| s01_hive_weight_rollup_early | remediate | late_upstream_partition |
| s02_funeral_director_chapel_bookings | remediate | database_saturation |
| s03_pottery_kiln_firing_programmes | remediate | recent_deploy_regression |
| s04_wildlife_rescue_report_routing | remediate | dependency_timeout |
| s05_farmers_market_stall_map_and_invoice_job | loop | recent_deploy_regression |
| s06_court_hearing_lists_cpu_steal | remediate | noisy_neighbour |
| s07_parish_records_cache_flush | remediate | cache_eviction |
| s08_community_radio_compliance_logger | remediate | disk_saturation |
| s09_wedding_venue_deposits | remediate | dependency_timeout |
| s10_amateur_radio_licence_renewals | remediate | recent_deploy_regression |
| s11_school_trip_consent_esign | remediate | dependency_timeout |
| s12_pharmacy_wholesaler_stock_aggregate | remediate | late_upstream_partition |
| s13_herbarium_specimen_export_stale_lock | remediate | ingestion_job_failure |
| s14_hospice_volunteer_rota_times | remediate | recent_deploy_regression |
| s15_reading_screening_cpu_throttling | remediate | noisy_neighbour |
| s16_driving_instructor_diary_pool_creep | remediate | database_saturation |
| s17_broadband_voucher_gateway_cert | escalate | certificate_expiry |
| s18_dairy_milk_fat_decimal_comma | escalate | schema_drift |
| s19_hospital_car_park_anpr_feed | escalate | upstream_volume_drop |
| s20_sheet_music_engraving_heap | escalate | memory_pressure |
| s21_cemetery_plot_reservation_hold | escalate | config_change |
| s22_village_hall_kiosks_vpn | escalate | network_partition |
| s23_lost_pet_alerts_fireworks_night | escalate | traffic_spike |
| s24_energy_coop_export_credits | escalate | recent_deploy_regression |
| s25_camera_trap_catalogue_wal_volume | escalate | disk_saturation |
| s26_food_hygiene_inspection_sync_and_address_lookup | loop | database_saturation |
| s27_scout_camp_payments_and_arrivals_export | loop | dependency_timeout |
| s28_timber_haulage_compaction_and_aggregate | loop | disk_saturation |
| s29_county_archives_tile_render_and_requests_export | loop | noisy_neighbour |
| s30_pollen_forecast_counts_aggregate | remediate | late_upstream_partition |
