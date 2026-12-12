"""`swarmshift keep`: a model stays only where it passed offline and won on the test seeds."""

import json

import pytest

from swarmshift.cli import main
from swarmshift.grid.metrics import METRICS
from swarmshift.grid.summary import RunRow, dump_summary, summarize
from swarmshift.ml.keep import Verdict, verdicts
from swarmshift.ml.store import read_manifest

SCENARIOS = ("peak", "normal")
PASSED = {name: {"passes": True} for name in ("anomaly", "forecaster", "task_times", "tuned")}


def row(policy, seed, scenario="peak", suite="main", variant="base", **values):
    metrics = dict.fromkeys(METRICS)
    metrics.update(values)
    return RunRow(
        id=f"{scenario}-{policy}-{seed}-{variant}",
        suite=suite,
        scenario=scenario,
        variant=variant,
        policy=policy,
        seed=seed,
        params_hash="0" * 16,
        metrics=metrics,
    )


def ablation(blocked_wins=0, idle_losses=0, seeds=10):
    """Swarmshift with every model against Swarmshift without the detector: with it, blocked
    is lower on the first `blocked_wins` seeds and idle higher on the first `idle_losses`."""
    rows = []
    for seed in range(seeds):
        for scenario in SCENARIOS:
            same = {"idle_min": 50.0, "blocked_min": 40.0, "on_time_share": 0.8}
            with_it = dict(same)
            if seed < blocked_wins:
                with_it["blocked_min"] = 30.0
            if seed < idle_losses:
                with_it["idle_min"] = 60.0
            for variant, figures in (("base", with_it), ("no_anomaly", same)):
                rows.append(
                    row(
                        "swarmshift",
                        seed,
                        scenario=scenario,
                        suite="ablation",
                        variant=variant,
                        wrong_location_picks=3,
                        **figures,
                    )
                )
    return summarize("ablation", "swarmshift grid --suite ablation", rows)


def test_a_model_that_wins_8_of_10_seeds_and_loses_8_on_none_is_kept():
    v = verdicts(ablation(blocked_wins=8, idle_losses=7), PASSED)["anomaly"]
    assert isinstance(v, Verdict) and v.kept and v.offline and v.seeds == 10
    assert v.wins["blocked_min"] == 8 and v.losses["idle_min"] == 7
    assert "blocked" in v.reason


def test_a_model_that_wins_only_7_is_dropped():
    v = verdicts(ablation(blocked_wins=7), PASSED)["anomaly"]
    assert not v.kept and v.wins["blocked_min"] == 7


def test_a_model_that_also_loses_8_of_10_somewhere_is_dropped():
    v = verdicts(ablation(blocked_wins=10, idle_losses=8), PASSED)["anomaly"]
    assert not v.kept and "idle" in v.reason


def test_a_model_that_failed_offline_is_dropped_whatever_it_wins():
    failed = {**PASSED, "anomaly": {"passes": False}}
    v = verdicts(ablation(blocked_wins=10), failed)["anomaly"]
    assert not v.kept and not v.offline and "offline" in v.reason


def test_a_model_the_ablation_did_not_measure_is_dropped():
    got = verdicts(ablation(blocked_wins=10), PASSED)
    assert not got["forecaster"].kept and got["forecaster"].seeds == 0


def test_kept_writes_the_kept_models_and_the_verdicts(tmp_path, capsys):
    path = tmp_path / "ablation.json"
    path.write_text(dump_summary(ablation(blocked_wins=9)), encoding="utf-8")
    d = tmp_path / "models"
    d.mkdir()
    (d / "models.json").write_text(
        json.dumps({**PASSED, "training": {"seeds": "100-149"}}), encoding="utf-8"
    )
    assert main(["keep", str(path), "--models-dir", str(d)]) == 0
    m = read_manifest(d)
    assert m["kept"] == ["anomaly"] and m["training"] == {"seeds": "100-149"}
    assert set(m["verdicts"]) == {"anomaly", "forecaster", "task_times", "tuned"}
    assert m["verdicts"]["anomaly"]["kept"] is True
    out = capsys.readouterr().out
    assert "anomaly: kept" in out and "forecaster: dropped" in out


@pytest.mark.parametrize("suite", ["main", "sensitivity"])
def test_keep_refuses_a_summary_of_another_suite(tmp_path, capsys, suite):
    path = tmp_path / "s.json"
    path.write_text(dump_summary(summarize(suite, "c", [row("fifo", 0)])), encoding="utf-8")
    assert main(["keep", str(path), "--models-dir", str(tmp_path)]) == 2
    assert "ablation" in capsys.readouterr().err
