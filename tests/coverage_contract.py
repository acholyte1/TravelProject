"""Approved §7.3, kept independent of the editable discovery manifest."""
PREFIX = "test_visit_mysql.VisitMySQLTest.test_"
NEW = {
    PREFIX + "purpose_lineage": "original parent_changed".split(),
    PREFIX + "status_ladder": "child_pick add_pick add_trip add_work add_life remove_life remove_work remove_trip remove_pick legacy_work".split(),
    PREFIX + "event_units": "all_trips life_only distinct_destinations".split(),
    PREFIX + "scope_first_and_status": "all_years year_2022 year_2023 may_only".split(),
    PREFIX + "visibility_and_pick": "all_active visible_only hidden_included hidden_excluded pick_only".split(),
    PREFIX + "country_name_race": "g01_add_en g02_add_ko g02_edit_ko".split(),
    PREFIX + "city_name_race": "same_en same_ko".split(),
    PREFIX + "city_name_by_country": "different_countries insert_empty insert_populated".split(),
    PREFIX + "city_rename_race": "rename_first add_first edit_pair".split(),
    PREFIX + "city_move_race": "move_first add_first".split(),
    PREFIX + "country_global_lock": "with_ko without_ko".split(),
    PREFIX + "trip_and_visit_purpose_race": "trip_first visit_first review_rollback".split(),
    PREFIX + "review_delete_race": "country_after_lookup country_after_commit country_review_first location_after_lookup location_after_commit location_review_first".split(),
    PREFIX + "order_visit_edit_race": "order_first edit_first".split(),
    PREFIX + "lock_recovery": "name_timeout_retry".split(),
    PREFIX + "country_duplicate_feedback": "add_name add_map edit_name edit_map".split(),
}
EXISTING = {
    PREFIX + "country_delete_serializes_city_add": "delete_first_keys".split(),
    PREFIX + "city_add_serializes_country_delete": "add_first_keys".split(),
    PREFIX + "parent_lock_timeout_rolls_back_and_preserves_add_input": "country_timeout_retry city_timeout_retry".split(),
    PREFIX + "city_order": "partial_rollback retry_pair".split(),
}


BASELINE = {
    PREFIX+"live_counts_across_lists_details_and_search": ["live","life"],
    PREFIX+"order_after_country_period_merge": ["pending","linked"],
    "test_visit_delete.VisitDeletionTest.test_single_visit_owns_missing_and_out_of_range_dates": ["pending","unique","owned"],
    "test_trip_countries.TripCountryRoutesTest.test_repeat_visits_group_by_dates_and_keep_unknown_cities_once": ["candidate","stored"],
    "test_dashboard.DashboardTests.test_overlap_affects_revisits_only": ["open","confirmed","dates"],
    "test_018_expand_mysql.Test018ExpandMySQL.test_review_only_and_migrated_db_guard": ["legacyGuard","reviewGate"],
    PREFIX+"country_edit_preserves_unlimited": ["Y","N"],
    PREFIX+"location_edit_preserves_unlimited": ["Y","N"],
}


GUARD_PREFIX = "test_018_access_guard.AccessGuardTests.test_"
GUARD = {
    GUARD_PREFIX + "schema_case": "exact windows sensitive preserving unknown different".split(),
    GUARD_PREFIX + "invalidation": "1054 1146 1356 2003 2006 2013 1062".split(),
    GUARD_PREFIX + "probe_timeouts": "cold cached".split(),
    GUARD_PREFIX + "review_metadata": "country_life country_ordinary country_state country_status location_life location_ordinary location_state location_status".split(),
    GUARD_PREFIX + "cache_race": "cold cached".split(),
    GUARD_PREFIX + "unconverted": "original links".split(),
    GUARD_PREFIX + "partial_prepare": "marker_only expand before_views empty_state".split(),
    GUARD_PREFIX + "column_contract": "country_list location_list trip_country_list trip_location_list trip_country_review trip_location_review migration_018_state trip_list trip_country_id map_code trip_type country_purpose location_purpose country_pick location_pick default type".split(),
    GUARD_PREFIX + "view_contract": "trip_country_purpose_view trip_location_purpose_view country_visit_purpose_union_view country_visit_summary_view location_visit_summary_view country_visit_count_view location_visit_count_view country_region_view wrong_kind output".split(),
    GUARD_PREFIX + "relation_contract": "uq_018_map_code uq_018_country_parent uq_018_location_review_parent country_pk fk_018_country_life_review fk_018_country_ordinary_review location_pk fk_018_location_life_review fk_018_location_ordinary_review parent".split(),
    GUARD_PREFIX + "post_cutover_unreviewed": "before after".split(),
    GUARD_PREFIX + "review_only": "general blocked dates".split(),
    GUARD_PREFIX + "restart_compatibility": "normal unreviewed legacy".split(),
    GUARD_PREFIX + "ready": "links nullable final_status".split(),
    GUARD_PREFIX + "failure_classes": "offline denied disconnect recovered".split(),
    GUARD_PREFIX + "cache_scope": "concurrent other_schema return server account target port".split(),
    GUARD_PREFIX + "transaction_boundary": "cli isolation".split(),
}


def check_contract(ids, exact):
    checks = NEW | EXISTING | BASELINE | GUARD
    exact(GUARD.keys(), [k for k in ids["migration_extra"] if k.startswith(GUARD_PREFIX)])
    exact(checks.keys(),ids["scenarios"].keys())
    for group, subset in (("current_extra", NEW), ("current", EXISTING)):
        exact(subset.keys(), [name for name in ids[group] if name in NEW or name in EXISTING])
    for name, values in checks.items():
        exact(values, ids["scenarios"].get(name, []))
    if [len(ids[k]) for k in ("current", "migration", "history", "edge", "history_extra",
                              "current_extra", "migration_extra", "scenarios")] != [234,21,5,4,7,19,18,45]:
        raise RuntimeError("Unapproved inventory")
