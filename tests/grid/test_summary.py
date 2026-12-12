"""summary.json: the grid's runs, their stats over seeds, and the comparisons with FIFO."""

import json
import statistics

import pytest

from swarmshift.grid.metrics import METRICS
from swarmshift.grid.summary import (
    LABEL,
    SUMMARY_VERSION,
    GridSummary,
    RunRow,
    dump_summary,
    summarize,
)
from swarmshift.log.writer import export_schema


def row(policy, seed, scenario="peak", suite="main", variant="base", **values):
    metrics = dict.fromkeys(METRICS)
    metrics.update(values)
    return RunRow(
        id=f"{scenario}-{policy}-{seed}",
        suite=suite,
        scenario=scenario,
        variant=variant,
        policy=policy,
        seed=seed,
        params_hash="0" * 16,
        metrics=metrics,
    )


def cell(summary, policy, scenario="peak"):
    (found,) = [c for c in summary.cells if c.policy == policy and c.scenario == scenario]
    return found


def comparison(summary, policy, metric):
    (found,) = [c for c in summary.comparisons if c.policy == policy and c.metric == metric]
    return found


def test_stats_over_seeds():
    rows = [row("fifo", s, idle_min=v) for s, v in enumerate([10.0, 12.0, 17.0])]
    stats = cell(summarize("main", "swarmshift grid", rows), "fifo").stats["idle_min"]
    assert stats.mean == pytest.approx(13.0)
    assert stats.sd == pytest.approx(round(statistics.stdev([10, 12, 17]), 4))
    assert (stats.min, stats.max, stats.n) == (10.0, 17.0, 3)


def test_a_missing_value_is_skipped_and_counted():
    rows = [row("fifo", 0, on_time_share=0.5), row("fifo", 1), row("fifo", 2, on_time_share=0.7)]
    c = cell(summarize("main", "swarmshift grid", rows), "fifo")
    assert c.seeds == [0, 1, 2]
    assert (c.stats["on_time_share"].n, c.stats["on_time_share"].mean) == (2, 0.6)
    assert c.stats["overtime_h"] is None  # no seed measured it


def test_one_seed_has_no_spread():
    stats = cell(summarize("main", "c", [row("fifo", 0, idle_min=4.0)]), "fifo").stats["idle_min"]
    assert (stats.mean, stats.sd, stats.n) == (4.0, None, 1)


def test_policies_are_compared_with_fifo_relative_and_in_points():
    rows = [
        row("fifo", 0, idle_min=100.0, on_time_share=0.60),
        row("fifo", 1, idle_min=80.0, on_time_share=0.70),
        row("swarmshift", 0, idle_min=70.0, on_time_share=0.66),
        row("swarmshift", 1, idle_min=90.0, on_time_share=0.74),
    ]
    s = summarize("main", "c", rows)
    idle = comparison(s, "swarmshift", "idle_min")
    assert (idle.fifo_mean, idle.policy_mean, idle.unit) == (90.0, 80.0, "relative")
    assert idle.change == pytest.approx(-0.1111)
    assert (idle.better_seeds, idle.seeds) == (1, 2)  # 70 < 100, but 90 > 80
    on_time = comparison(s, "swarmshift", "on_time_share")
    assert on_time.unit == "points" and on_time.change == pytest.approx(5.0)
    assert (on_time.better_seeds, on_time.seeds) == (2, 2)
    assert not [c for c in s.comparisons if c.policy == "fifo"]


def test_a_variant_without_fifo_is_compared_with_the_base_variants_fifo():
    rows = [
        row("fifo", 0, suite="ablation", idle_min=100.0),
        row("swarmshift", 0, suite="ablation", idle_min=70.0),
        row("swarmshift", 0, suite="ablation", variant="untuned", idle_min=80.0),
    ]
    s = summarize("ablation", "c", rows)
    found = {c.variant: c for c in s.comparisons if c.metric == "idle_min"}
    assert found["untuned"].fifo_mean == 100.0
    assert found["untuned"].change == pytest.approx(-0.2)
    assert found["base"].change == pytest.approx(-0.3)


