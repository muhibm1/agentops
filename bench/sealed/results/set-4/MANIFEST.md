# Sealed incident set, 2026-12-11

Fresh scenarios for scoring the AgentOps graph once, on a frozen version. Written without reading
the agent's logic. `sealed.sha256` holds the checksum of every sealed file (check with
`sha256sum -c sealed.sha256` from this folder).

## sealed (30 scenarios)

| id | expected_outcome | root_cause |
|---|---|---|
| s01_bakery_dozen_units | remediate | recent_deploy_regression |
| s02_tram_validator_cert | escalate | certificate_expiry |
| s03_interpreter_booking_pool | remediate | database_saturation |
| s04_toll_plate_and_card_vault | loop | recent_deploy_regression |
| s05_audio_guide_speech_synth | remediate | dependency_timeout |
| s06_blood_bank_pool_at_max | escalate | database_saturation |
| s07_milk_collection_late_dockets | remediate | late_upstream_partition |
| s08_bus_depot_backfill_bandwidth | remediate | noisy_neighbour |
| s09_frost_alerts_tiler_neighbour | escalate | noisy_neighbour |
| s10_video_relay_region_routing | remediate | recent_deploy_regression |
| s11_bin_reports_pool_and_photo_job | loop | database_saturation |
| s12_thesis_similarity_timeouts | remediate | dependency_timeout |
| s13_payroll_overtime_rounding | escalate | recent_deploy_regression |
| s14_food_bank_allocation_deadlock | remediate | ingestion_job_failure |
| s15_wine_auction_pool_injection | remediate | database_saturation |
| s16_tenant_portal_code_ttl | escalate | config_change |
| s17_school_meals_allergen_filter | remediate | recent_deploy_regression |
| s18_box_office_scan_archive_and_export | loop | noisy_neighbour |
| s19_telescope_night_plan_empty | remediate | late_upstream_partition |
| s20_marathon_tracking_surge | escalate | traffic_spike |
| s21_dog_licence_export_refused | remediate | ingestion_job_failure |
| s22_placement_test_form_b | remediate | recent_deploy_regression |
| s23_baggage_hall_b_partition | escalate | network_partition |
| s24_attendance_rollup_and_renderer | loop | late_upstream_partition |
| s25_parking_permit_vehicle_registry | remediate | dependency_timeout |
| s26_fishing_landings_unit_change | escalate | schema_drift |
| s27_newsroom_wire_transcode_job | remediate | noisy_neighbour |
| s28_tyre_fitting_slot_length | remediate | recent_deploy_regression |
| s29_genealogy_census_heap | escalate | memory_pressure |
| s30_car_park_permit_match_and_retention | loop | recent_deploy_regression |
