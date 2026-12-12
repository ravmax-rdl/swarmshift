import pytest

from swarmshift.assumptions import load_assumptions

YAML = """
picker_speed_mps: {value: 1.3, source: assumption}
pick_time_s: {mean: 9.0, sigma: 0.25, dist: lognormal, source: assumption}
wms_export_interval_s: {value: 120, source: assumption}
kpi_tick_s: {value: 30, source: design}
reach_speed_open_mps: {value: 2.0, source: assumption}
reach_speed_aisle_mps: {value: 1.0, source: assumption}
reach_handle_s: {value: 40, source: assumption}
forklift_speed_mps: {value: 2.5, source: assumption}
forklift_handle_s: {value: 60, source: assumption}
count_time_s: {value: 90, source: assumption}
count_list_locations: {value: 8, source: assumption}
count_sweep_window: {value: 2, source: assumption}
outbound_pallet_orders: {value: 8, source: assumption}
outbound_close_lead_s: {value: 1800, source: assumption}
backout_recheck_s: {value: 5, source: design}
# Data quality (spec §5.2, §5.3, §5.4). All assumptions until checked on a site.
wrong_location_share: {value: 0.05, source: assumption}  # SKUs whose recorded face is wrong
duplicate_scan_share: {value: 0.01, source: assumption}  # pick and count scans sent twice
count_mismatch_share: {value: 0.02, source: assumption}  # count scans off by 1-3 units
search_penalty_s: {value: 180, source: assumption}  # at a face where the SKU isn't
temporary_search_factor: {value: 1.5, source: assumption}  # temporary staff search longer
temporary_pick_factor: {value: 1.15, source: assumption}  # and pick 15% slower
radio_in_s: {value: 180, source: assumption}  # a free person whose done scan was lost
breakdown_report_s: {value: 120, source: assumption}  # until the system hears of a breakdown
trolley_lines: {value: 20, source: assumption}
sku_unit_kg: {values: [0.5, 2.0, 8.0], shares: [0.6, 0.3, 0.1], source: assumption}
heavy_list_kg: {value: 25, source: assumption}
"""


def test_nested_values_map_to_fields(tmp_path):
    p = tmp_path / "a.yaml"
    p.write_text(YAML, encoding="utf-8")
    a = load_assumptions(p)
    assert (a.picker_speed_mps, a.pick_time_mean_s, a.pick_time_sigma) == (1.3, 9.0, 0.25)
    assert (a.wms_export_interval_s, a.kpi_tick_s) == (120, 30)


def test_unlabelled_value_rejected(tmp_path):
    p = tmp_path / "a.yaml"
    p.write_text(YAML.replace("{value: 1.3, source: assumption}", "{value: 1.3}"), encoding="utf-8")
    with pytest.raises(ValueError, match="source"):
        load_assumptions(p)


def test_vehicle_and_work_times(tmp_path):
    p = tmp_path / "a.yaml"
    p.write_text(YAML, encoding="utf-8")
    a = load_assumptions(p)
    assert (a.reach_speed_open_mps, a.reach_speed_aisle_mps, a.reach_handle_s) == (2.0, 1.0, 40)
    assert (a.forklift_speed_mps, a.forklift_handle_s, a.count_time_s) == (2.5, 60, 90)
    assert (a.count_list_locations, a.count_sweep_window) == (8, 2)
    assert (a.outbound_pallet_orders, a.outbound_close_lead_s, a.backout_recheck_s) == (8, 1800, 5)


def test_repo_assumptions_load():
    from pathlib import Path

    a = load_assumptions(Path("data/assumptions.yaml"))
    assert a.reach_speed_open_mps == 2.0 and a.forklift_handle_s == 60


def test_estimator_from_assumptions():
    from pathlib import Path

    from support import docks_layout

    from swarmshift.policies.estimate import Estimator

    est = Estimator.from_assumptions(
        docks_layout(), load_assumptions(Path("data/assumptions.yaml"))
    )
    assert est.speed_for("reach_truck") == 2.0 and est.speed_for(None) == 1.0


def test_data_quality_assumptions():
    from pathlib import Path

    a = load_assumptions(Path("data/assumptions.yaml"))
    shares = (a.wrong_location_share, a.duplicate_scan_share, a.count_mismatch_share)
    assert shares == (0.05, 0.01, 0.02)
    assert (a.search_penalty_s, a.temporary_search_factor, a.temporary_pick_factor) == (
        180,
        1.5,
        1.15,
    )
    assert (a.radio_in_s, a.breakdown_report_s) == (180, 120)


def test_demand_and_fairness_values(tmp_path):
    p = tmp_path / "a.yaml"
    p.write_text(YAML, encoding="utf-8")
    a = load_assumptions(p)
    assert (a.trolley_lines, a.heavy_list_kg) == (20, 25)
    assert (a.sku_unit_kg, a.sku_unit_kg_shares) == ((0.5, 2.0, 8.0), (0.6, 0.3, 0.1))


def test_weights_need_one_share_each(tmp_path):
    p = tmp_path / "a.yaml"
    p.write_text(YAML.replace("shares: [0.6, 0.3, 0.1]", "shares: [0.6, 0.4]"), encoding="utf-8")
    with pytest.raises(ValueError, match="one share, at least 0, per weight"):
        load_assumptions(p)