def test_a_fifo_mean_of_zero_has_no_relative_change():
    rows = [row("fifo", 0, wrong_location_picks=0), row("greedy", 0, wrong_location_picks=3)]
    c = comparison(summarize("main", "c", rows), "greedy", "wrong_location_picks")
    assert (c.fifo_mean, c.policy_mean, c.change) == (0.0, 3.0, None)
    assert (c.better_seeds, c.seeds) == (0, 1)


def test_better_seeds_counts_only_seeds_both_policies_ran():
    rows = [row("fifo", 0, idle_min=10.0), row("fifo", 1, idle_min=10.0)]
    rows += [row("swarmshift", 1, idle_min=5.0), row("swarmshift", 2, idle_min=5.0)]
    c = comparison(summarize("main", "c", rows), "swarmshift", "idle_min")
    assert (c.better_seeds, c.seeds) == (1, 1)


def test_targets_are_swarmshift_against_fifo_on_peak():
    def kpis(policy, seed, idle, blocked, on_time, wrong):
        return row(
            policy,
            seed,
            idle_min=idle,
            blocked_min=blocked,
            on_time_share=on_time,
            wrong_location_picks=wrong,
        )

    rows = [kpis("fifo", 0, 100.0, 100.0, 0.50, 10), kpis("swarmshift", 0, 75.0, 60.0, 0.56, 6)]
    targets = {t.metric: t for t in summarize("main", "c", rows).targets}
    assert list(targets) == ["idle_min", "blocked_min", "on_time_share", "wrong_location_picks"]
    assert (targets["idle_min"].goal, targets["idle_min"].change) == (-0.2, -0.25)
    assert targets["idle_min"].met and targets["blocked_min"].met
    assert targets["on_time_share"].unit == "points" and targets["on_time_share"].met
    assert (
        targets["wrong_location_picks"].change == -0.4 and not targets["wrong_location_picks"].met
    )
    assert targets["idle_min"].better_seeds == 1


def test_other_suites_and_scenarios_have_no_targets():
    rows = [row("fifo", 0, idle_min=1.0), row("swarmshift", 0, idle_min=0.5)]
    assert summarize("main", "c", rows).targets  # the control: peak in the main suite
    other = [r.model_copy(update={"suite": "sensitivity"}) for r in rows]
    assert summarize("sensitivity", "c", other).targets == []
    normal = [r.model_copy(update={"scenario": "normal"}) for r in rows]
    assert summarize("main", "c", normal).targets == []


def test_the_file_is_the_same_bytes_whatever_the_row_order():
    rows = [
        row(p, s, scenario=sc, idle_min=s + 0.123456789)
        for p in ("fifo", "hungarian")
        for s in range(3)
        for sc in ("normal", "peak")
    ]
    first = dump_summary(summarize("main", "c", rows))
    assert dump_summary(summarize("main", "c", list(reversed(rows)))) == first
    data = json.loads(first)
    assert data["version"] == SUMMARY_VERSION and data["label"] == LABEL
    assert data["runs"][0]["metrics"]["idle_min"] == 0.1235  # four decimals
    assert [r["id"] for r in data["runs"]][:2] == ["normal-fifo-0", "normal-fifo-1"]
    assert GridSummary.model_validate_json(first) == summarize("main", "c", rows)


def test_the_summary_schema_is_written(tmp_path):
    export_schema(tmp_path / "s.json", GridSummary)
    schema = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))
    assert schema["title"] == "GridSummary"
    assert set(schema["required"]) >= {"version", "label", "runs", "cells", "targets"}


def test_the_summary_says_what_each_metric_is():
    metrics = summarize("main", "c", [row("fifo", 0)]).metrics
    assert list(metrics) == list(METRICS)
    assert metrics["on_time_share"].model_dump() == {
        "label": "Orders on their truck (KPI 3)",
        "unit": "share",
        "better": "higher",
        "points": True,
    }
