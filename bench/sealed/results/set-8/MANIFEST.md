# Sealed incident set, 2026-12-18b

Fresh scenarios for scoring the AgentOps graph once, on a frozen version. Written without reading
the agent's logic.

## sealed (30 scenarios)

| id | expected_outcome | root_cause |
|---|---|---|
| s01_beach_hut_weekly_hire_dates | remediate | recent_deploy_regression |
| s02_pigeon_race_velocity_aggregate_early | remediate | late_upstream_partition |
| s03_trampoline_park_waiver_pool | remediate | database_saturation |
| s04_seaweed_harvest_permit_register | remediate | dependency_timeout |
| s05_heritage_railway_poster_render_job | remediate | noisy_neighbour |
| s06_hair_salon_availability_cache_reboot | remediate | cache_eviction |
| s07_foster_carer_allowance_export_registry | remediate | ingestion_job_failure |
| s08_care_alarm_audio_export_disk_full | remediate | disk_saturation |
| s09_tennis_court_smart_lock_codes | remediate | dependency_timeout |
| s10_bowling_tenth_frame_scoring | remediate | recent_deploy_regression |
| s11_shearing_contractor_tally_aggregate | remediate | late_upstream_partition |
| s12_planning_portal_search_reindex_job | remediate | noisy_neighbour |
| s13_feed_mill_orders_pool_injected_note | remediate | database_saturation |
| s14_dog_grooming_breed_slot_lengths | remediate | recent_deploy_regression |
| s15_uniform_grant_export_overlapping_runs | remediate | ingestion_job_failure |
| s16_garden_centre_catalogue_cdn_purge | remediate | cache_eviction |
| s17_escape_room_booking_horizon_config | escalate | config_change |
| s18_rugby_turnstile_gateway_server_cert | escalate | certificate_expiry |
| s19_apprenticeship_applications_nested_postcode | escalate | schema_drift |
| s20_community_5k_timing_uploads | escalate | upstream_volume_drop |
| s21_theatre_box_office_rack_b_link | escalate | network_partition |
| s22_tattoo_studio_chat_session_heap | escalate | memory_pressure |
| s23_snow_day_school_closures | escalate | traffic_spike |
| s24_pharmacy_locker_pin_length | escalate | recent_deploy_regression |
| s25_campervan_damage_photos_volume_full | escalate | disk_saturation |
| s26_lifeguard_signin_deploy_and_hours_export | loop | recent_deploy_regression |
| s27_garden_waste_renewals_payments_and_route_job | loop | dependency_timeout |
| s28_ski_school_timelapse_job_and_booking_pool | loop | noisy_neighbour |
| s29_minicab_accounts_pool_and_invoice_export | loop | database_saturation |
| s30_advice_centre_callback_rollup_and_interpreter_api | loop | late_upstream_partition |
