# Sealed incident set, 2026-12-11c

Fresh scenarios for scoring the AgentOps graph once, on a frozen version. Written without reading
the agent's logic. `sealed.sha256` holds the checksum of every sealed file (check with
`sha256sum -c sealed.sha256` from this folder).

## sealed (30 scenarios)

| id | expected_outcome | root_cause |
|---|---|---|
| s01_golf_tee_time_competition_entries | remediate | recent_deploy_regression |
| s02_hearing_aid_remote_fitting | escalate | certificate_expiry |
| s03_dialysis_chair_checkin | remediate | database_saturation |
| s04_kayak_hire_tide_window | remediate | dependency_timeout |
| s05_museum_loans_portal_and_insurer_file | loop | recent_deploy_regression |
| s06_orienteering_split_times | remediate | late_upstream_partition |
| s07_distillery_duty_return | escalate | recent_deploy_regression |
| s08_grain_silo_moisture_report | remediate | ingestion_job_failure |
| s09_mountain_hut_nights_charged | remediate | recent_deploy_regression |
| s10_conference_badge_kiosks | escalate | database_saturation |
| s11_piano_tuner_dispatch | remediate | dependency_timeout |
| s12_harbour_fuel_dock_pumps | loop | dependency_timeout |
| s13_sports_club_season_renewals | remediate | database_saturation |
| s14_flood_warning_signups | escalate | traffic_spike |
| s15_vinyl_pressing_plant_orders | remediate | ingestion_job_failure |
| s16_street_tree_risk_survey | remediate | late_upstream_partition |
| s17_quarry_blast_notifications | escalate | network_partition |
| s18_music_exam_entries | loop | database_saturation |
| s19_toy_library_returns | remediate | recent_deploy_regression |
| s20_cheese_cave_humidity_alarms | escalate | memory_pressure |
| s21_airport_assistance_requests | remediate | database_saturation |
| s22_ice_rink_turnstiles | remediate | noisy_neighbour |
| s23_pet_adoption_applications | escalate | config_change |
| s24_community_fridge_pickups | loop | late_upstream_partition |
| s25_language_exchange_partner_match | remediate | noisy_neighbour |
| s26_school_bus_passes | escalate | schema_drift |
| s27_recycling_centre_slots | remediate | recent_deploy_regression |
| s28_travel_vaccination_checkin | escalate | dependency_timeout |
| s29_mobile_library_van_routes | remediate | dependency_timeout |
| s30_film_festival_screeners_and_scores | loop | noisy_neighbour |
