"""The brief's two test scenarios (spec §5.3, §5.6): input, baseline, result and metric."""

from pathlib import PurePosixPath, PureWindowsPath

from swarmshift.grid.brief import brief_rows, describe_input, shown
from swarmshift.grid.metrics import METRICS
from swarmshift.grid.report import render
from swarmshift.grid.suites import BRIEF_SCENARIOS
from swarmshift.grid.summary import RunRow, summarize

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


def brief_runs(scenarios=("normal", "spike")):
    fifo = dict(idle_min=100.0, blocked_min=50.0, on_time_share=0.5, wrong_location_picks=10)
    ours = dict(idle_min=70.0, blocked_min=40.0, on_time_share=0.6, wrong_location_picks=4)
    rows = []
    for scenario in scenarios:
        for seed, bump in ((0, 0.0), (1, 10.0)):
            for policy, kpis in (("fifo", fifo), ("swarmshift", ours)):
                values = {**kpis, "idle_min": kpis["idle_min"] + bump}
                rows.append(row(policy, seed, scenario=scenario, **values))
    return rows


def test_the_brief_scenarios_are_normal_and_spike():
    assert [name for name, _ in BRIEF_SCENARIOS] == ["normal", "spike"]


def test_describe_input_counts_roles_and_names_the_surge():
    text = describe_input("spike", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9])
    assert text.startswith("`spike`: the 20-aisle scenario warehouse, 06:00 for 8 hours")
    assert "22 pickers, 2 counters, 6 reach-truck drivers and 4 forklift drivers" in text
    assert "912 order lines an hour, +60% for 60 minutes from 10:30" in text
    assert "Online Retail II" in text
    assert "20 pallets on each inbound truck" in text
    assert "seeds 0 to 9" in text
    assert "`data/assumptions.yaml`" in text


def test_describe_input_of_normal_has_its_own_staff_and_volume():
    text = describe_input("normal", [0])
    assert "16 pickers, 2 counters" in text and "334 order lines an hour;" in text
    assert "; seed 0. Every speed" in text and "+60%" not in text


def test_brief_rows_give_the_four_fields():
    summary = summarize("main", COMMAND, brief_runs())
    rows = brief_rows(summary, "spike")
    assert [field for field, _ in rows] == ["Input", "Baseline", "Result", "Metric"]
    fields = dict(rows)
    assert "FIFO" in fields["Baseline"] and "the same seeds" in fields["Baseline"]
    result = fields["Result"]
    assert "Idle while work waits (KPI 1): 75.0 ± 7.1 min against FIFO's 105.0 ± 7.1 min" in result
    assert "-28.6%, better on 2 of 2 seeds" in result
    assert "Orders on their truck (KPI 3): 60.0 ± 0.0% against FIFO's 50.0 ± 0.0%" in result
    assert "+10.0 pts" in result
    assert "Wrong-location picks (KPI 4): 4.0 ± 0.0 against FIFO's 10.0 ± 0.0, -60.0%" in result
    assert result.count("<br>") == 3  # one KPI a line in a markdown table cell
    assert "true state in simulation" in fields["Metric"]
    assert "assumed" in fields["Metric"] and "synthetic" in fields["Metric"]


def test_brief_rows_need_both_policies():
    summary = summarize("main", COMMAND, [r for r in brief_runs() if r.policy == "fifo"])
    assert brief_rows(summary, "spike") is None


def test_report_leads_with_the_brief_scenarios():
    text = render(summarize("main", COMMAND, brief_runs()))
    head = "## The brief's two test scenarios"
    assert head in text
    assert text.index(head) < text.index("## normal")
    assert "### Normal conditions, `normal`" in text
    assert "### Stress: an order surge, `spike`" in text
    assert "| Field | normal |" in text and "| Input | `normal`: the 20-aisle" in text
    brief = text[text.index(head) : text.index("## normal")]
    assert brief.count(f"Reproduce: `{COMMAND}`") == 1


def test_report_without_a_brief_scenario_says_which():
    text = render(summarize("main", COMMAND, brief_runs(("normal",))))
    assert "### Normal conditions" not in text
    assert "The brief's two test scenarios need normal and spike; this grid has no spike." in text


def test_the_sensitivity_report_has_no_brief_section():
    rows = [row("fifo", 0, suite="sensitivity", variant="task_times_80", idle_min=1.0)]
    assert "brief's two" not in render(summarize("sensitivity", COMMAND, rows))


def test_report_without_the_scenario_files_says_where_it_looked(tmp_path):
    text = render(summarize("main", COMMAND, brief_runs()), scenarios_dir=tmp_path)
    assert "### Normal conditions" not in text
    assert f"The brief's inputs are read from the scenario files, and {tmp_path} has no " in text
    assert "## normal" in text  # the rest of the report still prints


def test_a_shown_path_uses_forward_slashes_on_windows_too():
    repo = PureWindowsPath(r"C:\repo")
    assert shown(repo / "data" / "assumptions.yaml", repo) == "data/assumptions.yaml"
    assert shown(PureWindowsPath(r"D:\elsewhere\assumptions.yaml"), repo) == "assumptions.yaml"
    assert shown(PurePosixPath("/repo/data/a.yaml"), PurePosixPath("/repo")) == "data/a.yaml"
    assert shown(PurePosixPath("/other/a.yaml"), PurePosixPath("/repo")) == "a.yaml"
