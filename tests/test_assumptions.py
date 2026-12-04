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
"""


def test_nested_values_map_to_fields(tmp_path):
    p = tmp_path / "a.yaml"
    p.write_text(YAML)
    a = load_assumptions(p)
    assert (a.picker_speed_mps, a.pick_time_mean_s, a.pick_time_sigma) == (1.3, 9.0, 0.25)
    assert (a.wms_export_interval_s, a.kpi_tick_s) == (120, 30)


def test_unlabelled_value_rejected(tmp_path):
    p = tmp_path / "a.yaml"
    p.write_text(YAML.replace("{value: 1.3, source: assumption}", "{value: 1.3}"))
    with pytest.raises(ValueError, match="source"):
        load_assumptions(p)


def test_vehicle_and_work_times(tmp_path):
    p = tmp_path / "a.yaml"
    p.write_text(YAML)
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
