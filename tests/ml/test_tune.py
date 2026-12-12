"""`swarmshift tune`: Optuna searches Swarmshift's parameters against FIFO (spec §5.7)."""

import json

import optuna
import pytest

from swarmshift.cli import main
from swarmshift.ml import tune as tune_module
from swarmshift.ml.store import read_manifest
from swarmshift.ml.tune import SPACE, objective, sample, tune
from swarmshift.policies.swarmshift.params import SwarmshiftParams


def figures(idle=60.0, blocked=30.0, on_time=0.8, wrong=20.0) -> dict:
    return {
        "idle_min": idle,
        "blocked_min": blocked,
        "on_time_share": on_time,
        "wrong_location_picks": wrong,
    }


def test_fifo_against_itself_scores_three():
    fifo = {"peak": [figures()], "normal": [figures(10, 5, 0.9, 4)]}
    assert objective(fifo, fifo) == pytest.approx(3.0)


def test_ten_points_more_on_time_lowers_the_objective_by_two():
    fifo = {"peak": [figures(on_time=0.7)]}
    better = {"peak": [figures(on_time=0.8)]}
    assert objective(better, fifo) == pytest.approx(3.0 - 2.0)


def test_half_the_wrong_location_picks_lowers_the_objective_by_a_half():
    fifo = {"peak": [figures(wrong=20)]}
    assert objective({"peak": [figures(wrong=10)]}, fifo) == pytest.approx(3.0 - 0.5)
    assert objective({"peak": [figures(wrong=30)]}, fifo) == pytest.approx(3.0 + 0.5)


def test_a_fifo_denominator_of_zero_counts_as_one():
    fifo = {"peak": [figures(idle=0.0, blocked=0.5, wrong=0)]}
    got = objective({"peak": [figures(idle=3.0, blocked=2.0, wrong=2)]}, fifo)
    assert got == pytest.approx(3.0 + 2.0 + 2.0)


def test_each_scenario_is_its_seeds_mean_and_scenarios_weigh_the_same():
    fifo = {"a": [figures(idle=10), figures(idle=30)], "b": [figures(idle=10)]}
    rows = {"a": [figures(idle=0), figures(idle=40)], "b": [figures(idle=20)]}
    assert objective(rows, fifo) == pytest.approx(((1.0 + 2) + (2.0 + 2)) / 2)


def test_every_sampled_trial_is_a_valid_parameter_set():
    study = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=0))
    for _ in range(30):
        trial = study.ask()
        params = sample(trial)
        assert set(params) == set(SPACE)
        SwarmshiftParams(**params)
        study.tell(trial, 0.0)


def small(models_dir, trials=3):
    return tune(
        models_dir,
        trials=trials,
        seeds=[100],
        check_seeds=[102],
        workers=1,
        scenarios=("tiny-full",),
    )


def test_tune_is_reproducible_and_tries_the_defaults_first(tmp_path):
    one = small(tmp_path / "one")
    two = small(tmp_path / "two")
    assert one == two
    defaults = SwarmshiftParams()
    assert one["defaults"] == {name: getattr(defaults, name) for name in SPACE}
    assert one["trials"] == 3 and one["default_value"] == one["history"][0]
    assert one["best"] == min(one["history"])
    SwarmshiftParams(**one["params"])
    check = one["check"]
    assert check["seeds"] == "102" and one["passes"] == (check["best"] < check["defaults"])
    assert read_manifest(tmp_path / "one")["tuned"] == one


def test_the_check_runs_the_values_the_manifest_stores(tmp_path, monkeypatch):
    """The manifest keeps 4 decimals and runs use what it keeps, so the check must
    measure those values, not the trial's unrounded ones."""
    checked = []
    measure = tune_module._measure

    def spy(job):
        if job.seed == 102 and job.policy == "swarmshift":
            checked.append(job.params)
        return measure(job)

    monkeypatch.setattr(tune_module, "_measure", spy)
    section = small(tmp_path, trials=5)  # trial 5 beats the defaults on tiny-full
    assert section["params"] != section["defaults"]  # else the check reruns nothing
    assert section["params"] in checked


def test_tune_keeps_the_other_sections_of_the_manifest(tmp_path):
    (tmp_path / "models.json").write_text(json.dumps({"kept": ["task_times"]}), encoding="utf-8")
    small(tmp_path, trials=1)
    assert read_manifest(tmp_path)["kept"] == ["task_times"]


def test_tuning_seeds_may_not_touch_the_test_seeds(tmp_path):
    with pytest.raises(ValueError, match="test seeds"):
        tune(tmp_path, trials=1, seeds=[3, 100], check_seeds=[102], workers=1)
    with pytest.raises(ValueError, match="test seeds"):
        tune(tmp_path, trials=1, seeds=[100], check_seeds=[9], workers=1)


def test_the_cli_refuses_test_seeds(tmp_path, capsys):
    code = main(["tune", "--seeds", "0,100", "--models-dir", str(tmp_path)])
    assert code == 2 and "test seeds" in capsys.readouterr().err
    assert not (tmp_path / "models.json").exists()


def test_the_default_tuning_seeds_are_the_ones_the_models_were_tuned_on():
    from swarmshift.cli import build_parser
    from swarmshift.grid.suites import parse_seeds
    from swarmshift.ml.store import MODELS_DIR

    args = build_parser().parse_args(["tune"])
    assert args.seeds == tune_module.TUNE_SEEDS == read_manifest(MODELS_DIR)["tuned"]["seeds"]
    seeds = set(parse_seeds(args.seeds))
    assert not seeds & set(parse_seeds(tune_module.CHECK_SEEDS)) and not seeds & set(range(10))
