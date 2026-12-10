import pytest

from swarmshift.assumptions import load_assumptions

YAML = """
picker_speed_mps: {value: 1.3, source: assumption}
pick_time_s: {mean: 9.0, sigma: 0.25, dist: lognormal, source: assumption}
wms_export_interval_s: {value: 120, source: assumption}
kpi_tick_s: {value: 30, source: design}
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
