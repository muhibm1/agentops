# Sealed incident set, 2026-12-11b

Fresh scenarios for scoring the AgentOps graph once, on a frozen version. Written without reading
the agent's logic. `sealed.sha256` holds the checksum of every sealed file (check with
`sha256sum -c sealed.sha256` from this folder).

## sealed (30 scenarios)

| id | expected_outcome | root_cause |
|---|---|---|
| s01_avalanche_bulletin_rating_field | remediate | recent_deploy_regression |
| s02_allotment_offer_day_pool | remediate | database_saturation |
| s03_wave_buoy_rollup_early | remediate | late_upstream_partition |
| s04_jury_summons_export_crash | remediate | ingestion_job_failure |
| s05_canal_lock_licence_check | remediate | dependency_timeout |
| s06_microchip_lookup_digit_rule | remediate | recent_deploy_regression |
| s07_climbing_gym_gate_highlight_job | remediate | noisy_neighbour |
| s08_lifeboat_pager_carrier | remediate | dependency_timeout |
| s09_air_quality_aggregate_early | remediate | late_upstream_partition |
| s10_lift_telemetry_fault_codes | remediate | recent_deploy_regression |
| s11_swim_lane_term_booking_pool | remediate | database_saturation |
| s12_choir_score_rights_clearance | remediate | dependency_timeout |
| s13_snow_plough_dispatch_dashcam_job | remediate | noisy_neighbour |
| s14_council_tax_rebate_per_adult | remediate | recent_deploy_regression |
| s15_drone_permit_window_pool | remediate | database_saturation |
| s16_coffee_subscription_nat_backup_job | remediate | noisy_neighbour |
| s17_lab_equipment_cache_cold | escalate | cache_eviction |
| s18_cable_car_season_pass_cert | escalate | certificate_expiry |
| s19_braille_transcription_parallelism | escalate | config_change |
| s20_heat_pump_region_prefix | escalate | recent_deploy_regression |
| s21_olive_mill_weighbridge_partial | escalate | upstream_volume_drop |
| s22_aquarium_historian_volume_full | escalate | disk_saturation |
| s23_lost_property_image_match_probe | escalate | dependency_timeout |
| s24_translation_memory_locale_codes | escalate | schema_drift |
| s25_makerspace_laser_queue_cron_job | escalate | noisy_neighbour |
| s26_regatta_lane_index_and_photo_finish | loop | recent_deploy_regression |
| s27_comic_grading_pool_and_insured_value | loop | database_saturation |
| s28_planetarium_sales_aggregate_and_render_job | loop | late_upstream_partition |
| s29_hospital_linen_rfid_hub_and_export | loop | dependency_timeout |
| s30_chess_pairings_engine_job_and_results_pool | loop | noisy_neighbour |
