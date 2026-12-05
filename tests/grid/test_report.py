"""`swarmshift report`: the grid's tables in markdown, every figure labelled simulated."""

import json

from swarmshift.cli import main
from swarmshift.grid.metrics import METRICS
from swarmshift.grid.report import render
from swarmshift.grid.summary import LABEL, RunRow, dump_summary, summarize

COMMAND = "swarmshift grid --suite main --seeds 0-1"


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


def peak_rows():
    fifo = dict(idle_min=100.0, blocked_min=50.0, on_time_share=0.5, wrong_location_picks=10)
    fifo.update(blocked_share=0.071, overtime_h=80.0)
    ours = dict(idle_min=70.0, blocked_min=40.0, on_time_share=0.6, wrong_location_picks=4)
    ours.update(blocked_share=0.069, overtime_h=60.0)
    rows = []
    for seed, bump in ((0, 0.0), (1, 10.0)):
        rows.append(row("fifo", seed, **{**fifo, "idle_min": fifo["idle_min"] + bump}))
        rows.append(row("swarmshift", seed, **{**ours, "idle_min": ours["idle_min"] + bump}))
    rows.append(row("fifo", 0, scenario="normal", idle_min=5.0))
    return rows


def test_the_report_opens_with_the_simulation_label():
    text = render(summarize("main", COMMAND, peak_rows()))
    assert text.splitlines()[0].startswith("# ")
    assert LABEL in "\n".join(text.splitlines()[:4])


def test_each_scenario_has_a_table_of_mean_sd_and_range_by_policy():
    text = render(summarize("main", COMMAND, peak_rows()))
    assert "## peak" in text and "## normal" in text
    assert text.index("## normal") < text.index("## peak")  # the suite's scenario order
    assert "| Metric | fifo | swarmshift |" in text
    assert "| Idle while work waits (KPI 1), min | 105.0 ± 7.1 (100.0 to 110.0) |" in text
    assert "| Orders on their truck (KPI 3), % | 50.0 ± 0.0 (50.0 to 50.0) |" in text
    assert "| Wrong-location picks (KPI 4) | 10.0 ± 0.0 (10.0 to 10.0) |" in text
    assert "| Idle while work waits (KPI 1), min | 5.0, 1 seed |" in text  # normal


def test_each_scenario_compares_the_policies_with_fifo():
    text = render(summarize("main", COMMAND, peak_rows()))
    assert "| Against FIFO | swarmshift |" in text
    assert "| Idle while work waits (KPI 1) | -28.6% (2 of 2 seeds better) |" in text
    assert "| Orders on their truck (KPI 3) | +10.0 pts (2 of 2 seeds better) |" in text


def test_the_targets_table_says_what_was_met():
    text = render(summarize("main", COMMAND, peak_rows()))
    assert "| KPI | Goal | Measured | Seeds better | Met |" in text
    assert "| Idle while work waits (KPI 1) | -20% | -28.6% | 2 of 2 | yes |" in text
    assert "| Orders on their truck (KPI 3) | +5 pts | +10.0 pts | 2 of 2 | yes |" in text
    assert "| Blocked in aisles (KPI 2) | -30% | -20.0% | 2 of 2 | no |" in text


def test_fifo_blocked_share_on_peak_is_set_against_gue_et_al():
    text = render(summarize("main", COMMAND, peak_rows()))
    assert "FIFO's blocked share of time on foot on peak is 7.1%" in text
    assert "Gue, Meller and Skufca (2006) report 2 to 11%" in text
    assert "inside that range" in text


def test_every_table_is_followed_by_the_command_that_made_it():
    text = render(summarize("main", COMMAND, peak_rows()), wage_lkr=1500)
    heads = ("\n| Metric |", "\n| KPI |", "\n| Scenario |")
    tables = sum(text.count(head) for head in heads)
    assert tables == 4  # normal, peak, the targets and the overtime price
    assert text.count(f"Reproduce: `{COMMAND}`") == tables


def test_a_wage_prices_overtime_as_an_assumption():
    summary = summarize("main", COMMAND, peak_rows())
    assert "LKR" not in render(summary)
    text = render(summary, wage_lkr=1500)
    assert "Overtime priced at LKR 1,500 an hour (an assumption" in text
    assert "| peak | fifo | 80.0 | LKR 120,000 |" in text
    assert "| peak | swarmshift | 60.0 | LKR 90,000 |" in text


def test_the_sensitivity_report_names_each_setting():
    rows = [
        row(p, 0, suite="sensitivity", variant=v, idle_min=1.0)
        for p in ("fifo", "swarmshift")
        for v in ("task_times_80", "staff_120")
    ]
    text = render(summarize("sensitivity", "swarmshift grid --suite sensitivity", rows))
    assert "## peak, task times 80%" in text and "## peak, staffing 120%" in text
    assert text.index("task times 80%") < text.index("staffing 120%")
    assert "Targets" not in text


def test_report_command_prints_the_tables(tmp_path, capsys):
    path = tmp_path / "summary.json"
    path.write_text(dump_summary(summarize("main", COMMAND, peak_rows())))
    assert main(["report", str(path), "--wage-lkr", "1500"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("# ") and "LKR 1,500" in out


def test_report_command_refuses_a_file_that_is_not_a_summary(tmp_path, capsys):
    path = tmp_path / "summary.json"
    path.write_text(json.dumps({"runs": []}))
    assert main(["report", str(path)]) == 2
    assert "is not a grid summary" in capsys.readouterr().err
